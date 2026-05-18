#!/usr/bin/env python3
"""IKA 2026 Yazılım Ekibi Durum Raporu v2 - DOCX Oluşturucu"""

from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from datetime import datetime
import os

doc = Document()

style = doc.styles["Normal"]
font = style.font
font.name = "Calibri"
font.size = Pt(11)


def add_table(headers, rows, style_name="Light Grid Accent 1"):
    t = doc.add_table(rows=len(rows) + 1, cols=len(headers), style=style_name)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        t.rows[0].cells[j].text = h
        for p in t.rows[0].cells[j].paragraphs:
            for r in p.runs:
                r.bold = True
    for i, row in enumerate(rows, 1):
        for j, val in enumerate(row):
            t.rows[i].cells[j].text = str(val)
    return t


def add_bullets(items):
    for item in items:
        if isinstance(item, tuple):
            p = doc.add_paragraph(style="List Bullet")
            run = p.add_run(f"{item[0]}: ")
            run.bold = True
            p.add_run(item[1])
        else:
            doc.add_paragraph(str(item), style="List Bullet")


# ============================================================
# KAPAK
# ============================================================
for _ in range(4):
    doc.add_paragraph("")

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run("IKA 2026\nYAZILIM EKİBİ DURUM RAPORU")
run.bold = True
run.font.size = Pt(28)
run.font.color.rgb = RGBColor(0, 51, 102)

doc.add_paragraph("")

subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = subtitle.add_run("TEKNOFEST İnsansız Kara Aracı Yarışması")
run.font.size = Pt(16)
run.font.color.rgb = RGBColor(100, 100, 100)

doc.add_paragraph("")

date_p = doc.add_paragraph()
date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = date_p.add_run(f"Tarih: {datetime.now().strftime('%d.%m.%Y')}")
run.font.size = Pt(14)

doc.add_paragraph("")

repo_p = doc.add_paragraph()
repo_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = repo_p.add_run("GitHub: github.com/iremacn/ika2026")
run.font.size = Pt(12)
run.font.color.rgb = RGBColor(0, 102, 204)

doc.add_page_break()

# ============================================================
# İÇİNDEKİLER
# ============================================================
doc.add_heading("İÇİNDEKİLER", level=1)
toc = [
    "1. Genel Bakış ve Özet Tablo",
    "2. Tamamlanan İşler (GitHub'da Yazılan Kodlar)",
    "   2.1 ROS 2 Paketleri (9 adet)",
    "   2.2 Teensy 4.1 Firmware (Gömülü Yazılım)",
    "   2.3 Altyapı ve DevOps",
    "   2.4 Geliştirme ve Test Araçları (13 adet)",
    "   2.5 Unit Testler (89+ test)",
    "   2.6 Konfigürasyon Dosyaları (10 adet)",
    "   2.7 Model Yönetim Sistemi (GitHub Releases)",
    "   2.8 Dokümantasyon",
    "3. Manuel Yapılması Gereken İşler",
    "   3.1 Donanım Kurulumu ve Yazılım Deploy",
    "   3.2 Sensör Kalibrasyonu",
    "   3.3 Dataset Toplama ve Model Eğitimi",
    "   3.4 best.pt Sonrası Süreç",
    "   3.5 PID Motor Tuning",
    "   3.6 Saha Testleri",
    "   3.7 Resmi Teslimler (KTR, AKV, Yarışma)",
    "4. Diğer Ekiplerle Ortak İşler",
    "5. Yapılacaklar Takvimi",
    "6. Hızlı Başlangıç - Tek Komutlar",
    "7. Sık Sorulan Sorular",
    "8. Sonuç ve Kritik Tarihler",
]
for item in toc:
    doc.add_paragraph(item)

doc.add_page_break()

# ============================================================
# 1. GENEL BAKIŞ
# ============================================================
doc.add_heading("1. GENEL BAKIŞ VE ÖZET TABLO", level=1)

doc.add_paragraph(
    "Bu rapor, IKA 2026 Teknofest İnsansız Kara Aracı yarışması için "
    "yazılım ekibinin mevcut durumunu özetlemektedir. GitHub reposundaki "
    "kodlar, yapılan ve yapılması gereken işler detaylı olarak listelenmiştir."
)

doc.add_paragraph("")

add_table(
    ["Metrik", "Değer"],
    [
        ("Toplam Dosya (Repo)", "156"),
        ("Toplam Kod Satırı", "~10,800"),
        ("ROS 2 Paketi", "9"),
        ("Unit Test", "89+ (5 modül)"),
        ("Geliştirme Aracı/Script", "13"),
        ("Konfigürasyon Dosyası", "10"),
        ("Merge Edilen PR", "5"),
        ("Kapatılan Görev (Issue)", "24 / 28"),
        ("Kalan Görev (Fiziksel)", "4"),
        ("GitHub Repo", "github.com/iremacn/ika2026"),
    ],
)

