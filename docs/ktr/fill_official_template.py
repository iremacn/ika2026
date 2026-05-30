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
from docx.shared import Inches, Pt, Cm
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
            # Bos paragraf bloklarini atla; anchor zaten yeterli alani
            # birakir. Yan etki: pesepese metinler arasinda gorsel
            # ayrim azalir ama 15 sayfa metin limiti onceliklidir.
            if not block.get("text", "").strip():
                continue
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
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Kısaltmalar ve Terimler Sözlüğü", "bold": True},
    {"type": "para", "text":
        "Aşağıdaki kısaltma ve terimler raporun tamamında ilk geçtikleri "
        "yerde açıklanmıştır; okuyucu rahatlığı için Tablo 1'de "
        "alfabetik olarak özetlenmiştir."},
    {"type": "table",
     "headers": ["Kısaltma", "Açılım", "Açıklama"],
     "rows": [
        ["ADR", "Architecture Decision Record",
         "Mimari kararların gerekçeleri ile birlikte sürümlenmiş kaydı (docs/decisions/)."],
        ["AKV", "Araç Kanıt Videosu",
         "TEKNOFEST'e teslim edilecek 20 Temmuz 2026 saha kanıt videosu."],
        ["BMS", "Battery Management System",
         "LiPo/LiFePO4 batarya hücre dengeleme, koruma ve durum izleme devresi."],
        ["BYS", "Bağımsız Yönetim Sistemi",
         "Şartname §7.7 zorunlu donanımsal acil durdurma birimi (RF + Jetson + buton AND)."],
        ["CSI", "Camera Serial Interface",
         "Jetson kamera arayüzü; CSI-2 paralel veri yolu."],
        ["DBSCAN", "Density-Based Spatial Clustering",
         "LIDAR nokta bulutu üzerinde hareketli engel kümelemesi için kullanılan algoritma."],
        ["DDS", "Data Distribution Service",
         "ROS 2'nin alt katman pub/sub middleware'i (Fast-DDS, Cyclone DDS)."],
        ["EKF", "Extended Kalman Filter",
         "Doğrusal olmayan sensör füzyonu için genişletilmiş Kalman filtresi (robot_localization)."],
        ["ELRS", "ExpressLRS",
         "Açık kaynak düşük-gecikme RC kontrol protokolü; BYS heartbeat kaynağı."],
        ["FMEA", "Failure Mode and Effects Analysis",
         "Hata modu etkileri analizi; risk = Severity × Occurrence × Detection (RPN)."],
        ["FOV", "Field of View",
         "Kamera görüş alanı (derece cinsinden yatay/dikey açıklık)."],
        ["FPS", "Frames Per Second",
         "Inference veya video akış hızı; saniyede işlenen çerçeve sayısı."],
        ["FSM", "Finite State Machine",
         "Sonlu durum makinesi; ika_fsm paketi 3 koşu modu × 14 state."],
        ["GCS", "Ground Control Station",
         "Operatör konsolu (Foxglove Studio + Wi-Fi köprüsü)."],
        ["IMU", "Inertial Measurement Unit",
         "Atalet ölçüm birimi (BNO085 — ivme + jiroskop + manyetometre)."],
        ["KTR", "Kritik Tasarım Raporu",
         "TEKNOFEST İKA 1 Haziran 2026 teslim aşaması (bu rapor)."],
        ["NC / NO", "Normally Closed / Open",
         "Fren rölesi tipi: NC = güç kesilirse fren aktif (fail-safe)."],
        ["PID", "Proportional-Integral-Derivative",
         "Kontrol algoritması; motor (100 Hz) ve Pan/Tilt servo (60 Hz)."],
        ["PnP", "Perspective-n-Point",
         "Kamera-LIDAR ekstrinsik kalibrasyonu için 3D-2D çözüm yöntemi."],
        ["RMS", "Root Mean Square",
         "Karekök ortalama; kalibrasyon yeniden projeksiyon hatası eşiği (≤ 0.5 px)."],
        ["RPN", "Risk Priority Number",
         "FMEA risk puanı (Severity × Occurrence × Detection)."],
        ["RTK", "Real-Time Kinematic",
         "Diferansiyel GPS yöntemi; ZED-F9P ile cm seviyesinde konum doğruluğu."],
        ["SLAM", "Simultaneous Localization and Mapping",
         "Eşzamanlı konumlama ve haritalama (slam_toolbox online_async)."],
        ["TensorRT", "NVIDIA TensorRT",
         "Jetson üzerinde optimize edilmiş NVIDIA inference motoru (FP16)."],
        ["TYF", "Tasarım Yarışma Formu",
         "TEKNOFEST 31 Mart 2026 ilk teslim aşaması."],
        ["UART", "Universal Asynchronous Receiver/Transmitter",
         "Jetson ↔ Teensy seri haberleşme arayüzü (460800 baud)."],
        ["URDF", "Unified Robot Description Format",
         "ROS robot model formatı (XML); ika_description paketinde xacro ile."],
        ["VRAM", "Video RAM",
         "GPU bellek; Jetson Orin Nano 8 GB üzerinde inference + Nav2 birlikte bütçelendi."],
        ["YOLO", "You Only Look Once",
         "Tek-aşamalı obje algılama mimarisi; Ultralytics YOLOv8 kullanılıyor."],
        ["ZINCIR", "Algı→Karar→Kontrol Zinciri",
         "/camera → /detections → /sign/command → /fsm/state → /cmd_vel uçtan uca veri akışı."],
     ],
     "caption": "Tablo 1 — Raporda geçen kısaltma ve teknik terimler sözlüğü."},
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
        "TYF (31 Mart 2026) teslimi sonrasında yazılım mimarisi üzerinde "
        "yapılan revizyonlar, TEKNOFEST 2026 İKA şartnamesi (Türkiye "
        "Teknoloji Takımı Vakfı, 2026a) §6 ve §7 maddeleri ile yeniden "
        "eşleştirilmiş; tasarım kararlarının izlenebilirliği için "
        "ADR (Architecture Decision Record) zincirine bağlanmıştır. "
        "Tablo 2, her sapmayı kaynak (TYF) ve mevcut (KTR) durum, "
        "tetikleyici gerekçe ve ilgili ADR referansı ile özetlemektedir."},
    {"type": "para", "text": ""},
    {"type": "table",
     "headers": ["Konu", "TYF (31 Mart)", "KTR (1 Haziran)", "Sapma Gerekçesi", "ADR"],
     "rows": [
        ["YOLO sınıf sayısı",
         "9 sınıf, tek model",
         "17 sınıf, 3 modelli ensemble",
         "Şartname §6.2 + Şekil-1 incelemesinde 'etap girişi' (düz numara) ve 'etap bitişi' (üzeri kırmızı çizgili) tabela ayrımı tespit edildi.",
         "ADR-001→002→003→004"],
        ["Inference hassasiyeti",
         "TensorRT INT8 hedefi",
         "TensorRT FP16 (258.9 FPS)",
         "FP16 ile yarış hedefi 30 FPS, 8.6× aşılarak karşılandı. INT8 calibration dataset gerektirir; opsiyonel olarak yarış öncesi tetiklenebilir.",
         "ADR-004"],
        ["moving_obstacle algısı",
         "YOLO görsel sınıfı",
         "LIDAR DBSCAN + Kalman filtresi (Kalman, 1960)",
         "Tek kameralı karede ±20 cm/s hareket ayırt edilemez; 1 m levha barrier'dan görsel olarak ayrışmaz. §6.8 geometrisi LIDAR'a uygundur.",
         "ADR-003 / ADR-004"],
        ["Tabela okuma",
         "YOLO + OCR (Tesseract/EasyOCR)",
         "OCR yok; YOLO doğrudan sınıflandırma",
         "OCR güvenilirliği uzak mesafe + açı + değişken aydınlatma altında %70 altına düşüyordu. Roboflow doğrulama doğruluğu (%92+) ile karşılaştırıldığında OCR fazlalık oldu.",
         "ADR-004"],
        ["Yarış sonu tetikleyici",
         "Belirtilmemiş",
         "sign_11_end tabelası + FSM YARIS_TAMAMLANDI terminal state",
         "Şartname Şekil-1 incelemesinde her etap için giriş + bitiş tabelası tespit edildi; gerçek saha fotoğrafında 0.96 confidence doğrulaması yapıldı.",
         "ADR-004"],
        ["URDF / TF zinciri",
         "ika_description yer tutucu (.gitkeep)",
         "Minimal URDF: base, 4 tekerlek, 3 kamera, LIDAR, IMU, GPS, pan/tilt servo",
         "Nav2 + SLAM TF zincirinin gerçek araç konfigürasyonunu yansıtması ve mock perception nokta bulutlarının frame uyumunun garantilenmesi gerekti.",
         "Mimari karar (KTR §3)"],
        ["FSM ön kontrol akışı",
         "BASLANGIC_KONTROL akışı placeholder True değerleriyle smoke-test seviyesinde",
         "Gerçek kaynaklara bağlandı: /motor_feedback, /system_status, sensor_health",
         "KTR aşamasında gerçek-zamanlı doğrulama eklenmiş; motor watchdog, batarya ve heartbeat kanalları üzerinden canlı sensör verileri ile bağlanmıştır.",
         "İç denetim (ZINCIR_TEST §2.4)"],
        ["Watchdog sözleşmesi",
         "'cmd_vel kesilirse fren' ima edilmiş",
         "Bridge timeout'ta yayın keser; Teensy 200 ms WATCHDOG_TIMEOUT_MS ile fren aktive eder",
         "İç denetimde teleop_bridge'in timeout sonrası [0,0] yayın sürdürerek donanım watchdog'unu maskelediği tespit edildi.",
         "İç denetim (FIRMWARE §11)"],
        ["Özel mesaj mimarisi (ika_msgs)",
         "Tip güvenli ika_msgs iddiası",
         "6 msg tanımlı; SystemStatus üretimde aktif, 5'i ad-hoc tipler ile köprülenmiş",
         "Pratik geçiş stratejisi; yarış kritik yolda fonksiyonel etkisi yok. KTR sonrası kademeli tip-güvenli geçiş planlandı.",
         "Yol haritası §6"],
        ["Pan/Tilt PID katsayıları",
         "TYF aşamasında nominal değerler ile tanımlı (saha tune planlı)",
         "Kp=0.003, Ki=1·10⁻⁴, Kd=1·10⁻³, ±5 px tolerans, 3 deneme retry, 8 s timeout",
         "Atış zinciri zaman bütçesi şartname §6.10 doğrultusunda saha testi öncesi tanımlandı; saha tune ile son rötuş yapılacak.",
         "ADR-004 / Saha tune planı"],
     ],
     "caption": "Tablo 2 — TYF (31 Mart 2026) sonrası yazılım mimarisi sapmaları ve gerekçeleri."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Bu sapmaların tamamı şartname §6 ve §7 maddeleri ile birebir "
        "izlenebilir; her satır karar kaydı (ADR) veya iç denetim notu "
        "ile desteklenmektedir. Saha test sonuçları sonrası ortaya çıkan "
        "ek revizyonlar §6 'Çıkarılan Dersler' bölümünde toplanacaktır."},
]

