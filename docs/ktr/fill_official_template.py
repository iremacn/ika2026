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
        elif t == "table":
            # Akış-içine tablo ekleme:
            #   1) doc.add_table ile dokümana ekle
            #   2) XML elementini pop et, last._element.addnext ile konumla
            #   3) Tablo sonrası yeni paragraf oluştur (last için anchor)
            from docx.text.paragraph import Paragraph
            headers = block.get("headers", [])
            rows_data = block["rows"]
            n_cols = len(headers) if headers else len(rows_data[0])
            tbl = doc.add_table(rows=(1 if headers else 0) + len(rows_data),
                                cols=n_cols)
            try:
                tbl.style = "Light Grid Accent 1"
            except KeyError:
                tbl.style = "Table Grid"
            if headers:
                for i, h in enumerate(headers):
                    cell = tbl.rows[0].cells[i]
                    cell.text = h
                    for run in cell.paragraphs[0].runs:
                        run.bold = True
                        run.font.size = Pt(10)
            data_start = 1 if headers else 0
            for r_idx, row_data in enumerate(rows_data, start=data_start):
                for c_idx, val in enumerate(row_data):
                    cell = tbl.rows[r_idx].cells[c_idx]
                    cell.text = str(val)
                    for run in cell.paragraphs[0].runs:
                        run.font.size = Pt(9)
            tbl_xml = tbl._element
            tbl_xml.getparent().remove(tbl_xml)
            last._element.addnext(tbl_xml)
            # Tablodan sonra anchor paragrafı oluştur
            anchor_xml = OxmlElement("w:p")
            tbl_xml.addnext(anchor_xml)
            anchor_para = Paragraph(anchor_xml, last._parent)
            last = anchor_para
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
        "Yazılım, test, §3.3 güvenlik, dersler ve kaynakça bölümleri "
        "yazılım ekibi tarafından doldurulmuştur; §3.1 mekanik ve §3.2 "
        "elektronik ilgili ekiplerce tamamlanacaktır."},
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
        "9 Paket (sahip → modüller → sayısal parametre): "
        "ika_perception (Hikmet, Python) — YOLOv8 multi-model loader "
        "(cone_best+barrier_best+best-3, 17 sınıf), lane_detector "
        "(HSV+Canny+Hough), sign_reader (YOLO doğrudan, OCR'sız), "
        "moving_obstacle_tracker (LIDAR DBSCAN+Kalman). "
        "ika_navigation (Yasin, Python+YAML) — Nav2 + SLAM Toolbox + "
        "GPS Waypoint Navigator + Speed Limit Adapter; costmap: "
        "static+obstacle+PointCloud(YOLO+LIDAR)+lane+inflation. "
        "ika_fsm (Berkant, Python) — 3 koşu modu × 14 state hiyerarşik; "
        "tetikler: IMU pitch>15°→RAMPA, /sign/command→TABELA, "
        "YOLO target→ATIS, sign_11_end→YARIS_TAMAMLANDI (terminal). "
        "ika_control (M. Emin, Python) — teleop_bridge diferansiyel "
        "kinematik (L=0.993m), 200 ms watchdog. "
        "ika_sensor (İrem, Python) — sensor_health DiagnosticArray "
        "(11 status), EKF divergence (pose_cov>1.0 / yaw_cov>0.5 → "
        "/autonomy_enable=false). "
        "ika_shooting (Berkant+Hikmet, Python) — Pan/Tilt PID "
        "(Kp=0.003, Ki=1e-4, Kd=1e-3), ±5 px, 3 deneme retry, 8 s timeout. "
        "ika_msgs (Metehan, CMake) — 6 custom msg (SystemStatus, "
        "VehicleState, MotorCommand, ShootCommand, MotorFeedback, "
        "SignDetection). "
        "ika_description (Metehan+Yasin, URDF) — xacro + 4 STL + "
        "diff_drive plugin (Gazebo). "
        "ika_bringup (Metehan, Python) — robot.launch.py + "
        "gazebo_full_test.launch.py + image capture."},
    {"type": "para", "text":
        "Programlama Dilleri ve Araçlar (Seçim Gerekçesi):", "bold": True},
    {"type": "para", "text":
        "Python 3.10 (ROS 2 üst node'lar — rclpy + Ultralytics/OpenCV "
        "ekosistemi, hızlı geliştirme); C++ (Teensy 4.1 firmware — "
        "100 Hz PID jitter <1 ms ARM Cortex-M7 üzerinde Python yok, "
        "PlatformIO build); YAML (Nav2 + EKF + perception runtime ayar, "
        "saha kalibrasyonunda yeniden derleme gereksiz); TensorRT 10.3 "
        "(Jetson FP16, native CUDA 12.6 — PyTorch CUDA 13 vs JetPack 6.2 "
        "uyumsuzluğunu bypass eder, 162× hızlanma → 258.9 FPS); "
        "Roboflow (YOLO etiketleme + augmentation + cloud training); "
        "Docker (Mac/Win üzerinde Linux ROS 2 Humble colcon build/test "
        "izolasyonu)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig5_topic_flow.png"),
     "width": 6.5,
     "caption": "Şekil 1 — ROS 2 Topic Akış Mimarisi: Sensör → Algı → Karar → Planlama → Kontrol → Aktüatör. End-to-end veri akışı."},
    {"type": "image", "path": os.path.join(FIGURES, "fig4_ensemble_architecture.png"),
     "width": 6.5,
     "caption": "Şekil 2 — ADR-004 Hikmet 17-sınıflı YOLO Ensemble + ADR-003 LIDAR moving_obstacle Tracker. Çift kayıt mimarisi (slider hem kamera hem LIDAR)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Otonomi Algoritma Akış Mimarisi (katman zinciri, Şekil 1):",
        "bold": True},
    {"type": "para", "text":
        "Sensör (/scan, /image, /imu/data, /odom, /fix) → Algı "
        "(yolo_detector, lane_detector, moving_obstacle_tracker, EKF) → "
        "işlenmiş topicler (/detections, /perception/obstacle_cloud, "
        "/lane/pointcloud, /perception/moving_obstacle, "
        "/odometry/filtered) → Karar (sign_reader + FSM) → "
        "/sign/command, /fsm/state, /fsm/speed_limit_kmh, "
        "/shoot/trigger, /brake/command, /cmd_vel → Planlama "
        "(Nav2 + Speed Limit Adapter) → Kontrol "
        "(teleop_bridge → micro-ROS → Teensy PWM/GPIO)."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "05_Main_System_FSM.png"),
     "width": 6.5,
     "caption": "Şekil 3 — Ana FSM Hiyerarşik Durum Makinesi: 3 koşu modu × 14 state. YARIS_TAMAMLANDI terminal state (sign_11_end tetikleyici) ADR-004 ile eklendi."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Parkur Etap Bazlı Algoritma Çözümleri (Şartname §-numarası → "
        "tetikleyici → çözüm → sensör):", "bold": True},
    {"type": "para", "text":
        "§6.2 Tabelalar: YOLO sign_01..sign_11+end → sign_reader_node → "
        "/sign/command (parkur_sign:N | :end) → FSM TABELA_OKUMA / "
        "YARIS_TAMAMLANDI (ön kamera). §6.7 Koniler: YOLO 'cone' → "
        "PointCloud2 → Nav2 obstacle layer → DWB kaçınma (ön kamera + "
        "LIDAR çift kayıt). §6.6 Dik engel (15 cm): IMU pitch teyit → "
        "Teensy full torque (IMU + enc). §6.4 Taşlı/çakıllı yol (5 cm): "
        "EKF kovaryans esnekliği — slip için yumuşatılmış güven (IMU + "
        "enc). §6.5 Yan eğim (%20): IMU roll izleme → kritik açıda hız "
        "limiti. §6.11 Hızlanma (30 m sıfırdan ivme): FSM HIZLANMA, "
        "vmax=3 m/s, 10 sn timeout (encoder). §6.3 Su geçişi (40 cm) + "
        "yağmurlama: donanım IP65 muhafaza + manual exposure/focus + "
        "sensor_health Hz izleme + YOLO confidence 0.5→0.65 (3 kamera + "
        "LIDAR). §6.9 Engebeli arazi: EKF gevşek kovaryans + Nav2 "
        "inflation azaltma (IMU + LIDAR). §6.10 Dik eğim + atış (%45): "
        "IMU pitch>15° → RAMPA_MODU (DUR-KALK 2 sn) → sign_stop dur → "
        "YOLO 'target' → ATIS_MODU Pan/Tilt PID + 3 deneme (IMU + ön "
        "kamera + Global Shutter atış). §6.8 Kayar engel (1 m levha "
        "±20 cm/s): LIDAR DBSCAN + Kalman tracker (primary, ADR-003) + "
        "YOLO 'slider' (secondary, ADR-004 a çift kayıt) → Nav2 dinamik "
        "obstacle layer (LIDAR + ön kamera)."},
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
        "(1) Hedef tespit: YOLO 'target' sınıfı (A3 beyaz/kırmızı "
        "konsantrik daire), best-3.engine 109 etiketli örnek, ≥0.94 "
        "confidence. (2) Yönlenme: Raspberry Pi Global Shutter Camera "
        "(Sony IMX296, 1.6 MP 1456×1088 @ 60 FPS, CSI) + 16 mm "
        "Telephoto CS lens (~18° H FOV); 10 m mesafede A3 hedef "
        "yaklaşık 140-190 piksel yatay → ±5 piksel tolerans yeterli; "
        "global shutter geometrik bozulmayı önler. Pan/Tilt servo PID "
        "(Kp=0.003, Ki=1e-4, Kd=1e-3); Teensy GPIO 14 (Pan), 15 (Tilt). "
        "(3) Lazer işaretleme: Teensy GPIO 12, 1.0 sn HIGH; 520 nm "
        "5 mW yeşil modül, 10 m'de ≤1.5 cm nokta (şartname uyumlu). "
        "(4) Retry: 3 deneme otomatik, her biri 8 sn timeout; "
        "/shoot/status → ATTEMPT_N_TRACKING / FIRING / COMPLETED_K/3 / "
        "FAILED_ALL."},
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
     "caption": "Şekil 6 — Test Piramidi: birim (hızlı) → entegrasyon → sistem (sahaya bağımlı)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Sonuçları (2026-05-16 itibariyle):", "bold": True},
    {"type": "para", "text":
        "Birim Testleri — 123/123 GEÇTİ (Docker ROS 2 Humble ARM64). "
        "Paket dağılımı: ika_perception 19, ika_control 17 "
        "(teleop_bridge timeout→/motor_cmd yayını kesilir), ika_fsm 46 "
        "(state enum, sign_11_end terminal, /system_status startup), "
        "ika_sensor 18 (DiagnosticArray, EKF divergence, /motor_feedback), "
        "ika_navigation 9 (haversine), ika_shooting 13 (PID, retry, "
        "lazer supervisor), ika_msgs 9, Teensy 12 (PID C++)."},
    {"type": "para", "text":
        "Offline Smoke Test — 37/37 GEÇTİ "
        "(scripts/smoke_test_offline.py, ROS'suz, Mac/Win). Kapsam: "
        "YOLO multi-model parsing, 17 sınıf tutarlılığı, sign_reader "
        "13 senaryo, FSM parkur_sign:end → YARIS_TAMAMLANDI, "
        "/detections target/slider tetikleyicileri, "
        "/autonomy_enable=false → ACIL_DURDURMA, BATTERY/CONNECTION "
        "/system_status kaynaklı startup recency. 33→37 genişletme "
        "audit_2026-05-16.md sonrası."},
    {"type": "para", "text":
        "Derin Audit (docs/audit_2026-05-16.md): 4 P0 + 16 P1; "
        "4 P0 + 6 P1 koddan kapatıldı (12 commit / 30 saat); 6 P1 "
        "saha kalibrasyonu bekliyor; 1 P1 (QoS RELIABLE → BEST_EFFORT, "
        "61 pub/sub) Yasin chain test verisi sonrası data-driven."},
    {"type": "para", "text":
        "Inference — Jetson TensorRT FP16: cone_best 3.75 ms/250 FPS, "
        "barrier_best 3.0 ms/250 FPS, best-3 (15 sınıf kritik) 3.85 ms "
        "ortalama (variance 0.6 ms) → 258.9 FPS. Hedef 30 FPS 8.6× "
        "aşıldı; CPU (1.6 FPS) karşı 162× hızlanma. Şekil 7."},
    {"type": "image", "path": os.path.join(FIGURES, "fig1_fps_comparison.png"),
     "width": 6.0,
     "caption": "Şekil 7 — Inference Hızı: CPU (PyTorch) vs TensorRT FP16 (Jetson GPU), 8.6× hedef üstü."},
    {"type": "para", "text":
        "YOLO Doğruluk — Gerçek HEIC (test_yolo_real_photos.py): "
        "30/30 tespit, ortalama 0.92 confidence; kritik tetikleyiciler "
        "sign_stop 0.99, sign_11_end 0.96-0.98 (4 örnek), sign_11 0.97. "
        "Sentetik tabela testi (test_yolo_sign_recognition.py): "
        "6-7/13 (%46-53) — eğitim dağılımı dışı (PIL çizim vs gerçek "
        "foto), gerçek dünya performansını yansıtmaz. Şekil 8."},
    {"type": "image", "path": os.path.join(FIGURES, "fig3_dataset_balance.png"),
     "width": 6.5,
     "caption": "Şekil 8 — Roboflow Dataset Dağılımı (751 görüntü, 16 sınıf): yeşil ≥100 yeterli, turuncu 50-99 sınırda, kırmızı <50 zayıf."},
    {"type": "para", "text":
        "Test Takvimi (KTR Sonrası):", "bold": True},
    {"type": "para", "text":
        "• 2026-05-17 Canlı Zincir Testi (Yasin/Jetson): 16 topic bag "
        "(/camera, /detections, /sign, /fsm, /cmd_vel, /brake, "
        "/motor_feedback, /shoot/fire_gpio, /diagnostics, "
        "/system_status, /tf...) — fren, watchdog, lazer fail-safe, "
        "Nav2 costmap canlı kanıt; ölçüt VRAM<6GB, gecikme<100ms, "
        "sıcaklık<75°C (docs/ZINCIR_TEST_PLANI.md). RPLIDAR ✅, "
        "kamera/IMU/GPS donanım sonrası."},
    {"type": "para", "text":
        "• 1. hafta: Teensy firmware + manuel sürüş "
        "(micro-ROS Agent + 9 topic canlı, firmware yüklü)."},
    {"type": "para", "text":
        "• 2. hafta: PID Ziegler-Nichols + kamera intrinsic (Zhang "
        "checkerboard ≥20 görüntü, RMS ≤0.5 px) + LIDAR-kamera "
        "extrinsic (PnP) + IMU eksen hizalama."},
    {"type": "para", "text":
        "• 2026-06-25: 11 etap <15 dk parkur denemesi. "
        "• 2026-07-15: AKV video çekimi."},
    {"type": "para", "text":
        "Test Ekipmanları:", "bold": True},
    {"type": "para", "text":
        "Docker Desktop (cross-platform build/test), Gazebo Classic "
        "(sim parkur), Jetson Orin Nano (TensorRT FP16 hedef), "
        "PlatformIO (Teensy unit test), RViz2 + rqt (runtime), "
        "rosbag2 (saha kaydı *.mcap), Roboflow "
        "(dataset + confusion matrix)."},
]

