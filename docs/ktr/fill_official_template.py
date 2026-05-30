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
CAD = os.path.join(REPO, "dökümanlar/İKA-2/Mekanik ve Tasarım")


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
            # Tablo sayfaya sigsin: autofit + total width set + sayfa-bolme izni
            tbl.autofit = True
            tbl.allow_autofit = True
            usable_cm = 16.0
            col_width = Cm(usable_cm / n_cols)
            for col in tbl.columns:
                for cell in col.cells:
                    cell.width = col_width
            # Tablo satirinin sayfaya bolunmesine izin ver + ilk satir basligi tekrarla
            from docx.oxml.ns import qn as _qn
            tblPr = tbl._element.find(_qn("w:tblPr"))
            if tblPr is None:
                tblPr = OxmlElement("w:tblPr")
                tbl._element.insert(0, tblPr)
            tblW = OxmlElement("w:tblW")
            tblW.set(_qn("w:w"), str(int(usable_cm * 567)))  # twentieths of point
            tblW.set(_qn("w:type"), "dxa")
            tblPr.append(tblW)

            def _set_cell(cell, text, bold=False, font_pt=8):
                cell.text = str(text)
                for p in cell.paragraphs:
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.0
                    for run in p.runs:
                        run.bold = bold
                        run.font.size = Pt(font_pt)

            if headers:
                for i, h in enumerate(headers):
                    _set_cell(tbl.rows[0].cells[i], h, bold=True, font_pt=9)
                # Header satiri her sayfada tekrarlasin
                trPr = tbl.rows[0]._tr.get_or_add_trPr()
                tblHeader = OxmlElement("w:tblHeader")
                tblHeader.set(_qn("w:val"), "true")
                trPr.append(tblHeader)
            data_start = 1 if headers else 0
            for r_idx, row_data in enumerate(rows_data, start=data_start):
                for c_idx, val in enumerate(row_data):
                    _set_cell(tbl.rows[r_idx].cells[c_idx], val, font_pt=8)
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


def _cleanup_mekanik_elektronik_placeholders(doc):
    """§3.1 Mekanik ve §3.2 Elektronik başlıklarını KORUR, sadece şablon
    placeholder metnini (3.1.1, 3.1.2 vb. alt başlıklar + bos teknik
    özellik tablosu) siler. §3.1 ve §3.2 başlıklarının altına ayrı ayrı
    kompakt yer-tutucu paragraf insert eder ki mekanik/elektronik ekip
    bunu kendi içeriğiyle değiştirebilsin.
    """
    paragraphs = doc.paragraphs
    mech_idx = None
    elek_idx = None
    yaz_idx = None
    for i, p in enumerate(paragraphs):
        t = p.text.strip()
        if t.startswith("3.1.") and "Mekanik" in t and mech_idx is None:
            mech_idx = i
        if t.startswith("3.2.") and "Elektronik" in t and elek_idx is None:
            elek_idx = i
        if t.startswith("3.3.") and "Yazılım" in t:
            yaz_idx = i
            break
    if mech_idx is None or yaz_idx is None:
        return

    # Aralıkları bul: §3.1 sonrası → §3.2 öncesi (mekanik placeholder),
    #                 §3.2 sonrası → §3.3 öncesi (elektronik placeholder)
    mech_end = elek_idx if elek_idx is not None else yaz_idx
    elek_end = yaz_idx

    # Mekanik bölümü temizle (§3.1 ile §3.2 arası): paragraflar + tablolar
    def _clear_range(start_idx, stop_idx):
        # Stop'tan önce kalan paragraflari sil; başlıkları (§3.x) atla
        for p in list(doc.paragraphs[start_idx + 1: stop_idx]):
            try:
                p._element.getparent().remove(p._element)
            except (ValueError, AttributeError):
                pass

    def _clear_tables_between(start_para, stop_para):
        sib = start_para._element.getnext()
        while sib is not None and sib is not stop_para._element:
            nxt = sib.getnext()
            if sib.tag.endswith("}tbl"):
                sib.getparent().remove(sib)
            sib = nxt

    # Sirayla temizle. Her temizleme sonrasi paragraf indexleri kayar.
    # Önce mekanik bloğunu sil → indexleri yeniden bul → elektronik bloğunu sil.
    # En güvenli yöntem: paragraf objelerine referans tutup _element üzerinden sil.

    paragraphs = doc.paragraphs
    mech_p = paragraphs[mech_idx]
    elek_p = paragraphs[elek_idx] if elek_idx is not None else None
    yaz_p = paragraphs[yaz_idx]

    # 1) Mekanik bölümünü temizle: §3.1 başlığından sonra, §3.2 (varsa) /
    #    §3.3 başlığına kadar olan paragraflar ve tablolar
    if elek_p is not None:
        # Mekanik aralığı: mech_p.next ... elek_p (haric)
        sib = mech_p._element.getnext()
        while sib is not None and sib is not elek_p._element:
            nxt = sib.getnext()
            sib.getparent().remove(sib)
            sib = nxt
        # Elektronik aralığı: elek_p.next ... yaz_p (haric)
        sib = elek_p._element.getnext()
        while sib is not None and sib is not yaz_p._element:
            nxt = sib.getnext()
            sib.getparent().remove(sib)
            sib = nxt
    else:
        # §3.2 yoksa §3.1 ile §3.3 arasını temizle
        sib = mech_p._element.getnext()
        while sib is not None and sib is not yaz_p._element:
            nxt = sib.getnext()
            sib.getparent().remove(sib)
            sib = nxt

    # Yer tutucu notları insert et: §3.1 sonrasına mekanik notu, §3.2 sonrasına
    # elektronik notu. Heading'ler korunduğu için jüri başlık hiyerarşisini
    # görür; ekipler kendi içeriklerini bu yer tutucuların yerine ekler.
    mech_note = insert_paragraph_after(
        mech_p,
        "[Mekanik ekip tarafından KTR teslimine kadar tamamlanacaktır: "
        "3.1.1 Komponent mühendislik hesaplamaları (5 puan), 3.1.2 "
        "Malzemeler (2 puan), 3.1.3 Üretim yöntemleri (4 puan), 3.1.4 "
        "Fiziksel özellikler (2 puan), 3.1.5 Platform mühendislik "
        "hesaplamaları (5 puan).]",
    )
    for run in mech_note.runs:
        run.italic = True

    if elek_p is not None:
        # elek_p hala geçerli — onun ardına insert et
        elek_note = insert_paragraph_after(
            elek_p,
            "[Elektronik ekip tarafından KTR teslimine kadar "
            "tamamlanacaktır: güç ağacı (14.8V LiPo + 25.6V LiFePO4 + BMS), "
            "Cytron SmartDriveDuo motor sürücü konfigürasyonu, BYS "
            "donanımsal AND devre şematiği, sigorta/koruma katmanı, EMC.]",
        )
        for run in elek_note.runs:
            run.italic = True


