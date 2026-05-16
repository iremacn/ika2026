#!/usr/bin/env python3
"""
KTR yazılım bölümü için ek görseller üretir.

Çıktı: docs/ktr/figures/*.png

Çalıştırma:
    python3 docs/ktr/figures/generate_figures.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))


def fig_fps_comparison():
    """Şekil 1: Inference Hızı — CPU vs TensorRT FP16 (Jetson Orin Nano)."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    modes = ["CPU mode\n(PyTorch)", "TensorRT FP16\n(Jetson GPU)"]
    fps = [1.6, 258.9]
    colors = ["#cc4444", "#22aa55"]
    bars = ax.bar(modes, fps, color=colors, width=0.55, edgecolor="black", linewidth=1.5)
    ax.axhline(y=30, color="orange", linestyle="--", linewidth=2, label="Yarış hedefi: 30 FPS")
    ax.set_ylabel("FPS (Frame per Second)", fontsize=13, fontweight="bold")
    ax.set_title("YOLOv8n best-3.engine — Inference Performansı\n(Jetson Orin Nano 8GB, 2026-05-16)",
                 fontsize=14, fontweight="bold")
    ax.set_ylim(0, 290)
    for b, v in zip(bars, fps):
        ax.text(b.get_x() + b.get_width()/2, v + 5, f"{v} FPS", ha="center",
                fontsize=14, fontweight="bold")
    ax.text(0, 35, "Hedef altı", ha="center", color="#cc4444", fontsize=10, fontweight="bold")
    ax.text(1, 240, "162x hızlanma\n8.6x hedef üstü", ha="center", color="#22aa55",
            fontsize=11, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#ddffdd", edgecolor="#22aa55"))
    ax.legend(loc="upper left", fontsize=11)
    ax.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    p = os.path.join(OUT, "fig1_fps_comparison.png")
    plt.savefig(p, dpi=150, bbox_inches="tight")
    plt.close()
    return p


def fig_test_pyramid():
    """Şekil 2: Test Piramidi — birim + smoke + entegrasyon."""
    fig, ax = plt.subplots(figsize=(9, 6))
    layers = [
        ("Sistem Testleri\n(saha — donanım gelince)", 0.95, 0.20, "#ff8866"),
        ("Entegrasyon Testleri\n(Docker + Gazebo sim)", 0.70, 0.40, "#ffcc66"),
        ("Birim Testleri\n123/123 ✅ + Smoke 37/37 ✅", 0.30, 0.65, "#88dd88"),
    ]
    y = 0
    for label, h, w, color in layers:
        ax.add_patch(mpatches.Rectangle(((1-w)/2, y), w, h, facecolor=color,
                                        edgecolor="black", linewidth=1.5))
        ax.text(0.5, y + h/2, label, ha="center", va="center",
                fontsize=12, fontweight="bold")
        y += h
    ax.text(1.05, 0.15, "Yavaş, pahalı,\nsahaya bağımlı", fontsize=9, color="#aa4422",
            style="italic", va="center")
    ax.text(1.05, 0.50, "Otomatik (Docker)\nROS topic akışı", fontsize=9, color="#aa6622",
            style="italic", va="center")
    ax.text(1.05, 1.30, "Hızlı, ucuz, sıkça\nkoşar (CI/CD)", fontsize=9, color="#226622",
            style="italic", va="center")
    ax.set_xlim(-0.05, 1.7)
    ax.set_ylim(-0.05, 1.95)
    ax.axis("off")
    ax.set_title("İKA 2026 Test Stratejisi — 3 Seviyeli Piramit",
                 fontsize=14, fontweight="bold")
    plt.tight_layout()
    p = os.path.join(OUT, "fig2_test_pyramid.png")
    plt.savefig(p, dpi=150, bbox_inches="tight")
    plt.close()
    return p


def fig_dataset_balance():
    """Şekil 3: Roboflow dataset sınıf dağılımı (dengesizlik kanıtı)."""
    fig, ax = plt.subplots(figsize=(11, 6))
    classes = [
        "sign_05", "sign_06", "sign_09", "sign_08", "sign_10", "sign_11",
        "sign_04", "sign_stop", "sign_07", "sign_01", "sign_02",
        "target", "sign_03", "sign_11_end"
    ]
    counts = [25, 26, 34, 36, 42, 42, 49, 55, 58, 78, 81, 109, 110, 149]
    colors = []
    for c in counts:
        if c >= 100:
            colors.append("#22aa55")  # yeterli
        elif c >= 50:
            colors.append("#ffaa44")  # sınırda
        else:
            colors.append("#cc4444")  # zayıf

    bars = ax.barh(classes, counts, color=colors, edgecolor="black", linewidth=0.8)
    ax.axvline(x=100, color="green", linestyle="--", linewidth=1.5,
               label="Önerilen min: 100 örnek")
    ax.axvline(x=50, color="orange", linestyle="--", linewidth=1.5,
               label="Sınırda eşik: 50 örnek")
    ax.set_xlabel("Etiketli Örnek Sayısı", fontsize=12, fontweight="bold")
    ax.set_title("Roboflow Dataset Sınıf Dağılımı (751 görüntü, 16 sınıf)\n"
                 "Yeşil: yeterli (≥100), Turuncu: sınırda (50-99), Kırmızı: zayıf (<50)",
                 fontsize=13, fontweight="bold")
    for b, v in zip(bars, counts):
        ax.text(v + 2, b.get_y() + b.get_height()/2, str(v), va="center", fontsize=10)
    ax.legend(loc="lower right", fontsize=10)
    ax.grid(axis="x", alpha=0.3)
    plt.tight_layout()
    p = os.path.join(OUT, "fig3_dataset_balance.png")
    plt.savefig(p, dpi=150, bbox_inches="tight")
    plt.close()
    return p


def fig_ensemble_architecture():
    """Şekil 4: 3-modelli YOLO ensemble + LIDAR tracker mimarisi."""
    fig, ax = plt.subplots(figsize=(12, 7))

    def box(x, y, w, h, text, color="#dde7ff", text_color="black", fontsize=10, bold=True):
        rect = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                              facecolor=color, edgecolor="black", linewidth=1.4)
        ax.add_patch(rect)
        ax.text(x + w/2, y + h/2, text, ha="center", va="center",
                fontsize=fontsize, fontweight="bold" if bold else "normal", color=text_color)

    def arrow(x1, y1, x2, y2, label="", color="black"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                     arrowstyle="->", mutation_scale=15,
                                     color=color, linewidth=1.5))
        if label:
            mx, my = (x1+x2)/2, (y1+y2)/2
            ax.text(mx + 0.1, my + 0.05, label, fontsize=8, color=color, style="italic")

    # Sensors
    box(0.5, 6, 2.4, 0.7, "Ön Kamera\n(IMX335 USB)", color="#ffeecc")
    box(0.5, 4.5, 2.4, 0.7, "RPLIDAR S2\n(USB)", color="#ffeecc")

    # YOLO Multi-model
    box(4, 6.4, 5, 0.7, "yolo_detector_node (multi-model loader)", color="#cce0ff", fontsize=11)
    box(4, 5.4, 1.5, 0.7, "cone_best\n.engine\n1 sınıf", color="#aaccff", fontsize=9)
    box(5.7, 5.4, 1.5, 0.7, "barrier_best\n.engine\n1 sınıf", color="#aaccff", fontsize=9)
    box(7.4, 5.4, 1.5, 0.7, "best-3.engine\n15 sınıf\n258.9 FPS", color="#88bbff", fontsize=9)

    # LIDAR tracker
    box(4, 4.5, 5, 0.7, "moving_obstacle_tracker (DBSCAN + Kalman)", color="#ccffcc", fontsize=10)

    # sign_reader
    box(4, 3.4, 5, 0.7, "sign_reader_node\n(/detections → sign_NN, sign_11_end, stop)", color="#ffd6a5", fontsize=9)

    # FSM
    box(4, 2, 5, 0.9, "FSM (ika_fsm)\n14 state, YARIS_TAMAMLANDI dahil", color="#ffb3ba", fontsize=11)

    # Outputs
    box(10, 4.7, 2.4, 0.7, "Nav2 costmap\n(obstacle layer)", color="#ddffdd", fontsize=9)
    box(10, 3.5, 2.4, 0.7, "/sign/command\nstring topic", color="#ffe4b5", fontsize=9)
    box(10, 2.2, 2.4, 0.7, "/cmd_vel + brake\n→ Teensy", color="#ffcccc", fontsize=9)

    # Arrows
    arrow(2.9, 6.35, 4, 6.75, "Image")
    arrow(2.9, 4.85, 4, 4.85, "/scan")
    arrow(9, 5.4, 10, 5.0, "PointCloud2")
    arrow(9, 4.85, 10, 4.85, "moving_obstacle")
    arrow(6.5, 6.4, 6.5, 4.1, color="gray")
    arrow(6.5, 3.4, 6.5, 2.9)
    arrow(9, 3.65, 10, 3.65)
    arrow(9, 2.4, 10, 2.4, "Twist + Bool")

    # Labels
    ax.text(6.5, 7.4, "ADR-004 Hikmet 17-sınıflı Ensemble + ADR-003 LIDAR Tracker (çift kayıt)",
            ha="center", fontsize=12, fontweight="bold")
    ax.text(0.5, 0.6, "Sınıflar (17): cone, barrier, sign_01..sign_11, sign_11_end, sign_stop, slider, target",
            fontsize=9, style="italic", color="#444")
    ax.text(0.5, 0.2, "Çıktı: /detections (Detection2DArray) + /perception/obstacle_cloud (PointCloud2)",
            fontsize=9, style="italic", color="#444")

    ax.set_xlim(0, 13)
    ax.set_ylim(0, 8)
    ax.axis("off")
    plt.tight_layout()
    p = os.path.join(OUT, "fig4_ensemble_architecture.png")
    plt.savefig(p, dpi=150, bbox_inches="tight")
    plt.close()
    return p