doc.add_paragraph("")

p = doc.add_paragraph()
run = p.add_run("Özet: ")
run.bold = True
p.add_run(
    "Yazılım ekibinin kodlama işlerinin büyük bölümü tamamlandı. "
    "9 ROS 2 paketi, Teensy firmware, tam konfigürasyon, 89+ unit test "
    "ve 13 geliştirme aracı GitHub'da hazır. Şu andan itibaren odak "
    "fiziksel entegrasyon (Jetson kurulum, sensör bağlantı, kalibrasyon, "
    "dataset eğitimi, saha testi) olmalıdır."
)

# ============================================================
# 2. TAMAMLANAN İŞLER
# ============================================================
doc.add_page_break()
doc.add_heading("2. TAMAMLANAN İŞLER (GitHub'da Yazılan Kodlar)", level=1)

doc.add_paragraph(
    "Aşağıdaki tüm modüller kodlanmış, test edilmiş ve GitHub reposunun "
    "develop branch'ine merge edilmiştir."
)

# 2.1
doc.add_heading("2.1 ROS 2 Paketleri (9 adet)", level=2)

packages = [
    ("ika_msgs",
     "6 adet custom mesaj tipi: SystemStatus (sistem durumu), MotorCommand (motor komutu), "
     "MotorFeedback (motor geri bildirim), SignDetection (tabela algılama), "
     "ShootCommand (atış komutu), VehicleState (araç durumu)"),
    ("ika_sensor",
     "Sensör sürücü launch dosyaları, EKF sensör füzyon konfigürasyonu "
     "(Encoder + IMU + GPS birleştirme), RPLIDAR S2 konfigürasyonu, "
     "GPS→odom NavSat transform, sensör sağlığı izleme node'u "
     "(tüm sensörlerin frekansını izler, arıza uyarısı verir)"),
    ("ika_control",
     "/cmd_vel mesajlarını diferansiyel kinematik ile sol/sağ motor hızlarına "
     "dönüştüren köprü node'u. micro-ROS agent launch. "
     "Watchdog: 0.5 sn komut gelmezse motorları durdurur."),
    ("ika_perception",
     "3 algılama node'u: (1) YOLOv8 nesne algılama - 8 sınıf (koni, DUR tabelası, "
     "hız tabelası, yön tabelası, hedef, bariyer, kayar engel, insan), TensorRT destekli, "
     "PointCloud2 çıktısı Nav2 costmap'e engel olarak eklenir. "
     "(2) OpenCV şerit algılama - HSV→Canny→Hough pipeline, şerit sınırlarını "
     "PointCloud2 sanal duvar olarak yayınlar. "
     "(3) Tabela OCR okuma - kırmızı/mavi renk tespiti + EasyOCR/Tesseract ile "
     "DUR/hız/yön tabelası içeriği okuma."),
    ("ika_navigation",
     "Nav2 tam konfigürasyon: NavFn global planner (A* algoritması), "
     "DWB local planner (Dynamic Window), 4 katmanlı costmap "
     "(Lidar engel + YOLOv8 engel + şerit sanal duvar + inflation). "
     "SLAM Toolbox online_async konfigürasyonu (5cm grid, loop closure). "
     "Recovery behavior'lar: spin, backup, wait."),
    ("ika_fsm",
     "10 durumlu (state) durum makinesi: BASLANGIC_KONTROL → BEKLEME_IDLE → "
     "MANUEL_MOD / TAM OTONOM. Otonom alt durumlar: SERIT_TAKIP, ENGEL_ALGILAMA, "
     "TABELA_OKUMA, RAMPA_MODU (DUR-KALK: fren→2sn bekle→devam), "
     "ATIS_MODU (3 deneme), HIZLANMA (30m sprint), ACIL_DURDURMA. "
     "IMU pitch > 15° → otomatik rampa moduna geçiş. Acil durdurma her durumda öncelikli."),
    ("ika_shooting",
     "Pan/tilt servo PID hedef takip node'u. Global Shutter nisan kamerasi ile beyaz A3 kagit "
     "(atış hedefi) tespiti. HSV + kontur analizi ile hedef merkeze oturtulur, "
     "servo komutları gönderilir, hedef kilitlenince atış tetiklenir. "
     "FSM ile koordineli 3 atış denemesi."),
    ("ika_description",
     "URDF paket yapısı, sensör transform konfigürasyonu (tüm sensörlerin "
     "base_link'e göre x,y,z,roll,pitch,yaw pozisyonları), robot description launch."),
    ("ika_bringup",
     "Ana robot.launch.py: tek komutla tüm 8 modülü başlatır (sensör, kontrol, "
     "perception, navigation, FSM, shooting, teleop, rosbag). "
     "Gazebo tam otonom parkur testi launch'ı: 11 etaplı simülasyonda sıralı "
     "başlatma + otomatik otonom mod komutu. "
     "Ayrıca: waypoint follower, veri toplama launch'ı."),
]