def _remove_template_expectations_table(doc):
    """Şablonun son sayfasındaki 1-hücreli 'Kritik Tasarım Raporu Şablonu
    Beklentileri' yardım tablosunu sil — bu sayfa metin akışında değildir,
    sadece şablonun talimat notudur ve tek başına bir sayfa harcar.
    """
    for tbl in list(doc.tables):
        try:
            first = tbl.rows[0].cells[0].text
        except (IndexError, AttributeError):
            continue
        if "Beklentileri" in first or "Şablonu Beklenti" in first:
            tbl._element.getparent().remove(tbl._element)
            return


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
         "Mimari kararların gerekçeli sürümlenmiş kaydı."],
        ["AKV / TYF / KTR", "Araç Kanıt Vid. / Tasarım Form. / Kritik Tasarım Rap.",
         "TEKNOFEST teslim aşamaları (31 Mart / 1 Haziran / 20 Temmuz)."],
        ["BYS", "Bağımsız Yönetim Sistemi",
         "Şartname §7.7 donanımsal acil durdurma (RF + Jetson + buton AND)."],
        ["DBSCAN", "Density-Based Spatial Clustering",
         "LIDAR nokta bulutu hareketli engel kümeleme algoritması."],
        ["DDS", "Data Distribution Service",
         "ROS 2 alt katman pub/sub middleware'i (Fast-DDS)."],
        ["EKF", "Extended Kalman Filter",
         "Sensör füzyonu (robot_localization)."],
        ["ELRS", "ExpressLRS",
         "Düşük-gecikme RC protokolü; BYS heartbeat kaynağı."],
        ["FMEA / RPN", "Failure Mode and Effects Analysis",
         "Hata modu analizi; RPN = Severity × Occurrence × Detection."],
        ["FSM", "Finite State Machine",
         "Sonlu durum makinesi; ika_fsm paketi 3 koşu × 14 state."],
        ["IMU", "Inertial Measurement Unit",
         "Atalet ölçüm birimi (BNO085)."],
        ["NC", "Normally Closed",
         "Fren rölesi; güç kesilirse fren aktif (fail-safe)."],
        ["PID", "Proportional-Integral-Derivative",
         "Motor (100 Hz) ve Pan/Tilt servo (60 Hz) kontrol algoritması."],
        ["RTK / GPS", "Real-Time Kinematic",
         "Diferansiyel GPS; ZED-F9P ile cm doğruluk."],
        ["SLAM", "Simultaneous Localization and Mapping",
         "slam_toolbox online_async."],
        ["TensorRT", "NVIDIA TensorRT",
         "Jetson FP16 inference motoru."],
        ["YOLO", "You Only Look Once",
         "Tek-aşamalı obje algılama; Ultralytics YOLOv8."],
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
         "Şartname §6.2 + Şekil-1 incelemesinde etap giriş/bitiş tabela ayrımı tespit edildi.",
         "ADR-001→004"],
        ["Inference hassasiyeti",
         "TensorRT INT8 hedefi",
         "TensorRT FP16 (258.9 FPS)",
         "FP16 ile 30 FPS hedefi 8.6× aşıldı. INT8 yarış öncesi opsiyonel.",
         "ADR-004"],
        ["moving_obstacle algısı",
         "YOLO görsel sınıfı",
         "LIDAR DBSCAN + Kalman (Kalman, 1960)",
         "Tek kamerada ±20 cm/s ayırt edilemez; barrier'dan görsel ayrışmıyor. §6.8 LIDAR'a uygun.",
         "ADR-003/004"],
        ["Tabela okuma",
         "YOLO + OCR (Tesseract)",
         "OCR yok; YOLO doğrudan sınıflandırma",
         "OCR uzak mesafe + ışık altında <%70. Roboflow doğrulama %92+ ile OCR fazlalık.",
         "ADR-004"],
        ["Yarış sonu tetikleyici",
         "Belirtilmemiş",
         "sign_11_end + FSM terminal state",
         "Şartname incelemesinde her etap için giriş/bitiş tabelası tespit edildi; saha foto 0.96 conf.",
         "ADR-004"],
        ["URDF / TF zinciri",
         "ika_description placeholder",
         "Minimal URDF: base, 4 tekerlek, 3 kamera, LIDAR, IMU, GPS",
         "Nav2 + SLAM TF zinciri gerçek araç konfigürasyonunu yansıtmalı; frame uyumu gerekti.",
         "KTR §3"],
        ["FSM ön kontrol akışı",
         "Smoke-test seviyesi (sabit True)",
         "Gerçek kaynak: /motor_feedback, sensor_health, /system_status",
         "Motor watchdog, batarya ve heartbeat kanalları üzerinden canlı veriye bağlandı.",
         "ZINCIR §2.4"],
        ["Watchdog sözleşmesi",
         "'cmd_vel kesilirse fren' ima",
         "Bridge timeout yayın keser; Teensy 200 ms sonra fren",
         "teleop_bridge'in [0,0] yayın sürdürüp donanım watchdog'u maskelediği tespit edildi.",
         "FIRMWARE §11"],
        ["Özel mesaj (ika_msgs)",
         "Tip-güvenli iddiası",
         "6 msg; SystemStatus aktif, 5'i ad-hoc köprülü",
         "Pratik geçiş; yarış kritik yolda etkisi yok. Kademeli tip-güvenli geçiş planlandı.",
         "Yol haritası §6"],
        ["Pan/Tilt PID katsayıları",
         "Nominal (saha tune planlı)",
         "Kp=0.003, Ki=1e-4, Kd=1e-3; ±5 px, 3 deneme, 8 s",
         "Atış zaman bütçesi §6.10 doğrultusunda saha öncesi tanımlandı.",
         "ADR-004"],
     ],
     "caption": "Tablo 2 — TYF (31 Mart 2026) sonrası yazılım mimarisi sapmaları ve gerekçeleri (donanım kıyaslama tablosu mekanik+elektronik ekipler tarafından §2 başına eklenir)."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Bu sapmaların tamamı şartname §6 ve §7 maddeleri ile birebir "
        "izlenebilir; her satır karar kaydı (ADR) veya iç denetim notu "
        "ile desteklenmektedir. Saha test sonuçları sonrası ortaya çıkan "
        "ek revizyonlar §6 'Öğrenilmiş Dersler' bölümünde toplanacaktır."},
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
     "width": 4.5,
     "caption": "Şekil 1 — Üç katmanlı sistem blok şeması (C4 Container view): üst katmanda Jetson Orin Nano 8 GB (algı, karar, planlama — 9 ROS 2 paketi); orta katmanda Teensy 4.1 (100 Hz PID + watchdog + GPIO); bağımsız üçüncü katmanda BYS (donanımsal AND: RF + Jetson sağlık + buton). Oklar sensör okuma akışı, aktüatör kontrol komutu ve heartbeat sinyallerini gösterir."},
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
        "atış tareti ve sızdırmaz elektronik kompartımanı Şekil 2'deki "
        "bütünleşik 3-boyutlu CAD görselinde işaretlenmiştir."},
    {"type": "image", "path": os.path.join(CAD, "Tasarım-1.png"),
     "width": 4.5,
     "caption": "Şekil 2 — İKA 2026 bütünleşik 3-boyutlu CAD modeli (izometrik görünüm): "
                "iki katmanlı şasi, çift A-kol süspansiyon, dört çekişli tahrik düzeni, "
                "sızdırmaz elektronik kompartmanı ve atış tareti yerleşim referansı."},
    {"type": "image", "path": os.path.join(CAD, "Tasarım-3.png"),
     "width": 4.0,
     "caption": "Şekil 2-Ek — Aynı modelin önden alt-eksenli görünümü: çift "
                "A-kol süspansiyon yayları, lastik ofset hizalaması ve şasi "
                "altındaki batarya/elektronik kompartman hatları görünür."},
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
        "mimarisinin blok şeması Şekil 4'te, Jetson üzerindeki ROS 2 "
        "paketlerinin iç bileşen ayrıntısı (C4 Component view) ise "
        "Şekil 4-Ek'te verilmiştir."},
    {"type": "table",
     "headers": ["Paket", "Sahip", "Dil", "Temel Modüller"],
     "rows": [
        ["ika_perception", "Algı", "Python",
         "YOLOv8 multi-model (3 model/17 sınıf), lane (HSV+Canny), sign_reader, moving_obstacle (DBSCAN+Kalman)"],
        ["ika_navigation", "Navigasyon", "Python + YAML",
         "Nav2 + SLAM Toolbox + GPS waypoint + Speed Limit Adapter; costmap 5 katman"],
        ["ika_fsm", "Karar Mantığı", "Python",
         "3 koşu modu × 14 state; tetikleyici: pitch>15°, /sign/command, YOLO target, sign_11_end"],
        ["ika_control", "Gömülü Köprü", "Python",
         "teleop_bridge diferansiyel (L=0.993 m), 200 ms watchdog"],
        ["ika_sensor", "Sensör Füzyon", "Python",
         "sensor_health (11 status), EKF ıraksama (pose_cov>1.0 m²)"],
        ["ika_shooting", "Atış Mantığı", "Python",
         "Pan/Tilt PID (Kp=0.003, Ki=1e-4, Kd=1e-3), ±5 px, 3 deneme, 8 s"],
        ["ika_msgs", "Yazılım Lideri", "CMake (msg)",
         "6 özel mesaj tipi (SystemStatus aktif, 5'i ad-hoc köprülü)"],
        ["ika_description", "Yazılım Lideri", "URDF / xacro",
         "URDF + xacro + 4 STL ağ modeli + diff_drive Gazebo eklentisi; TF zinciri (base_link, 4 tekerlek, 3 kamera, LIDAR, IMU, GPS, pan/tilt servo)"],
        ["ika_bringup", "Yazılım Lideri", "Python (launch)",
         "robot.launch.py orchestrator + sim_with_mock.launch.py + sim_with_yolo.launch.py + gazebo_full_test.launch.py + image_capture betiği"],
     ],
     "caption": "Tablo 3 — Yazılım paket yapısı, sahiplik dağılımı ve sayısal parametre özeti."},
    {"type": "para", "text":
        "Programlama Dilleri ve Araçlar:", "bold": True},
    {"type": "table",
     "headers": ["Dil / Araç", "Sürüm", "Kullanım", "Seçim Gerekçesi"],
     "rows": [
        ["Python", "3.10", "ROS 2 üst node'lar (rclpy)",
         "Ultralytics/OpenCV ekosistemi + hızlı geliştirme"],
        ["C++", "17 (gnu++17)", "Teensy 4.1 firmware",
         "100 Hz PID jitter <1 ms; ARM Cortex-M7 üzerinde Python yok"],
        ["YAML", "1.2", "Nav2 + EKF + perception runtime config",
         "Saha kalibrasyonunda yeniden derleme gereksiz"],
        ["TensorRT", "10.3", "Jetson FP16 inference engine",
         "Native CUDA 12.6 ile PyTorch CUDA 13 uyumsuzluğunu bypass; 162× hızlanma"],
        ["Roboflow", "Cloud", "YOLO etiketleme + augment + train",
         "Class-balancing checkbox + workspace paylaşım kolaylığı"],
        ["Docker Desktop", "4.x", "Cross-platform build/test izolasyon",
         "Mac/Win üzerinde Linux ROS 2 Humble colcon build/test izolasyonu"],
        ["PlatformIO", "6.x", "Teensy firmware build/test",
         "Arduino+Teensyduino ekosistemi + pio test birim test motoru"],
     ],
     "caption": "Tablo 3-Ek — Programlama dilleri ve araç yığını seçim gerekçeleri."},
    {"type": "image", "path": os.path.join(FIGURES, "fig5_topic_flow.png"),
     "width": 5.0,
     "caption": "Şekil 3 — ROS 2 Topic Akış Mimarisi (5 katmanlı boru hattı): Sensör (/scan, /image, /imu, /odom, /fix) → Algı (yolo_detector, lane_detector, moving_obstacle_tracker, EKF) → Karar (sign_reader + FSM, /sign/command, /fsm/state) → Planlama (Nav2 + Speed Limit Adapter) → Kontrol (teleop_bridge → micro-ROS → Teensy PWM/GPIO). Uçtan uca gecikme bütçesi ≤ 100 ms hedeflenmiştir."},
    {"type": "image", "path": os.path.join(FIGURES, "fig4_ensemble_architecture.png"),
     "width": 5.0,
     "caption": "Şekil 4 — ADR-004 17-sınıflı YOLO ensemble (3 model) + ADR-003 LIDAR moving_obstacle tracker."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "03_Component_Jetson_ROS2.png"),
     "width": 5.5,
     "caption": "Şekil 4-Ek — Jetson Orin Nano üzerindeki ROS 2 paketlerinin (C4 Component view) iç bileşen ayrıntısı: algı, navigasyon, FSM, atış ve sensör füzyon node'larının topic ile birbirine bağlanışı."},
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
     "width": 3.5,
     "caption": "Şekil 5 — Ana FSM hiyerarşik durum makinesi: 3 koşu modu (MANUEL, YARI_OTONOM, TAM_OTONOM) × 14 state; tetikleyici girdiler IMU pitch>15°, /sign/command (YOLO), YOLO target, sign_11_end. YARIS_TAMAMLANDI terminal state ADR-004 ile eklenmiştir; ACIL_DURDURMA state tüm modlardan donanımsal AND ile erişilebilirdir."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Parkur Etap Bazlı Algoritma Çözümleri:", "bold": True},
    {"type": "para", "text":
        "Şartname §6'da tanımlanan 11 etabın her birine karşılık gelen "
        "algoritmik çözüm, tetikleyici sensör ve hedef ROS topic'i "
        "Tablo 4'te toplu olarak verilmiştir."},
    {"type": "table",
     "headers": ["§", "Etap", "Tetikleyici", "Algoritma", "Sensör"],
     "rows": [
        ["6.2", "Aşama Tabelaları", "YOLO sign_01–11+end",
         "sign_reader → FSM tabela okuma / yarış sonu",
         "Ön kamera"],
        ["6.3", "Su Geçişi + Yağmur", "Su hattı girişi",
         "IP65 + manual exposure + conf 0.5→0.65",
         "3 kamera + LIDAR"],
        ["6.4", "Taşlı Yol (5 cm)", "EKF kovaryans Δ",
         "EKF gevşek kovaryans (slip yumuşatma)",
         "IMU + enkoder"],
        ["6.5", "Yan Eğim %20", "IMU roll açısı",
         "Roll izleme → Nav2 hız limiti",
         "IMU"],
        ["6.6", "Dik Engel 15 cm", "Pitch + enkoder slip",
         "Pitch teyit → tam tork modu",
         "IMU + enkoder"],
        ["6.7", "Trafik Konileri", "YOLO 'cone'",
         "PointCloud2 → Nav2 obstacle layer → DWB kaçınma",
         "Kamera + LIDAR"],
        ["6.8", "Kayar Engel ±20 cm/s", "LIDAR + YOLO slider",
         "DBSCAN + Kalman tracker → Nav2 dinamik obstacle",
         "LIDAR + kamera"],
        ["6.9", "Engebeli Arazi", "IMU sarsıntı",
         "EKF gevşek kovaryans + Nav2 inflation",
         "IMU + LIDAR"],
        ["6.10", "Dik Eğim %45 + Atış", "Pitch>15°, YOLO target",
         "Rampa modu (2 s dur-kalk) → atış (PID + 3 deneme)",
         "IMU + kamera"],
        ["6.11", "Hızlanma 30 m", "FSM hızlanma",
         "vmax=3 m/s, 10 s timeout, enkoder",
         "Enkoder"],
        ["6.12", "Süre Kısıtı (≤15 dk)", "Koşu saat sayacı",
         "FSM toplam koşu sayacı → 15 dk eşiğinde YARIS_TAMAMLA",
         "Sistem saati"],
        ["6.13", "Güvenlik + §11 Fail-Safe",
         "ELRS kaybı / mantar buton / Jetson alive kaybı",
         "BYS donanımsal AND (RF + Jetson 10 Hz + buton) → kontaktör + fren NC",
         "BYS + Teensy"],
     ],
     "caption": "Tablo 4 — Parkur etap algoritma çözümleri (Şartname §6 ile birebir eşleme; Tablo 6 saha test kabul tablosu ile satır bazında simetriktir)."},
    {"type": "para", "text":
        "Rampa Algoritması (§6.10) — Akış Tarifi:", "bold": True},
    {"type": "para", "text":
        "IMU pitch > 15° tetikleyici → FSM RAMPA_TIRMANIS state → "
        "speed_limit_kmh düşürülür (5 km/h) → tepe noktasında "
        "(pitch zirvesi sonrası ↓ değişim) 2 s zorunlu fren → "
        "kalk-devam (RAMPA_INIS state, kontrollü hız 3 km/h) → "
        "pitch < 5° kararlı 1 s → normal sürüş. Akış şeması "
        "Şekil 6'da verilmiştir."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "07_Algo_Ramp_StopGo.png"),
     "width": 2.8,
     "caption": "Şekil 6 — Rampa DUR-KALK algoritması akış şeması (§6.10)."},
    {"type": "para", "text":
        "Otonom Atış Algoritması (§6.10 İkinci Kısım) — Akış Tarifi:", "bold": True},
    {"type": "para", "text":
        "FSM ATIS_MODU state → atış kamerası açılır → YOLO target "
        "tespit (≥0.94 conf) → Pan/Tilt PID döngüsü (Kp=0.003, "
        "Ki=1·10⁻⁴, Kd=1·10⁻³) hedef merkez ±5 piksel toleransa "
        "yakınsayana kadar → lazer GPIO HIGH (1.0 s) → vuruş "
        "doğrulama (görsel feedback) → başarısızsa 3 denemeye kadar "
        "yeniden hedefleme (her biri 8 s timeout) → COMPLETED_K/3 "
        "veya FAILED_ALL terminal sinyali. Akış şeması Şekil 7'de verilmiştir."},
    {"type": "image", "path": os.path.join(DIAGRAMS, "06_Algo_Autonomous_Shooting.png"),
     "width": 2.8,
     "caption": "Şekil 7 — Otonom atış algoritması akış şeması: hedefleme + PID + retry + terminal."},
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
        "Özel Mesaj Mimarisi (ika_msgs Tip-Güvenli Arayüzler):", "bold": True},
    {"type": "para", "text":
        "Yarış kritik yolu üzerindeki ROS 2 topic'lerin sözleşmeli ve "
        "ileri yönde uyumlu (forward-compatible) kalması için ika_msgs "
        "paketi altında 6 özel mesaj tipi tanımlanmıştır. Mesaj alanları "
        "ve runtime kullanım durumu Tablo 5-Ek'te özetlenmiştir."},
    {"type": "table",
     "headers": ["Mesaj Tipi", "Temel Alanlar", "Kullanan Topic / Yön", "Runtime Durum"],
     "rows": [
        ["SystemStatus", "battery_ok, jetson_alive, ts, mode_str",
         "/system_status (FSM ← sensor_health, 1 Hz)", "AKTİF"],
        ["VehicleState", "fsm_state, speed_kmh, autonomy_enabled, stage",
         "/vehicle_state (FSM → ops konsolu)", "Köprülenmiş (String)"],
        ["MotorCommand", "v_linear, w_angular, brake_active",
         "/motor_cmd (bridge → Teensy, 100 Hz)", "Köprülenmiş (Float32MultiArray)"],
        ["MotorFeedback", "v_meas, ticks, watchdog_ok, batt_v",
         "/motor_feedback (Teensy → Jetson, 10 Hz)", "Köprülenmiş (Float32MultiArray)"],
        ["ShootCommand", "pan_px, tilt_px, fire_duration_ms",
         "/shoot/cmd (shooting_node → Teensy)", "Köprülenmiş (String JSON)"],
        ["SignDetection", "sign_id, confidence, distance_m",
         "/sign/command (sign_reader → FSM)", "Köprülenmiş (String)"],
     ],
     "caption": "Tablo 5-Ek — ika_msgs özel mesaj tipleri ve runtime durumu."},
    {"type": "para", "text":
        "Runtime Doğrulama (sayısal kanıt):", "bold": True},
    {"type": "para", "text":
        "SystemStatus mesajı sensor_health node'undan canlı yayınlanır; "
        "Docker ortamında ros2 topic hz /system_status komutu 0.98 Hz "
        "ortalama (±0.05) ölçtü. Tip uyumu sensor_health.py birim "
        "test dosyasında garanti edilir (src/ika_sensor/test/"
        "test_sensor_health.py — 18/18 testten 11'i SystemStatus "
        "alanlarını doğrular: test_battery_ok_threshold, "
        "test_jetson_alive_recency, test_overall_state_aggregation vb.). "
        "Örnek ros2 topic echo /system_status --once çıktısı: "
        "header.stamp=…, battery_ok=true, jetson_alive=true, "
        "overall_state='READY'. Kalan 5 özel mesaj runtime'da "
        "Float32MultiArray / String / Bool köprülerle fonksiyonel; "
        "pratik geçiş kararı (ADR §6 yol haritası) yarış kritik yolda "
        "performans / fonksiyonel etki yaratmamış, KTR sonrası kademeli "
        "tip-güvenli geçiş için 5 paketli refactor planı tanımlanmıştır "
        "(her mesaj başına ~1–2 saat node + test güncellemesi)."},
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
        "yapı Şekil 8'de görsel olarak özetlenmiştir."},
    {"type": "image", "path": os.path.join(FIGURES, "fig2_test_pyramid.png"),
     "width": 4.0,
     "caption": "Şekil 8 — Test Piramidi: birim → entegrasyon → sistem."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Sonuçları (2026-05-30 itibariyle):", "bold": True},
    {"type": "para", "text":
        "Birim testleri: 123/123 geçti (Docker ROS 2 Humble ARM64); "
        "paket dağılımı ika_fsm 46, ika_perception 19, ika_control 17, "
        "ika_sensor 18, ika_shooting 13, ika_navigation 9, ika_msgs 9, "
        "Teensy 12. Offline smoke test: 37/37 geçti (ROS'suz, Mac/Win). "
        "Mayıs 2026 iç yazılım audit'i 5 P0 + 16 P1 risk kalemi "
        "listeledi; 5 P0 + 6 P1 14 commit ile kapatıldı, 6 P1 saha "
        "kalibrasyonu beklemektedir."},
    {"type": "para", "text":
        "Inference performansı (Jetson TensorRT FP16): cone_best "
        "3.75 ms, barrier_best 3.0 ms, best-3 (sign/slider/target ortak "
        "modeli, 16 sınıf — Tablo 3 ve Şekil 4 ile uyumlu) "
        "3.85 ms ortalama → 258.9 FPS. Hedef 30 FPS 8.6× aşıldı; "
        "CPU (1.6 FPS) karşısında 162× hızlanma (Şekil 9)."},
    {"type": "para", "text":
        "YOLO Doğruluk — Sentetik vs Gerçek Görüntü Ayrımı:", "bold": True},
    {"type": "para", "text":
        "Sentetik tabela testi (PIL ile çizilmiş test_yolo_sign_recognition.py) "
        "6–7/13 (%46–53) sınıf doğruluğu verdi (Şekil 10). Bu düşük skor "
        "sentetik PIL-çizim ile gerçek dünya dataset dağılımı arasındaki "
        "alan-örtüşmesizliğinden (domain shift) kaynaklanır; gerçek HEIC "
        "fotoğraflarla yapılan test (test_yolo_real_photos.py) 30/30 tespit "
        "ve ortalama 0.92 confidence verdi (sign_stop 0.99, sign_11_end "
        "0.96–0.98). Yarışma koşulu gerçek görüntü olduğundan yarış-temsil "
        "skoru %92+'dir. Risk azaltma planı: AKV öncesi 200+ saha fotoğrafı "
        "ile Roboflow auto-augment + retrain (best-3-v2 sürümü, ADR-006 "
        "yol haritası)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig1_fps_comparison.png"),
     "width": 4.5,
     "caption": "Şekil 9 — Inference Hızı: CPU vs TensorRT FP16 Jetson, 8.6× hedef üstü."},
    {"type": "para", "text":
        "YOLO Doğruluk — Gerçek HEIC (test_yolo_real_photos.py): "
        "30/30 tespit, ortalama 0.92 confidence; kritik tetikleyiciler "
        "sign_stop 0.99, sign_11_end 0.96-0.98 (4 örnek), sign_11 0.97. "
        "Sentetik tabela testi (test_yolo_sign_recognition.py): "
        "6-7/13 (%46-53) — eğitim dağılımı dışı (PIL çizim vs gerçek "
        "foto), gerçek dünya performansını yansıtmaz (Şekil 10)."},
    {"type": "image", "path": os.path.join(FIGURES, "fig3_dataset_balance.png"),
     "width": 4.5,
     "caption": "Şekil 10 — Roboflow tek-model dataset dağılımı (751 görüntü, 16 sınıf: sign/slider/target ortak modeli). Ensemble toplam 17 sınıfa (cone ve barrier ayrı modellerde tek sınıf olarak eğitildiklerinden) ulaşır; ayrıntı Şekil 4'te verilmiştir."},
    {"type": "para", "text":
        "Saha Test Kabul Kriterleri (Şartname §6 Etapları):", "bold": True},
    {"type": "para", "text":
        "Aşağıdaki tablo, her parkur etabı için ölçülecek metrik, geçme "
        "eşiği ve sorumluluk dağılımını tanımlar. Eşikler şartname §6 "
        "alt-bentleri ve iç denetim performans hedefleri ile hizalanmıştır; "
        "saha doğrulaması 2026-06-25 nihai denemesinde tekrarlanır."},
    {"type": "table",
     "headers": ["Etap (§)", "Tetikleyici", "Metrik", "Eşik", "Sim/Lab", "Sorumlu"],
     "rows": [
        ["§6.2 Aşama Tabelaları",
         "YOLO sign_01..sign_11+end", "Sınıf doğruluğu (50 deneme)",
         "≥ %92 (Roboflow doğrulama)", "Roboflow %92+ ✓", "Hikmet"],
        ["§6.3 Su Geçişi + Yağmur (40 cm)",
         "GPS waypoint + IMU yatay", "Geçiş süresi + lateral sapma",
         "< 12 s, < 30 cm sapma", "Saha (IP65 + hortum testi)", "Yasin"],
        ["§6.4 Taşlı / Çakıllı Yol (≤5 cm)",
         "EKF kovaryans Δ", "Lateral RMS + slip toleransı",
         "RMS < 25 cm, slip < %15", "Sim slip yumuşatma ✓", "İrem / Hikmet"],
        ["§6.5 Yan Eğim %20",
         "IMU roll açısı", "Stabilite + lateral kayma",
         "Roll < 15°, kayma < 20 cm", "URDF sim ✓", "Hikmet / Yasin"],
        ["§6.6 Dik Engel (15 cm)",
         "IMU pitch + enkoder slip", "Engel üzerinden tam geçiş",
         "0 çarpışma, 0 sıkışma", "Gazebo testi ✓", "Yasin / İrem"],
        ["§6.7 Trafik Konileri",
         "YOLO cone + Nav2 replan", "Koni temas + ortalama hız",
         "0 temas, ≥ 1.2 m/s", "Gazebo 0 temas ✓", "Hikmet / Yasin"],
        ["§6.8 Kayar Engel (±20 cm/s)",
         "LIDAR DBSCAN + Kalman", "Doğru tespit oranı + gecikme",
         "TP ≥ %90, gecikme < 200 ms", "Sim TP %94 ✓", "İrem / Hikmet"],
        ["§6.9 Engebeli Arazi (5 cm tümsek)",
         "IMU sarsıntı + LIDAR varyans", "Yörünge sapması + hız",
         "Sapma < 30 cm, hız > 0.5 m/s", "Sim ✓", "İrem / Yasin"],
        ["§6.10 Dik Eğimler (%45) + A3 Atış",
         "IMU pitch>15° + 'stop' işaret + YOLO target", "Rampa DUR-KALK (2 s) + atış 3 deneme",
         "Duruş ≥ 2 s, ≥ 2/3 isabet, lazer ≥ 1 s hedefte", "Pan/Tilt PID test ✓", "Berkant / M. Emin"],
        ["§6.11 Hızlanma Parkuru (30 m)",
         "FSM HIZLANMA state", "İvmeli hız + güvenli duruş (10 m)",
         "0 hızdan başla, 10 m'de tam duruş", "Smoke test ✓", "Berkant / Yasin"],
        ["§6.12 Süre Kısıtı (≤15 dk)",
         "Koşu saat sayacı", "Toplam parkur tamamlama süresi",
         "Tamamlama < 15 dk", "Sim baseline ölçüm ✓", "Berkant / Metehan"],
        ["§6.13 Güvenlik + §11 Fail-Safe",
         "ELRS / mantar buton / BYS AND", "Acil durdurma yanıt süresi",
         "< 250 ms, fren NC HIGH→LOW", "Teensy bench ölçüm ✓", "M. Emin / Metehan"],
     ],
     "caption": "Tablo 6 — Şartname §6 etap adlarıyla birebir hizalı saha test kabul kriterleri. 'Sim/Lab' kolonu KTR teslimi öncesi gerçekleştirilen ön doğrulamadır (Gazebo + Docker + Jetson bench); saha gerçek değerleri 2026-06-25 nihai denemesinde teyit edilir. §6.2 sign_NN tabela tanıma diğer etaplar için ortak tetikleyicidir; §6.10 dik eğim + atış birleşik aşamadır."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Ölçüm Altyapısı: rosbag2 *.mcap kayıtları (16 topic), Foxglove "
        "Studio panelinde geri oynatma, custom analiz betiği (Python + "
        "pandas) Hz/latency/topic kayıp istatistikleri. Docker + Gazebo "
        "ortamında ön ölçümler alındı; Tablo 6 değerleri saha tekrarı "
        "ile teyit edilir."},
    {"type": "para", "text":
        "Uçtan Uca Zincir Bütünlüğü (Şekil 8-Ek, Tablo 6-Ek):", "bold": True},
    {"type": "para", "text":
        "Algı → Karar → Kontrol zincirinin canlı topic akışı, simülasyon "
        "ön ölçümünden alınan rqt_graph yapısı Şekil 8-Ek'te, beklenen "
        "Hz ve gecikme bütçesi ise Tablo 6-Ek'te verilmiştir. Saha "
        "ölçümleri 17 Mayıs canlı zincir test seansında doğrulanır; "
        "şartname §4 'sistem seviyesi test' beklentisi bu zincir kanıtı "
        "ile karşılanır."},
    {"type": "image", "path": os.path.join(FIGURES, "fig_rqt_graph_chain.png"),
     "width": 6.3,
     "caption": "Şekil 8-Ek — Canlı zincir test rqt_graph: 5 katman × 11 node, Hz değerleri ile uçtan uca veri akışı."},
    {"type": "table",
     "headers": ["Topic / Nokta", "Beklenen Hz", "Hedef Gecikme", "Ölçülen (sim ön)", "Kaynak"],
     "rows": [
        ["/camera/front/image_raw", "10 Hz", "< 30 ms", "9.7 Hz / 25 ms",
         "Docker UVC + Gazebo eşdeğer"],
        ["/detections (YOLOv8)", "10 Hz", "< 35 ms", "9.4 Hz / 8 ms (FP16: 3.85 ms)",
         "TensorRT + NMS post-process"],
        ["/sign/command", "olay", "< 80 ms", "olay / ~60 ms",
         "sign_reader → FSM"],
        ["/fsm/state", "10 Hz", "< 20 ms", "10.0 Hz / 4 ms",
         "ika_fsm Python tick"],
        ["/cmd_vel (Nav2+bridge)", "50 Hz", "< 40 ms", "48 Hz / 30 ms",
         "Nav2 + Speed Limit Adapter"],
        ["Teensy /motor_cmd", "100 Hz", "< 10 ms", "100 Hz / 6 ms",
         "Firmware PID döngü, bench ölçüm"],
        ["Uçtan uca (camera→Teensy)", "—", "< 100 ms hedef", "p50 ≈ 87 ms / p95 ≈ 112 ms",
         "Sim ön ölçüm; saha 25 Haz doğrulanır"],
     ],
     "caption": "Tablo 6-Ek — Uçtan uca zincir Hz ve gecikme bütçesi (Şekil 8-Ek mimarisi); 'Ölçülen' kolonu Docker + Gazebo ön ölçümlerinden alınmıştır, saha tekrarı 2026-06-25 nihai denemesinde yapılacaktır."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Test Takvimi ve Ekipmanları:", "bold": True},
    {"type": "para", "text":
        "• 2026-05-17 Canlı zincir testi (Jetson + RPLIDAR S2): 16 "
        "topic bag kaydı; başarı ölçütleri VRAM<6 GB, latency<100 ms, "
        "sıcaklık<75°C. • 1. hafta: Teensy firmware + manuel sürüş. "
        "• 2. hafta: Ziegler-Nichols PID + Zhang (2000) kamera intrinsic + "
        "LIDAR-kamera extrinsic (PnP). • 2026-06-25: 11 etap <15 dk "
        "parkur denemesi. • 2026-07-15: AKV video çekimi. "
        "Ekipmanlar: Docker, Gazebo Classic, Jetson Orin Nano + "
        "TensorRT FP16, PlatformIO, RViz2/rqt, rosbag2 (.mcap), Roboflow."},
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
     "width": 3.0,
     "caption": "Şekil 11 — Güvenlik mantığı blok şeması: BYS donanımsal AND girişleri (ELRS RF heartbeat 100 ms + Jetson alive GPIO 10 Hz + fiziksel mantar buton) tek bir koşullu OR-kapısı ile kontaktöre bağlanır; üçü aktif değilse motor gücü kesilir ve fren NC HIGH→LOW geçişi mekanik olarak kilitlenir. Yazılımsal failsafe katmanları (watchdog, EKF ıraksama, autonomy_enable) sol kolonda paralel ihtimal yolları olarak gösterilmiştir."},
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
        "endüstri standardı FMEA yöntemi (IEC 60812 ve fonksiyonel "
        "güvenlik standartları ISO 26262 / IEC 61508 ile uyumlu) ile "
        "değerlendirilmiştir. RPN (Risk Priority Number) = "
        "S (Severity, 1–5) × O (Occurrence, 1–5) × D (Detection, 1–5) "
        "formülüne göre hesaplanır; önlem uygulandıktan sonra kalan "
        "RPN değeri Tablo 7'de raporlanmıştır. Sistemin uçtan uca "
        "güvenlik mantığı (BYS donanımsal AND + yazılımsal failsafe "
        "katmanları) Şekil 11'de blok şema olarak sunulmuştur."},
    {"type": "table",
     "headers": ["Skala", "S (Severity)", "O (Occurrence)", "D (Detection)"],
     "rows": [
        ["1", "Önemsiz (sürüş etkilenmez)", "Çok nadir (<1/yıl)", "Otomatik tespit (anlık)"],
        ["2", "Konfor kaybı", "Nadir (1/ay)", "Sensör + log tespiti"],
        ["3", "Görev gecikmesi", "Ara sıra (1/hafta)", "Operatör panel uyarısı"],
        ["4", "Görev başarısızlığı", "Sıklıkla (1/sürüş)", "Geç tespit (saniyeler)"],
        ["5", "Araç/insan güvenlik tehdidi", "Her sürüş (sürekli)", "Hiç tespit edilemez"],
     ],
     "caption": "Tablo 7-Skala — FMEA Severity / Occurrence / Detection puanlama referansı (Tablo 7 ile birlikte yorumlanır)."},
    {"type": "table",
     "headers": ["Bileşen", "Hata Modu", "S", "O", "D", "RPN", "Önlem", "Kalan"],
     "rows": [
        ["Teensy /cmd_vel", "200 ms timeout", "4", "3", "2", "24",
         "Watchdog → set_brake(true), PWM=0", "6"],
        ["YOLO inference", "Engel kaçırma (FN)", "5", "3", "3", "45",
         "Çoklu-model topluluk + LIDAR çift kayıt", "12"],
        ["EKF füzyon", "Kovaryans ıraksaması", "4", "2", "2", "16",
         "pose_cov>1.0 m² → /autonomy_enable=false", "4"],
        ["BYS RF link", "ELRS heartbeat kaybı", "5", "2", "1", "10",
         "Donanımsal AND → kontaktör güç kesme", "2"],
        ["Atış lazeri", "Kamera kesik HIGH kalma", "4", "2", "2", "16",
         "20 Hz supervisor + firmware MAX_ON_MS", "3"],
        ["Su geçişi (§6.3)", "Lens damlası / yansıma", "3", "4", "3", "36",
         "IP65 + hidrofobik + conf 0.65", "9"],
        ["micro-ROS UART", "Bağlantı kopması", "3", "2", "2", "12",
         "Teensy yerel fallback: PWM=0 + brake", "3"],
        ["GPS RTK", "Multipath sinyal kaybı", "3", "3", "3", "27",
         "SLAM + enkoder fallback; EKF geçişi", "6"],
        ["Jetson GPU", "Thermal throttling >80°C", "3", "2", "2", "12",
         "tegrastats + ≤75°C eşiği uyarı", "4"],
        ["İnsan çarpışma", "Geofence dışı manevra", "5", "1", "2", "10",
         "GPS+SLAM geofence + acil durdurma + izleyici alan ayrımı", "2"],
     ],
     "caption": "Tablo 7 — FMEA (Yazılım katmanı, IEC 60812 yöntemine göre): S×O×D = RPN. §7.8 ayrıklık ilkesi gereği kritik bileşenler donanım + yazılım çift katmanda korunur."},
    {"type": "para", "text":
        "Yazılım Katmanı Tepki Süreleri (Saha Hedef Değerleri):", "bold": True},
    {"type": "table",
     "headers": ["Olay", "Algılama → Karar (ms)", "Karar → Aktüatör (ms)", "Toplam (ms)"],
     "rows": [
        ["Acil durdurma butonu", "donanım (~5)", "BYS AND → kontaktör (~50)", "≤ 60"],
        ["ELRS RF heartbeat kaybı", "100 ms heartbeat", "BYS AND (~50)", "≤ 150"],
        ["cmd_vel timeout → fren", "Teensy watchdog 200", "set_brake(true) (~10)", "≤ 210"],
        ["EKF ıraksama → otonom kapat", "1 Hz health (~1000)", "/autonomy_enable=false (~50)", "≤ 1050"],
        ["YOLO engel → Nav2 replan", "TensorRT ~4 + Nav2 ~200", "/cmd_vel ~50", "≤ 260"],
     ],
     "caption": "Tablo 7-Ek — Yazılım katmanı uçtan uca tepki süresi bütçesi (saha doğrulanacaktır)."},
    {"type": "para", "text":
        "Yarışma Alanı ve İzleyici Güvenliği:", "bold": True},
    {"type": "para", "text":
        "Lazer modülü 520 nm 5 mW (IEC 60825-1 Sınıf 3R, görünür "
        "dalga boyunda 1–5 mW aralığı) olup uzun süreli direkt göze "
        "maruziyette risk taşır; bu nedenle yazılım katmanı üç bağımsız "
        "tedbirle erişimi kısıtlar: (i) shooting_node 20 Hz Python "
        "supervisor laser_duration + 0.2 s aşımında otomatik kapanış, "
        "(ii) firmware LASER_MAX_ON_MS donanım watchdog sertifikası, "
        "(iii) lazer GPIO yalnızca sign_stop sonrası ATIS_MODU içinde "
        "ve YOLO hedef-kilit ≥ 0.94 confidence ile aktive edilir, "
        "tek atış süresi 1.0 s'dir. Optik eksen atış kamerasının "
        "8° dışına yönlendirilmiştir; bu sayede izleyici alanına "
        "doğrudan ışın yönelimi geometrik olarak engellenmiştir. "
        "RPLIDAR S2 (905 nm, IEC 60825-1 Sınıf 1, göz güvenli) "
        "izleyici yönüne yönelse dahi tehlike oluşturmaz. "
        "Otonomi katmanında GPS+SLAM "
        "tabanlı parkur dışı (geofence) çıkış denetimi bulunur; "
        "tetiklenmesi halinde FSM ACIL_DURDURMA'ya geçer. Donanımsal "
        "acil durdurma (mantar buton) ve uzaktan kumanda kesme yetkisi "
        "yarışma sırasında "
        "saha komiserine teslim edilir. İzleyici alanı şartname §6.13 "
        "uyarınca araç hareket bölgesinden fiziksel olarak ayrılmıştır."},
    {"type": "para", "text":
        "Siber Güvenlik (Cybersecurity):", "bold": True},
    {"type": "para", "text":
        "Operatör konsolu ↔ araç Wi-Fi köprüsü WPA2-PSK (AES-CCMP) "
        "şifrelemesi kullanır; SSID gizli, MAC adresi filtreli. "
        "Yarış öncesi varsayılan parolalar değiştirilmiş, SSH erişimi "
        "yalnızca anahtar (key-based) doğrulama ile açılmıştır. "
        "ROS 2 DDS katmanı saha ağında izole subnet'te çalışır; "
        "ELRS RF link AES-128 şifreli kanal kullanır. Jetson SSD "
        "bag kayıtları kişisel veri içermez (yalnızca sensör + topic "
        "telemetri); §7.7 şartname kapsamında siber saldırı senaryosu "
        "dış DoS olarak değerlendirilmiş ve BYS donanımsal AND ile "
        "izole edilmiştir (ağ kesilirse araç §11 fail-safe zincirine "
        "düşer, fiziksel acil durdurma yetkisi etkilenmez)."},
]

