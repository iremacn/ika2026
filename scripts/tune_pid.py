#!/usr/bin/env python3
"""
PID Ayarlama (Tuning) ROS 2 Node'u
=====================================
Teknofest IKA 2026 - İnsansız Kara Aracı

Bu ROS 2 node'u, motor kontrol döngüsünün PID parametrelerini ayarlamak için
step response analizi yapar.

İşlev:
  1. /motor_cmd topic'ine step girdi (basamak fonksiyonu) yayınlar
  2. /motor_feedback topic'inden yanıt verisini kaydeder
  3. Zaman - hedef - gerçek hız grafiği çizer
  4. Kontrol performans metriklerini hesaplar:
     - Overshoot (aşım) yüzdesi
     - Settling time (yerleşme süresi)
     - Rise time (yükselme süresi)
     - Steady-state error (kararlı durum hatası)
  5. Sonuçları CSV dosyasına kaydeder

Topic'ler:
  Abone: /motor_feedback (std_msgs/Float64 veya geometry_msgs/Twist)
  Yayın:  /motor_cmd (std_msgs/Float64 veya geometry_msgs/Twist)

Kullanım:
  # Temel kullanım (step input = 1.0 m/s, süre = 10 saniye)
  ros2 run ika_bringup tune_pid  # Eğer pakete eklenmişse
  # veya doğrudan:
  python3 tune_pid.py

  # Özel parametrelerle
  python3 tune_pid.py --step-value 2.0 --duration 15 --output pid_results.csv

  # Farklı topic'lerle
  python3 tune_pid.py --cmd-topic /cmd_vel --feedback-topic /odom_vel

  # Tekrarlanan testler (PID parametrelerini değiştirip karşılaştırma)
  python3 tune_pid.py --step-value 1.5 --label "Kp=1.0_Ki=0.1_Kd=0.01"

Gereksinimler:
  - ROS 2 (Humble/Iron/Jazzy)
  - pip install matplotlib numpy
"""

import argparse
import csv
import os
import signal
import sys
import time
from datetime import datetime

import numpy as np

try:
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
    from std_msgs.msg import Float64
except ImportError:
    print("[HATA] ROS 2 Python paketleri bulunamadı!")
    print("  ROS 2 ortamını kaynaklayın: source /opt/ros/<distro>/setup.bash")
    sys.exit(1)

try:
    from geometry_msgs.msg import Twist
    HAS_TWIST = True
except ImportError:
    HAS_TWIST = False

try:
    import matplotlib
    matplotlib.use("Agg")  # GUI olmadan çalışabilmesi için
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False
    print("[UYARI] matplotlib kurulu değil. Grafik oluşturulamayacak.")
    print("  Kurmak için: pip install matplotlib")


