#!/usr/bin/env python3
"""
TEKNOFEST resmi KTR şablonunun YAZILIM EKİBİ sorumluluğundaki bölümlerini
yazılım ekibinin gerçek içeriği ile doldurur.

Şablon: dökümanlar/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx
Çıktı:  docs/ktr/output/KTR_2026_TEKNOFEST_yazilim_dolu.docx

Doldurulan bölümler (yazılım ekibi):
  - Takım Organizasyonu (yazılım ekibi tablosu)
  - Proje Mevcut Durum Kıyaslaması (TYF→KTR yazılım sapmaları)
  - 3.3 Yazılım Geliştirme, Algoritma Tasarımı ve Haberleşme (ana içerik)
  - Test (123/123 birim + 37/37 smoke + 258.9 FPS)
  - Güvenlik Ve Emniyet (yazılım katmanı)
  - Öğrenilmiş Dersler (ADR evrimi)
  - Zaman, Bütçe Ve Risk Planlaması (yazılım sprint)
  - Kaynakça (22 referans)

Bırakılan bölümler (mekanik/elektronik ekipler doldurur):
  - 3.1 Mekanik Tasarım
  - 3.2 Elektronik Tasarım
"""

import os
import shutil
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Şablon dosyası — önce docs/ktr/'da ara, sonra dökümanlar/'da
_template_candidates = [
    os.path.join(REPO, "docs/ktr/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx"),
    os.path.join(REPO, "dökümanlar/TEKNOFEST_2026_İKA_KTR_ŞABLONU_xi1fe.docx"),
]
TEMPLATE = next((p for p in _template_candidates if os.path.exists(p)), _template_candidates[0])
OUTPUT = os.path.join(REPO, "docs/ktr/output/KTR_2026_TEKNOFEST_yazilim_dolu.docx")
FIGURES = os.path.join(REPO, "docs/ktr/figures")
DIAGRAMS = os.path.join(REPO, "docs/diagrams")


def find_heading(doc, text_starts_with):
    """Belirli bir metinle başlayan başlık paragrafının indeksini döndür."""
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip().lower().startswith(text_starts_with.lower()):
            return i
    return -1


def insert_paragraph_after(paragraph, text="", style=None):
    """Verilen paragraf SONRASINA yeni paragraf ekle."""
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    from docx.text.paragraph import Paragraph
    new_para = Paragraph(new_p, paragraph._parent)
    if style is not None:
        new_para.style = style
    if text:
        new_para.add_run(text)
    return new_para


def add_run_after_paragraph(after_idx, doc, content_blocks):
    """
    after_idx'deki paragrafın SONRASINA content_blocks'u ekle.
    content_blocks: list of dict — {"type": "para"/"heading"/"image"/"table", ...}
    """
    anchor = doc.paragraphs[after_idx]
    last = anchor
    for block in content_blocks:
        t = block["type"]
        if t == "para":
            new_p = insert_paragraph_after(last, block["text"])
            if block.get("bold"):
                for run in new_p.runs:
                    run.bold = True
            last = new_p
        elif t == "heading":
            level = block.get("level", 2)
            style = f"Heading {level}"
            try:
                new_p = insert_paragraph_after(last, block["text"], style=style)
            except KeyError:
                new_p = insert_paragraph_after(last, block["text"])
                for run in new_p.runs:
                    run.bold = True
                    run.font.size = Pt(14 if level == 2 else 12)
            last = new_p
        elif t == "image":
            new_p = insert_paragraph_after(last, "")
            run = new_p.add_run()
            try:
                run.add_picture(block["path"], width=Inches(block.get("width", 6.0)))
            except Exception as e:
                new_p.text = f"[GÖRSEL EKLENEMEDİ: {block['path']} — {e}]"
            new_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            last = new_p
            if block.get("caption"):
                cap_p = insert_paragraph_after(last, block["caption"])
                cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in cap_p.runs:
                    run.italic = True
                    run.font.size = Pt(9)
                last = cap_p


def remove_paragraphs_until_next_heading(doc, after_idx):
    """after_idx'ten sonra bir sonraki başlığa kadar olan paragrafları sil."""
    paragraphs = doc.paragraphs
    to_remove = []
    for i in range(after_idx + 1, len(paragraphs)):
        p = paragraphs[i]
        if "Heading" in p.style.name:
            break
        # Sadece metin var olan paragrafları sil
        if p.text.strip():
            to_remove.append(p)
    for p in to_remove:
        p._element.getparent().remove(p._element)


def fill_team_organization_table(doc):
    """Resmi şablondaki takım organizasyonu tablosunu içerikle doldur."""
    if not doc.tables:
        print("  ⚠ Takım organizasyonu tablosu bulunamadı")
        return

    table = doc.tables[0]
    rows_needed = 1 + len(TEAM_TABLE_ROWS)
    if len(table.rows) < rows_needed or len(table.columns) < 3:
        print("  ⚠ Takım organizasyonu tablosu beklenen geometride değil")
        return

    for row_idx, values in enumerate(TEAM_TABLE_ROWS, start=1):
        for col_idx, value in enumerate(values):
            table.cell(row_idx, col_idx).text = value
    print("  ✓ Takım organizasyonu tablosu dolduruldu")


# ============================================================
# İÇERİKLER — yazılım ekibinin doldurduğu bölümler
# ============================================================

TAKIM_BLOCKS = [
    {"type": "para", "text":
        "Yazılım ekibi rolleri resmi şablondaki takım organizasyonu "
        "tablosunda doldurulmuştur. Mekanik ve elektronik ekip üyeleri "
        "ilgili ekipler tarafından aynı tabloya eklenebilir."},
    {"type": "para", "text":
        "Not: Bu KTR'nin yazılım, test, güvenlik (yazılım katmanı), "
        "öğrenilmiş dersler ve kaynakça bölümleri yazılım ekibi "
        "tarafından doldurulmuştur. Mekanik (§3.1) ve elektronik "
        "(§3.2) bölümleri ilgili ekipler tarafından tamamlanacaktır.",
        "bold": False},
]

TEAM_TABLE_ROWS = [
    (
        "1",
        "Yazılım Lideri / Sistem Entegrasyonu",
        "Metehan Ulusoy — ROS 2 Humble + CI/CD altyapısı, ika_msgs, "
        "Docker + colcon build sistemi, FSM ana çatısı, KTR/TYF dökümantasyonu.",
    ),
    (
        "2",
        "FSM + Atış + Parkur Mantığı",
        "Berkant — ika_fsm hiyerarşik durum makinesi (3 koşu modu, 14 state), "
        "ika_shooting Pan/Tilt PID + 3 deneme retry, parkur etap algoritmaları.",
    ),
    (
        "3",
        "Navigation + Simülasyon + Jetson",
        "Yasin — ika_navigation Nav2 + SLAM Toolbox, GPS Waypoint Navigator, "
        "Gazebo URDF/SDF altyapısı, Jetson Orin Nano kurulum + TensorRT export.",
    ),
    (
        "4",
        "Görüntü İşleme + Yapay Zeka",
        "Hikmet — ika_perception YOLOv8 ensemble (3 model, 17 sınıf), "
        "Roboflow dataset, lane detection, TensorRT FP16 entegrasyonu.",
    ),
    (
        "5",
        "Gömülü Sistem + Motor Kontrol",
        "M. Emin — Teensy 4.1 firmware (PlatformIO + C++), 100 Hz PID motor "
        "kontrolü, encoder ISR, watchdog 200 ms, micro-ROS UART köprüsü.",
    ),
    (
        "6",
        "Sensor Füzyon + Kalibrasyon",
        "İrem Acan — robot_localization EKF, sensor health monitor, "
        "divergence detection, kamera-LIDAR kalibrasyon planı.",
    ),
    (
        "7",
        "Mekanik / Elektronik Ekip",
        "Şasi, güç dağıtımı, BMS, motor sürücü, BYS donanımı ve üretim "
        "detayları ilgili ekipler tarafından tamamlanacaktır.",
    ),
]

