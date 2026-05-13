# ADR-001: Tek YOLOv8 Modeli, Etap Başına Ayrı Model Değil

**Durum**: Kabul edildi
**Tarih**: 2026-04-23
**Karar veren**: Metehan (takım lideri), Hikmet (perception sorumlu)
**Bağlam**: KTR'ye 39 gün, Sprint B dataset eğitimi başlangıcı

> **NOT (2026-04-23 revize, iki aşama)**: Sınıf sayısı bu ADR yazıldıktan kısa
> süre sonra ADR-002 (`docs/decisions/ADR-002-spec-driven-class-list.md`) ile
> **9 → 7** sınıfa indirildi (speed/direction/ramp_sign çıkarıldı), ardından
> aynı gün **7 → 6** revize edildi (person çıkarıldı — şartname §6 nesne
> envanterinde yok, §7.8 hardware güvenlik donanımı zaten mevcut). Bu
> dokümanın "tek model" ve "etap başına model değil" kararı **geçerlidir**.
> Sınıf listesi ve hedef örnek sayıları için **ADR-002 otorite**dir; bu
> dokümandaki sınıf bölümleri tarihsel referans olarak kalır.

## Bağlam

IKA 2026 parkurunda 11 etap, her biri farklı nesneler tespit ediyor:
cone (etap 5), ramp_sign + stop_sign (etap 8), target (etap 9),
speed_sign + direction_sign (etap 11), moving_obstacle (etap 6), vb.

Algılama mimarisi için iki seçenek tartışıldı:

**A) Tek YOLO modeli, 9 sınıf** — her frame'de tüm sınıfları tespit et, FSM mevcut etaba göre filtrele
**B) Etap başına ayrı model** — etap değişince model swap

## Karar

**A seçildi**: Tek YOLOv8 nano modeli, 9 sınıf, `datasets/ika_dataset.yaml` tanımı.

## Gerekçe

### 1. Donanım kısıtları (bağlayıcı)

| Konu | Tek model (A) | 11 ayrı model (B) |
|------|---------------|-------------------|
| Jetson Orin Nano VRAM (8 GB) | ~400 MB TensorRT engine | ~4 GB, **sığmaz** |
| Model swap süresi | yok | 2-3 sn donma/etap |
| FPS | ~20 (tek inference) | 20 ama 2-3 sn gap |

### 2. TYF taahhüdü (geri dönüş yok)

`IKA_TYF_Yazilim_Taslak.pdf` (31 Mart 2026 teslim edildi) §3.2'de **9 sınıflı tek model** yazıyor.
`IKA_VeriSeti_Rehber.pdf` sec.2 ve `IKA_Algoritma_Listesi.pdf` YOLOv8 satırı aynı listeyi destekliyor.

### 3. Dataset boyutu (istatistiksel gerekçe)

Elimizde 536 HEIC foto + public dataset tamamlayıcı. Tek modele bölünürse sınıf başına ~200-800 örnek,
YOLOv8n için yeterli. 11 modele bölünürse sınıf başına 50 altı — generalization çöker.

### 4. Senaryo gerçekliği

Şartname parkurunda etaplar arası geçiş keskin değil: koni alanından çıkarken bir sonraki tabela
zaten görüş alanında. Model swap yapılsa o anda tabela kaçırılır.

### 5. Bakım maliyeti

Tek model = tek `best.pt`, tek TensorRT engine, tek validation metriği.
11 model = versiyon yönetimi, hangi etap hangi model, ayrı CI/CD dalları.

## Sınıf başına hedef örnek sayıları

Dataset dengesizliğini önlemek için sınıf kritikliğine göre farklı hedefler:

| ID | Sınıf | Hedef | Neden |
|----|-------|-------|-------|
| 0 | cone | 600+ | En çok karşılaşılan, false negative kabul edilemez |
| 1 | stop_sign | 500+ | Yanlış pozitif = yanlış duruş, yüksek precision lazım |
| 2 | speed_sign | 300+ | Hız limiti |
| 3 | direction_sign | 300+ | Yön tabelası |
| 4 | target | 800+ | Atış kritik, mesafe (10/15/20m) + açı + ışık varyasyonu |
| 5 | barrier | 200+ | Bariyer, LIDAR'la da yedekleniyor |
| 6 | moving_obstacle | 400+ | LIDAR füzyon için class doğru olmalı |
| 7 | ramp_sign | 200+ | IMU pitch ile çift tetik (ADR-005) |
| 8 | person | 300+ | Her etapta aktif, emniyet freni |

**Başarı metriği**: mAP@0.5 ortalama ≥ %75, her sınıf ≥ %60, `target` + `cone` ≥ %80.

## FSM filtreleme mimarisi

YOLO her frame'de 9 sınıfı tespit eder. `ika_fsm/state_machine.py` mevcut etaba göre filtreler:

```python
RELEVANT_CLASSES = {
    "KONI":   [0],           # cone
    "TABELA": [1, 2, 3, 7],  # stop/speed/direction/ramp signs
    "ATIS":   [4],           # target
    "RAMPA":  [7],           # ramp_sign + IMU pitch çift tetik
}
# person (8) HER ZAMAN aktif -- emniyet freni
```

## Sonuçlar

**Pozitif**
- VRAM içinde kalıyor, FPS >15 hedef tutuyor
- Etap geçişinde kesinti yok
- Tek dataset = daha az etiketleme işçiliği
- TYF vaadiyle uyumlu

**Negatif / risk**
- Bazı sınıflar az örnekle kalırsa (ramp_sign, moving_obstacle) mAP çöker
  → Azaltma: hedef sayılar ve `audit_classes.py` ile takip
- Tek model regresyon olursa tüm etaplar etkilenir
  → Azaltma: her yeni `best.pt` için `scripts/benchmark_inference.py` + saha test

## Alternatifler (reddedildi)

- **B) Etap başına model**: Yukarıdaki gerekçelerle VRAM ve dataset açısından infizible
- **C) YOLO + ayrı küçük target modeli**: Atış için ek precision isteniyor ama bu cascade ile
  (ADR-003 Aim Refinement) çözüldü, ayrı model gereksiz

## Bağlı dökümanlar

- `datasets/ika_dataset.yaml` — sınıf tanımları
- `datasets/README.md` — pipeline adımları
- `docs/decisions/ADR-003-aim-cascade.md` (yazılacak) — atış için 2-aşamalı cascade
- `docs/decisions/ADR-005-ramp-dual-trigger.md` (yazılacak) — ramp_sign + IMU çift tetik
- KTR §5 "Algoritma Tasarımı" → bu ADR'a referans