class PIDTunerNode(Node):
    """
    PID ayarlama için step response analizi yapan ROS 2 node'u.

    Bu node:
    - Belirli bir süre boyunca step girdi yayınlar
    - Motordan gelen yanıtı kaydeder
    - Test sonunda analiz yapar ve grafik çizer
    """

    def __init__(
        self,
        step_value: float = 1.0,
        duration: float = 10.0,
        settle_threshold: float = 0.02,
        cmd_topic: str = "/motor_cmd",
        feedback_topic: str = "/motor_feedback",
        use_twist: bool = False,
        output_csv: str = "pid_step_response.csv",
        output_plot: str = "pid_step_response.png",
        label: str = "",
        pre_delay: float = 2.0,
        post_delay: float = 3.0,
    ):
        super().__init__("pid_tuner")

        self.step_value = step_value
        self.duration = duration
        self.settle_threshold = settle_threshold
        self.use_twist = use_twist
        self.output_csv = output_csv
        self.output_plot = output_plot
        self.label = label or f"step_{step_value}"
        self.pre_delay = pre_delay
        self.post_delay = post_delay

        # Veri kayıt yapıları
        self.time_data = []       # Zaman damgaları (saniye)
        self.target_data = []     # Hedef değerler
        self.actual_data = []     # Gerçek (feedback) değerler

        # Durum değişkenleri
        self.test_start_time = None
        self.step_active = False
        self.test_complete = False
        self.latest_feedback = 0.0
        self.feedback_received = False

        # QoS profili
        qos = QoSProfile(
            reliability=ReliabilityPolicy.RELIABLE,
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
        )

        # Publisher ve Subscriber oluştur
        if use_twist and HAS_TWIST:
            self.cmd_pub = self.create_publisher(Twist, cmd_topic, qos)
            self.feedback_sub = self.create_subscription(
                Twist, feedback_topic, self._twist_feedback_callback, qos
            )
            self.get_logger().info(f"Twist modu: cmd={cmd_topic}, feedback={feedback_topic}")
        else:
            self.cmd_pub = self.create_publisher(Float64, cmd_topic, qos)
            self.feedback_sub = self.create_subscription(
                Float64, feedback_topic, self._float_feedback_callback, qos
            )
            self.get_logger().info(f"Float64 modu: cmd={cmd_topic}, feedback={feedback_topic}")

        # Ana döngü zamanlayıcısı (50 Hz)
        self.control_timer = self.create_timer(0.02, self._control_loop)

        # Durum bilgisi
        self.get_logger().info("=" * 50)
        self.get_logger().info("  PID Tuner Node başlatıldı")
        self.get_logger().info(f"  Step değeri   : {step_value}")
        self.get_logger().info(f"  Test süresi   : {duration} s")
        self.get_logger().info(f"  Ön bekleme    : {pre_delay} s")
        self.get_logger().info(f"  Son bekleme   : {post_delay} s")
        self.get_logger().info(f"  Etiket        : {self.label}")
        self.get_logger().info("=" * 50)

        self.test_start_time = self.get_clock().now()

    def _float_feedback_callback(self, msg: Float64):
        """Float64 feedback mesajını işle."""
        self.latest_feedback = msg.data
        self.feedback_received = True

    def _twist_feedback_callback(self, msg):
        """Twist feedback mesajını işle (linear.x kullanılır)."""
        self.latest_feedback = msg.linear.x
        self.feedback_received = True

    def _publish_command(self, value: float):
        """Komut mesajını yayınla."""
        if self.use_twist and HAS_TWIST:
            msg = Twist()
            msg.linear.x = value
            self.cmd_pub.publish(msg)
        else:
            msg = Float64()
            msg.data = value
            self.cmd_pub.publish(msg)

    def _control_loop(self):
        """
        Ana kontrol döngüsü (50 Hz).

        Test aşamaları:
        1. Ön bekleme (pre_delay): Sistemi sıfırla, 0 komutu gönder
        2. Step girdi (duration): Hedef değeri gönder ve yanıtı kaydet
        3. Son bekleme (post_delay): Step sonrası yanıtı kaydet (0 gönder)
        4. Test tamamlandı: Analiz yap ve çık
        """
        if self.test_complete:
            return

        now = self.get_clock().now()
        elapsed = (now - self.test_start_time).nanoseconds / 1e9

        # Aşama 1: Ön bekleme
        if elapsed < self.pre_delay:
            self._publish_command(0.0)
            return

        # Zaman ofseti (step başlangıcından itibaren)
        t = elapsed - self.pre_delay
        total_test_time = self.duration + self.post_delay

        if t > total_test_time:
            # Test tamamlandı
            self._publish_command(0.0)
            self.test_complete = True
            self.get_logger().info("Test tamamlandı! Analiz yapılıyor...")
            self._analyze_and_save()
            return

        # Aşama 2 & 3: Step girdi ve sonrası
        if t <= self.duration:
            # Step aktif
            target = self.step_value
            self._publish_command(target)
        else:
            # Step bitti, 0 gönder (settling gözlemi)
            target = 0.0
            self._publish_command(0.0)

        # Veri kaydet
        self.time_data.append(t)
        self.target_data.append(target)
        self.actual_data.append(self.latest_feedback)

        # Periyodik durum bildirimi
        if len(self.time_data) % 250 == 0:  # Her 5 saniyede
            if self.feedback_received:
                self.get_logger().info(
                    f"  t={t:.1f}s | hedef={target:.2f} | gerçek={self.latest_feedback:.2f}"
                )
            else:
                self.get_logger().warn(
                    f"  t={t:.1f}s | Feedback alınamıyor! Topic'i kontrol edin."
                )

    def _analyze_and_save(self):
        """Step response verilerini analiz et, grafik çiz ve kaydet."""
        if len(self.time_data) < 10:
            self.get_logger().error("Yeterli veri toplanamadı!")
            rclpy.shutdown()
            return

        t = np.array(self.time_data)
        target = np.array(self.target_data)
        actual = np.array(self.actual_data)

        # Sadece step aktif olan bölümü analiz et
        step_mask = t <= self.duration
        t_step = t[step_mask]
        actual_step = actual[step_mask]

        if len(t_step) < 5:
            self.get_logger().error("Step bölümünde yeterli veri yok!")
            rclpy.shutdown()
            return

        # --- Performans Metrikleri ---
        steady_state = np.mean(actual_step[-int(len(actual_step) * 0.1):])

        # Overshoot (aşım)
        if self.step_value > 0:
            peak = np.max(actual_step)
            overshoot_pct = max(0, (peak - self.step_value) / self.step_value * 100)
        else:
            peak = np.min(actual_step)
            overshoot_pct = max(0, (self.step_value - peak) / abs(self.step_value) * 100) if self.step_value != 0 else 0

        # Rise time (yükselme süresi): %10'dan %90'a ulaşma süresi
        target_10 = 0.1 * self.step_value
        target_90 = 0.9 * self.step_value
        rise_time = None

        t10_idx = np.where(actual_step >= target_10)[0]
        t90_idx = np.where(actual_step >= target_90)[0]

        if len(t10_idx) > 0 and len(t90_idx) > 0:
            rise_time = t_step[t90_idx[0]] - t_step[t10_idx[0]]

        # Settling time (yerleşme süresi): Son kez tolerans bandı dışına çıktığı an
        settling_time = None
        tolerance = self.settle_threshold * abs(self.step_value)
        upper = self.step_value + tolerance
        lower = self.step_value - tolerance

        # Sondan başa doğru tara
        for i in range(len(actual_step) - 1, -1, -1):
            if actual_step[i] > upper or actual_step[i] < lower:
                if i < len(actual_step) - 1:
                    settling_time = t_step[i + 1]
                break

        # Steady-state error (kararlı durum hatası)
        ss_error = abs(self.step_value - steady_state)
        ss_error_pct = (ss_error / abs(self.step_value) * 100) if self.step_value != 0 else 0

        # --- Sonuçları yazdır ---
        self.get_logger().info("")
        self.get_logger().info("=" * 55)
        self.get_logger().info("  STEP RESPONSE ANALİZ SONUÇLARI")
        self.get_logger().info("=" * 55)
        self.get_logger().info(f"  Etiket             : {self.label}")
        self.get_logger().info(f"  Step Değeri        : {self.step_value}")
        self.get_logger().info(f"  Kararlı Durum      : {steady_state:.4f}")
        self.get_logger().info(f"  Tepe Değeri        : {peak:.4f}")
        self.get_logger().info(f"")
        self.get_logger().info(f"  Overshoot          : {overshoot_pct:.2f}%")
        self.get_logger().info(f"  Rise Time          : {rise_time:.4f} s" if rise_time else "  Rise Time          : N/A")
        self.get_logger().info(f"  Settling Time      : {settling_time:.4f} s" if settling_time else "  Settling Time      : N/A")
        self.get_logger().info(f"  SS Error           : {ss_error:.4f} ({ss_error_pct:.2f}%)")
        self.get_logger().info(f"  Veri Noktası Sayısı: {len(t)}")
        self.get_logger().info("=" * 55)

        # Kalite değerlendirmesi
        self.get_logger().info("")
        if overshoot_pct < 5 and ss_error_pct < 2 and settling_time and settling_time < self.duration * 0.3:
            self.get_logger().info("  Değerlendirme: MÜKEMMEL - PID parametreleri iyi ayarlanmış")
        elif overshoot_pct < 15 and ss_error_pct < 5:
            self.get_logger().info("  Değerlendirme: İYİ - Küçük iyileştirmeler yapılabilir")
        elif overshoot_pct < 25:
            self.get_logger().info("  Değerlendirme: KABUL EDİLEBİLİR - D kazancını artırmayı deneyin")
        else:
            self.get_logger().info("  Değerlendirme: İYİLEŞTİRME GEREKLİ")
            self.get_logger().info("    Öneriler:")
            if overshoot_pct > 20:
                self.get_logger().info("    - P kazancını azaltın veya D kazancını artırın")
            if ss_error_pct > 5:
                self.get_logger().info("    - I kazancını artırın (kararlı durum hatası yüksek)")
            if settling_time and settling_time > self.duration * 0.5:
                self.get_logger().info("    - P kazancını artırın (yanıt çok yavaş)")

        # --- CSV kaydet ---
        self._save_csv(t, target, actual, {
            "label": self.label,
            "step_value": self.step_value,
            "overshoot_pct": overshoot_pct,
            "rise_time": rise_time,
            "settling_time": settling_time,
            "ss_error": ss_error,
            "ss_error_pct": ss_error_pct,
            "steady_state": steady_state,
            "peak": peak,
        })

        # --- Grafik çiz ---
        if HAS_MATPLOTLIB:
            self._plot_response(t, target, actual, {
                "overshoot_pct": overshoot_pct,
                "rise_time": rise_time,
                "settling_time": settling_time,
                "ss_error_pct": ss_error_pct,
            })

        # Node'u kapat
        self.get_logger().info(f"\n[BİLGİ] Sonuçlar kaydedildi:")
        self.get_logger().info(f"  CSV   : {self.output_csv}")
        if HAS_MATPLOTLIB:
            self.get_logger().info(f"  Grafik: {self.output_plot}")

        # Güvenli kapatma için timer'ı durdur
        self.control_timer.cancel()
        rclpy.shutdown()

    def _save_csv(self, t: np.ndarray, target: np.ndarray, actual: np.ndarray, metrics: dict):
        """Step response verilerini ve metrikleri CSV'ye kaydet."""
        with open(self.output_csv, "w", newline="") as f:
            writer = csv.writer(f)

            # Meta bilgiler (yorum satırları)
            writer.writerow(["# Teknofest IKA 2026 - PID Step Response"])
            writer.writerow([f"# Tarih: {datetime.now().isoformat()}"])
            writer.writerow([f"# Etiket: {metrics['label']}"])
            writer.writerow([f"# Step Degeri: {metrics['step_value']}"])
            writer.writerow([f"# Overshoot: {metrics['overshoot_pct']:.2f}%"])
            writer.writerow([f"# Rise Time: {metrics['rise_time']}" if metrics['rise_time'] else "# Rise Time: N/A"])
            writer.writerow([f"# Settling Time: {metrics['settling_time']}" if metrics['settling_time'] else "# Settling Time: N/A"])
            writer.writerow([f"# SS Error: {metrics['ss_error']:.4f} ({metrics['ss_error_pct']:.2f}%)"])
            writer.writerow([])

            # Veri başlıkları
            writer.writerow(["time_s", "target", "actual", "error"])

            # Veri satırları
            for i in range(len(t)):
                error = target[i] - actual[i]
                writer.writerow([f"{t[i]:.4f}", f"{target[i]:.4f}", f"{actual[i]:.4f}", f"{error:.4f}"])

        self.get_logger().info(f"[BİLGİ] CSV kaydedildi: {self.output_csv}")

    def _plot_response(self, t: np.ndarray, target: np.ndarray, actual: np.ndarray, metrics: dict):
        """Step response grafiğini çiz ve kaydet."""
        fig, axes = plt.subplots(2, 1, figsize=(12, 8), height_ratios=[3, 1])

        # --- Üst grafik: Step Response ---
        ax1 = axes[0]
        ax1.plot(t, target, "b--", linewidth=1.5, label="Hedef (Step)", alpha=0.7)
        ax1.plot(t, actual, "r-", linewidth=1.5, label="Gercek (Feedback)")

        # Tolerans bandı
        tolerance = self.settle_threshold * abs(self.step_value)
        ax1.fill_between(
            t,
            self.step_value - tolerance,
            self.step_value + tolerance,
            alpha=0.1,
            color="green",
            label=f"Yerlesme bandi (±{self.settle_threshold * 100:.0f}%)",
        )

        # Metrik işaretleri
        if metrics["settling_time"]:
            ax1.axvline(
                metrics["settling_time"],
                color="green",
                linestyle=":",
                alpha=0.7,
                label=f"Yerlesme: {metrics['settling_time']:.2f}s",
            )

        if metrics["rise_time"]:
            ax1.annotate(
                f"Rise: {metrics['rise_time']:.3f}s",
                xy=(0.02, 0.95),
                xycoords="axes fraction",
                fontsize=9,
                bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.7),
            )

        ax1.set_ylabel("Hiz (m/s)")
        ax1.set_title(
            f"PID Step Response - {self.label}\n"
            f"Overshoot: {metrics['overshoot_pct']:.1f}% | "
            f"SS Hata: {metrics['ss_error_pct']:.1f}%",
            fontsize=12,
        )
        ax1.legend(loc="lower right", fontsize=9)
        ax1.grid(True, alpha=0.3)

        # --- Alt grafik: Hata ---
        ax2 = axes[1]
        error = target - actual
        ax2.plot(t, error, "k-", linewidth=1.0, label="Hata (target - actual)")
        ax2.axhline(0, color="gray", linestyle="-", alpha=0.3)
        ax2.fill_between(t, error, alpha=0.3, color="orange")
        ax2.set_xlabel("Zaman (s)")
        ax2.set_ylabel("Hata")
        ax2.legend(loc="upper right", fontsize=9)
        ax2.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig(self.output_plot, dpi=150, bbox_inches="tight")
        self.get_logger().info(f"[BİLGİ] Grafik kaydedildi: {self.output_plot}")
        plt.close()