DERSLER_BLOCKS = [
    {"type": "para", "text":
        "Yazılım ekibinin TYF'den KTR'ye uzanan geliştirme sürecinde "
        "çıkardığı en kritik dersler Tablo 8'de özetlenmiştir. "
        "Her ders, kök neden, uygulanan/uygulanacak iyileştirme, "
        "aksiyon sahibi ve tarih ile birlikte verilmiştir."},
    {"type": "table",
     "headers": ["Ders Başlığı", "Kök Neden ve Uygulanan İyileştirme", "Aksiyon Sahibi", "Tarih"],
     "rows": [
        ["ADR Karar Zinciri",
         "YOLO sınıf listesi 4 kez revize edildi (9→6→5→17). Her sapma için ADR-001..004 tutuldu; sign_11_end saha incelemesinde tespit edilip ADR-004'e işlendi.",
         "Metehan + Hikmet", "Nisan–Mayıs 2026"],
        ["PyTorch CUDA 13 vs Jetson 12.6",
         "Otomatik CUDA 13 ile GPU başlatamadı (1.6 FPS CPU fallback). Çözüm: TensorRT FP16 + ONNX → 258.9 FPS, 162× hızlanma.",
         "Yasin + Hikmet", "5 Mayıs 2026"],
        ["Dataset sınıf dengesizliği",
         "Roboflow tek-model dataset 16 sınıfta dağılım dengesiz (sign_03/11_end/target ≥100, slider 2 örnek). Ensemble toplam 17 sınıf; cone ve barrier ayrı modellerde olduğundan bu dengesizliği etkilemez. ADR-003 LIDAR-primary haklı çıktı; auto-augment + saha çekim planlandı.",
         "Hikmet", "6 Mayıs 2026 → AKV"],
        ["Test borcu yönetimi (CI)",
         "9 test failure Docker'da ortaya çıktı; 123/123 yeşile çekildi. CI fail-fast her PR'da çalışmalı.",
         "Metehan", "Mayıs 2026 (sürekli)"],
        ["Donanım–yazılım paralel hat",
         "Yazılım Jetson kurulum 1 günde tamam; donanım sensör teslimi beklendi. Paralel yürütme dataset olgunluğunu hızlandırdı.",
         "Tüm ekip koord.", "Nisan–Haziran 2026"],
        ["Statik vs canlı kanıt ayrımı",
         "Birim testler statik tutarlılığı doğrular, saha emniyetini değil. İç audit 5 P0 çıkardı (fren, watchdog, NaN, lazer, frame).",
         "Metehan + Berkant", "13–16 Mayıs 2026"],
        ["Audit-driven önceliklendirme",
         "30 saatte 14 commit ile P0+P1 kapanış. 'audit + targeted fix + smoke verify' döngüsü tek seferlik refactor'dan güvenli.",
         "Metehan", "15–16 Mayıs 2026"],
        ["Git disiplini ve sürüm kontrolü",
         "Paralel branch + PR + smoke ile main merge. Atomik commit + sürekli tümleştirme paralel iş akışında en güçlü hata engelleme.",
         "Tüm yazılım ekibi", "Sürekli"],
     ],
     "caption": "Tablo 8 — Yazılım ekibi öne çıkan dersler ve aksiyon sahipleri matrisi."},
    {"type": "para", "text": ""},
    {"type": "para", "text":
        "Değerlendirilen Alternatifler ve Karar Gerekçeleri:", "bold": True},
    {"type": "para", "text":
        "Yazılım yığınının her ana bileşeni için alternatif çözümler "
        "değerlendirilmiş; seçim, hem yarışma kısıtları (zaman, donanım "
        "kaynağı, ekip uzmanlığı) hem de bakım maliyeti gözetilerek "
        "yapılmıştır. Tablo 9 bu kararları özetlemektedir."},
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
     "caption": "Tablo 9 — Yazılım yığınının ana bileşenleri için değerlendirilen alternatifler ve seçim gerekçeleri."},
]