# §3 Sistem Tasarımı (6 puan: blok şema 3 + bütünleşik fotoğraf 3)
# Şablonda bu başlık altı boştu; iki zorunlu görsel + kısa açıklama ile dolduruldu.
SISTEM_BLOCKS = [
    {"type": "para", "text":
        "İKA 2026 platformu iki katmanlı bir mimari üzerine kurulmuştur: "
        "üst katmanda otonom karar, algı ve planlama işlevlerini yürüten "
        "NVIDIA Jetson Orin Nano 8 GB (NVIDIA Corporation, 2024) bilgisayarı; alt katmanda gerçek-"
        "zamanlı motor kontrolü, enkoder okuma ve donanımsal güvenlik "
        "katmanı için Teensy 4.1 (PJRC, 2023) mikrodenetleyici yer almaktadır. Sistem "
        "Bağımsız Yönetim Sistemi (BYS) tarafından üçüncü bir donanımsal "
        "güvenlik halkası ile çevrilir. Üç katmanlı bu mimari Şekil 1'de "
        "blok şema olarak özetlenmiştir."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "02_Container_Architecture.png"),
     "width": 5.5,
     "caption": "Şekil 1 — İKA 2026 Sistem Blok Şeması: Jetson Orin Nano (algı/karar/planlama), Teensy 4.1 (gerçek-zamanlı kontrol), BYS (donanımsal güvenlik). Sensör grubu (RPLIDAR S2, kameralar, IMU, GPS) ile aktüatör grubu (motor sürücüler, fren aktüatörü, atış tareti) arasındaki veri ve güç akışları gösterilmiştir."},
    {"type": "para", "text":
        "Algı sensörleri olarak 360° 2B tarama için RPLIDAR S2 "
        "(Slamtec, 2023), yüksek hassasiyetli konum için ZED-F9P RTK "
        "GPS modülü (u-blox AG, 2023) ve 9 eksenli atalet ölçümü için "
        "BNO085 (Bosch Sensortec & CEVA, 2023) tercih edilmiştir. "
        "Lane ve görüntü işleme katmanı OpenCV (Bradski, 2000) "
        "kütüphanesi üzerine kuruludur."},
    {"type": "para", "text":
        "Aracın bütünleşik mekanik tasarımı, ağırlık merkezi optimizasyonu "
        "ve elektronik yerleşim kriterleri göz önünde bulundurularak "
        "modellenmiştir. Çift A-kol süspansiyon, dört çekişli tahrik, "
        "atış tareti ve sızdırmaz elektronik kompartımanı bütünleşik "
        "görselde işaretlenmiştir."},
    {"type": "para", "text":
        "[Şekil 2 — Aracın bütünleşik 3-boyutlu CAD modeli (mekanik "
        "ekip tarafından KTR teslim öncesi son CAD render eklenecektir).]",
        "bold": True},
    {"type": "para", "text":
        "Mekanik tasarımın detayları §3.1, elektronik tasarımın detayları "
        "§3.2 ve yazılım/algoritma/haberleşme mimarisinin detayları §3.3 "
        "bölümlerinde verilmiştir."},
]