for name, desc in packages:
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(f"{name}: ")
    run.bold = True
    p.add_run(desc)

# 2.2
doc.add_heading("2.2 Teensy 4.1 Firmware (Gömülü Yazılım)", level=2)
doc.add_paragraph(
    "Teensy 4.1 mikrodenetleyici için tam firmware yazıldı. "
    "PlatformIO ile derlenir ve USB üzerinden yüklenir."
)
add_bullets([
    "PID motor kontrol (100 Hz döngü, başlangıç Kp=0.8, Ki=0.1, Kd=0.05)",
    "Quadrature encoder ISR (interrupt) ile anlık hız ölçümü",
    "Diferansiyel odometri hesaplama ve /odom topic yayını (50 Hz)",
    "200ms watchdog timer: Jetson'dan komut kesilirse motorlar otomatik durur",
    "Elektromanyetik fren GPIO kontrolü (24V, FSM'den komut alır)",
    "micro-ROS ile Jetson iletişimi (UART 460800 baud)",
    "PWM 20kHz motor sürme, 8-bit çözünürlük",
    "PlatformIO proje yapısı: platformio.ini, config.h, pid.h, main.cpp",
])

# 2.3
doc.add_heading("2.3 Altyapı ve DevOps", level=2)
add_bullets([
    ("Docker Jetson Image",
     "ROS 2 Humble + TensorRT + CUDA + micro-ROS. Tek komutla build ve deploy. "
     "GPU erişimi, sensör cihazları ve network_mode:host ile yapılandırılmış."),
    ("GitHub Actions CI/CD",
     "Her PR'da otomatik: flake8 lint + ROS 2 Humble container'da colcon build + colcon test. "
     "Develop ve main branch'lere push'ta da çalışır."),
    ("Systemd Service",
     "Jetson açıldığında yazılımı otomatik başlatan systemd service. "
     "install/remove/status komutlarıyla yönetilir."),
    ("Kurulum Scriptleri",
     "install_deps.sh: ROS 2 Humble + Nav2 + SLAM + robot_localization + tüm bağımlılıklar. "
     "setup_workspace.sh: colcon build + test + overlay source."),
])

# 2.4
doc.add_heading("2.4 Geliştirme ve Test Araçları (13 adet)", level=2)

add_table(
    ["Araç", "Açıklama", "Kullanım"],
    [
        ("train_yolov8.py", "YOLOv8 eğitim (Colab uyumlu, augmentation, export)",
         "python datasets/train_yolov8.py --data datasets/ika_dataset.yaml"),
        ("download_datasets.sh", "FSOCO koni + Roboflow tabela dataset indirme",
         "bash datasets/download_datasets.sh"),
        ("upload_model.sh", "Eğitilen modeli GitHub Releases'a yükleme (otomatik versiyon)",
         "bash scripts/upload_model.sh models/best.pt \"mAP: 87%\""),
        ("export_tensorrt.py", "YOLOv8 → TensorRT FP16/INT8 (Jetson üzerinde)",
         "python3 scripts/export_tensorrt.py --model best.pt --half"),
        ("calibrate_camera.py", "Kamera intrinsic kalibrasyon (checkerboard)",
         "python3 scripts/calibrate_camera.py --images klasor/"),
        ("calibrate_lidar_camera.py", "Lidar-kamera extrinsic kalibrasyon (ArUco/manuel)",
         "python3 scripts/calibrate_lidar_camera.py --mode aruco"),
        ("benchmark_inference.py", "YOLOv8 FPS/latency/GPU benchmark",
         "python3 scripts/benchmark_inference.py --model best.pt"),
        ("tune_pid.py", "PID step response testi, grafik, analiz",
         "python3 scripts/tune_pid.py"),
        ("monitor_system.py", "Gerçek zamanlı sistem monitörü",
         "python3 scripts/monitor_system.py"),
        ("record_rosbag.sh", "Tüm topic'leri rosbag2 ile kaydet",
         "bash scripts/record_rosbag.sh test_01"),
        ("replay_rosbag.sh", "Kayıtlı bag dosyasını oynat",
         "bash scripts/replay_rosbag.sh ika_bag_20260415/"),
        ("jetson_autostart.sh", "Jetson boot'ta otomatik başlatma kurulumu",
         "sudo bash scripts/jetson_autostart.sh install"),
        ("setup_workspace.sh", "colcon build + test",
         "bash scripts/setup_workspace.sh"),
    ],
)

# 2.5
doc.add_heading("2.5 Unit Testler (89+ test, 5 modül)", level=2)
doc.add_paragraph(
    "Her kritik modül için unit testler yazıldı. colcon test ile çalıştırılır."
)