KIYASLAMA_BLOCKS = [
    {"type": "para", "text":
        "TYF (31 Mart 2026) sonrası yazılım tarafında gerçekleştirilen "
        "kritik değişiklikler ve gerekçeleri aşağıdaki tabloda özetlenmiştir."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "YOLO sınıf sayısı: TYF'de 9 sınıf vaat edilmişti. Şartname §6.2 + "
        "Şekil-1 yeniden incelenince 'etap girişi' (düz numara) ile 'etap "
        "bitişi' (üzeri kırmızı çizgili) tabela ayrımı tespit edildi. "
        "Hikmet'in eğitim sonrası teslim ettiği 17-sınıflı ensemble buna "
        "birebir uydu. Karar zinciri: ADR-001 → ADR-002 (6 sınıf) → "
        "ADR-003 (5 sınıf, moving_obstacle LIDAR'a) → ADR-004 (mevcut "
        "master, 17 sınıf 3 model)."},
    {"type": "para", "text":
        "Inference platformu: TensorRT INT8 hedefi yerine FP16 kullanıldı. "
        "Jetson Orin Nano üzerinde best-3.engine ölçüm sonucu 258.9 FPS — "
        "yarış hedefi 30 FPS 8.6x aşıldı. INT8 calibration dataset "
        "gerektirdiği ve FP16 yeterli olduğu için INT8'e geçilmedi "
        "(opsiyonel, yarış öncesi yapılabilir)."},
    {"type": "para", "text":
        "moving_obstacle algılama: TYF'de YOLO sınıfı olarak planlanmıştı. "
        "ADR-003 ile LIDAR'a taşındı (DBSCAN + Kalman). Gerekçe: ±20 cm/s "
        "tek kameralı karede algılanamaz, 1m levha barrier'dan görsel "
        "olarak ayırt edilemez, şartname §6.8 geometri LIDAR'a ideal. "
        "ADR-004 revizyonu ile kamera 'slider' sınıfı redundant validation "
        "olarak korundu (a şıkkı çift kayıt)."},
    {"type": "para", "text":
        "Sign reader: TYF'de YOLO + OCR (Tesseract/EasyOCR) pipeline'ı "
        "vardı. ADR-004 ile OCR tamamen kaldırıldı, YOLO direkt "
        "sınıflandırma kullanılır (sign_NN her etap için ayrı sınıf). "
        "OCR güvenilmezliği (uzak mesafe + açı + ışık <%70) eğitime "
        "taşındı; Roboflow validation accuracy %92+."},
    {"type": "para", "text":
        "Yarış sonu tetikleyici: TYF'de belirtilmemişti. Şartname Şekil-1 "
        "incelemesi ile her etap için 'giriş + bitiş' tabelası tespit "
        "edildi. sign_11_end tabelası (üzeri kırmızı çizgili 11) yarış "
        "sonu tetikleyici olarak FSM'e eklendi (YARIS_TAMAMLANDI terminal "
        "state, 0.96 confidence ile gerçek HEIC fotoğrafta doğrulandı)."},
    {"type": "para", "text":
        "URDF/TF zinciri: TYF'de ika_description paketi yer tutucuydu "
        "(.gitkeep). KTR öncesi minimal URDF eklendi (base_link, "
        "base_footprint, 4 tekerlek, 3 kamera, LIDAR, IMU, GPS frame'leri). "
        "Pan/tilt servo modeli revolute joint olarak yer aldı. Bu sayede "
        "Nav2 + SLAM TF zinciri /tf üzerinden gerçek araç konfigürasyonunu "
        "yansıtır; mock perception cloud'larının frame uyumsuzluğu "
        "(camera_link → camera_front_link) audit P1.1 ile düzeltildi."},
    {"type": "para", "text":
        "FSM startup sahte True kaldırıldı: TYF'de FSM BASLANGIC_KONTROL "
        "alt-akışı (SENSOR/MOTOR/BATTERY/CONNECTION) sembolik olarak "
        "vardı; KTR öncesi gerçek kaynaklara bağlandı. MOTOR adımı Teensy "
        "/motor_feedback watchdog_ok + son 1sn recency, BATTERY adımı "
        "/system_status.battery_ok (sensor_health üzerinden), CONNECTION "
        "adımı /system_status mesajının son 2sn recency'si "
        "(Jetson alive heartbeat proxy). Eski battery_ok=True / "
        "connection_ok=True sabit atamaları kaldırıldı."},
    {"type": "para", "text":
        "Watchdog sözleşmesi yeniden tanımlandı: TYF'de ima edilen "
        "'cmd_vel kesilirse araç frenlenir' iddiası audit P0.2 ile "
        "denetlendi: teleop_bridge timeout sonrası [0,0] yayınlamaya "
        "devam ediyordu, bu Teensy donanım watchdog'unu maskeliyordu. "
        "Düzeltildi: bridge timeout'ta yayını keser, Teensy 200ms "
        "WATCHDOG_TIMEOUT_MS sonrası set_brake(true) ile sertçe durur. "
        "Şimdi KTR §11 'cmd_vel kesilirse Teensy frenler' iddiası "
        "fiilen geçerlidir."},
    {"type": "para", "text":
        "Custom mesaj mimarisi yarım: TYF'de 'tip-güvenli ika_msgs "
        "mimarisi' iddiası vardı; KTR'de gerçek durum belirtilmiştir: "
        "6 custom msg tanımlı (MotorCommand, MotorFeedback, ShootCommand, "
        "SignDetection, VehicleState, SystemStatus), runtime'da sadece "
        "SystemStatus aktif kullanımda; diğer 5'i Float32MultiArray/"
        "String/Bool ile ad-hoc çalışıyor. Pratik tercih, yarış için "
        "sorun değil; KTR sonrası kademeli typed-mesaj geçişi planlandı."},
]