YAZILIM_BLOCKS = [
    {"type": "para", "text":
        "Yazılım Mimarisi — 9 ROS 2 Paketi:", "bold": True},
    {"type": "para", "text":
        "İKA 2026 yazılım altyapısı 9 modüler ROS 2 Humble paketinden "
        "oluşur (monorepo). Üst seviyede ROS 2 Humble (Quigley et al., "
        "2009; Open Robotics Foundation, 2024) çatısı kullanılmış; "
        "navigasyon yığını Nav2 (Macenski et al., 2020), eşzamanlı "
        "haritalama ise SLAM Toolbox (Macenski & Jambrecic, 2021) "
        "üzerinden sağlanmıştır. Algı tarafında YOLOv8 (Jocher et al., "
        "2023; Redmon et al., 2016) ile obje tespiti, robot_localization "
        "EKF (Moore & Stouch, 2014; Welch & Bishop, 2006) ile sensör "
        "füzyonu, DBSCAN (Ester et al., 1996) ile LIDAR kümelemesi, "
        "TensorRT (NVIDIA Corporation, 2024) ile Jetson üzerinde FP16 "
        "hızlandırma uygulanmıştır. Paket sahipliği, programlama dili ve "
        "sayısal parametreler Tablo 3'te özetlenmiştir; ensemble algı "
        "mimarisinin blok şeması ise Şekil 4'te verilmiştir."},
    {"type": "table",
     "headers": ["Paket", "Sahip", "Dil", "Temel Modüller ve Sayısal Parametreler"],
     "rows": [
        ["ika_perception", "Algı Sorumlusu", "Python 3.10",
         "YOLOv8 multi-model loader (3 model, 17 sınıf), lane_detector (HSV+Canny+Hough), sign_reader (OCR'sız), moving_obstacle_tracker (LIDAR DBSCAN+Kalman)"],
        ["ika_navigation", "Navigasyon Sorumlusu", "Python + YAML",
         "Nav2 launch + SLAM Toolbox config + GPS Waypoint Navigator + Speed Limit Adapter; costmap: static + obstacle + PointCloud + lane + inflation"],
        ["ika_fsm", "Karar Mantığı Sorumlusu", "Python",
         "3 koşu modu × 14 state hiyerarşik FSM; tetikleyiciler: IMU pitch>15°, /sign/command, YOLO target, sign_11_end"],
        ["ika_control", "Gömülü Sistem Sorumlusu", "Python",
         "teleop_bridge diferansiyel kinematik (L=0.993 m), 200 ms watchdog"],
        ["ika_sensor", "Sensör Füzyon Sorumlusu", "Python",
         "sensor_health DiagnosticArray (11 status), EKF ıraksama (pose_cov>1.0 m² veya yaw_cov>0.5 rad²)"],
        ["ika_shooting", "Atış Mantığı Sorumlusu", "Python",
         "Pan/Tilt PID (Kp=0.003, Ki=1·10⁻⁴, Kd=1·10⁻³), ±5 piksel tolerans, 3 deneme retry, 8 s timeout"],
        ["ika_msgs", "Yazılım Lideri", "CMake (msg)",
         "6 özel mesaj tipi: SystemStatus, VehicleState, MotorCommand, ShootCommand, MotorFeedback, SignDetection"],
        ["ika_description", "Yazılım Lideri", "URDF (xacro)",
         "xacro + 4 STL ağ modeli + diff_drive eklentisi (Gazebo)"],
        ["ika_bringup", "Yazılım Lideri", "Python (launch)",
         "robot.launch.py + gazebo_full_test.launch.py + image_capture betiği"],
     ],
     "caption": "Tablo 3 — Yazılım paket yapısı, sahiplik dağılımı ve sayısal parametre özeti."},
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
     "caption": "Şekil 3 — ROS 2 Topic Akış Mimarisi: Sensör → Algı → Karar → Planlama → Kontrol → Aktüatör. End-to-end veri akışı."},
    {"type": "image", "path": os.path.join(FIGURES, "fig4_ensemble_architecture.png"),
     "width": 6.5,
     "caption": "Şekil 4 — ADR-004 17-sınıflı YOLO ensemble (3 model) + ADR-003 LIDAR moving_obstacle tracker. Çift kayıt mimarisi (slider hem kamera hem LIDAR ile algılanır)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Otonomi Algoritma Akış Mimarisi (katman zinciri, Şekil 3):",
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
        "(teleop_bridge → micro-ROS (eProsima et al., 2024) → "
        "Teensy PWM/GPIO; ROS 2 alt katman pub/sub middleware'i DDS "
        "tabanlıdır — Object Management Group, 2015). Aracın otonomi "
        "karar mantığı, 3 koşu modu × 14 state hiyerarşisi içinde "
        "yönetilir; bu yapı Şekil 5'te durum geçişleriyle gösterilmiştir."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "05_Main_System_FSM.png"),
     "width": 4.5,
     "caption": "Şekil 5 — Ana FSM hiyerarşik durum makinesi: 3 koşu modu × 14 state. YARIS_TAMAMLANDI terminal state (sign_11_end tetikleyici) ADR-004 ile eklenmiştir."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Parkur Etap Bazlı Algoritma Çözümleri:", "bold": True},
    {"type": "para", "text":
        "Şartname §6'da tanımlanan 11 etabın her birine karşılık gelen "
        "algoritmik çözüm, tetikleyici sensör ve hedef ROS topic'i "
        "Tablo 4'te toplu olarak verilmiştir."},
    {"type": "table",
     "headers": ["Şartname §", "Etap", "Tetikleyici", "Algoritma Çözümü", "Sensör"],
     "rows": [
        ["§6.2", "Aşama Tabelaları", "YOLO sign_01..sign_11+end",
         "sign_reader_node → /sign/command → FSM TABELA_OKUMA / YARIS_TAMAMLANDI",
         "Ön kamera"],
        ["§6.3", "Su Geçişi (40 cm) + Yağmurlama", "Su hattı girişi",
         "IP65 muhafaza + manual exposure/focus + sensor_health Hz + YOLO conf 0.5→0.65",
         "3 kamera + LIDAR"],
        ["§6.4", "Taşlı/Çakıllı Yol (5 cm)", "EKF kovaryans değişimi",
         "EKF kovaryans esnekliği (slip için yumuşatılmış güven)",
         "IMU + encoder"],
        ["§6.5", "Yan Eğim (%20)", "IMU roll açısı",
         "IMU roll izleme → kritik açıda Nav2 hız limiti",
         "IMU"],
        ["§6.6", "Dik Engel (15 cm)", "IMU pitch + encoder slip",
         "IMU pitch teyit → Teensy PID tam tork modu",
         "IMU + encoder"],
        ["§6.7", "Trafik Konileri", "YOLO 'cone' sınıfı",
         "PointCloud2 dönüşümü → Nav2 obstacle layer → DWB local planner kaçınma",
         "Ön kamera + LIDAR"],
        ["§6.8", "Kayar Engel (1 m, ±20 cm/s)", "LIDAR cluster + YOLO 'slider'",
         "DBSCAN + Kalman tracker (primary, ADR-003) + kamera çift kayıt → Nav2 dinamik obstacle",
         "LIDAR + ön kamera"],
        ["§6.9", "Engebeli Arazi", "IMU sarsıntı + LIDAR varyans",
         "EKF gevşek kovaryans + Nav2 inflation azaltma",
         "IMU + LIDAR"],
        ["§6.10", "Dik Eğim + Atış (%45)", "IMU pitch>15°, YOLO 'target'",
         "RAMPA_MODU (DUR-KALK 2 s) → sign_stop dur → ATIS_MODU Pan/Tilt PID + 3 deneme",
         "IMU + ön kamera + Global Shutter atış"],
        ["§6.11", "Hızlanma Parkuru (30 m)", "FSM HIZLANMA state",
         "vmax=3 m/s, 10 sn timeout, encoder odometri",
         "Encoder"],
     ],
     "caption": "Tablo 4 — Parkur etap algoritma çözümleri (Şartname §6 ile birebir eşleme)."},
    {"type": "para", "text":
        "Rampa Algoritması (§6.10) — Akış Tarifi:", "bold": True},
    {"type": "para", "text":
        "IMU pitch > 15° tetikleyici → FSM RAMPA_TIRMANIS state → "
        "speed_limit_kmh düşürülür (5 km/s) → tepe noktasında "
        "(pitch zirvesi sonrası ↓ değişim) 2 s zorunlu fren → "
        "kalk-devam (RAMPA_INIS state, kontrollü hız 3 km/s) → "
        "pitch < 5° kararlı 1 s → normal sürüş. Tam akış şeması "
        "depoda docs/diagrams/07_Algo_Ramp_StopGo.png olarak "
        "muhafaza edilir."},
    {"type": "para", "text":
        "Otonom Atış Algoritması (§6.10 İkinci Kısım) — Akış Tarifi:", "bold": True},
    {"type": "para", "text":
        "FSM ATIS_MODU state → atış kamerası açılır → YOLO target "
        "tespit (≥0.94 conf) → Pan/Tilt PID döngüsü (Kp=0.003, "
        "Ki=1·10⁻⁴, Kd=1·10⁻³) hedef merkez ±5 piksel toleransa "
        "yakınsayana kadar → lazer GPIO HIGH (1.0 s) → vuruş "
        "doğrulama (görsel feedback) → başarısızsa 3 denemeye kadar "
        "yeniden hedefleme (her biri 8 s timeout) → COMPLETED_K/3 "
        "veya FAILED_ALL terminal sinyali. Tam akış şeması depoda "
        "docs/diagrams/06_Algo_Autonomous_Shooting.png olarak "
        "muhafaza edilir."},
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
        "Sistemin uçtan uca haberleşme katmanları — bağlantı türü, "
        "protokol, veri hızı ve yön/topic eşlemesi — Tablo 5'te "
        "özetlenmiştir. Tablo, hem araç içi (Jetson↔Teensy↔sensör) "
        "hem de araç↔yer istasyonu (operatör↔BYS) hatlarını kapsar."},
    {"type": "table",
     "headers": ["Bağlantı", "Protokol", "Hız / Baud", "Yön ve Topic / Sinyal"],
     "rows": [
        ["Jetson ↔ Teensy", "micro-ROS DDS (USB seri)", "460800 baud",
         "Gönder: /motor_cmd (100 Hz), /brake/command, /shoot/trigger; Al: /odom (10 Hz), /imu/data (100 Hz)"],
        ["Sensör → Jetson", "USB UVC / CSI / I²C", "30-100 Hz",
         "RPLIDAR S2 (USB), IMX335 ön kamera (USB), ZED-F9P RTK GPS (USB), Global Shutter atış (CSI), IMX477 arka (CSI), BNO085 IMU (I²C, Teensy üzerinden)"],
        ["RC alıcı → Teensy", "ELRS UART", "100 ms heartbeat",
         "Manuel cmd_vel + acil durdurma sinyali"],
        ["Operatör → Araç", "ROS 2 DDS (FastRTPS)", "Wi-Fi 5 GHz, ≈150 Mbps",
         "Olay tabanlı: /run_mode, /operator/handover_done, /emergency_stop; Ubiquiti Loco M5 (≈10 km menzil)"],
        ["BYS Donanımsal AND", "GPIO + RF + buton", "10 Hz heartbeat",
         "Teensy pin 11 + ELRS RF + fiziksel buton AND; üçü aktif değilse kontaktör açılır, fren mekanik kilitlenir"],
     ],
     "caption": "Tablo 5 — Haberleşme katmanları, protokoller ve veri akışı."},
    {"type": "para", "text":
        "Beş Katmanlı Güvenli Hata (Fail-Safe) Akışı: (1) /cmd_vel kesilirse "
        "Teensy watchdog 200 ms sonra PWM=0 + fren aktif; (2) ELRS RF "
        "kaybında BYS donanımsal AND açılır, kontaktör güç keser; "
        "(3) acil durdurma butonu aynı kapı yolunu tetikler; "
        "(4) EKF ıraksaması (pose_cov>1.0 m² veya yaw_cov>0.5 rad²) "
        "→ /autonomy_enable=false → otonom mod devre dışı; "
        "(5) Donanımsal güvenlik katmanı yazılım katmanından fiziksel "
        "olarak izole edilmiştir (şartname §7.8 ayrıklık ilkesi)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Operatör Konsolu (Ground Control Station):", "bold": True},
    {"type": "para", "text":
        "Saha operasyonunda araç ile operatör arasındaki insan-makine "
        "arayüzü Ubiquiti Loco M5 5 GHz Wi-Fi köprüsü üzerinden "
        "Foxglove Studio panelinde toplanır. Panel; çoklu kamera akışı "
        "(/camera/front/image_raw, /camera/aim/image_raw, /camera/rear/"
        "image_raw), LIDAR + costmap görüntüleyici, /fsm/state metin "
        "rozeti, /system_status batarya/sıcaklık/heartbeat ışıkları, "
        "/cmd_vel ve /motor_feedback canlı grafiklerini eş zamanlı "
        "sunar. Operatör; ELRS verici ile manuel sürüş, fiziksel "
        "mantar buton ile acil durdurma ve panel üzerinden otonom "
        "modu serbest bırakma yetkisine sahiptir. Bu mimari §7.7 BYS "
        "ile çelişmeyen, salt görüntüleme + insan-elinde-yetki "
        "modelidir; ağ kesintisinde araç §11 fail-safe zincirine "
        "düşer ve operatör müdahalesi gerekmeden güvenli duruma geçer."},
]