add_table(
    ["Modül", "Test Sayısı", "Kapsam"],
    [
        ("FSM (test_fsm.py)", "30+",
         "Tüm state geçişleri, rampa DUR-KALK sekansı, atış 3 deneme limiti, "
         "acil durdurma önceliği (8 state'ten), tabela komutları, IMU pitch→rampa, "
         "dış komutlar (start_auto, stop)"),
        ("Perception (test_lane_detector.py)", "16",
         "HSV filtreleme (beyaz tespit, karanlık red, renkli red, ROI crop), "
         "Canny edge detection, HoughLinesP çizgi tespiti, "
         "PointCloud2 kodlama, tam pipeline entegrasyon"),
        ("Control (test_teleop_bridge.py)", "15",
         "Diferansiyel kinematik doğruluk (v_l = vx - wz*L/2), "
         "hız sınırlama (linear + angular), watchdog timeout → sıfır çıktı, "
         "parametre validasyonu"),
        ("Sensor (test_sensor_health.py)", "16",
         "Frekans hesabı, sayaç sıfırlama, OK/WARN/ERROR geçişleri, "
         "DiagnosticArray format, overall durum hesabı"),
        ("PID C++ (test_pid.cpp)", "12",
         "Proportional/integral/derivative yanıt, anti-windup, output clamping, "
         "reset fonksiyonu, stres testi (7 senaryo × 100 iterasyon)"),
    ],
)

# 2.6
doc.add_heading("2.6 Konfigürasyon Dosyaları (10 adet)", level=2)
add_bullets([
    ("ekf.yaml", "EKF sensör füzyon - 3 kaynak (encoder + IMU + GPS), covariance matrisi, frame ayarları"),
    ("nav2_params.yaml", "Nav2 tam konfig - NavFn planner, DWB controller, 4 costmap layer, recovery behavior"),
    ("slam_params.yaml", "SLAM Toolbox - online_async, 5cm grid, 18m laser range, loop closure parametreleri"),
    ("perception_params.yaml", "YOLOv8 confidence, HSV threshold, Canny/Hough parametreleri"),
    ("control_params.yaml", "Motor kontrol - wheel_separation, wheel_radius, max_speed, timeout"),
    ("rplidar.yaml", "RPLIDAR S2 - serial port, baud rate, scan mode"),
    ("navsat_transform.yaml", "GPS → odom dönüşüm, magnetic declination"),
    ("rviz_config.rviz", "RViz görselleştirme - SLAM harita, costmap, lidar, kamera, odometri, path"),
    ("parkur_waypoints.yaml", "11 etap GPS waypoint şablonu (Şanlıurfa koordinatları güncellenecek)"),
    ("sensor_transforms.yaml", "Tüm sensörlerin base_link'e göre tf2 pozisyonları"),
])

# 2.7
doc.add_heading("2.7 Model Yönetim Sistemi (GitHub Releases)", level=2)
doc.add_paragraph(
    "YOLOv8 model dosyaları (.pt) büyük olduğu için Git'e eklenmez. "
    "Bunun yerine GitHub Releases sistemi kullanılır. "
    "Her yeni eğitimde versiyon otomatik artar (v0.1.0-model, v0.2.0-model...)."
)
add_bullets([
    ("Model yükleme", "bash scripts/upload_model.sh models/best.pt \"mAP50: 87%\""),
    ("Model indirme", "gh release download --repo iremacn/ika2026 --pattern \"*.pt\" --dir models/"),
    ("Eski versiyona dönme", "gh release download v0.1.0-model --repo iremacn/ika2026 --dir models/"),
])

# 2.8
doc.add_heading("2.8 Dokümantasyon", level=2)
add_bullets([
    ("KTR Rapor Şablonu", "docs/ktr/KTR_SABLONU.md - Tüm bölümler hazır, test sonuçları ve veriler doldurulacak"),
    ("Geliştirme Rehberi", "CONTRIBUTING.md - Branch stratejisi, commit formatı, launch komutları, sorumluluk alanları"),
    ("Dataset YAML", "datasets/ika_dataset.yaml - 8 sınıf tanımı, klasör yapısı"),
    ("Model README", "models/README.md - Model indirme/yükleme/TensorRT dönüşüm rehberi"),
    ("Durum Raporu", "Bu doküman - docs/raporlar/"),
])

# ============================================================
# 3. MANUEL YAPILMASI GEREKEN İŞLER
# ============================================================
doc.add_page_break()
doc.add_heading("3. MANUEL YAPILMASI GEREKEN İŞLER", level=1)

doc.add_paragraph(
    "Aşağıdaki işler fiziksel erişim, donanım veya gerçek ortam gerektirdiği için "
    "bilgisayar başında yapılamaz. Bunları biz yazılım ekibi olarak yapmalıyız. "
    "İşler öncelik sırasına göre listelenmiştir."
)