GUVENLIK_BLOCKS = [
    {"type": "para", "text":
        "Yazılımsal Güvenlik Katmanı (Bu KTR'de odaklandığımız tarafı):", "bold": True},
    {"type": "para", "text":
        "2026-05-16 Derin Yazılım Audit Sonrası 5 Kritik P0 Güvenlik "
        "Kapanışı (audit_2026-05-16.md):", "bold": True},
    {"type": "para", "text":
        "(1) Brake Release: Teensy boot'ta fren AKTİF (fail-safe). "
        "FSM MOVING_STATES (MANUEL_MOD/YARI/TAM_OTONOM/SERIT_TAKIP/"
        "HIZLANMA/TABELA_OKUMA) state-girişinde brake=False; "
        "STOPPED_STATES (BASLANGIC/BEKLEME/ACIL/YARIS_TAMAMLANDI/"
        "ATIS_MODU) brake=True. RAMPA + ENGEL özel handler. Önceden "
        "drive state'lerinde brake release yoktu; komut akıyor ama "
        "araç hareket etmeme riski vardı."},
    {"type": "para", "text":
        "(2) Watchdog Maskeleme Önlemi: teleop_bridge timeout sonrası "
        "[0,0] yayınlamayı bıraktı (önceden Teensy last_cmd_time'i "
        "tazeliyordu, donanım watchdog hiç tetiklenmiyordu). cmd_vel "
        "kesilirse bridge yayını keser → Teensy 200 ms WATCHDOG_TIMEOUT_MS "
        "sonrası set_brake(true). §11 'cmd_vel kesilirse Teensy frenler' "
        "iddiası bu sözleşme ile fiilen geçerli."},
    {"type": "para", "text":
        "(3) /motor_cmd Çift Katman Validation: Python (teleop_bridge) "
        "math.isfinite NaN/Inf reddi, last_cmd_time tazelenmez. Teensy "
        "(main.cpp) size!=2, NULL, NaN/Inf veya MOTOR_CMD_MAX_ABS_MPS "
        "aşımı → reject_motor_cmd_fail_safe(): hız=0, watchdog=false, "
        "brake aktif. Bozuk mesaj artık watchdog'u besleyemez."},
    {"type": "para", "text":
        "(4) Lazer Fail-Safe Supervisor (İki Katmanlı): shooting_node "
        "_fire_supervisor 20 Hz bağımsız timer (kamera frame'inden "
        "ayrı) — laser_duration+0.2 s tolerans aşılırsa zorla "
        "_end_fire(False). Kamera callback durması lazer HIGH'da "
        "kalmasına yol açamaz. Firmware LASER_MAX_ON_MS donanım "
        "watchdog (M.Emin) geliştirme listesinde."},
    {"type": "para", "text":
        "(5) Frame Mismatch Düzeltmesi: yolo_detector + lane_detector "
        "PointCloud2 frame_id 'camera_link' → 'camera_front_link' "
        "(URDF uyumu). Önceden Nav2 obstacle_layer cloud'ları sessizce "
        "düşürüyordu (Message Filter dropping); sensor_transforms.yaml "
        "anahtar adı da hizalandı."},
    {"type": "para", "text":
        "Diğer Yazılım Emniyet Mekanizmaları:", "bold": True},
    {"type": "para", "text":
        "Watchdog (Teensy 200 ms): /motor_cmd yenilenmezse PWM=0 + fren "
        "aktif + LED uyarı. /cmd_vel kesilirse teleop_bridge "
        "/motor_cmd yayınını durdurur — aynı watchdog yolu devreye girer."},
    {"type": "para", "text":
        "EKF Divergence: robot_localization /odometry/filtered "
        "pose.covariance > 1.0 m² veya yaw_cov > 0.5 rad² → "
        "sensor_health /autonomy_enable=false; FSM BEKLEME_IDLE'a düşer."},
    {"type": "para", "text":
        "Sensor Health Monitor (sensor_health.py, 1 Hz DiagnosticArray, "
        "11 status): 7 sensör + EKF + motor_feedback + battery + overall; "
        "her birinde frequency_hz / expected_hz / min_hz / topic. "
        "Motor: /motor_feedback Float32MultiArray[5] watchdog_ok + recency. "
        "Battery: payload v1 BMS donanım koruma varsayımı, payload v2 "
        "(6 alan) geldiğinde gerçek voltaj eşiği. Konsolide /system_status "
        "(ika_msgs/SystemStatus) → Foxglove/GCS + FSM BATTERY/CONNECTION "
        "kaynağı."},
    {"type": "para", "text":
        "Hız Limiti (TYF §4.3 m.11): FSM /fsm/speed_limit_kmh Float32 "
        "→ Nav2 Speed Limit Adapter runtime max_velocity. Hız tabelası "
        "YOLO ensemble'da yok (dataset eğitilmedi), altyapı korundu."},
    {"type": "para", "text":
        "Otonom Disable Tetikleyicileri: (1) EKF divergence, (2) ELRS RF "
        "kaybı → manuel mod, (3) Acil buton, (4) /autonomy_enable=false, "
        "(5) BYS donanımsal AND açılması. Tümü yazılım + donanım çift "
        "katman."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "09_Safety_Critical_Logic.png"),
     "width": 6.5,
     "caption": "Şekil 9 — Güvenlik Mantığı: BYS AND (RF + Jetson sağlık + buton) + yazılımsal failsafe."},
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
        "Statik vs Canlı Kanıt Ayrımı:", "bold": True},
    {"type": "para", "text":
        "'Kod statik olarak tutarlı' ile 'sahada güvenli çalışır' farklı "
        "seviyelerdir. 2026-05-15/16 entegrasyon borçları (FSM-algı, "
        "topic standardı, URDF/TF, model fallback, CI) statik kapandı; "
        "audit_2026-05-16.md statik analizden 4 P0 çıkardı (fren bırakma, "
        "watchdog maskeleme, NaN validation, lazer fail-safe). Ders: "
        "KTR'de 'tüm testler geçiyor' iddiası ile 'sahada güvenle "
        "hareket eder' iddiası karıştırılmamalı."},
    {"type": "para", "text":
        "Audit-Driven Önceliklendirme:", "bold": True},
    {"type": "para", "text":
        "30 saatlik turda 14 commit ile entegrasyon borçları kapandı "
        "(CI fail-fast + topic standardı, URDF + sensor_health "
        "/motor_feedback, FSM startup, 5 P0 audit kapanışı, Teensy "
        "motor_cmd fail-safe, GPS waypoint guard, bag topic genişletme — "
        "her commit audit referanslı). Ders: 'audit + targeted fix + "
        "smoke verify' döngüsü tek seferlik refactor'dan güvenli."},
    {"type": "para", "text":
        "AI Ajan İşbirliği:", "bold": True},
    {"type": "para", "text":
        "KTR öncesi GitHub Copilot + Claude Code paralel kullanıldı "
        "(biri audit, diğeri targeted fix); git pull/push ile senkronize. "
        "Çakışma riskleri git atomik commit + smoke test ile yakalandı. "
        "Ders: AI ajanları arası tek köprü git'tir; takım lideri "
        "commit/push disiplinini elinde tutmalı."},
]