def fig_topic_flow():
    """Şekil 5: ROS 2 topic akış grafiği — sensör → FSM → aktüatör."""
    fig, ax = plt.subplots(figsize=(13, 8))

    def box(x, y, w, h, text, color, fontsize=10):
        rect = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05",
                              facecolor=color, edgecolor="black", linewidth=1.4)
        ax.add_patch(rect)
        ax.text(x + w/2, y + h/2, text, ha="center", va="center",
                fontsize=fontsize, fontweight="bold")

    def arrow(x1, y1, x2, y2, label="", offset=(0.05, 0.05)):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                     arrowstyle="->", mutation_scale=12,
                                     color="#444", linewidth=1.2))
        if label:
            mx, my = (x1+x2)/2, (y1+y2)/2
            ax.text(mx + offset[0], my + offset[1], label, fontsize=8,
                    color="#222", style="italic", fontweight="bold")

    # SENSORS column
    box(0, 7, 2, 0.6, "RPLIDAR S2", "#ffeecc")
    box(0, 6, 2, 0.6, "IMX335 (ön)", "#ffeecc")
    box(0, 5, 2, 0.6, "BNO085 IMU", "#ffeecc")
    box(0, 4, 2, 0.6, "Encoder (Teensy)", "#ffeecc")
    box(0, 3, 2, 0.6, "ZED-F9P GPS", "#ffeecc")
    ax.text(1, 7.9, "SENSÖRLER", ha="center", fontsize=11, fontweight="bold", color="#aa6622")

    # PERCEPTION column
    box(3, 7, 2.5, 0.6, "moving_obstacle\ntracker", "#ccffcc", 9)
    box(3, 6, 2.5, 0.6, "yolo_detector\n(3 model)", "#cce0ff", 9)
    box(3, 5, 2.5, 0.6, "lane_detector", "#cce0ff", 9)
    box(3, 4, 2.5, 0.6, "robot_localization\nEKF", "#ddffdd", 9)
    ax.text(4.25, 7.9, "ALGI", ha="center", fontsize=11, fontweight="bold", color="#226622")

    # DECISION column
    box(6.5, 5.5, 2.5, 1.2, "FSM (ika_fsm)\n14 state\nhiyerarşik", "#ffb3ba", 10)
    box(6.5, 3.8, 2.5, 0.7, "sign_reader", "#ffd6a5", 10)
    box(6.5, 2.7, 2.5, 0.6, "sensor_health", "#ffe4b5", 9)
    ax.text(7.75, 7.9, "KARAR", ha="center", fontsize=11, fontweight="bold", color="#aa2244")

    # PLANNING column
    box(10, 6, 2.5, 0.7, "Nav2\n(Global+Local)", "#e0ccff", 9)
    box(10, 5, 2.5, 0.6, "Speed Limit\nAdapter", "#e0ccff", 9)
    ax.text(11.25, 7.9, "PLANLAMA", ha="center", fontsize=11, fontweight="bold", color="#552288")

    # CONTROL column
    box(10, 3.5, 2.5, 0.7, "teleop_bridge\n(Twist→motor)", "#ffcccc", 9)
    box(10, 2.5, 2.5, 0.6, "shooting_node", "#ffcccc", 9)

    # ACTUATORS column
    box(10, 1, 2.5, 0.6, "Teensy 4.1\nPID 100Hz", "#aaaaaa", 9)
    box(0, 1, 2.5, 0.6, "Motor + Fren\n+ Lazer", "#888888", 9)
    ax.text(11.25, 0.4, "AKTÜATÖR", ha="center", fontsize=11, fontweight="bold", color="#444")

    # Arrows
    arrow(2, 7.3, 3, 7.3, "/scan")
    arrow(2, 6.3, 3, 6.3, "/image")
    arrow(2, 6.3, 3, 5.3)
    arrow(2, 5.3, 3, 4.3, "/imu")
    arrow(2, 4.3, 3, 4.3, "/odom")
    arrow(2, 3.3, 3, 4.3, "/gps")

    arrow(5.5, 7.3, 10, 6.5, "obstacle_cloud")
    arrow(5.5, 6.3, 6.5, 4.2, "/detections")
    arrow(5.5, 6.3, 10, 6.3)
    arrow(9, 4.3, 6.5, 5.7, "/sign/command")
    arrow(5.5, 4.3, 6.5, 6.0, "/odom/filt.")

    arrow(9, 6.0, 10, 6.5, "/cmd_vel")
    arrow(9, 6.0, 10, 5.3, "/speed_limit_kmh")
    arrow(9, 5.7, 10, 3.8, "/shoot/trigger")

    arrow(11.25, 5, 11.25, 4.2)
    arrow(11.25, 3.5, 11.25, 1.6, "Float32MultiArray")
    arrow(11.25, 1.3, 2.5, 1.3, "PWM+GPIO")

    ax.set_xlim(-0.5, 13)
    ax.set_ylim(0, 8.5)
    ax.axis("off")
    ax.set_title("ROS 2 Topic Akış Mimarisi — Sensör → Algı → Karar → Planlama → Kontrol → Aktüatör",
                 fontsize=13, fontweight="bold")
    plt.tight_layout()
    p = os.path.join(OUT, "fig5_topic_flow.png")
    plt.savefig(p, dpi=150, bbox_inches="tight")
    plt.close()
    return p


def main():
    print("KTR yazılım figürleri üretiliyor...\n")
    figs = [
        ("Şekil 1 — FPS Karşılaştırma", fig_fps_comparison),
        ("Şekil 2 — Test Piramidi", fig_test_pyramid),
        ("Şekil 3 — Dataset Sınıf Dengesizliği", fig_dataset_balance),
        ("Şekil 4 — Ensemble Mimarisi", fig_ensemble_architecture),
        ("Şekil 5 — Topic Akış", fig_topic_flow),
    ]
    for name, fn in figs:
        path = fn()
        size_kb = os.path.getsize(path) // 1024
        print(f"  ✓ {name}: {os.path.basename(path)} ({size_kb} KB)")
    print(f"\nÇıktı klasörü: {OUT}/")


if __name__ == "__main__":
    main()