# 3.1
doc.add_heading("3.1 Donanım Kurulumu ve Yazılım Deploy", level=2)

p = doc.add_paragraph()
run = p.add_run("ÖNCELİK: EN YÜKSEK - Her şey buna bağlı!")
run.bold = True
run.font.color.rgb = RGBColor(180, 0, 0)

add_table(
    ["Sıra", "İş", "Nasıl Yapılır", "Süre"],
    [
        ("1", "Jetson Orin Nano'ya Ubuntu 22.04 + ROS 2 Kurulumu",
         "Jetson'u monitöre bağla, Ubuntu flash et, sonra:\nbash scripts/install_deps.sh",
         "2-3 saat"),
        ("2", "Teensy 4.1'e Firmware Yükleme",
         "PlatformIO kur, Teensy'yi USB ile bağla:\ncd firmware/teensy && pio run --target upload",
         "30 dk"),
        ("3", "Sensörleri Fiziksel Bağlama",
         "RPLIDAR (USB), Kamera (CSI/USB), IMU (I2C), GPS (UART), "
         "Encoder (Teensy pin 6-9). Pin detayları: firmware/teensy/include/config.h",
         "1-2 saat"),
        ("4", "Sensör Bağlantı Testi",
         "ros2 launch ika_sensor sensors.launch.py\n"
         "Her sensör için: ros2 topic hz /scan, ros2 topic hz /imu/data ...",
         "1 saat"),
        ("5", "Teleop ile Manuel Sürüş Testi",
         "ros2 launch ika_bringup robot.launch.py autonomous:=false enable_teleop:=true\n"
         "Klavyeyle aracı sür: W/A/S/D/X",
         "30 dk"),
    ],
)

# 3.2
doc.add_heading("3.2 Sensör Kalibrasyonu", level=2)

add_table(
    ["Kalibrasyon", "Nasıl Yapılır", "Ne Zaman"],
    [
        ("Kamera Intrinsic",
         "Checkerboard pattern bastır (A4'e 9×6). Farklı açılardan 20+ foto çek.\n"
         "python3 scripts/calibrate_camera.py --images fotos/ --output config/camera_info.yaml",
         "Sensörler bağlandıktan sonra"),
        ("Lidar-Kamera Extrinsic",
         "ArUco marker bastır, aracın önüne koy.\n"
         "python3 scripts/calibrate_lidar_camera.py --mode aruco",
         "Kamera kalibrasyonundan sonra"),
        ("IMU Hizalama",
         "Aracı düz zemine koy, IMU verilerini kontrol et.\n"
         "Titreşim filtresi gerekirse ayarla.",
         "Sensörler bağlandıktan sonra"),
        ("EKF Tuning",
         "Aracı 10m düz sürt, drift ölç.\n"
         "src/ika_sensor/config/ekf.yaml covariance değerlerini ayarla.",
         "Manuel sürüş çalıştıktan sonra"),
    ],
)

# 3.3
doc.add_heading("3.3 Dataset Toplama ve Model Eğitimi", level=2)

p = doc.add_paragraph()
run = p.add_run("NOT: Bu iş ŞİMDİ başlayabilir - fiziksel araç gerekmez!")
run.bold = True
run.font.color.rgb = RGBColor(0, 120, 0)

doc.add_paragraph(
    "YOLOv8 modelinin 8 sınıfı algılayabilmesi için veri seti hazırlanmalı. "
    "Online datasetler + kendi fotoğraflarımız birleştirilerek eğitilir."
)

add_table(
    ["Adım", "İş", "Nasıl", "Durum"],
    [
        ("1", "Online dataset indir",
         "bash datasets/download_datasets.sh\n(FSOCO koni + Roboflow tabela)",
         "ŞİMDİ YAPILABİLİR"),
        ("2", "Custom fotoğraf çek",
         "Telefon kamerasıyla: koni, tabela, A3 kağıt (hedef), bariyer\n"
         "Her sınıftan minimum 200 fotoğraf",
         "ŞİMDİ YAPILABİLİR"),
        ("3", "Etiketleme",
         "roboflow.com'da ücretsiz hesap aç, fotoğrafları yükle,\n"
         "bounding box çiz (8 sınıf)",
         "ŞİMDİ YAPILABİLİR"),
        ("4", "Eğitim",
         "Google Colab'da (ücretsiz T4 GPU):\n"
         "python datasets/train_yolov8.py --data datasets/ika_dataset.yaml --epochs 100",
         "Dataset hazır olunca"),
        ("5", "best.pt'yi yükle",
         "bash scripts/upload_model.sh models/best.pt \"mAP50: XX%\"",
         "Eğitim bitince"),
    ],
)