def main():
    parser = argparse.ArgumentParser(
        description="PID Ayarlama (Step Response Analizi) - Teknofest IKA 2026",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  # Temel kullanım
  %(prog)s --step-value 1.0 --duration 10

  # Özel topic'ler ve Twist mesajı
  %(prog)s --cmd-topic /cmd_vel --feedback-topic /odom_vel --use-twist

  # Farklı PID ayarlarını etiketle
  %(prog)s --step-value 1.5 --label "Kp2.0_Ki0.5_Kd0.1"

  # Hızlı test
  %(prog)s --step-value 0.5 --duration 5 --pre-delay 1 --post-delay 2

İpuçları:
  - Farklı PID değerleriyle test yapıp CSV'leri karşılaştırın
  - Overshoot yüksekse: Kd artırın veya Kp azaltın
  - SS hatası yüksekse: Ki artırın
  - Yanıt yavaşsa: Kp artırın
        """,
    )

    parser.add_argument(
        "--step-value",
        type=float,
        default=1.0,
        help="Step girdi değeri (m/s, varsayılan: 1.0)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="Step süresi (saniye, varsayılan: 10.0)",
    )
    parser.add_argument(
        "--settle-threshold",
        type=float,
        default=0.02,
        help="Yerleşme eşiği (oran, varsayılan: 0.02 = %%2)",
    )
    parser.add_argument(
        "--cmd-topic",
        type=str,
        default="/motor_cmd",
        help="Komut topic'i (varsayılan: /motor_cmd)",
    )
    parser.add_argument(
        "--feedback-topic",
        type=str,
        default="/motor_feedback",
        help="Feedback topic'i (varsayılan: /motor_feedback)",
    )
    parser.add_argument(
        "--use-twist",
        action="store_true",
        help="geometry_msgs/Twist mesaj tipi kullan (linear.x)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="pid_step_response.csv",
        help="Çıktı CSV dosyası (varsayılan: pid_step_response.csv)",
    )
    parser.add_argument(
        "--plot",
        type=str,
        default="pid_step_response.png",
        help="Çıktı grafik dosyası (varsayılan: pid_step_response.png)",
    )
    parser.add_argument(
        "--label",
        type=str,
        default="",
        help="Test etiketi (ör: 'Kp1.0_Ki0.1_Kd0.01')",
    )
    parser.add_argument(
        "--pre-delay",
        type=float,
        default=2.0,
        help="Step öncesi bekleme süresi (varsayılan: 2.0s)",
    )
    parser.add_argument(
        "--post-delay",
        type=float,
        default=3.0,
        help="Step sonrası kayıt süresi (varsayılan: 3.0s)",
    )

    args = parser.parse_args()

    # ROS 2 başlat
    rclpy.init(args=None)

    node = PIDTunerNode(
        step_value=args.step_value,
        duration=args.duration,
        settle_threshold=args.settle_threshold,
        cmd_topic=args.cmd_topic,
        feedback_topic=args.feedback_topic,
        use_twist=args.use_twist,
        output_csv=args.output,
        output_plot=args.plot,
        label=args.label,
        pre_delay=args.pre_delay,
        post_delay=args.post_delay,
    )

    # Ctrl+C ile güvenli kapatma
    def signal_handler(sig, frame):
        node.get_logger().info("\nKullanıcı tarafından durduruldu (Ctrl+C)")
        node._publish_command(0.0)  # Motoru durdur
        node.control_timer.cancel()
        rclpy.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    try:
        rclpy.spin(node)
    except Exception:
        pass
    finally:
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