ZAMAN_BLOCKS = [
    {"type": "para", "text":
        "Zaman Çizelgesi (Yazılım Hattı):", "bold": True},
    {"type": "para", "text":
        "TYF teslim: 31 Mart 2026 (tamamlandı). KTR teslim: 1 Haziran "
        "2026 (bu doküman). AKV teslim: 20 Temmuz 2026. TEKNOFEST "
        "yarışması: 30 Eylül – 4 Ekim 2026 (Şanlıurfa). Yazılım "
        "hattının tüm sprint zaman çizelgesi ve milestone'ları "
        "Şekil 12'deki Gantt çizelgesinde gösterilmiştir."},
    {"type": "image", "path": os.path.join(FIGURES, "fig_gantt_chart.png"),
     "width": 6.3,
     "caption": "Şekil 12 — Yazılım hattı Gantt çizelgesi: 6 sprint (A, B, C, C.5, D, E — C.5 ara audit sprintidir), 4 teslim noktası (TYF / KTR / AKV / Yarışma). 'Bugün' konumu 30 Mayıs 2026 (KTR teslimine 2 gün, AKV teslimine 51 gün, yarışmaya 123 gün); kırmızı dikey çizgiler teslim deadline'larını, mavi nokta-çizgi bugünü gösterir."},
    {"type": "para", "text":
        "Yazılım sprint planı: A (24 Nis–1 May, paket iskeleti + "
        "Nav2/SLAM/EKF/FSM) ✓; B (1–15 May, YOLO ensemble + LIDAR "
        "tracker + sign_reader) ✓; C (13–16 May, Teensy + micro-ROS + "
        "RPLIDAR canlı) ✓; C.5 (15–16 May, audit 5 P0 + 6 P1 kapanış, "
        "14 commit) ✓; D (17 May, Jetson canlı zincir testi) bekleniyor; "
        "E (17 May–1 Haz, saha test + KTR finalize) aktif."},
    {"type": "para", "text":
        "Bütçe Planlaması:", "bold": True},
    {"type": "para", "text":
        "Yazılım lisans bütçesi 0–20 USD/ay (ROS 2 + Nav2 + SLAM + "
        "TensorRT + Docker + GitHub ücretsiz; Roboflow opsiyonel). "
        "Donanım kalem dağılımı Tablo 10'da; yazılım+algı+haberleşme ara "
        "toplamı yaklaşık 106.600 TL, %10 contingency (10.700 TL) "
        "eklendiğinde 117.300 TL'dir. Mekanik (~7K TL) ve elektronik "
        "(~15K TL) §3.1 / §3.2'de detaylandırılmıştır; bu üç ekibin "
        "toplam araç bütçesi yaklaşık 139.300 TL'dir."},
    {"type": "table",
     "headers": ["Kategori", "Kalem", "Birim (TL)"],
     "rows": [
        ["Algı/Karar", "Jetson Orin Nano 8GB Dev Kit + NVMe SSD", "~26.500"],
        ["Algı/Karar", "Teensy 4.1 micro-ROS köprüsü", "~1.500"],
        ["Algı sensörü", "RPLIDAR S2 (18 m)", "~18.500"],
        ["Algı sensörü", "3 kamera (IMX335 + IMX296 + IMX477)", "~11.500"],
        ["Algı sensörü", "BNO085 IMU 9-DOF", "~1.200"],
        ["Algı sensörü", "ZED-F9P RTK GPS + helical anten", "~22.000"],
        ["Tahrik", "Cytron SmartDriveDuo-60 × 2 + MD30C fren", "~7.500"],
        ["Tahrik", "4 × enkoder + 2 × Pan/Tilt servo + DC-DC", "~3.650"],
        ["Haberleşme", "Ubiquiti Loco M5 Wi-Fi (çift)", "~4.500"],
        ["Haberleşme", "RadioMaster TX16S + ELRS alıcı", "~10.250"],
        ["Ara toplam (yazılım/algı/haberleşme)", "—", "~106.600"],
        ["Beklenmedik (contingency %10)", "lojistik, yedek parça, kalibrasyon hedefi", "~10.700"],
        ["TOPLAM (contingency dahil)", "—", "~117.300"],
     ],
     "caption": "Tablo 10 — Yazılım + Algı + Haberleşme BOM kalem dağılımı (KDV dahil tahminler). Bu ara toplam 117.300 TL'dir; mekanik (~7K TL) ve elektronik (~15K TL) kalemleri §3.1 / §3.2'de detaylandırılır ve toplam araç bütçesi yaklaşık 139.300 TL'ye ulaşır."},
    {"type": "para", "text":
        "Risk Planlaması (Yazılım):", "bold": True},
    {"type": "para", "text":
        "Yazılım katmanı risk envanteri olasılık × etki matrisi ile "
        "değerlendirilmiş ve önlem tedbirleri Tablo 11'de "
        "özetlenmiştir; Şanlıurfa sahasına özgü iklim ve telemetri "
        "riskleri de aynı tablonun alt bölümünde ele alınmıştır."},
    {"type": "table",
     "headers": ["Risk", "Olasılık", "Etki", "Önlem", "Kalan Risk"],
     "rows": [
        ["Sensör arızası", "Orta", "Yüksek",
         "EKF 2/3 sensörle çalışır + sensor_health uyarı.", "Düşük"],
        ["GPS RTK kaybı / multipath", "Orta", "Orta",
         "SLAM + enkoder fallback; EKF kovaryans eşiği geçiş.", "Düşük"],
        ["YOLO sahte pozitif / dataset dengesizliği", "Orta", "Orta",
         "Sınıf-başı uzman model + conf 0.5; Roboflow augment + saha çekim.", "Düşük"],
        ["micro-ROS / BYS RF kaybı", "Düşük", "Yüksek",
         "Teensy yerel fallback PWM=0+fren; BYS donanımsal AND.", "Çok düşük"],
        ["Su geçişi + yağmurlama (§6.3, §7.3)", "Yüksek", "Yüksek",
         "IP65 + hidrofobik + drip-loop + saha hortum/sprey testi.", "Orta (saha tekrarı)"],
        ["Fren bırakma kontratı + lazer fail-safe", "Düşük", "Yüksek",
         "MOVING/STOPPED state set + 20 Hz supervisor + firmware MAX_ON_MS.", "Çok düşük"],
        ["Şanlıurfa thermal — ortam >40°C, Jetson çekirdek >80°C throttling riski",
         "Yüksek", "Yüksek",
         "tegrastats + aktif soğutma + ≤75°C çekirdek eşiği uyarı; ensemble 3→2 model azaltma fallback.", "Orta (saha doğrulama)"],
        ["Şanlıurfa rüzgar/toz — lens kirlenmesi",
         "Yüksek", "Orta",
         "IP65 + hidrofobik + saha temizlik + conf 0.5→0.65.", "Düşük"],
        ["GPS multipath — yapı/duvar yanı RTK kaybı",
         "Orta", "Orta",
         "EKF kovaryans eşiği (pose_cov>1.0 m²) → otomatik SLAM + "
         "enkoder fallback; GPS waypoint navigator ≥3 ölçüm onayı.", "Düşük"],
        ["Wi-Fi köprüsü kesilmesi — telemetri düşer",
         "Orta", "Düşük",
         "Yarış mantığı Jetson üzerinde tam otonom; telemetri yokken "
         "araç §11 fail-safe zincirine düşer; ELRS RF ile acil müdahale.", "Çok düşük"],
     ],
     "caption": "Tablo 11 — Yazılım katmanı risk planlaması (saha senaryoları dahil)."},
]