doc.add_paragraph("")
doc.add_paragraph(
    "4 sınıf (şartname bazlı): cone (trafik konisi), target (atış hedefi A3 kağıt), "
    "parkur_sign (kırmızı daire numara tabelası), stop_marking (rampa stop işareti). "
    "NOT: kayar engel (moving_obstacle) LIDAR + Nav2 ile algılanır"
)

doc.add_paragraph("")
p = doc.add_paragraph()
run = p.add_run("ÖNEMLİ: ")
run.bold = True
run.font.color.rgb = RGBColor(180, 0, 0)
p.add_run(
    "Dataset eğitimi yapılabilir ve paralel gitmelidir. AMA herkes sadece dataset'e "
    "odaklanmamalı. Jetson kurulumu + sensör bağlantısı daha acildir. "
    "Önerimiz: 1-2 kişi dataset, geri kalan donanım entegrasyonu."
)

# 3.4
doc.add_heading("3.4 best.pt Sonrası Süreç", level=2)

doc.add_paragraph("Model eğitimi tamamlanıp best.pt elde edildikten sonra:")

steps = [
    "best.pt'yi GitHub Releases'a yükle:\n  bash scripts/upload_model.sh models/best.pt \"açıklama\"",
    "Jetson'da indir:\n  gh release download --repo iremacn/ika2026 --pattern \"*.pt\" --dir models/",
    "TensorRT'ye çevir (Jetson üzerinde çalıştırılmalı!):\n  python3 scripts/export_tensorrt.py --model models/best.pt --half",
    "Benchmark yap:\n  python3 scripts/benchmark_inference.py --model models/best.engine",
    "Hedef: >30 FPS, latency <33ms",
    "Perception node'a modeli tanıt:\n  perception_params.yaml → model_path: models/best.engine",
]
for i, step in enumerate(steps, 1):
    doc.add_paragraph(f"{i}. {step}")

# 3.5
doc.add_heading("3.5 PID Motor Tuning", level=2)
doc.add_paragraph(
    "Firmware'daki başlangıç PID değerleri tahminidir. "
    "Gerçek araçta motorları çalıştırıp optimize etmeliyiz."
)
add_bullets([
    "Aracı sabit platforma koy veya tekerlekleri yerden kaldır",
    "python3 scripts/tune_pid.py komutu ile step response testi başlat",
    "Grafikteki overshoot < %10, settling time < 500ms olmalı",
    "config.h'daki PID_KP, PID_KI, PID_KD değerlerini ayarla",
    "Firmware'ı tekrar yükle (pio run --target upload) ve testi tekrarla",
    "Rampa için yüksek tork PID seti de ayrıca ayarlanmalı",
])

# 3.6
doc.add_heading("3.6 Saha Testleri", level=2)
doc.add_paragraph(
    "Tüm yazılım modülleri entegre edildikten sonra açık alanda test yapmalıyız."
)

add_table(
    ["Test", "Başarı Kriteri", "Öncelik"],
    [
        ("Düz zeminde otonom sürüş", "100m'de sapma < 20cm", "YÜKSEK"),
        ("Koni slalomu", "Tüm konilerden çarpışmadan geçme", "YÜKSEK"),
        ("Tabela okuma", "DUR/hız/yön doğru algılama", "YÜKSEK"),
        ("GPS waypoint navigasyonu", "Hedef noktaya < 1m hassasiyetle ulaşma", "ORTA"),
        ("Rampa + DUR-KALK", "%45 eğimde çıkma, 2sn durma, devam etme", "YÜKSEK"),
        ("Atış sistemi", "10m'den 3 denemede en az 1 isabet", "ORTA"),
        ("Hızlanma bölgesi", "30m'de max hız + güvenli frenleme", "ORTA"),
        ("Acil durdurma", "Butona basınca < 1sn'de tam durdurma", "YÜKSEK"),
        ("Tam parkur (11 etap)", "< 15 dakikada kesintisiz tamamlama", "KRİTİK"),
    ],
)

# 3.7
doc.add_heading("3.7 Resmi Teslimler", level=2)

add_table(
    ["Teslim", "Son Tarih", "Durum"],
    [
        ("KTR - Kritik Tasarım Raporu",
         "1 Haziran 2026",
         "Şablon hazır (docs/ktr/KTR_SABLONU.md). "
         "Test sonuçları ve performans verileri eklenerek tamamlanacak."),
        ("AKV - Araç Kanıt Videosu",
         "20 Temmuz 2026",
         "2-5 dk video. 11 etap otonom sürüş + acil durdurma. "
         "720p+, 30 FPS. YouTube unlisted."),
        ("Yarışma Sunumu",
         "Eylül 2026",
         "Jüri önünde teknik sunum. Mimari, algoritmalar, test sonuçları."),
    ],
)

# ============================================================
# 4. DİĞER EKİPLERLE ORTAK İŞLER
# ============================================================
doc.add_page_break()
doc.add_heading("4. DİĞER EKİPLERLE ORTAK İŞLER", level=1)