TEST_BLOCKS = [
    {"type": "para", "text":
        "Test Stratejisi — 3 Seviyeli Piramit:", "bold": True},
    {"type": "para", "text":
        "Yazılım test stratejisi 3 seviyeli test piramidine dayanır: "
        "(1) Birim testleri (en alt katman, en hızlı, en sık koşar — "
        "pytest + colcon test), (2) Entegrasyon testleri "
        "(Docker + Gazebo simülasyonu — ROS topic akışı doğrulaması), "
        "(3) Sistem testleri (en üst katman, gerçek araç + saha — "
        "donanım entegrasyonu sonrası yürütülecek). Bu üç katmanlı "
        "yapı Şekil 6'da görsel olarak özetlenmiştir."},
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
        "iç audit sonrası FSM-algı entegrasyonu eklendi."},
    {"type": "para", "text":
        "Derin Yazılım Audit (Mayıs 2026): 5 P0 + 16 P1 risk kalemi "
        "sistematik listelendi; 5 P0 + 6 P1 koddan kapatıldı (14 commit "
        "/ 30 saat); 6 P1 saha kalibrasyonu bekliyor; 1 P1 (QoS "
        "RELIABLE → BEST_EFFORT, 61 pub/sub) saha chain test paket "
        "kaybı verisi sonrası data-driven kapatılacak."},
    {"type": "para", "text":
        "Inference — Jetson TensorRT FP16: cone_best 3.75 ms/250 FPS, "
        "barrier_best 3.0 ms/250 FPS, best-3 (15 sınıf kritik) 3.85 ms "
        "ortalama (variance 0.6 ms) → 258.9 FPS. Hedef 30 FPS 8.6× "
        "aşıldı; CPU (1.6 FPS) karşı 162× hızlanma (Şekil 7)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig1_fps_comparison.png"),
     "width": 6.0,
     "caption": "Şekil 7 — Inference Hızı: CPU (PyTorch) vs TensorRT FP16 (Jetson GPU), 8.6× hedef üstü."},
    {"type": "para", "text":
        "YOLO Doğruluk — Gerçek HEIC (test_yolo_real_photos.py): "
        "30/30 tespit, ortalama 0.92 confidence; kritik tetikleyiciler "
        "sign_stop 0.99, sign_11_end 0.96-0.98 (4 örnek), sign_11 0.97. "
        "Sentetik tabela testi (test_yolo_sign_recognition.py): "
        "6-7/13 (%46-53) — eğitim dağılımı dışı (PIL çizim vs gerçek "
        "foto), gerçek dünya performansını yansıtmaz (Şekil 8)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig3_dataset_balance.png"),
     "width": 6.5,
     "caption": "Şekil 8 — Roboflow Dataset Dağılımı (751 görüntü, 16 sınıf): yeşil ≥100 yeterli, turuncu 50-99 sınırda, kırmızı <50 zayıf."},
    {"type": "para", "text":
        "Saha Test Kabul Kriterleri (Şartname §6 Etapları):", "bold": True},
    {"type": "para", "text":
        "Aşağıdaki tablo, her parkur etabı için ölçülecek metrik, geçme "
        "eşiği ve sorumluluk dağılımını tanımlar. Eşikler şartname §6 "
        "alt-bentleri ve iç denetim performans hedefleri ile hizalanmıştır; "
        "saha doğrulaması 2026-06-25 nihai denemesinde tekrarlanır."},
    {"type": "table",
     "headers": ["Etap (Şartname §)", "Tetikleyici", "Ölçülecek Metrik", "Geçme Eşiği", "Sorumlu"],
     "rows": [
        ["§6.2 Şerit Takibi",
         "Lane HSV+Canny+Hough", "Şerit içinde kalma oranı (lateral hata)",
         "≥ %95 (lateral RMS < 25 cm)", "Hikmet / Berkant"],
        ["§6.3 Su Geçişi",
         "GPS waypoint + IMU yatay düzlem", "Geçiş süresi + sapma",
         "< 12 s, lateral sapma < 30 cm", "Yasin"],
        ["§6.4 Engelden Kaçınma",
         "YOLO barrier + Nav2 obstacle layer", "Çarpışma sayısı + kaçınma marjı",
         "0 çarpışma, marj ≥ 40 cm", "Hikmet / Yasin"],
        ["§6.5 Koni Slalom",
         "YOLO cone (sol/sağ) + path replan", "Koni temas sayısı",
         "0 temas, ortalama hız ≥ 1.2 m/s", "Hikmet / Yasin"],
        ["§6.6 Rampa Çıkış/İniş",
         "IMU pitch > 15°, FSM RAMPA_TIRMANIS", "Devrilme olmadan tamamlama",
         "Pitch ≤ 25°, hız > 0 m/s", "Berkant / İrem"],
        ["§6.7 Trafik Tabelası Okuma",
         "YOLO sign_NN", "Sınıflandırma doğruluğu (50 deneme)",
         "≥ %92 (Roboflow doğrulama referansı)", "Hikmet"],
        ["§6.8 Hareketli Engel",
         "LIDAR DBSCAN + Kalman tracker", "Doğru tespit oranı (TP rate)",
         "≥ %90, gecikme < 200 ms", "İrem / Hikmet"],
        ["§6.9 Dur Tabelası",
         "sign_stop ≥ 0.85 confidence", "Tam duruş süresi (≥ 3 s zorunlu)",
         "Duruş 3.0–4.0 s, kalkış sapması < 15 cm", "Berkant"],
        ["§6.10 A3 Hedef Atış",
         "shooting_node Pan/Tilt PID", "Vuruş başarısı (3 deneme)",
         "En az 2/3 isabet, toplam < 20 s", "Berkant / M. Emin"],
        ["§6.11 Yarış Sonu",
         "sign_11_end terminal state", "FSM YARIS_TAMAMLANDI ve fren aktif",
         "Tetikleyici sonrası < 1.5 s duruş", "Berkant / Metehan"],
        ["Sistem (BYS / Acil)",
         "ELRS RF / mantar buton / BYS AND", "Acil durdurma yanıt süresi",
         "< 250 ms, fren NC HIGH→LOW geçişi", "M. Emin / Metehan"],
     ],
     "caption": "Tablo 6 — Şartname §6 etap bazlı saha test kabul kriterleri (2026-06-25 nihai deneme)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Ölçüm Altyapısı: rosbag2 *.mcap kayıtları (16 topic), Foxglove "
        "Studio panelinde geri oynatma, custom analiz betiği (Python + "
        "pandas) Hz/latency/topic kayıp istatistikleri. Docker + Gazebo "
        "ortamında ön ölçümler alındı; Tablo 6 değerleri saha tekrarı "
        "ile teyit edilir."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Takvimi (KTR Sonrası):", "bold": True},
    {"type": "para", "text":
        "• 2026-05-17 Canlı Zincir Testi (Jetson üzerinde): 16 topic "
        "bag kaydı (/camera, /detections, /sign, /fsm, /cmd_vel, "
        "/brake, /motor_feedback, /shoot/fire_gpio, /diagnostics, "
        "/system_status, /tf...) — fren açma politikası, watchdog "
        "davranışı, lazer fail-safe ve Nav2 costmap zinciri canlı "
        "kanıtı; başarı ölçütleri VRAM<6 GB, end-to-end "
        "gecikme<100 ms, sıcaklık<75 °C. RPLIDAR S2 entegre, "
        "kamera/IMU/GPS donanım teslimi sonrası."},
    {"type": "para", "text":
        "• 1. hafta: Teensy firmware + manuel sürüş "
        "(micro-ROS Agent + 9 topic canlı, firmware yüklü)."},
    {"type": "para", "text":
        "• 2. hafta: PID Ziegler-Nichols + kamera intrinsic "
        "(Zhang, 2000 checkerboard yöntemi, ≥20 görüntü, RMS ≤0.5 px) + LIDAR-kamera "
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
        "Yazılımsal Güvenlik Katmanı:", "bold": True},
    {"type": "para", "text":
        "Mayıs 2026 İç Audit Sonrası 5 Kritik P0 Güvenlik Kapanışı:",
        "bold": True},
    {"type": "para", "text":
        "(1) Brake Release: Teensy boot brake AKTİF (fail-safe). FSM "
        "MOVING_STATES (MANUEL/YARI/TAM_OTONOM/SERIT/HIZLANMA/TABELA) "
        "state-girişinde brake=False; STOPPED_STATES (BASLANGIC/BEKLEME/"
        "ACIL/YARIS_TAMAMLANDI/ATIS) brake=True; RAMPA+ENGEL özel handler. "
        "Sürüş state-girişinde brake release garantisi (MOVING_STATES "
        "seti) ve duruş state-girişinde brake aktivasyonu garantisi "
        "yapılandırılmıştır. "
        "(2) Watchdog Sözleşmesi Sertleştirildi: teleop_bridge timeout sonrası "
        "[0,0] yayını durdurulur; cmd_vel kesilirse Teensy 200 ms "
        "WATCHDOG_TIMEOUT_MS sonrası set_brake(true) ile sertçe durur "
        "(§11 fail-safe sözleşmesi). "
        "(3) /motor_cmd Çift Katman: Python math.isfinite NaN/Inf reddi "
        "(last_cmd_time tazelenmez) + Teensy size/NULL/NaN/"
        "MOTOR_CMD_MAX_ABS_MPS reject_motor_cmd_fail_safe (hız=0 + "
        "watchdog=false + brake aktif). "
        "(4) Lazer Fail-Safe: shooting_node _fire_supervisor 20 Hz "
        "bağımsız timer (kameradan ayrı); laser_duration+0.2 s aşımında "
        "_end_fire(False). Firmware LASER_MAX_ON_MS donanım watchdog "
        "(M.Emin) görev listesinde. "
        "(5) Frame Mismatch: yolo_detector + lane_detector PointCloud2 "
        "frame_id 'camera_link' → 'camera_front_link' (URDF uyumu); "
        "Nav2 obstacle_layer sessiz drop sorunu kapandı; "
        "sensor_transforms.yaml hizalandı."},
    {"type": "para", "text":
        "Diğer Yazılım Emniyet Mekanizmaları: Watchdog (Teensy 200 ms) "
        "/motor_cmd yenilenmezse PWM=0 + fren + LED; /cmd_vel kesilirse "
        "teleop_bridge yayını durur, aynı yol tetiklenir. EKF Divergence: "
        "/odometry/filtered pose_cov>1.0 m² veya yaw_cov>0.5 rad² → "
        "sensor_health /autonomy_enable=false → FSM BEKLEME_IDLE. "
        "Sensor Health (sensor_health.py, 1 Hz DiagnosticArray, 11 status: "
        "7 sensör + EKF + motor + battery + overall); motor "
        "/motor_feedback Float32MultiArray[5] watchdog_ok+recency, "
        "battery payload v1 BMS koruma → v2 gerçek voltaj eşiği. "
        "Konsolide /system_status → Foxglove/GCS + FSM "
        "BATTERY/CONNECTION kaynağı. Hız Limiti (TYF §4.3 m.11): FSM "
        "/fsm/speed_limit_kmh → Nav2 Speed Limit Adapter runtime "
        "max_velocity (hız tabelası eğitilmedi, altyapı korundu). "
        "Otonom Disable: (1) EKF divergence, (2) ELRS RF kaybı→manuel, "
        "(3) Acil buton, (4) /autonomy_enable=false, (5) BYS AND "
        "açılması — tümü yazılım+donanım çift katman."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "09_Safety_Critical_Logic.png"),
     "width": 4.0,
     "caption": "Şekil 9 — Güvenlik Mantığı: BYS AND (RF + Jetson sağlık + buton) + yazılımsal failsafe."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Donanım-Yazılım Ayrımı (Şartname §7.8): Yarış kontrol mantığı "
        "(FSM/Nav2/YOLO) Jetson (Linux + ROS 2 Humble); emniyet "
        "işlevleri (BYS AND, fren GPIO, watchdog) Teensy 4.1 (C++) "
        "bağımsız. Jetson çökerse Teensy fren uygular; Teensy çökerse "
        "BYS RF heartbeat kesilir, kontaktör güç keser. Not: Donanımsal "
        "güvenlik (BMS, sigorta, mantar buton, EMC) §3.2'de elektronik "
        "ekip tarafından detaylandırılır."},
    {"type": "para", "text":
        "Hata Modu Etkileri Analizi (FMEA, Yazılım Katmanı):",
        "bold": True},
    {"type": "para", "text":
        "Yazılım katmanındaki kritik bileşenlerin olası hata modları, "
        "S (Severity) × O (Occurrence) × D (Detection) = RPN (Risk "
        "Priority Number) yöntemi ile Tablo 7'de değerlendirilmiştir. "
        "Sistemin uçtan uca güvenlik mantığı (BYS donanımsal AND + "
        "yazılımsal failsafe katmanları) ise Şekil 9'da blok şema "
        "olarak sunulmuştur."},
    {"type": "table",
     "headers": ["Bileşen", "Hata Modu", "S", "O", "D", "RPN", "Önlem", "Kalan RPN"],
     "rows": [
        ["Teensy /cmd_vel", "200 ms timeout", "4", "3", "2", "24",
         "Watchdog → set_brake(true), PWM=0", "6"],
        ["YOLO inference", "Engel kaçırma (false negative)", "5", "3", "3", "45",
         "Çoklu-model topluluk + LIDAR çift kayıt", "12"],
        ["EKF füzyon", "Pose kovaryans ıraksaması", "4", "2", "2", "16",
         "pose_cov>1.0 m² → /autonomy_enable=false", "4"],
        ["BYS RF link", "ELRS heartbeat kaybı", "5", "2", "1", "10",
         "Donanımsal AND → kontaktör güç kesme", "2"],
        ["Atış lazeri", "Kamera kesilirken HIGH kalma", "4", "2", "2", "16",
         "20 Hz fire_supervisor + firmware MAX_ON_MS", "3"],
        ["Su geçişi (§6.3)", "Lens damlası / yansıma", "3", "4", "3", "36",
         "IP65 muhafaza + hidrofobik + confidence 0.65", "9"],
        ["micro-ROS UART", "Bağlantı kopması", "3", "2", "2", "12",
         "Teensy yerel fallback: PWM=0 + brake", "3"],
        ["GPS RTK", "Sinyal kaybı (multipath)", "3", "3", "3", "27",
         "SLAM + encoder fallback; EKF kovaryans geçişi", "6"],
        ["Jetson GPU", "Thermal throttling (>80 °C)", "3", "2", "2", "12",
         "tegrastats izleme + sıcaklık eşiği ≤75 °C uyarı", "4"],
        ["Operatör Wi-Fi", "Bağlantı kesilmesi", "2", "3", "1", "6",
         "5 sn timeout → FSM BEKLEME_IDLE", "2"],
     ],
     "caption": "Tablo 7 — FMEA (Hata Modu Etkileri Analizi) yazılım katmanı: S=Severity (1-5), O=Occurrence (1-5), D=Detection (1-5), RPN=S·O·D. Yarışma şartnamesi §7.8 emniyet ayrıklığı gereksinimine göre tüm kritik bileşenler donanımsal+yazılımsal çift katmanda korunur."},
    {"type": "para", "text":
        "Yarışma Alanı ve İzleyici Güvenliği:", "bold": True},
    {"type": "para", "text":
        "Lazer modülü 520 nm 5 mW (sınıf 2 eşdeğeri, anlık göze maruziyette "
        "yanıp-sönme refleksi ile güvenli) seçilmiş ve atış kamerası "
        "tarafı dışına yönlendirilmiştir. Otonomi katmanında GPS+SLAM "
        "tabanlı parkur dışı (geofence) çıkış denetimi bulunur; tetiklenmesi "
        "halinde FSM ACIL_DURDURMA'ya geçer. Donanımsal acil durdurma "
        "(mantar buton) ve uzaktan kumanda kesme yetkisi yarışma sırasında "
        "saha komiserine teslim edilir. İzleyici alanı şartname §6.13 "
        "uyarınca araç hareket bölgesinden fiziksel olarak ayrılmıştır."},
]