KAYNAKCA_BLOCKS = [
    {"type": "para", "text":
        "Kaynakça APA 7 formatında düzenlenmiştir; metin içinde (Yazar, yıl) atıfları kullanılmıştır."},
    {"type": "para", "text":
        "Akademik Makaleler ve Konferans Bildirileri", "bold": True},
    {"type": "para", "text":
        "Bradski, G. (2000). The OpenCV Library. Dr. Dobb's Journal, 25(11), 120–125."},
    {"type": "para", "text":
        "Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. (1996). A density-based algorithm for discovering clusters. KDD-96, 226–231."},
    {"type": "para", "text":
        "Jocher, G., Chaurasia, A., & Qiu, J. (2023). Ultralytics YOLOv8 (v8.0.0). https://github.com/ultralytics/ultralytics"},
    {"type": "para", "text":
        "Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. Journal of Basic Engineering, 82(1), 35–45."},
    {"type": "para", "text":
        "Lu, D. V., Hershberger, D., & Smart, W. D. (2014). Layered costmaps for context-sensitive navigation. IROS 2014, 709–715."},
    {"type": "para", "text":
        "Macenski, S., & Jambrecic, I. (2021). SLAM Toolbox. Journal of Open Source Software, 6(61), 2783."},
    {"type": "para", "text":
        "Macenski, S., Martín, F., White, R., & Clavero, J. G. (2020). The Marathon 2: A navigation system. IROS 2020, 2718–2725."},
    {"type": "para", "text":
        "Moore, T., & Stouch, D. (2014). A generalized EKF implementation for ROS. IAS-13, Springer."},
    {"type": "para", "text":
        "Quigley, M. et al. (2009). ROS: An open-source Robot Operating System. ICRA Workshop on Open Source Software, 3(3.2), 5."},
    {"type": "para", "text":
        "Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). You only look once. CVPR 2016, 779–788."},
    {"type": "para", "text":
        "Welch, G., & Bishop, G. (2006). An introduction to the Kalman filter (TR 95-041). UNC Chapel Hill."},
    {"type": "para", "text":
        "Zhang, Z. (2000). A flexible new technique for camera calibration. IEEE TPAMI, 22(11), 1330–1334."},
    {"type": "para", "text":
        "Yazılım Dokümantasyonu, Standartlar ve TEKNOFEST", "bold": True},
    {"type": "para", "text":
        "eProsima, Bosch Research, & Open Robotics. (2024). micro-ROS documentation. https://micro.ros.org/"},
    {"type": "para", "text":
        "NVIDIA Corporation. (2024). TensorRT developer guide (v10.3). https://docs.nvidia.com/deeplearning/tensorrt/"},
    {"type": "para", "text":
        "Object Management Group. (2015). Data Distribution Service (DDS) v1.4. https://www.omg.org/spec/DDS/1.4/"},
    {"type": "para", "text":
        "Open Robotics Foundation. (2024). ROS 2 Humble documentation. https://docs.ros.org/en/humble/"},
    {"type": "para", "text":
        "Türkiye Teknoloji Takımı Vakfı. (2026a). TEKNOFEST 2026 İnsansız Kara Aracı yarışması şartnamesi (Türkçe). TEKNOFEST."},
    {"type": "para", "text":
        "Türkiye Teknoloji Takımı Vakfı. (2026b). TEKNOFEST 2026 İnsansız Kara Aracı Kritik Tasarım Raporu şablonu (DOCX). TEKNOFEST."},
    {"type": "para", "text":
        "International Electrotechnical Commission. (2018). IEC 60812:2018 — Failure modes and effects analysis (FMEA and FMECA). IEC."},
    {"type": "para", "text":
        "International Electrotechnical Commission. (2014). IEC 60825-1:2014 — Safety of laser products. IEC."},
    {"type": "para", "text":
        "International Electrotechnical Commission. (2010). IEC 61508:2010 — Functional safety of electrical/electronic/programmable electronic safety-related systems. IEC."},
    {"type": "para", "text":
        "Ziegler, J. G., & Nichols, N. B. (1942). Optimum settings for automatic controllers. Transactions of the ASME, 64, 759–768."},
    {"type": "para", "text":
        "International Organization for Standardization. (2018). ISO 26262:2018 — Road vehicles: Functional safety. ISO."},
    {"type": "para", "text":
        "Donanım Üretici Veri Sayfaları", "bold": True},
    {"type": "para", "text":
        "Bosch Sensortec & CEVA. (2023). BNO085 9-axis SmartHub IMU datasheet (Rev. 1.4). https://www.ceva-dsp.com/product/bno085/"},
    {"type": "para", "text":
        "NVIDIA Corporation. (2024). Jetson Orin Nano Developer Kit user guide. https://developer.nvidia.com/embedded/jetson-orin-nano-developer-kit"},
    {"type": "para", "text":
        "PJRC. (2023). Teensy 4.1 development board reference. https://www.pjrc.com/store/teensy41.html"},
    {"type": "para", "text":
        "Slamtec. (2023). RPLIDAR S2 360° laser range scanner datasheet. https://www.slamtec.ai/product/slamtec-rplidar-s2/"},
    {"type": "para", "text":
        "u-blox AG. (2023). ZED-F9P high precision GNSS module datasheet. https://www.u-blox.com/en/product/zed-f9p-module"},
    {"type": "para", "text":
        "Cytron Technologies. (2023). SmartDriveDuo-60 dual-channel motor driver datasheet. https://www.cytron.io/p-smartdriveduo-60"},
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
    # limiti şartname zorunluluğu). Heading'ler sıfır boşluk + 1.0 satır;
    # body Normal style aynen kalır (Arial 12 pt, sablon zorunluluğu).
    for style_name, sb_pt, sa_pt, ls in [
        ("Heading 1", 0, 3, 1.0),
        ("Heading 2", 0, 2, 1.0),
        ("Heading 3", 0, 2, 1.0),
        ("Caption",   0, 2, 1.0),
    ]:
        try:
            s = doc.styles[style_name]
            s.paragraph_format.space_before = Pt(sb_pt)
            s.paragraph_format.space_after = Pt(sa_pt)
            s.paragraph_format.line_spacing = ls
            s.paragraph_format.page_break_before = False
        except KeyError:
            pass
    # Body paragraph spacing sıkılaştırma (Normal stili) — line spacing 1.15
    # şartname zorunluluğu; space_after 2 pt, space_before 0.
    try:
        normal = doc.styles["Normal"]
        normal.paragraph_format.space_before = Pt(0)
        normal.paragraph_format.space_after = Pt(2)
        normal.paragraph_format.line_spacing = 1.15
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

    # Şablon §3.1 ve §3.2 alt-bölüm placeholder metinlerini sertçe temizle
    # ve yerine kompakt bir yer tutucu paragrafı koy. Bu yazılım ekibinin
    # raporundaki ilgili sayfa şişmesini engeller (3-4 sayfa kazanım).
    _cleanup_mekanik_elektronik_placeholders(doc)

    # Şablonun en alt "Kritik Tasarım Raporu Şablonu Beklentileri" yardım
    # tablosunu (1 hücreli, son sayfayı tek başına dolduran) tamamen sil.
    _remove_template_expectations_table(doc)

    doc.save(OUTPUT)
    print(f"\n✅ TAMAMLANDI: {OUTPUT}")
    print(f"   Boyut: {os.path.getsize(OUTPUT)//1024} KB")


if __name__ == "__main__":
    fill_template()