doc.add_heading("4.1 Elektronik Ekip ile Koordine Edilecekler", level=2)
add_bullets([
    "Motor sürücü bağlantıları ve güç dağıtımı",
    "Elektromanyetik fren sürücü devresi (24V aktüatör)",
    "Teensy 4.1 güç beslemesi ve sinyal kablolaması",
    "BYS (Bağımsız Yardımcı Sistem) entegrasyonu",
    "Batarya voltaj izleme ve düşük batarya uyarısı",
    "ELRS RC alıcı bağlantısı (manuel mod için)",
    "Rampa yüksek akım çekimi ve fren kapasitesi",
])

doc.add_heading("4.2 Mekanik Ekip ile Koordine Edilecekler", level=2)
add_bullets([
    "Pan/tilt atış mekanizması montajı ve servo bağlantısı",
    "Sensör montaj pozisyonları (lidar, kamera, IMU, GPS tam yerleri)",
    "Araç boyutları ve ağırlık dağılımı (URDF modeli güncelleme)",
    "Süspansiyon ve şasi dayanıklılık bilgileri",
    "Kablolama ve konnektör yerleşimi",
])

# ============================================================
# 5. TAKVİM
# ============================================================
doc.add_page_break()
doc.add_heading("5. YAPILACAKLAR TAKVİMİ", level=1)

add_table(
    ["Dönem", "Yapılacaklar"],
    [
        ("ŞİMDİ\n(Bu Hafta)",
         "• GitHub reposunu clone edip colcon build test edin\n"
         "• Dataset toplama ve etiketleme başlasın (1-2 kişi)\n"
         "• Jetson kurulumuna başlayın (geri kalan ekip)\n"
         "• Elektronik ekipten motor sürücü ve kablo bilgisi alın"),
        ("Nisan Ortası",
         "• Jetson'a Ubuntu + ROS 2 kurulumu tamamlansın\n"
         "• Teensy firmware yükleme\n"
         "• Sensörleri fiziksel bağlama ve test\n"
         "• YOLOv8 model eğitimi (Colab) tamamlansın → best.pt"),
        ("Nisan Sonu",
         "• Teleop ile aracı manuel sürme testi\n"
         "• Kamera ve Lidar kalibrasyonu\n"
         "• PID motor tuning\n"
         "• EKF sensör füzyon testi\n"
         "• best.pt → TensorRT dönüşümü"),
        ("Mayıs\n(Entegrasyon)",
         "• SLAM harita çıkarma\n"
         "• Nav2 ile ilk otonom sürüş\n"
         "• Saha testleri başlasın\n"
         "• Bug fix ve parametre tuning\n"
         "• Gazebo'da tam parkur simülasyonu"),
        ("Haziran",
         "• Tam parkur başarılı tamamlama\n"
         "• KTR raporu tamamla ve teslim et (1 Haziran)\n"
         "• Performans optimizasyonu (<15 dk hedefi)"),
        ("Temmuz",
         "• Araç kanıt videosu çek (20 Temmuz)\n"
         "• Video düzenleme ve YouTube yükleme\n"
         "• Son iyileştirmeler"),
        ("Ağustos-Eylül",
         "• Final optimizasyonlar\n"
         "• Yarışma sunumu hazırlığı\n"
         "• Yedek plan ve senaryo çalışmaları\n"
         "• TEKNOFEST yarışması (30 Eylül - 4 Ekim, Şanlıurfa)"),
    ],
)

# ============================================================
# 6. TEK KOMUTLAR
# ============================================================
doc.add_page_break()
doc.add_heading("6. HIZLI BAŞLANGIÇ - TEK KOMUTLAR", level=1)

doc.add_paragraph("Tüm yazılım sistemi aşağıdaki komutlarla çalıştırılır:")

add_table(
    ["İş", "Komut"],
    [
        ("İlk kurulum (bir kere)", "bash scripts/install_deps.sh"),
        ("Workspace build", "bash scripts/setup_workspace.sh"),
        ("Gazebo simülasyon testi", "ros2 launch ika_bringup gazebo_full_test.launch.py"),
        ("Gerçek araç - tam otonom", "ros2 launch ika_bringup robot.launch.py"),
        ("Gerçek araç - manuel mod",
         "ros2 launch ika_bringup robot.launch.py autonomous:=false enable_teleop:=true"),
        ("Sadece sensörler", "ros2 launch ika_sensor sensors.launch.py"),
        ("Sadece navigasyon", "ros2 launch ika_navigation navigation.launch.py"),
        ("RViz görselleştirme", "rviz2 -d ika_bringup/ika_bringup/config/rviz_config.rviz"),
        ("Sistem monitörü", "python3 scripts/monitor_system.py"),
        ("rosbag kayıt", "bash scripts/record_rosbag.sh test_01"),
        ("YOLOv8 eğitim", "python datasets/train_yolov8.py --data datasets/ika_dataset.yaml"),
        ("Model yükle (Release)", "bash scripts/upload_model.sh models/best.pt \"aciklama\""),
        ("Model indir", "gh release download --repo iremacn/ika2026 --pattern '*.pt' --dir models/"),
        ("TensorRT dönüşüm", "python3 scripts/export_tensorrt.py --model models/best.pt --half"),
        ("Teensy firmware yükle", "cd firmware/teensy && pio run --target upload"),
        ("Kamera kalibrasyon", "python3 scripts/calibrate_camera.py --images fotos/"),
        ("PID tuning", "python3 scripts/tune_pid.py"),
        ("Jetson autostart kur", "sudo bash scripts/jetson_autostart.sh install"),
        ("Testleri çalıştır", "colcon test"),
    ],
)