DERSLER_BLOCKS = [
    {"type": "para", "text":
        "ADR (Mimari Karar Kayıtları) Evrimi — En Önemli Ders:", "bold": True},
    {"type": "para", "text":
        "YOLO sınıf listesi 4 kez revize edildi (9 → 6 → 5 → 17 sınıf). "
        "Her sapma için iç Mimari Karar Kaydı (ADR) tutuldu. ADR-001 "
        "(tek model felsefesi) → ADR-004'te 3-modelli ensemble'a evrildi "
        "(Hikmet'in eğitim çıktısına uydurma). ADR-002 (6 sınıf, "
        "şartname §6 sadık) → person sınıfı çıkarıldı (donanım emniyet "
        "yeterli), sonra moving_obstacle çıkarıldı. ADR-003 (LIDAR-only "
        "moving_obstacle) → ADR-004'te kamera redundant validation "
        "eklendi (Hikmet 'slider' eğitti). ADR-004 (mevcut master, 17 "
        "sınıf 3 model)."},
    {"type": "para", "text":
        "Ders: Şartname görsellerinin (özellikle şartname Şekil 1 — "
        "parkur üzerindeki tabela örneklerini gösteren görsel) metin "
        "tabanlı değil görsel inceleme ile değerlendirilmesi gerekmektedir; "
        "sign_11_end tabelası (üzeri kırmızı çizgili 11) saha "
        "incelemesi sırasında tespit edilmiş ve karar zincirine ADR-004 "
        "olarak işlenmiştir. Yapılan tüm revizyonlar mevcut donanım ve "
        "dataset gerçeğine uyum sağlamış; izlenebilirlik karar kayıtları "
        "(ADR-001 → ADR-004) ile güvence altına alınmıştır."},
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
        "Yazılım kurulum adımları Jetson Orin Nano üzerinde tek günde "
        "tamamlanmıştır (ROS 2 Humble + monorepo + colcon build + 37/37 "
        "offline smoke test geçişi). Donanım hattı sensör teslim "
        "takvimine bağlı olarak ilerlemiş; iki hattın paralel "
        "yürütülmesi sayesinde dataset hazırlığı (Hikmet, ADR-004) "
        "yazılım altyapısı ile eş zamanlı olgunlaşmıştır. Sonuç: birim "
        "test kapsamı %100 (123/123), TensorRT inference hedefi "
        "(30 FPS) 8.6× aşılmış (258.9 FPS), saha testi 25 Haziran "
        "2026'da gerçekleştirilecektir."},
    {"type": "para", "text":
        "Statik vs Canlı Kanıt Ayrımı:", "bold": True},
    {"type": "para", "text":
        "'Kod statik olarak tutarlı' ile 'sahada güvenli çalışır' farklı "
        "seviyelerdir. Mayıs 2026 entegrasyon borçları (FSM-algı, "
        "topic standardı, URDF/TF, model fallback, CI) statik kapandı; "
        "ardından yürütülen iç yazılım audit'i statik analizden 5 P0 "
        "çıkardı (fren bırakma, watchdog maskeleme, NaN validation, "
        "lazer fail-safe, frame mismatch). Ders: KTR'de 'tüm testler geçiyor' iddiası "
        "ile 'sahada güvenle hareket eder' iddiası karıştırılmamalı."},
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
        "Git Disiplini ve Sürüm Kontrolü:", "bold": True},
    {"type": "para", "text":
        "Yoğun geliştirme döneminde takım üyeleri paralel branch'lerde "
        "çalıştı; her değişiklik pull request + kod inceleme + "
        "smoke test döngüsünden geçtikten sonra main dalına birleştirildi. "
        "Çakışma riskleri git'in atomik commit modeli + sürekli "
        "tümleştirme hattı ile yakalandı. Ders: paralel iş akışında "
        "merkezi git disiplini, otomatik test kapısı ve commit/push "
        "sözleşmesi takım hatasını engelleyen en güçlü mekanizmadır."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Değerlendirilen Alternatifler ve Karar Gerekçeleri:", "bold": True},
    {"type": "para", "text":
        "Yazılım yığınının her ana bileşeni için alternatif çözümler "
        "değerlendirilmiş; seçim, hem yarışma kısıtları (zaman, donanım "
        "kaynağı, ekip uzmanlığı) hem de bakım maliyeti gözetilerek "
        "yapılmıştır. Tablo 8 bu kararları özetlemektedir."},
    {"type": "table",
     "headers": ["Bileşen", "Seçilen", "Değerlendirilen Alternatif(ler)", "Seçim Gerekçesi"],
     "rows": [
        ["Navigasyon yığını",
         "Nav2 (ROS 2)",
         "Custom A* + DWA, MoveIt",
         "Katmanlı costmap mimarisi (Lu et al., 2014) ile genişleme, geniş topluluk desteği, Speed Limit Adapter ile FSM entegrasyonu kolaydır."],
        ["SLAM",
         "slam_toolbox (online_async)",
         "Cartographer, RTAB-Map",
         "ROS 2 Humble native, düşük CPU ayak izi, harita kalitesi 2D LIDAR için yeterlidir."],
        ["Obje algılama",
         "YOLOv8 (Ultralytics)",
         "YOLO-NAS, YOLOv5, RT-DETR",
         "Roboflow eğitim ekosistemi, TensorRT FP16 dönüşüm zinciri olgun, ekip eğitim deneyimi mevcut."],
        ["Sensör füzyon",
         "EKF (robot_localization)",
         "UKF, particle filter",
         "Diferansiyel sürüş + 2D LIDAR senaryosunda EKF doğrusal olmayan kazançlar için yeterlidir; UKF hesaplama yükü gereksizdir."],
        ["FSM kütüphanesi",
         "Custom Python FSM (ika_fsm)",
         "transitions, smach, behavior_tree.cpp",
         "Yarışma özgü 3 koşu modu × 14 state için bağımlılık eklemeden okunabilir; behavior_tree bakım yükü taşımaktan kaçınıldı."],
        ["Inference platformu",
         "TensorRT FP16",
         "PyTorch GPU, ONNX Runtime, OpenVINO",
         "Jetson native; JetPack 6.2 + CUDA 12.6 zincirinde 258.9 FPS sağladı (8.6× hedef üstü)."],
        ["Operatör konsolu",
         "Foxglove Studio + Wi-Fi köprüsü",
         "RViz2 uzak, rqt + web dashboard, custom Tauri",
         "Saha kurulumu hızlı, bag oynatma + canlı topic gözlem aynı arayüzde; geliştirme efor maliyeti düşüktür."],
        ["Embedded RTOS",
         "Arduino/Teensyduino (bare-metal döngü)",
         "FreeRTOS, Zephyr",
         "100 Hz PID + ISR encoder için RTOS overhead'i gereksiz; micro-ROS Teensyduino üzerinde olgun."],
     ],
     "caption": "Tablo 8 — Yazılım yığınının ana bileşenleri için değerlendirilen alternatifler ve seçim gerekçeleri."},
]