ZAMAN_BLOCKS = [
    {"type": "para", "text":
        "Zaman Çizelgesi (Yazılım Hattı):", "bold": True},
    {"type": "para", "text":
        "TYF Teslim: 31 Mart 2026 (tamamlandı). KTR Teslim: 1 Haziran "
        "2026 (bu doküman). AKV Teslim: 20 Temmuz 2026 (parkur işlevsel "
        "olmalı). TEKNOFEST Yarışma: 30 Eylül - 4 Ekim 2026 (Şanlıurfa)."},
    {"type": "para", "text":
        "Yazılım Sprint Planı (docs/EKIP_PLANI_2026-04-23.md + "
        "docs/ROADMAP.md):"},
    {"type": "para", "text":
        "• Sprint A (24 Nis-1 May): ROS 2 paketleri + Nav2/SLAM/EKF/FSM "
        "iskelet — tamamlandı."},
    {"type": "para", "text":
        "• Sprint B (1-15 May): YOLO ensemble + LIDAR tracker + "
        "sign_reader — tamamlandı."},
    {"type": "para", "text":
        "• Sprint C (13-16 May): Teensy firmware yüklü + micro-ROS Agent "
        "+ 9 ROS 2 topic canlı + RPLIDAR S2 /scan 10 Hz; kamera/IMU/GPS/"
        "motor donanım teslimi bekleniyor — aktif."},
    {"type": "para", "text":
        "• Sprint C.5 (15-16 May): Audit + 5 P0 + 6 P1 kapanış, 14 commit "
        "— tamamlandı."},
    {"type": "para", "text":
        "• Sprint D (17 May): Yasin Jetson canlı zincir testi — bekleniyor."},
    {"type": "para", "text":
        "• Sprint E (17 May-1 Haz): Saha test + KTR finalize — başlıyor."},
    {"type": "para", "text":
        "Bütçe Planlaması:", "bold": True},
    {"type": "para", "text":
        "Yazılım lisans bütçesi: 0-20 USD/ay (ROS 2 Humble + Nav2 + "
        "SLAM Toolbox + TensorRT + Docker + GitHub ücretsiz; Roboflow "
        "opsiyonel ~20 USD/ay yarışma süresi). Donanım kalem dağılımı "
        "Tablo 4'te verilmiştir; yazılım/algı/haberleşme kalemleri "
        "yaklaşık 106.600 TL, mekanik+elektronik kalemleri §3.1/§3.2'de "
        "detaylandırılmıştır. Toplam araç bütçesi yaklaşık 128.662 TL."},
    {"type": "table",
     "headers": ["Kategori", "Kalem", "Birim (TL)"],
     "rows": [
        ["Algı/Karar", "NVIDIA Jetson Orin Nano 8GB Dev Kit", "~24.000"],
        ["Algı/Karar", "Teensy 4.1 micro-ROS köprüsü", "~1.500"],
        ["Algı/Karar", "Samsung 970 EVO Plus 500GB NVMe", "~2.500"],
        ["Algı sensörü", "Slamtec RPLIDAR S2 (18 m)", "~18.500"],
        ["Algı sensörü", "Arducam IMX335 5MP USB ön kamera + lens", "~5.500"],
        ["Algı sensörü", "RPi Global Shutter IMX296 + 16mm CS atış", "atölyede"],
        ["Algı sensörü", "Arducam IMX477 HQ + 6mm CS arka kamera", "~6.000"],
        ["Algı sensörü", "BNO085 IMU 9-DOF", "~1.200"],
        ["Algı sensörü", "u-blox ZED-F9P RTK GPS + helical anten", "~22.000"],
        ["Tahrik", "Cytron SmartDriveDuo-60 × 2", "~6.000"],
        ["Tahrik", "Cytron MD30C fren sürücü", "~1.500"],
        ["Tahrik", "4 × A/B 1440 CPR kuadratür enkoder", "~2.800"],
        ["Tahrik", "MG996R metal servo × 2 (Pan/Tilt)", "~600"],
        ["Tahrik", "XL4016 izole DC-DC servo besleme", "~250"],
        ["Haberleşme", "Ubiquiti Loco M5 Wi-Fi köprüsü (çift)", "~4.500"],
        ["Haberleşme", "RadioMaster TX16S MK II ELRS verici", "~9.500"],
        ["Haberleşme", "ELRS 2.4GHz alıcı", "~750"],
        ["TOPLAM (yazılım/algı/haberleşme)", "—", "~106.600"],
     ],
     "caption": "Tablo 4 — Yazılım ekibi sorumluluğundaki donanım BOM kalem dağılımı (KDV dahil tahminler). Mekanik + elektronik kalemleri (~22 K TL) §3.1/§3.2'de."},
    {"type": "para", "text":
        "Risk Planlaması (Yazılım):", "bold": True},
    {"type": "table",
     "headers": ["Risk", "Olasılık", "Etki", "Önlem"],
     "rows": [
        ["Sensör arızası", "Orta", "Yüksek",
         "EKF 2/3 sensörle çalışır + sensor_health DiagnosticArray uyarı."],
        ["GPS RTK kaybı", "Düşük", "Orta",
         "SLAM + encoder fallback; EKF kovaryans eşiği ile otomatik geçiş."],
        ["YOLO sahte pozitif", "Orta", "Orta",
         "Sınıf başına uzman model (cone/barrier ayrı) + conf eşiği 0.5."],
        ["3-model ensemble FPS düşüşü", "Orta", "Düşük",
         "FP16 zaten hedefin 8.6× (258.9 FPS); INT8 yedek hat hazır."],
        ["Dataset sınıf dengesizliği", "Yüksek", "Orta",
         "Roboflow auto-augment + class balancing + saha çekim."],
        ["sign_NN_end 10 sınıf eksik", "Orta", "Düşük",
         "Etap girişi (sign_NN) zaten algılanıyor; mantıksal çıkarım yapılır."],
        ["slider YOLO örneği yetersiz (2 örnek)", "Yüksek", "Düşük",
         "LIDAR primary (ADR-003), kamera secondary; birincil hat yeterli."],
        ["micro-ROS bağlantı kopması", "Orta", "Yüksek",
         "Teensy yerel fallback: PWM=0 + fren aktif."],
        ["BYS RF kaybı", "Düşük", "Çok yüksek",
         "Donanımsal AND kapısı → otomatik kontaktör güç kesme."],
        ["Su geçişi + yağmurlama (§6.3, §7.3, §7.7)", "Yüksek", "Yüksek",
         "IP65 muhafaza + akrilik eğimli pencere + yağmur siperliği + "
         "drip-loop + hidrofobik kaplama + silica gel; atış kamerası "
         "PTC heater; YOLO conf 0.5→0.65; manual exposure/focus; saha "
         "öncesi hortum/sprey testi."],
        ["Fren bırakma kontratı (audit P0.1)", "Düşük", "Yüksek",
         "MOVING/STOPPED state set'leri + state-girişi brake release; "
         "saha testte fiilen kanıtlanacak."],
        ["Lazer fail-safe (audit P0.4)", "Düşük", "Yüksek",
         "Defense-in-depth: 20 Hz Python supervisor (laser_duration+0.2s) "
         "+ firmware LASER_MAX_ON_MS donanım watchdog (M.Emin görev)."],
        ["QoS RELIABLE → BEST_EFFORT (audit P1.11)", "Orta", "Düşük",
         "61 pub/sub default RELIABLE; sensor stream'leri için "
         "BEST_EFFORT geçişi Yasin chain test paket kaybı verisinden "
         "sonra targeted yapılacak."],
     ],
     "caption": "Tablo 5 — Yazılım katmanı risk planlaması (audit_2026-05-16.md kapsamında)."},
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