# ============================================================
# 7. SSS
# ============================================================
doc.add_page_break()
doc.add_heading("7. SIK SORULAN SORULAR", level=1)

faq = [
    ("Gazebo'dan veri seti toplayıp ayrı eğitmeli miyiz?",
     "HAYIR. Tek model eğitilir (gerçek verilerle), hem simülasyonda hem gerçekte kullanılır. "
     "Gazebo navigasyon/FSM mantığını test etmek içindir, YOLOv8 için değil."),
    ("best.pt dosyasını Git'e eklemeli miyiz?",
     "HAYIR. Model dosyaları büyüktür (~50-100MB). GitHub Releases kullanılır: "
     "bash scripts/upload_model.sh models/best.pt"),
    ("Dataset eğitimi şimdi mi yapılmalı?",
     "Başlanabilir ama herkes buna odaklanmamalı. Paralelde Jetson kurulumu + "
     "sensör bağlantısı daha acildir. 1-2 kişi dataset, geri kalan donanım."),
    ("Hangi sırayla çalışmalıyız?",
     "1) Jetson kur → 2) Sensör bağla → 3) Teensy firmware → 4) Manuel sürüş testi → "
     "5) Kalibrasyon → 6) PID tuning → 7) SLAM → 8) Nav2 otonom → 9) YOLOv8 entegre → 10) Tam parkur"),
    ("colcon build hata verirse?",
     "Önce: source /opt/ros/humble/setup.bash\n"
     "Sonra: rosdep install --from-paths src --ignore-src -r -y\n"
     "Sonra: colcon build --symlink-install"),
    ("RViz'de harita görünmüyor?",
     "Fixed Frame'i 'map' yapın. SLAM çalışıyor olmalı: "
     "ros2 launch ika_navigation navigation.launch.py"),
]

for q, a in faq:
    p = doc.add_paragraph()
    run = p.add_run(f"S: {q}")
    run.bold = True
    doc.add_paragraph(f"C: {a}")
    doc.add_paragraph("")

# ============================================================
# 8. SONUÇ
# ============================================================
doc.add_heading("8. SONUÇ VE KRİTİK TARİHLER", level=1)

doc.add_paragraph(
    "Yazılım ekibi olarak kodlama aşamasının büyük bölümünü tamamladık. "
    "GitHub reposunda 9 ROS 2 paketi, Teensy firmware, 89+ unit test, "
    "13 geliştirme aracı, tam konfigürasyon dosyaları ve model yönetim "
    "altyapısı hazır durumda."
)

doc.add_paragraph(
    "Şu andan itibaren odak noktamız fiziksel entegrasyon olmalı: "
    "Jetson kurulumu, sensör bağlantıları, kalibrasyon, PID tuning ve saha testleri. "
    "Paralel olarak dataset toplama ve YOLOv8 eğitimi devam etmeli."
)

doc.add_paragraph("")

p = doc.add_paragraph()
run = p.add_run("KRİTİK TARİHLER:")
run.bold = True
run.font.size = Pt(14)
run.font.color.rgb = RGBColor(180, 0, 0)

dates = [
    ("1 Haziran 2026", "KTR Raporu teslimi"),
    ("20 Temmuz 2026", "AKV Video teslimi"),
    ("30 Eylül - 4 Ekim 2026", "TEKNOFEST Yarışması (Şanlıurfa)"),
]
for date, desc in dates:
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(f"{date}: ")
    run.bold = True
    p.add_run(desc)

doc.add_paragraph("")
doc.add_paragraph("")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("GitHub: github.com/iremacn/ika2026")
run.font.size = Pt(14)
run.font.color.rgb = RGBColor(0, 102, 204)

# ============================================================
# KAYDET
# ============================================================
output_path = os.path.join(os.path.dirname(__file__), "IKA2026_Yazilim_Durum_Raporu.docx")
doc.save(output_path)
print(f"Rapor olusturuldu: {output_path}")
print(f"Boyut: {os.path.getsize(output_path) / 1024:.0f} KB")