ZAMAN_BLOCKS = [
    {"type": "para", "text":
        "Zaman Çizelgesi (Yazılım Hattı):", "bold": True},
    {"type": "para", "text":
        "TYF Teslim: 31 Mart 2026 (tamamlandı). KTR Teslim: 1 Haziran "
        "2026 (bu doküman). AKV Teslim: 20 Temmuz 2026 (parkur işlevsel "
        "olmalı). TEKNOFEST Yarışma: 30 Eylül - 4 Ekim 2026 (Şanlıurfa)."},
    {"type": "para", "text":
        "Yazılım Sprint Planı:"},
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
        "Tablo 9'da verilmiştir; yazılım/algı/haberleşme kalemleri "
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
     "caption": "Tablo 9 — Yazılım ekibi sorumluluğundaki donanım BOM kalem dağılımı (KDV dahil tahminler). Mekanik + elektronik kalemleri (~22 K TL) §3.1/§3.2'de."},
    {"type": "para", "text":
        "Risk Planlaması (Yazılım):", "bold": True},
    {"type": "para", "text":
        "Yazılım katmanı risk envanteri olasılık × etki matrisi ile "
        "değerlendirilmiş ve önlem tedbirleri Tablo 10'da "
        "özetlenmiştir; Şanlıurfa sahasına özgü iklim ve telemetri "
        "riskleri de aynı tablonun alt bölümünde ele alınmıştır."},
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
        ["Fren bırakma kontratı", "Düşük", "Yüksek",
         "MOVING/STOPPED state set'leri + state-girişi brake release; "
         "saha testte fiilen kanıtlanacak."],
        ["Lazer fail-safe", "Düşük", "Yüksek",
         "Defense-in-depth: 20 Hz Python supervisor (laser_duration+0.2 s) "
         "+ firmware LASER_MAX_ON_MS donanım watchdog (gömülü ekip görevi)."],
        ["QoS RELIABLE → BEST_EFFORT geçişi", "Orta", "Düşük",
         "61 pub/sub default RELIABLE; sensor stream'leri için "
         "BEST_EFFORT geçişi saha chain test paket kaybı verisi sonrası "
         "data-driven yapılacak."],
        ["Şanlıurfa yüksek sıcaklık — Jetson thermal throttling",
         "Yüksek", "Yüksek",
         "Saha sıcaklık tahmini >40 °C; tegrastats izleme + aktif "
         "soğutma fanı + sıcaklık eşiği ≤75 °C uyarısı; gerekirse "
         "ensemble 3 model → 2 model azaltma."],
        ["Şanlıurfa rüzgar ve toz — kamera lens kirlenmesi",
         "Yüksek", "Orta",
         "IP65 muhafaza + lens hidrofobik kaplama + saha öncesi temizlik "
         "rutini; YOLO confidence 0.5→0.65 sıkılaştırma."],
        ["GPS multipath — yapı/duvar yanı RTK kaybı",
         "Orta", "Orta",
         "EKF kovaryans eşiği (pose_cov>1.0 m²) → otomatik SLAM + "
         "encoder fallback; GPS waypoint navigator ardışık kayıp "
         "korumalı (≥3 ölçüm onayı)."],
        ["Wi-Fi köprüsü kesilmesi — operatör telemetrisi düşer",
         "Orta", "Düşük",
         "Yarış mantığı Jetson üzerinde tam otonom; telemetri yokken "
         "araç §11 fail-safe zincirine düşer (cmd_vel timeout → fren). "
         "Operatör ELRS RF ile doğrudan acil müdahale yapabilir."],
     ],
     "caption": "Tablo 10 — Yazılım katmanı risk planlaması (saha senaryoları dahil)."},
]