YAZILIM_BLOCKS = [
    {"type": "para", "text":
        "Yazılım Mimarisi — 9 ROS 2 Paketi:", "bold": True},
    {"type": "para", "text":
        "İKA 2026 yazılım altyapısı 9 modüler ROS 2 Humble paketinden "
        "oluşur, hepsi monorepo yapıda (github.com/iremacn/ika2026, "
        "feature/tam-paket dalı):"},
    {"type": "para", "text":
        "ika_perception (Hikmet): YOLOv8 multi-model loader (cone_best, "
        "barrier_best, best-3 — toplam 17 sınıf), lane_detector "
        "(HSV+Canny+Hough), sign_reader (YOLO direkt sınıflandırma, "
        "OCR'sız), moving_obstacle_tracker (LIDAR DBSCAN+Kalman). "
        "Programlama dili: Python 3.10."},
    {"type": "para", "text":
        "ika_navigation (Yasin): Nav2 launch + SLAM Toolbox config + "
        "GPS Waypoint Navigator (NavigateToPose action client) + Speed "
        "Limit Adapter. Costmap katmanları: static + obstacle + "
        "PointCloud (YOLO + LIDAR füzyon) + lane (sanal duvar) + "
        "inflation. Programlama: Python + YAML."},
    {"type": "para", "text":
        "ika_fsm (Berkant): Hiyerarşik durum makinesi — 3 koşu modu "
        "(MANUEL/YARI_OTONOM/TAM_OTONOM) × 14 state. Tetikleyiciler: "
        "IMU pitch>15° → RAMPA_MODU, /sign/command → TABELA_OKUMA, "
        "YOLO target → ATIS_MODU, sign_11_end → YARIS_TAMAMLANDI "
        "(terminal, fren kilitli). Programlama: Python."},
    {"type": "para", "text":
        "ika_control (M. Emin): teleop_bridge cmd_vel → motor_cmd "
        "diferansiyel kinematik dönüşümü (v_left = vx - wz·L/2, "
        "v_right = vx + wz·L/2, L=0.993m aks genişliği). 200ms "
        "watchdog timeout. Programlama: Python."},
    {"type": "para", "text":
        "ika_sensor (İrem): sensor_health node DiagnosticArray yayınlar "
        "(7 status: 5 sensör + EKF + overall), robot_localization EKF "
        "divergence detection (pose_cov>1.0m² veya yaw_cov>0.5rad² → "
        "/autonomy_enable=false), kalibrasyon scriptleri."},
    {"type": "para", "text":
        "ika_shooting (Berkant + Hikmet): shooting_node Pan/Tilt PID "
        "(Kp=0.003, Ki=0.0001, Kd=0.001), ±5 piksel tolerans, 3 deneme "
        "retry, attempt timeout 8s, status durumları "
        "(ATTEMPT_N_TRACKING, FIRING, COMPLETED_K/3, FAILED_ALL)."},
    {"type": "para", "text":
        "ika_msgs (Metehan): 6 custom mesaj tipi (SystemStatus, "
        "VehicleState, MotorCommand, ShootCommand, MotorFeedback, "
        "SignDetection). CMake build."},
    {"type": "para", "text":
        "ika_description (Metehan + Yasin): URDF (xacro) + 4 STL mesh + "
        "diff_drive plugin. Gazebo simülasyonu için tam araç modeli."},
    {"type": "para", "text":
        "ika_bringup (Metehan): robot.launch.py (gerçek araç tam "
        "bringup), gazebo_full_test.launch.py (simülasyon), image "
        "capture script."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Programlama Dilleri ve Araçların Seçim Gerekçeleri:", "bold": True},
    {"type": "para", "text":
        "Python 3.10 — ROS 2 üst seviye node'ları için seçildi. Geniş "
        "ekosistem (ultralytics, opencv-python, scikit-learn, "
        "robot_localization wrapper'ları), hızlı geliştirme döngüsü, "
        "ROS 2 rclpy resmi destek. Gerçek-zamanlı kritik olmayan tüm "
        "node'lar Python."},
    {"type": "para", "text":
        "C++ — Teensy 4.1 firmware için seçildi. Gerçek-zamanlı "
        "deterministik PID döngüsü (100 Hz, jitter < 1 ms), encoder ISR "
        "düşük gecikme (10 ms quadrature işleme), watchdog determinizmi. "
        "Python interpreter'ın ARM Cortex-M7 üzerinde olmaması nedeniyle "
        "C++/PlatformIO."},
    {"type": "para", "text":
        "YAML — Nav2, EKF, perception parametreleri için. Kod yeniden "
        "derleme gerektirmeden runtime ayar imkânı; özellikle saha "
        "kalibrasyonu (PID kazancı, Nav2 inflation, YOLO confidence) "
        "için kritik."},
    {"type": "para", "text":
        "PlatformIO — Teensy build sistemi. Çoklu kart desteği, "
        "kütüphane yönetimi, Arduino IDE'den daha hızlı CI/CD entegrasyonu."},
    {"type": "para", "text":
        "TensorRT 10.3 — Jetson Orin Nano FP16 inference için. Native "
        "CUDA 12.6 runtime, PyTorch CUDA 13 vs JetPack 6.2 CUDA 12.6 "
        "uyumsuzluğunu bypass eder. Sonuç: 162x hızlanma "
        "(1.6 FPS CPU → 258.9 FPS TensorRT FP16)."},
    {"type": "para", "text":
        "Roboflow — YOLO dataset etiketleme + augmentation + cloud "
        "training. Workflow yönetimi, version control, doğrudan "
        "YOLOv8 export."},
    {"type": "para", "text":
        "Docker — geliştirme ortamı izolasyonu. Mac/Windows üzerinde "
        "Linux ROS 2 Humble container ile colcon build/test "
        "(Dockerfile + docker-compose.yml + scripts/docker_test.sh)."},
    {"type": "para", "text": ""},
    {"type": "image", "path": os.path.join(FIGURES, "fig5_topic_flow.png"),
     "width": 6.5,
     "caption": "Şekil 1 — ROS 2 Topic Akış Mimarisi: Sensör → Algı → Karar → Planlama → Kontrol → Aktüatör. End-to-end veri akışı."},
    {"type": "image", "path": os.path.join(FIGURES, "fig4_ensemble_architecture.png"),
     "width": 6.5,
     "caption": "Şekil 2 — ADR-004 Hikmet 17-sınıflı YOLO Ensemble + ADR-003 LIDAR moving_obstacle Tracker. Çift kayıt mimarisi (slider hem kamera hem LIDAR)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Otonomi Algoritma Akış Mimarisi:", "bold": True},
    {"type": "para", "text":
        "Üst seviye veri akışı: Sensör verileri (LIDAR /scan, kamera "
        "/image, IMU /imu/data, encoder /odom, GPS /fix) algı "
        "katmanına girer. Algı katmanı (yolo_detector, lane_detector, "
        "moving_obstacle_tracker, robot_localization EKF) işlenmiş "
        "topicleri (/detections, /perception/obstacle_cloud, "
        "/lane/pointcloud, /perception/moving_obstacle, "
        "/odometry/filtered) yayar. Karar katmanı (sign_reader + FSM) "
        "bu girdilerden /sign/command, /fsm/state, "
        "/fsm/speed_limit_kmh, /shoot/trigger, /brake/command, "
        "/cmd_vel topic'lerini üretir. Planlama katmanı (Nav2 + Speed "
        "Limit Adapter) Twist mesajlarını teleop_bridge'e iletir. "
        "Kontrol katmanı (teleop_bridge → micro-ROS → Teensy) PWM ve "
        "GPIO sinyallerine dönüştürür."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "05_Main_System_FSM.png"),
     "width": 6.5,
     "caption": "Şekil 3 — Ana FSM Hiyerarşik Durum Makinesi: 3 koşu modu × 14 state. YARIS_TAMAMLANDI terminal state (sign_11_end tetikleyici) ADR-004 ile eklendi."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Parkur Etap Bazlı Algoritma Çözümleri:", "bold": True},
    {"type": "para", "text":
        "Aşama Tabelaları (§6.2): YOLO ensemble sign_01..sign_11 + "
        "sign_11_end sınıfları → sign_reader_node → /sign/command "
        "(parkur_sign:N veya parkur_sign:end) → FSM TABELA_OKUMA "
        "veya YARIS_TAMAMLANDI state. İlgili sensör: ön kamera IMX335."},
    {"type": "para", "text":
        "Trafik Konileri (§6.7): YOLO 'cone' sınıfı → PointCloud2 → "
        "Nav2 obstacle layer → DWB local planner kaçınma. İlgili "
        "sensörler: ön kamera + LIDAR (çift kayıt)."},
    {"type": "para", "text":
        "Dik Engel (§6.6, 15 cm): URDF temas modeli + IMU pitch teyit "
        "→ Teensy PID full torque. İlgili sensörler: IMU + encoder."},
    {"type": "para", "text":
        "Taşlı/Çakıllı Yol (§6.4, 5 cm taş): EKF kovaryans esnekliği "
        "(slip için yumuşatılmış güven). İlgili sensörler: IMU + encoder."},
    {"type": "para", "text":
        "Yan Eğim (§6.5, %20): IMU roll izleme, kritik açıda hız "
        "limiti. İlgili sensör: IMU."},
    {"type": "para", "text":
        "Hızlanma Parkuru (§6.11, 30 m sıfırdan ivme): FSM HIZLANMA "
        "state, /cmd_vel max linear (3 m/s), 10 sn timeout. İlgili "
        "sensör: encoder odometri."},
    {"type": "para", "text":
        "Su Geçişi + Yağmurlama (§6.3, 40 cm su): Kamera/lidar yüksek "
        "montajı ve IP korumalı muhafaza donanım sorumluluğundadır. "
        "Yazılım tarafında su damlası/yansıma riskine karşı manual "
        "exposure/focus, sensor_health kamera Hz izleme ve gerekirse "
        "su geçişinde YOLO confidence artırımı uygulanır. İlgili "
        "sensörler: ön/arka/atış kamera + LIDAR."},
    {"type": "para", "text":
        "Engebeli Arazi (§6.9): EKF gevşek kovaryans + Nav2 inflation "
        "azaltma. İlgili sensörler: IMU + LIDAR."},
    {"type": "para", "text":
        "Dik Eğim + Atış (§6.10, %45 eğim): IMU pitch>15° → RAMPA_MODU "
        "(DUR-KALK 2 sn fren). Atış: sign_stop → durdur. Atış bölgesi → "
        "YOLO 'target' → ATIS_MODU Pan/Tilt PID + 3 deneme. İlgili "
        "sensörler: IMU + ön kamera + Global Shutter atış kamerası."},
    {"type": "para", "text":
        "Kayar Engel (§6.8, 1m levha ±20 cm/s): LIDAR DBSCAN cluster "
        "+ Kalman tracker (primary, ADR-003) + YOLO 'slider' "
        "(secondary, ADR-004 a şıkkı çift kayıt) → Nav2 dinamik "
        "obstacle layer. İlgili sensörler: LIDAR + ön kamera."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "07_Algo_Ramp_StopGo.png"),
     "width": 5.5,
     "caption": "Şekil 4 — Rampa DUR-KALK Algoritması (§6.10): IMU pitch>15° tetikleyici → 2 sn fren → kalk-devam."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "06_Algo_Autonomous_Shooting.png"),
     "width": 5.5,
     "caption": "Şekil 5 — Otonom Atış Algoritması: target tespit → Pan/Tilt PID (±5 px) → 3 deneme retry → COMPLETED_K/3 veya FAILED_ALL."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Atış Kontrol Yazılımı:", "bold": True},
    {"type": "para", "text":
        "Hedef Tespit: YOLO 'target' sınıfı (A3 beyaz/kırmızı "
        "konsantrik daire) — best-3.engine modelinde 109 etiketli "
        "örnek, 0.94+ confidence ile algılanır."},
    {"type": "para", "text":
        "Hedefe Yönlenme: Atış kamerası (Raspberry Pi Global Shutter "
        "Camera — Sony IMX296, 1.6MP 1456x1088 @ 60 FPS, CSI) + 16mm "
        "Telephoto CS lens (yaklaşık 18° yatay / 22° diyagonal FOV). "
        "16mm telephoto seçimi: ~10 m mesafede A3 (29.7x42 cm) hedef "
        "yaklaşık 140-190 piksel yatay görünür, ±5 piksel tolerans "
        "için yeterli görüntü ölçeği sağlar. Global shutter "
        "rolling-shutter geometrik bozulmasını önler; kısa pozlama "
        "ile motion blur azaltılır. → Pan/Tilt servo PID (Kp=0.003, "
        "Ki=0.0001, Kd=0.001), ±5 piksel tolerans. Servo pinleri: "
        "Teensy GPIO 14 (Pan), 15 (Tilt)."},
    {"type": "para", "text":
        "Lazer İşaretleme: Teensy GPIO pin 12, 1.0 saniye HIGH atış "
        "sinyali. 10 m mesafede ≤1.5 cm nokta çapı (520 nm 5 mW yeşil "
        "lazer modülü, şartname uyumlu)."},
    {"type": "para", "text":
        "Retry Logic: 3 deneme otomatik (shoot_count / shoot_max_attempts "
        "parametresi), her deneme timeout 8 sn. Sonuç durumları FSM'e "
        "/shoot/status topic ile bildirilir: ATTEMPT_N_TRACKING, FIRING, "
        "COMPLETED_K/3, FAILED_ALL."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Haberleşme Mimarisi:", "bold": True},
    {"type": "para", "text":
        "Jetson ↔ Teensy: micro-ROS DDS over USB serial 460800 baud. "
        "Gönderilen mesajlar: /motor_cmd (100 Hz, Float32MultiArray), "
        "/brake/command (event, Bool), /shoot/trigger (event, Bool). "
        "Alınan: /odom (10 Hz), /imu/data (100 Hz)."},
    {"type": "para", "text":
        "Sensör → Jetson: USB (RPLIDAR S2, IMX335 ön kamera, ZED-F9P "
        "GPS), CSI (Global Shutter atış, IMX477 arka), Teensy aracılı I2C "
        "(BNO085 IMU)."},
    {"type": "para", "text":
        "RC alıcı → Teensy: ELRS UART, 100 ms heartbeat, manuel sürüş "
        "cmd_vel + acil durdurma sinyali."},
    {"type": "para", "text":
        "Operatör konsol → Araç: ROS 2 DDS (FastRTPS), event-driven "
        "(/run_mode mod seçimi, /operator/handover_done atış devir, "
        "/emergency_stop). Wi-Fi 5GHz Ubiquiti Loco M5 üzerinden "
        "(150 Mbps, 10 km menzil)."},
    {"type": "para", "text":
        "BYS Donanımsal AND: GPIO sinyali Teensy pin 11 (10 Hz "
        "heartbeat) + RF heartbeat (ELRS) + fiziksel buton birleşir. "
        "Üçü de aktif değilse kontaktör fiziksel olarak açılır → motor "
        "sürücü gücü kesilir → elektromanyetik fren mekanik aktive olur."},
    {"type": "para", "text":
        "Failsafe Akışı: (1) cmd_vel kesilirse Teensy watchdog 200 ms → "
        "PWM=0 + fren AKTİF. (2) ELRS RF kaybı → BYS donanımsal AND "
        "açık → kontaktör keser. (3) Acil buton → aynı yol. "
        "(4) EKF divergence (pose_cov>1.0 veya yaw_cov>0.5) → "
        "/autonomy_enable=false → FSM otonom mod kapanır. (5) Donanım "
        "katmanı fiziksel olarak yazılım katmanından bağımsız."},
]

TEST_BLOCKS = [
    {"type": "para", "text":
        "Test Stratejisi — 3 Seviyeli Piramit:", "bold": True},
    {"type": "para", "text":
        "Yazılım test stratejimiz 3 seviyeli test piramidine dayanır: "
        "(1) Birim testleri (en alt katman, en hızlı, en sık koşar — "
        "pytest + colcon test), (2) Entegrasyon testleri "
        "(Docker + Gazebo simülasyonu — ROS topic akışı doğrulaması), "
        "(3) Sistem testleri (en üst katman, gerçek araç + saha — "
        "donanım gelince yapılacak)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig2_test_pyramid.png"),
     "width": 5.5,
     "caption": "Şekil 6 — İKA 2026 Test Stratejisi: 3 Seviyeli Test Piramidi. Birim testler hızlı/ucuz, sistem testleri yavaş/sahaya bağımlı."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Sonuçları (2026-05-16 itibariyle):", "bold": True},
    {"type": "para", "text":
        "Birim Testleri — TOPLAM 123/123 GEÇTİ (0 fail, 0 error). "
        "Docker ROS 2 Humble ARM64 container'da doğrulandı. Paket "
        "dağılımı: ika_perception 19 (lane detector pipeline), "
        "ika_control 17 (teleop bridge + watchdog — yeni davranış: "
        "timeout sonrası /motor_cmd yayını kesilir, Teensy donanım "
        "watchdog'u devreye girer), ika_fsm 46 (state enum, FSM "
        "transitions, sign_11_end terminal, /system_status startup "
        "kaynağı), ika_sensor 18 (DiagnosticArray, EKF divergence, "
        "/motor_feedback motor + battery), ika_navigation 9 "
        "(haversine, GPS waypoint), ika_shooting 13 (PID, target "
        "tracking, retry, lazer fail-safe supervisor), ika_msgs 9 "
        "(msg dosya formatı), Teensy firmware 12 (PID C++ unit test)."},
    {"type": "para", "text":
        "Offline Smoke Test — 37/37 GEÇTİ. scripts/smoke_test_offline.py "
        "scriptiyle ROS 2 ortamı gerektirmeden Mac/Windows üzerinde "
        "saf-Python doğrulama: yolo_detector multi-model parsing, "
        "CLASS_NAMES 17 sınıf tutarlılığı, sign_reader 13 senaryo, "
        "FSM parkur_sign:end → YARIS_TAMAMLANDI, /detections target/"
        "slider tetikleyicileri, /autonomy_enable=false → ACIL_DURDURMA "
        "geçişi, BASLANGIC_KONTROL BATTERY/CONNECTION /system_status "
        "kaynaklı, config↔best-3.pt names birebir uyum. 33/33'ten "
        "37/37'ye genişletme: FSM-algı entegrasyonu ve startup recency "
        "test kapsamına eklendi (audit_2026-05-16.md sonrası)."},
    {"type": "para", "text":
        "Derin Yazılım Audit (2026-05-16) — 4 P0 + 16 P1 risk "
        "kalemi sistematik olarak listelendi (docs/audit_2026-05-16.md). "
        "Kapanış durumu: 4 P0 + 6 P1 koddan kapatıldı (12 commit, "
        "30 saat); kalan 6 P1 saha kalibrasyonu bekliyor; 1 P1 "
        "(QoS RELIABLE→BEST_EFFORT, 61 publisher/subscriber) Yasin "
        "chain test verisinden sonra data-driven kapatılacak."},
    {"type": "para", "text":
        "Inference Performans Testi — Jetson Orin Nano TensorRT FP16: "
        "cone_best.engine 3.75 ms/250 FPS, barrier_best.engine 3.0 ms/"
        "250 FPS, best-3.engine (15 sınıflı kritik model) 3.85 ms "
        "ortalama (variance 0.6 ms) → 258.9 FPS. Yarış hedefi 30 FPS "
        "8.6x aşıldı, CPU mode (1.6 FPS) ile karşılaştırıldığında 162x "
        "hızlanma."},
    {"type": "image", "path": os.path.join(FIGURES, "fig1_fps_comparison.png"),
     "width": 6.0,
     "caption": "Şekil 7 — Inference Hızı Karşılaştırması: CPU mode (PyTorch) vs TensorRT FP16 (Jetson GPU). Yarış hedefinin 8.6x üstüne çıkıldı."},
    {"type": "para", "text":
        "YOLO Doğruluk Testleri — Gerçek HEIC fotoğraf testi "
        "(scripts/test_yolo_real_photos.py): 30/30 tespit oranı "
        "(no-detection sıfır), ortalama 0.92 confidence. Kritik "
        "tetikleyiciler tutarlı: sign_stop 0.99, sign_11_end 0.96-0.98 "
        "(4 örnekte tutarlı), sign_11 0.97. Sentetik tabela testi "
        "(scripts/test_yolo_sign_recognition.py) 6-7/13 doğru tahmin "
        "(%46-53) — distribution mismatch (PIL ile çizilen tabela vs "
        "gerçek dünya foto, eğitim dağılımının dışı)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig3_dataset_balance.png"),
     "width": 6.5,
     "caption": "Şekil 8 — Roboflow Dataset Sınıf Dağılımı: 751 görüntü, 16 sınıf. Yeşil yeterli (≥100), turuncu sınırda, kırmızı zayıf. Sınıf dengesizliği YOLO doğruluğunu etkileyen ana risk faktörü."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Takvimi (KTR Sonrası):", "bold": True},
    {"type": "para", "text":
        "Canlı Zincir Testi (Yasin/Jetson): 2026-05-17 — Bag kaydı "
        "(/camera→/detections→/sign→/fsm→/cmd_vel→/brake→/motor_feedback→"
        "/shoot/fire_gpio→/diagnostics→/system_status→/tf, 16 topic) ile "
        "fren açma politikası, watchdog davranışı, lazer fail-safe ve "
        "Nav2 costmap zinciri canlı kanıtlanacak. Beklenen ölçütler: "
        "VRAM<6GB, end-to-end gecikme<100ms, sıcaklık<75°C "
        "(docs/ZINCIR_TEST_PLANI.md). Sensor tek tek bağlantı "
        "(RPLIDAR ✅ tamam, kameralar/IMU/GPS donanım teslimi sonrası). "
        "Teensy firmware + manuel sürüş: donanım sonrası 1. hafta "
        "(firmware Jetson'da derlendi ve Teensy'ye yüklendi, "
        "micro-ROS Agent + 9 ROS 2 topic canlı). PID kalibrasyon "
        "(Ziegler-Nichols): 2. hafta. Sensor kalibrasyonu (kamera "
        "intrinsic + LIDAR-kamera extrinsic, checkerboard): 2. hafta. "
        "11 etap < 15 dk parkur denemesi: 2026-06-25. AKV video "
        "çekimi: 2026-07-15."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Ekipmanları:", "bold": True},
    {"type": "para", "text":
        "Docker Desktop (Mac/Windows üzerinde build/test, GPU yok), "
        "Gazebo Classic (sim parkur), Jetson Orin Nano (gerçek hedef "
        "platform — TensorRT FP16 doğrulandı), PlatformIO (Teensy unit "
        "test), RViz2 + rqt (runtime görselleştirme), rosbag2 (saha "
        "test kaydı, *.mcap formatı), Roboflow (dataset eğitim/"
        "değerlendirme + confusion matrix)."},
]

GUVENLIK_BLOCKS = [
    {"type": "para", "text":
        "Yazılımsal Güvenlik Katmanı (Bu KTR'de odaklandığımız tarafı):", "bold": True},
    {"type": "para", "text":
        "2026-05-16 Derin Yazılım Audit Sonrası 5 Kritik P0 Güvenlik "
        "Kapanışı (audit_2026-05-16.md):", "bold": True},
    {"type": "para", "text":
        "(1) Brake Release Politikası: Teensy boot'ta fren AKTİF "
        "(fail-safe). Önceden FSM normal sürüş state'lerine geçişte "
        "freni açıkça bırakmıyordu — komut akışı görünür ama araç "
        "hareket etmeme riski vardı. Şimdi: MOVING_STATES "
        "(MANUEL_MOD/YARI_OTONOM/TAM_OTONOM/SERIT_TAKIP/HIZLANMA/"
        "TABELA_OKUMA) girişinde brake=False, STOPPED_STATES "
        "(BASLANGIC/BEKLEME/ACIL/YARIS_TAMAMLANDI/ATIS_MODU) girişinde "
        "brake=True. RAMPA ve ENGEL özelleşmiş handler'lara bırakıldı."},
    {"type": "para", "text":
        "(2) Watchdog Maskelenmesinin Önlenmesi: ika_control "
        "teleop_bridge timeout sonrası [0,0] yayınlamayı durdurdu. "
        "Önceden Teensy bunu komut sayıp last_cmd_time'i tazeliyor, "
        "donanım watchdog hiç tetiklenmiyordu. Şimdi: cmd_vel kesilirse "
        "bridge yayını keser, Teensy 200ms WATCHDOG_TIMEOUT_MS sonrası "
        "set_brake(true) yapar. KTR §11 'cmd_vel kesilirse Teensy "
        "frenler' iddiası bu sözleşme ile gerçekten geçerli."},
    {"type": "para", "text":
        "(3) /motor_cmd Validation (Çift Katman): "
        "Python tarafı (teleop_bridge): math.isfinite ile NaN/Inf "
        "reddi, last_cmd_time UPDATE EDİLMEZ. "
        "Firmware tarafı (Teensy main.cpp): size != 2, NULL pointer, "
        "NaN/Inf veya MOTOR_CMD_MAX_ABS_MPS aşımı durumunda "
        "reject_motor_cmd_fail_safe(): hedef hız sıfır + watchdog "
        "false + brake aktif. Bozuk mesaj artık watchdog'u besleyemez."},
    {"type": "para", "text":
        "(4) Lazer Fail-Safe Supervisor (İki Katmanlı): "
        "shooting_node _fire_supervisor 20 Hz bağımsız timer "
        "(kamera frame'inden bağımsız) — laser_duration + 0.2s "
        "tolerans aşılırsa zorla _end_fire(success=False). Kamera "
        "callback durması artık lazer HIGH'da kalmasına neden olamaz. "
        "Firmware tarafında LASER_MAX_ON_MS donanım fail-safe "
        "geliştirme listesindedir (M.Emin)."},
    {"type": "para", "text":
        "(5) Frame Mismatch Düzeltmesi: yolo_detector ve lane_detector "
        "PointCloud2 header.frame_id 'camera_link' yayınlıyordu, URDF'de "
        "'camera_front_link' var. Nav2 obstacle_layer cloud'ları sessizce "
        "düşürüyordu (Message Filter dropping). Düzeltildi: her iki "
        "cloud artık 'camera_front_link' yayınlar, sensor_transforms.yaml "
        "anahtar adı da uyumlu hale getirildi."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Diğer Yazılım Emniyet Mekanizmaları:", "bold": True},
    {"type": "para", "text":
        "Watchdog (Teensy 200 ms): /motor_cmd 200 ms boyunca "
        "yenilenmezse Teensy control timer döngüsünde otomatik PWM=0 + "
        "fren aktif + LED uyarı tetikler. Üst seviye /cmd_vel kesilirse "
        "teleop_bridge /motor_cmd yayınını durdurur; böylece aynı "
        "watchdog yolu devreye girer."},
    {"type": "para", "text":
        "EKF Divergence Detection: robot_localization/ekf_node "
        "/odometry/filtered topic'ten pose.covariance okunur. Eğer "
        "pose_cov > 1.0 m² veya yaw_cov > 0.5 rad² olursa sensor_health "
        "node /autonomy_enable=false yayınlar. FSM otomatik olarak "
        "BEKLEME_IDLE'a düşer ve operatör müdahalesi bekler."},
    {"type": "para", "text":
        "Sensor Health Monitor: ika_sensor/sensor_health.py her 1 sn "
        "DiagnosticArray yayınlar. 7 sensör (LIDAR, 3 kamera, IMU, GPS, "
        "odom) + EKF + motor_feedback + battery + overall = 11 status. "
        "Her sensör için frequency_hz, expected_hz, min_hz, topic adı "
        "yer alır. Motor: Teensy /motor_feedback Float32MultiArray[5] "
        "watchdog_ok bayrağı + recency. Battery: payload v1 (5 alan) "
        "için BMS donanım koruma varsayımı, payload v2 (6 alan) "
        "geldiğinde gerçek voltaj eşiği uygulanır. Konsolide /system_status "
        "(ika_msgs/SystemStatus) Foxglove/GCS dashboard ve FSM startup "
        "BATTERY/CONNECTION check kaynağı."},
    {"type": "para", "text":
        "Hız Limiti (FSM-Driven Dynamic): TYF §4.3 madde 11 vaadi "
        "doğrultusunda FSM /fsm/speed_limit_kmh Float32 yayınlar. Nav2 "
        "Speed Limit Adapter consume eder ve max_velocity parametresini "
        "runtime ayarlar. Hız tabelası YOLO ensemble'ında şu an yok "
        "(Hikmet'in dataset'inde hız sınıfı eğitilmedi), altyapı "
        "gelecek için korundu."},
    {"type": "para", "text":
        "Otonom Mod Disable Tetikleyicileri: (1) EKF divergence, "
        "(2) ELRS RF kaybı (manuel mod aktif olur), (3) Acil buton, "
        "(4) /autonomy_enable=false sinyali, (5) BYS donanımsal AND "
        "kapısı açılması. Tüm tetikleyiciler yazılım+donanım çift "
        "katman ile çalışır."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "09_Safety_Critical_Logic.png"),
     "width": 6.5,
     "caption": "Şekil 9 — Güvenlik Kritik Mantık Şeması: BYS donanımsal AND kapısı (RF heartbeat + Jetson sağlık + fiziksel buton) + yazılımsal failsafe katmanları."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Donanım-Yazılım Ayrımı (Şartname Gereği):", "bold": True},
    {"type": "para", "text":
        "Yarış kontrol mantığı (FSM, Nav2, YOLO inference) Jetson "
        "Orin Nano üzerinde Linux + ROS 2 Humble ile koşar. Emniyet "
        "işlevleri (BYS donanımsal AND, fren GPIO, watchdog) Teensy "
        "4.1 üzerinde C++ ile bağımsız çalışır. İki sistem farklı "
        "işlemcide olduğu için bir tarafın çökmesi diğerini "
        "etkilemez — Jetson çökerse Teensy hala fren komutunu "
        "uygulayabilir, Teensy çökerse BYS RF heartbeat kesilir ve "
        "donanımsal kontaktör güç keser."},
    {"type": "para", "text":
        "Not: Donanımsal güvenlik bileşenleri (BMS, sigorta, mantar "
        "buton kablajlama, EMC önlemleri) elektronik ekibin "
        "sorumluluğundadır ve bu KTR'nin §3.2 bölümünde elektronik "
        "ekip tarafından detaylandırılacaktır."},
]

DERSLER_BLOCKS = [
    {"type": "para", "text":
        "ADR (Mimari Karar Kayıtları) Evrimi — En Önemli Ders:", "bold": True},
    {"type": "para", "text":
        "YOLO sınıf listesi 4 kez revize edildi (9 → 6 → 5 → 17 sınıf). "
        "Her sapma docs/decisions/ altında ADR'ye bağlandı. ADR-001 "
        "(tek model felsefesi) → ADR-004'te 3-modelli ensemble'a evrildi "
        "(Hikmet'in eğitim çıktısına uydurma). ADR-002 (6 sınıf, "
        "şartname §6 sadık) → person sınıfı çıkarıldı (donanım emniyet "
        "yeterli), sonra moving_obstacle çıkarıldı. ADR-003 (LIDAR-only "
        "moving_obstacle) → ADR-004'te kamera redundant validation "
        "eklendi (Hikmet 'slider' eğitti). ADR-004 (mevcut master, 17 "
        "sınıf 3 model)."},
    {"type": "para", "text":
        "Ders: Şartname Şekil-1'i sadece metin extraction ile okumamak "
        "— gerçek görsel inceleme şart. sign_11_end (üzeri çizili 11) "
        "tabelasını fark etmemiz takım üyesinin saha bilgisi sayesinde "
        "oldu. Yapılan revizyonlar her ne kadar TYF'le tutarsız görünse "
        "de mevcut donanım/dataset gerçeğine uyum sağladığı için "
        "savunulabilir; karar zinciri ADR'lerle iz bırakıldı."},
    {"type": "para", "text":
        "PyTorch CUDA 13 vs Jetson CUDA 12.6 Uyumsuzluğu:", "bold": True},
    {"type": "para", "text":
        "pip install torch komutu PyPI'dan otomatik CUDA 13 sürümü "
        "indirir, JetPack 6.2 (CUDA 12.6) ile uyumsuz çıktı → PyTorch "
        "GPU başlatamadı → CPU fallback (1.6 FPS, kullanılamaz seviye). "
        "Çözüm: TensorRT runtime PyTorch CUDA bağımlılığını bypass "
        "eder. ONNX export PyTorch CPU üzerinden, sonra trtexec --fp16 "
        "native CUDA 12.6 ile engine build → 258.9 FPS. Ders: Jetson "
        "PyTorch için NVIDIA'nın özel wheel'i (pypi.jetson-ai-lab.dev/"
        "jp6/cu126) önceden kurulmalı, ya da TensorRT pipeline'ı "
        "doğrudan tercih edilmeli."},
    {"type": "para", "text":
        "Dataset Sınıf Dengesizliği:", "bold": True},
    {"type": "para", "text":
        "Roboflow workspace'inde 16 sınıf var ama dağılım çok dengesiz: "
        "yeterli (>100 örnek): sign_03 (110), sign_11_end (149), target "
        "(109). Zayıf (25-50 örnek): sign_05 (25), sign_06 (26), "
        "sign_09 (34), sign_08 (36). Kullanımsız: slider (2), steep "
        "(0). Sentetik testte az veri olan sınıflar baskın sınıflara "
        "(sign_02, sign_11_end) bias yapıyor — klasik imbalanced "
        "dataset problemi. Ders: Roboflow auto-augment + class "
        "balancing checkbox ile öncelikle az olan sınıfları çoğalt, "
        "sonra saha çekim ile gerçek varyasyon ekle. ADR-003'ün "
        "slider LIDAR-primary kararı 2 örnekli dataset gerçeğiyle "
        "haklı çıktı."},
    {"type": "para", "text":
        "Test Borcu Yönetimi:", "bold": True},
    {"type": "para", "text":
        "Önceki commit'lerden gelen 9 test failure (FSM state count, "
        "ATIS_MODU shoot_count, watchdog clock_type vb.) Docker test "
        "ortamı kurulduktan sonra ortaya çıkınca tek tek düzeltildi → "
        "123/123 yeşil. Ders: CI sistemi sürekli çalışmalı; "
        ".github/workflows/build.yml her PR'da koşturulmalı. Test borcu "
        "birikirse jüri sunumunda 'tüm testler geçiyor' iddiası "
        "savunulamaz."},
    {"type": "para", "text":
        "Donanım-Yazılım Senkronizasyonu:", "bold": True},
    {"type": "para", "text":
        "Yazılım (YAPILACAKLAR_PLANI Adım 1-3) Jetson'da 1 günde "
        "tamamlandı (ROS 2 + repo + colcon build + 37/37 smoke). "
        "Donanım (Adım 4-9) sensör teslimi beklendiği için durdu. "
        "Yazılım+donanım hat ayrı yürütülmeliydi — TYF planında bu söz "
        "vardı ama dataset hattı (Hikmet) yazılım hattıyla aynı zamanda "
        "olgunlaştı; donanım gecikmesi sadece test/saha tarafını "
        "etkiledi, yazılım altyapısı yarış-hazır seviyede."},
    {"type": "para", "text":
        "Statik Tutarlılık vs Canlı Saha Kanıtı Ayrımı:", "bold": True},
    {"type": "para", "text":
        "Önemli ders: 'Kod statik olarak tutarlı' ile 'sahada güvenli "
        "çalışır' farklı seviyelerdir. 2026-05-15/16 itibariyle entegrasyon "
        "borçları (FSM-algı bağı, topic standardı, URDF/TF, model fallback, "
        "CI fail-fast) statik olarak kapatıldı; ancak derin yazılım audit'i "
        "(audit_2026-05-16.md) statik analizden 4 P0 ortaya çıkardı: "
        "fren bırakma politikası, watchdog maskelenmesi, NaN validation "
        "ve lazer kapatma fail-safe. Bunların her biri 'kod derleniyor "
        "ve testler geçiyor' iddiasının altından çıkan gerçek güvenlik "
        "açıklarıydı. Ders: KTR'de 'statik temizlik' ile 'canlı kanıt' "
        "ayrımı net yapılmalı; 'tüm testler geçiyor' iddiası ile "
        "'sahada güvenle hareket eder' iddiası karıştırılmamalı."},
    {"type": "para", "text":
        "Audit-Driven Önceliklendirme:", "bold": True},
    {"type": "para", "text":
        "30 saatlik yoğun bir geliştirme turunda yazılım ekibi 14 commit "
        "ile entegrasyon borçlarını sistematik kapattı: 0daea26 (CI fail-fast "
        "+ topic standardı + FSM algı), cbb83e0 (URDF + sensor_health "
        "/motor_feedback), faf9f81 (FSM startup sahte True kaldırıldı), "
        "47b91a9 (5 P0 audit kapanışı), bfd4052 (Teensy firmware "
        "motor_cmd fail-safe), a37961e (GPS waypoint guard + post-kinematic "
        "wheel clamp), 3f478ee (canlı kanıt için bag topic genişletme). "
        "Her commit explicit audit referansı içerir. Ders: Düzenli derin "
        "audit yazılım kalitesini reaktif değil proaktif hale getirir; "
        "tek seferlik refactor yerine 'audit + targeted fix + smoke "
        "verify' döngüsü daha güvenli."},
    {"type": "para", "text":
        "Yazılım Geliştirmede AI Ajan İşbirliği:", "bold": True},
    {"type": "para", "text":
        "KTR öncesi yoğun çalışmada GitHub Copilot ve Claude Code gibi "
        "AI kod ajanları paralel olarak kullanıldı: takım lideri ortak "
        "git repo üzerinden iki ajanı koordine etti, biri statik audit "
        "raporu üretirken diğeri targeted fix uyguladı, sonra iki taraf "
        "git pull/push döngüsü ile senkronize oldu. Birkaç çakışma riski "
        "ortaya çıktı (aynı dosyaya iki ajan müdahale, eski bir snapshot "
        "üzerinden yorum) ama git'in atomik commit modeli ve smoke test "
        "döngüsü bunları yakaladı. Ders: AI ajanları arasındaki tek "
        "köprü git'tir; 'gerçek-zamanlı işbirliği' yanılgısına düşmemek "
        "için takım lideri commit/push disiplinini elinde tutmalı."},
]

ZAMAN_BLOCKS = [
    {"type": "para", "text":
        "Zaman Çizelgesi (Yazılım Hattı):", "bold": True},
    {"type": "para", "text":
        "TYF Teslim: 31 Mart 2026 (tamamlandı). KTR Teslim: 1 Haziran "
        "2026 (bu doküman). AKV Teslim: 20 Temmuz 2026 (parkur işlevsel "
        "olmalı). TEKNOFEST Yarışma: 30 Eylül - 4 Ekim 2026 (Şanlıurfa)."},
    {"type": "para", "text":
        "Yazılım Sprint Planı (docs/EKIP_PLANI_2026-04-23.md, "
        "docs/ROADMAP.md): "
        "Sprint A (24 Nis-1 May, ROS 2 paketleri + Nav2/SLAM/EKF/FSM "
        "iskelet) - tamamlandı. Sprint B (1-15 May, YOLO ensemble + "
        "LIDAR tracker + sign_reader) - tamamlandı. Sprint C "
        "(13-16 May, kısmi donanım bütünleme: Teensy firmware Jetson'da "
        "derlendi + yüklendi, micro-ROS Agent çalışıyor + 9 ROS 2 topic "
        "canlı, RPLIDAR S2 entegre /scan 10 Hz; kameralar+IMU+GPS+motor "
        "donanım teslimi bekleniyor) - aktif. Sprint C.5 (15-16 May, "
        "derin yazılım audit + 5 P0 + 6 P1 koddan kapanış, 14 commit) "
        "- tamamlandı. Sprint D (17 May, Yasin Jetson canlı zincir "
        "testi - bag/Hz/latency/VRAM kanıtı) - bekleniyor. Sprint E "
        "(17 May-1 Haz, saha test + KTR finalize) - başlıyor."},
    {"type": "para", "text":
        "Bütçe Planlaması:", "bold": True},
    {"type": "para", "text":
        "Yazılım tarafı bütçesi (toplam 0-20 USD/ay): ROS 2 Humble + "
        "Nav2 + SLAM Toolbox: 0 USD (açık kaynak). Roboflow eğitim: "
        "0 USD free tier 10K görüntü, veya 20 USD/ay yarışma süresi. "
        "TensorRT 10.3 + CUDA 12.6: 0 USD (Jetson JetPack içinde). "
        "Docker Desktop: 0 USD (kişisel kullanım). GitHub: 0 USD "
        "(private repo, takım hesabı)."},
    {"type": "para", "text":
        "Donanım Bütçesi (Yazılım Ekibinin Sorumlu Olduğu Kalemler):",
        "bold": True},
    {"type": "para", "text":
        "Algı/Karar platformu: NVIDIA Jetson Orin Nano 8GB Dev Kit "
        "(~24.000 TL), Teensy 4.1 micro-ROS köprüsü (~1.500 TL), "
        "Samsung 970 EVO Plus 500GB NVMe SSD (~2.500 TL)."},
    {"type": "para", "text":
        "Algı sensörleri: RPLIDAR S2 18m (~18.500 TL), Arducam IMX335 "
        "5MP USB ön kamera + 6mm lens (~5.500 TL), Raspberry Pi Global "
        "Shutter Camera IMX296 + 16mm telephoto CS atış kamerası "
        "(atölyede mevcut), Arducam IMX477 HQ + 6mm CS arka kamera "
        "(~6.000 TL), BNO085 IMU (~1.200 TL), u-blox ZED-F9P RTK GPS "
        "modülü + helical anten (~22.000 TL)."},
    {"type": "para", "text":
        "Tahrik ve eyleyici: Cytron SmartDriveDuo-60 × 2 (~6.000 TL), "
        "Cytron MD30C fren sürücü (~1.500 TL), 4 × A/B fazlı 1440 CPR "
        "kuadratür enkoder (~2.800 TL), MG996R metal dişli servo × 2 "
        "(Pan/Tilt, ~600 TL), XL4016 izole DC-DC servo besleme "
        "(~250 TL)."},
    {"type": "para", "text":
        "Haberleşme: Ubiquiti Loco M5 Wi-Fi köprüsü çifti (~4.500 TL), "
        "RadioMaster TX16S MK II ELRS verici (~9.500 TL), ELRS 2.4GHz "
        "alıcı (~750 TL)."},
    {"type": "para", "text":
        "Toplam yazılım/algı/haberleşme donanım kalemleri: "
        "~106.600 TL. Mekanik (şasi, süspansiyon, fren mekanik aksamı, "
        "atış tareti) ve elektronik (batarya, BMS, güç dağıtım, kablaj, "
        "koruma muhafazası) kalemleri ilgili ekiplerin §3.1 ve §3.2 "
        "bölümlerinde detaylandırılmıştır. Toplam araç bütçesi yaklaşık "
        "128.662 TL olarak planlanmıştır."},
    {"type": "para", "text":
        "Risk Planlaması (Yazılım):", "bold": True},
    {"type": "para", "text":
        "Sensor arızası (Olasılık: Orta, Etki: Yüksek) → EKF 2/3 "
        "sensörle çalışır + sensor_health uyarı."},
    {"type": "para", "text":
        "GPS RTK kaybı (Düşük, Orta) → SLAM + encoder fallback "
        "(EKF kovaryans threshold ile otomatik geçiş)."},
    {"type": "para", "text":
        "YOLO false positive (Orta, Orta) → Per-class uzman model "
        "(cone, barrier ayrı) + confidence threshold 0.5."},
    {"type": "para", "text":
        "3-model ensemble FPS (Orta, Düşük) → TensorRT INT8 fallback "
        "hazır (FP16 zaten 258.9 FPS, hedefin 8.6 katı)."},
    {"type": "para", "text":
        "Roboflow dataset sınıf dengesizliği (Yüksek, Orta) → "
        "Auto-augment + class balancing + saha çekim ile çözülecek."},
    {"type": "para", "text":
        "sign_NN_end 10 sınıf eksik (Orta, Düşük) → Etap girişleri "
        "zaten algılanıyor, 'önceki etap bittiği' çıkarımı yapılabilir."},
    {"type": "para", "text":
        "slider 2 örnek - YOLO için kullanımsız (Yüksek, Düşük) → "
        "LIDAR primary, kamera secondary - ADR-003 haklı çıkardı."},
    {"type": "para", "text":
        "micro-ROS bağlantı kopması (Orta, Yüksek) → Teensy local "
        "fallback PWM=0 + fren."},
    {"type": "para", "text":
        "BYS RF kaybı (Düşük, Çok yüksek) → Donanımsal AND → "
        "otomatik güç kesme."},
    {"type": "para", "text":
        "Su geçişi + yağmurlama (§6.3, 40 cm + üst sprey) kamera/sensör "
        "algısını bozması (Yüksek, Yüksek) → Ön/arka/atış kameraları "
        "şeffaf akrilik pencereli IP65 muhafaza (5-10° aşağı eğimli "
        "pencere + üst yağmur siperliği), USB konnektörler kutu içinde "
        "+ kablo rakoru + drip loop, pencereye hidrofobik kaplama "
        "(Rain-X), kutu içine silica gel (buğu önleme), atış kamerası "
        "için ek PTC heater opsiyonu, saha öncesi hortum/sprey testi, "
        "manual exposure/focus kalibrasyonu, su geçişinde YOLO "
        "confidence 0.5→0.65; §7.3 ve §7.7 gereği elektronik "
        "kompartıman + bağlantılar sızdırmaz (mekanik/elektronik ekip "
        "kapsamı)."},
    {"type": "para", "text":
        "Fren kontratı (audit P0.1, kapatıldı) → MOVING/STOPPED state "
        "set'leri ile otomatik brake release; KTR §11 risk olarak "
        "izlenmeye devam, saha testte fiilen kanıtlanacak."},
    {"type": "para", "text":
        "Lazer fail-safe (audit P0.4, Python supervisor kapalı; "
        "firmware LASER_MAX_ON_MS açık görev) → defense-in-depth: "
        "Python tarafı 20 Hz watchdog aktif, firmware tarafı M.Emin'in "
        "donanım watchdog görevi olarak işlenmiştir."},
    {"type": "para", "text":
        "QoS profil ayarı (audit P1.11, ertelendi) → 61 publisher/"
        "subscriber default RELIABLE QoS kullanıyor; sensor stream'leri "
        "için BEST_EFFORT'a geçiş Yasin chain test paket kaybı verisi "
        "geldikten sonra targeted yapılacak (Wi-Fi/yük altında gerçek "
        "drop oranı bilinmeden topic'leri körü körüne gevşetmek "
        "komut/fren mesajları için risk yaratır)."},
]

KAYNAKCA_BLOCKS = [
    {"type": "para", "text":
        "Kullanılan Yazılım Çerçeveleri:", "bold": True},
    {"type": "para", "text":
        "1. ROS 2 Humble — Open Robotics Foundation. "
        "https://docs.ros.org/en/humble/ (erişim 2026-05-18)"},
    {"type": "para", "text":
        "2. Nav2 — Macenski, S., Martín, F., White, R., & Clavero, J. G. "
        "(2020). 'The Marathon 2: A Navigation System'. IROS 2020. "
        "https://navigation.ros.org/"},
    {"type": "para", "text":
        "3. SLAM Toolbox — Macenski, S., & Jambrecic, I. (2021). "
        "'SLAM Toolbox: SLAM for the dynamic world'. Journal of Open "
        "Source Software, 6(61), 2783. "
        "https://github.com/SteveMacenski/slam_toolbox"},
    {"type": "para", "text":
        "4. robot_localization — Moore, T., & Stouch, D. (2014). "
        "'A Generalized Extended Kalman Filter Implementation for the "
        "Robot Operating System'. IAS-13. "
        "https://docs.ros.org/en/humble/p/robot_localization/"},
    {"type": "para", "text":
        "5. YOLOv8 (Ultralytics) — Jocher, G., et al. (2023). "
        "https://docs.ultralytics.com/"},
    {"type": "para", "text":
        "6. TensorRT — NVIDIA Corporation. TensorRT Developer Guide, "
        "v10.3. https://docs.nvidia.com/deeplearning/tensorrt/"},
    {"type": "para", "text":
        "7. micro-ROS — eProsima + Bosch + IndraStretch. "
        "https://micro.ros.org/"},
    {"type": "para", "text":
        "8. OpenCV — Bradski, G. (2000). 'The OpenCV Library'. "
        "Dr. Dobb's Journal. https://opencv.org/"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Algoritma Referansları:", "bold": True},
    {"type": "para", "text":
        "9. DBSCAN — Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. "
        "(1996). 'A density-based algorithm for discovering clusters'. "
        "KDD-96."},
    {"type": "para", "text":
        "10. Kalman Filter (EKF) — Welch, G., & Bishop, G. (2006). "
        "'An Introduction to the Kalman Filter'. UNC Chapel Hill "
        "Technical Report TR 95-041."},
    {"type": "para", "text":
        "11. DWB Local Planner — Lu, D. V., Hershberger, D., & Smart, "
        "W. D. (2014). 'Layered costmaps for context-sensitive "
        "navigation'. IROS 2014."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "TEKNOFEST Resmi Kaynaklar:", "bold": True},
    {"type": "para", "text":
        "12. TEKNOFEST 2026 İnsansız Kara Aracı Yarışması Şartnamesi "
        "(Türkçe), TEKNOFEST."},
    {"type": "para", "text":
        "13. TEKNOFEST KTR Şablonu (DOCX). "
        "TEKNOFEST_2026_İKA_KTR_ŞABLONU.docx"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Donanım Veri Sayfaları:", "bold": True},
    {"type": "para", "text":
        "14. Jetson Orin Nano — NVIDIA. "
        "https://developer.nvidia.com/embedded/jetson-orin-nano-developer-kit"},
    {"type": "para", "text":
        "15. Teensy 4.1 — PJRC. https://www.pjrc.com/store/teensy41.html"},
    {"type": "para", "text":
        "16. RPLIDAR S2 — Slamtec. "
        "https://www.slamtec.ai/product/slamtec-rplidar-s2/"},
    {"type": "para", "text":
        "17. BNO085 IMU — Bosch Sensortec / Hillcrest Labs. "
        "https://www.ceva-dsp.com/product/bno085/"},
    {"type": "para", "text":
        "18. u-blox ZED-F9P — u-blox AG. "
        "https://www.u-blox.com/en/product/zed-f9p-module"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Mimari Karar Kayıtları (İç Dökümanlar):", "bold": True},
    {"type": "para", "text":
        "19. ADR-001 Tek YOLO Modeli Kararı (artık ensemble'a evrildi). "
        "github.com/iremacn/ika2026/blob/feature/tam-paket/docs/decisions/"
        "ADR-001-single-yolo-model.md"},
    {"type": "para", "text":
        "20. ADR-002 Şartname Sadık 6 Sınıf (superseded by ADR-004). "
        "docs/decisions/ADR-002-spec-driven-class-list.md"},
    {"type": "para", "text":
        "21. ADR-003 moving_obstacle LIDAR Tracker (revised by ADR-004). "
        "docs/decisions/ADR-003-moving-obstacle-lidar-only.md"},
    {"type": "para", "text":
        "22. ADR-004 Hikmet 17-Sınıflı Ensemble — MEVCUT MASTER KARAR. "
        "docs/decisions/ADR-004-hikmet-ensemble.md"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Audit ve Test Planlama Belgeleri (İç Dökümanlar):", "bold": True},
    {"type": "para", "text":
        "23. Derin Yazılım Audit Raporu (2026-05-16). "
        "docs/audit_2026-05-16.md — 4 P0 + 16 P1 risk kalemi sistematik "
        "değerlendirmesi; brake policy, watchdog masking, NaN validation, "
        "lazer fail-safe, frame mismatch P0 kapanışlarına kaynak."},
    {"type": "para", "text":
        "24. Canlı Zincir Testi Planı. docs/ZINCIR_TEST_PLANI.md — "
        "Yasin/Jetson chain test prosedürü, sim için sahte motor_feedback "
        "publisher komutu, çıktıdan önce 5-nokta failure-mode checklist."},
    {"type": "para", "text":
        "25. Proje Geçmişi ve Takım Hafızası. docs/PROJE_GECMISI.md — "
        "TYF→KTR arası tüm kritik kararların kronolojik kaydı, ADR "
        "evrimi, donanım entegrasyon kilometre taşları."},
    {"type": "para", "text":
        "26. ROADMAP — Yarış-Hazır Yol Haritası (2026-05-16 güncel). "
        "docs/ROADMAP.md — Sprint A-E planı, kalan P1/P2 borçları, "
        "saha kalibrasyon takvimi."},
]


# ============================================================
# Doldurma sırası
# ============================================================

def fill_template():
    print(f"Şablon yükleniyor: {TEMPLATE}")
    shutil.copy(TEMPLATE, OUTPUT)
    doc = Document(OUTPUT)
    print(f"Çıktı dosyası kopyalandı: {OUTPUT}")
    fill_team_organization_table(doc)

    # Bölüm bazında doldur — başlık metniyle bul, içeriği insert et
    sections = [
        ("Takım Organizasyonu", TAKIM_BLOCKS),
        ("Proje Mevcut Durum Kıyaslaması", KIYASLAMA_BLOCKS),
        ("3.3. Yazılım Geliştirme", YAZILIM_BLOCKS),
        ("Test", TEST_BLOCKS),
        ("Güvenlik Ve Emniyet", GUVENLIK_BLOCKS),
        ("Öğrenilmiş Dersler", DERSLER_BLOCKS),
        ("Zaman, Bütçe Ve Risk Planlaması", ZAMAN_BLOCKS),
        ("Kaynakça", KAYNAKCA_BLOCKS),
    ]

    for heading_text, blocks in sections:
        idx = find_heading(doc, heading_text)
        if idx == -1:
            print(f"  ⚠ Başlık bulunamadı: '{heading_text}'")
            continue
        print(f"  ✓ Doldurmaya başlıyor: '{heading_text}' (paragraf {idx})")
        # Şablonun açıklama metnini sil (bir sonraki başlığa kadar)
        remove_paragraphs_until_next_heading(doc, idx)
        # Bizim içeriği insert et
        add_run_after_paragraph(idx, doc, blocks)

    doc.save(OUTPUT)
    print(f"\n✅ TAMAMLANDI: {OUTPUT}")
    print(f"   Boyut: {os.path.getsize(OUTPUT)//1024} KB")


if __name__ == "__main__":
    fill_template()