KAYNAKCA_BLOCKS = [
    {"type": "para", "text":
        "Aşağıdaki kaynakça APA 7 (American Psychological Association, "
        "7. baskı) formatında düzenlenmiştir; kullanıcı kılavuzları ve "
        "yazılım dokümantasyonları için uyarlanmış akademik atıf "
        "kuralları gözetilmiştir. Kaynaklar metin içinde "
        "(Yazar, yıl) formatında atıfta bulunulmuştur."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Akademik Makaleler ve Konferans Bildirileri", "bold": True},
    {"type": "para", "text":
        "Bradski, G. (2000). The OpenCV Library. Dr. Dobb's Journal of "
        "Software Tools, 25(11), 120–125."},
    {"type": "para", "text":
        "Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. (1996). A "
        "density-based algorithm for discovering clusters in large "
        "spatial databases with noise. Proceedings of the Second "
        "International Conference on Knowledge Discovery and Data "
        "Mining (KDD-96), 226–231."},
    {"type": "para", "text":
        "Jocher, G., Chaurasia, A., & Qiu, J. (2023). Ultralytics "
        "YOLOv8 (Version 8.0.0) [Computer software]. Ultralytics. "
        "https://github.com/ultralytics/ultralytics"},
    {"type": "para", "text":
        "Kalman, R. E. (1960). A new approach to linear filtering and "
        "prediction problems. Journal of Basic Engineering, 82(1), 35–45. "
        "https://doi.org/10.1115/1.3662552"},
    {"type": "para", "text":
        "Lu, D. V., Hershberger, D., & Smart, W. D. (2014). Layered "
        "costmaps for context-sensitive navigation. 2014 IEEE/RSJ "
        "International Conference on Intelligent Robots and Systems "
        "(IROS), 709–715. https://doi.org/10.1109/IROS.2014.6942636"},
    {"type": "para", "text":
        "Macenski, S., & Jambrecic, I. (2021). SLAM Toolbox: SLAM for "
        "the dynamic world. Journal of Open Source Software, 6(61), "
        "2783. https://doi.org/10.21105/joss.02783"},
    {"type": "para", "text":
        "Macenski, S., Martín, F., White, R., & Clavero, J. G. (2020). "
        "The Marathon 2: A navigation system. 2020 IEEE/RSJ International "
        "Conference on Intelligent Robots and Systems (IROS), 2718–2725. "
        "https://doi.org/10.1109/IROS45743.2020.9341207"},
    {"type": "para", "text":
        "Moore, T., & Stouch, D. (2014). A generalized extended Kalman "
        "filter implementation for the Robot Operating System. "
        "Proceedings of the 13th International Conference on "
        "Intelligent Autonomous Systems (IAS-13). Springer."},
    {"type": "para", "text":
        "Quigley, M., Conley, K., Gerkey, B., Faust, J., Foote, T., "
        "Leibs, J., Wheeler, R., & Ng, A. Y. (2009). ROS: An open-source "
        "Robot Operating System. ICRA Workshop on Open Source Software, "
        "3(3.2), 5."},
    {"type": "para", "text":
        "Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). "
        "You only look once: Unified, real-time object detection. "
        "Proceedings of the IEEE Conference on Computer Vision and "
        "Pattern Recognition (CVPR), 779–788. "
        "https://doi.org/10.1109/CVPR.2016.91"},
    {"type": "para", "text":
        "Welch, G., & Bishop, G. (2006). An introduction to the Kalman "
        "filter (Technical Report TR 95-041). University of North "
        "Carolina at Chapel Hill, Department of Computer Science."},
    {"type": "para", "text":
        "Zhang, Z. (2000). A flexible new technique for camera "
        "calibration. IEEE Transactions on Pattern Analysis and "
        "Machine Intelligence, 22(11), 1330–1334. "
        "https://doi.org/10.1109/34.888718"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Yazılım Dokümantasyonu ve Standartlar", "bold": True},
    {"type": "para", "text":
        "eProsima, Bosch Research, & Open Robotics. (2024). micro-ROS: "
        "ROS 2 on microcontrollers (Documentation). "
        "https://micro.ros.org/"},
    {"type": "para", "text":
        "NVIDIA Corporation. (2024). TensorRT developer guide (Version "
        "10.3) [Software documentation]. "
        "https://docs.nvidia.com/deeplearning/tensorrt/"},
    {"type": "para", "text":
        "Object Management Group. (2015). Data Distribution Service "
        "(DDS) specification (Version 1.4). "
        "https://www.omg.org/spec/DDS/1.4/"},
    {"type": "para", "text":
        "Open Robotics Foundation. (2024). ROS 2 Humble documentation "
        "[Software documentation]. https://docs.ros.org/en/humble/"},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "TEKNOFEST Resmi Kaynakları", "bold": True},
    {"type": "para", "text":
        "Türkiye Teknoloji Takımı Vakfı. (2026a). TEKNOFEST 2026 "
        "İnsansız Kara Aracı yarışması şartnamesi (Türkçe). TEKNOFEST."},
    {"type": "para", "text":
        "Türkiye Teknoloji Takımı Vakfı. (2026b). TEKNOFEST 2026 "
        "İnsansız Kara Aracı Kritik Tasarım Raporu şablonu [DOCX]. "
        "TEKNOFEST."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Donanım Üretici Veri Sayfaları", "bold": True},
    {"type": "para", "text":
        "Bosch Sensortec & CEVA. (2023). BNO085 9-axis SmartHub IMU "
        "datasheet (Rev. 1.4) [Datasheet]. "
        "https://www.ceva-dsp.com/product/bno085/"},
    {"type": "para", "text":
        "NVIDIA Corporation. (2024). Jetson Orin Nano Developer Kit "
        "user guide [Datasheet]. "
        "https://developer.nvidia.com/embedded/jetson-orin-nano-developer-kit"},
    {"type": "para", "text":
        "PJRC. (2023). Teensy 4.1 development board reference "
        "[Datasheet]. https://www.pjrc.com/store/teensy41.html"},
    {"type": "para", "text":
        "Slamtec. (2023). RPLIDAR S2 360° laser range scanner "
        "datasheet [Datasheet]. "
        "https://www.slamtec.ai/product/slamtec-rplidar-s2/"},
    {"type": "para", "text":
        "u-blox AG. (2023). ZED-F9P high precision GNSS module "
        "datasheet [Datasheet]. "
        "https://www.u-blox.com/en/product/zed-f9p-module"},
]


# ============================================================
# Doldurma sırası
# ============================================================

def fill_template():
    print(f"Şablon yükleniyor: {TEMPLATE}")
    shutil.copy(TEMPLATE, OUTPUT)
    doc = Document(OUTPUT)
    print(f"Çıktı dosyası kopyalandı: {OUTPUT}")

    # Şartname zorunlu sayfa kenar boşlukları (üst/alt/sağ/sol 2.5 cm).
    # Şablon üst marj 3.76 cm idi → sayfa sayısı sapması ve kati eleme
    # riskini önlemek için TÜM marjları idempotent olarak set et.
    for sec in doc.sections:
        sec.top_margin = Cm(2.5)
        sec.bottom_margin = Cm(2.5)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(2.5)

    # Sayfa sayısını sıkılaştırmak için stil optimizasyonu (15 sayfa metin
    # limiti şartname zorunluluğu). Heading 1: space_after 12→6 pt, line
    # spacing 1.5→1.15. Heading 2/3 benzer. Body Normal style aynen kalır
    # (Arial 12 pt, sablon zorunluluğu).
    for style_name, sa_pt, ls in [
        ("Heading 1", 6, 1.15),
        ("Heading 2", 4, 1.15),
        ("Heading 3", 4, 1.15),
    ]:
        try:
            s = doc.styles[style_name]
            s.paragraph_format.space_after = Pt(sa_pt)
            s.paragraph_format.space_before = Pt(sa_pt)
            s.paragraph_format.line_spacing = ls
        except KeyError:
            pass

    fill_team_organization_table(doc)

    # Bölüm bazında doldur — başlık metniyle bul, içeriği insert et
    sections = [
        ("Takım Organizasyonu", TAKIM_BLOCKS),
        ("Proje Mevcut Durum Kıyaslaması", KIYASLAMA_BLOCKS),
        ("Sistem Tasarımı", SISTEM_BLOCKS),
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
