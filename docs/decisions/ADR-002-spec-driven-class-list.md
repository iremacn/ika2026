# ADR-002: Şartname Sadık Sınıf Listesi (6 sınıf)

> **REVİZE EDİLDİ — 2026-05-02**: ADR-004 ile değiştirildi.
> Hikmet'in eğittiği 3-modelli ensemble (`cone_best.pt` + `barrier_best.pt` + `best-3.pt`) toplam **17 sınıf** sağlıyor:
> - Etap tabelaları **ayrı sınıflar** olarak eğitildi (`sign_01..sign_11`) — OCR pipeline gereksiz, doğrudan etap algılanır.
> - `sign_11_end` (etap 11 bitiş, üzeri kırmızı çizgili) = **yarış sonu tetikleyici**. Şartname §6.2 + Şekil-1'de "etap girişi" + "etap bitişi" tabela ayrımı teyit edildi.
> - `slider` (§6.8 kayar engel) kamera modelinde de var — ADR-003 LIDAR-only kararı **çift kayıt** olarak gevşetildi (a şıkkı).
>
> Bu ADR'nin "6 sınıf" sınırı geçersizdir; sınıf gerekçeleri ve şartname referansları (özellikle §6.2 stage_sign mantığı, §6.10 stop_sign, §6.8 slider) aşağıda referans olarak korunur.

**Durum**: Superseded by ADR-004 (2026-05-02). Orijinal kabul: 2026-04-23.
**Tarih**: 2026-04-23
**Karar veren**: Metehan (takım lideri)
**Bağlam**: Sprint B dataset eğitimi başlangıcı
**Üst-üste**: ADR-001 (tek model kararı korunur)

> **Revizyon tarihçesi (2026-04-23, iki aşama)**:
> 1. **İlk yazım (9 → 7)**: `speed_sign`, `direction_sign`, `ramp_sign` çıkarıldı (şartnamede yok). İlk taslakta `stop_sign` de çıkarılmıştı (6 sınıf); Şekil-1 ve §6.10 satır 814-815 yeniden incelenince etap 8 ve 10'da kırmızı yuvarlak "stop" işaretleri tespit edildi → `stop_sign` geri eklendi (7 sınıf).
> 2. **İkinci revizyon (7 → 6, aynı gün akşam)**: `person` çıkarıldı. Şartname §6 nesne envanterinde (6.1-6.12) insan tespiti yok; §6.13 "yarışacağı alan izleyicilerden kısmen izole" + §6.15 "takım üyesi ve danışmanı haricinde kimse bulunamayacaktır" + §7.8 acil durdurma butonu zorunluluğu → parkurda insan senaryosu şartname kapsamı dışı. Emniyet zaten 4 katmanlı (LIDAR <1m fren + watchdog fail-safe + acil durdurma butonu + BYS heartbeat). Kullanıcı onayı ile 6 sınıfa indirildi.

## Bağlam

ADR-001 tek YOLOv8 modeli + 9 sınıf kararıydı. 9 sınıf listesi `IKA_VeriSeti_Rehber.pdf`
ve `IKA_Algoritma_Listesi.pdf` (ekibimizin yorumları) referans alınarak hazırlandı.

Dataset toplama hazırlığı sırasında şartname (`2026_İnsansız_Kara_Aracı_Türkçe_Şartname.pdf`)
§6 ve Şekil-1 yeniden incelendi. **Sonuç**: 9 sınıflı liste ile şartname gerçeği farklı.

## Karar

Sınıf listesi şartname §6 nesne envanteri + Şekil-1 parkur görseli ile **birebir** hizalanır. **9 → 6 sınıf** (iki aşamada: önce 9→7, sonra 7→6).

```yaml
nc: 6
names:
  0: cone              # §6.7
  1: stage_sign        # §6.2 - OCR ile 1-11 numara okunur
  2: stop_sign         # §6.10 + Şekil-1 - rampa girişlerinde (etap 8, 10)
  3: target            # §6.9
  4: barrier           # §6.1
  5: moving_obstacle   # §6.8
```

## Çıkarılan Sınıflar (gerekçe)

| Sınıf | Şartname referansı | Karar |
|-------|---------------------|-------|
| `speed_sign` | YOK. §6.11 etap 11 = "hızlanma parkuru" (30m sıfırdan ivme). Hız tabelası bahsi yok, Şekil-1'de görünmüyor. | **Çıkarıldı** |
| `direction_sign` | YOK. Şartname'de yön tabelası tanımı yok, Şekil-1'de görünmüyor. | **Çıkarıldı** |
| `ramp_sign` | YOK. Rampa fiziksel olarak görünür. Ayrı uyarı tabelası Şekil-1'de yok. | **Çıkarıldı**. IMU pitch>15° ile algılanır. |
| `person` | YOK. §6 nesne envanterinde insan tespiti yok. §6.13 "izleyicilerden kısmen izole", §6.15 "takım üyesi/danışman haricinde kimse bulunamayacaktır". Güvenlik §7.8'deki hardware (acil durdurma butonu, haberleşme kesintisi fren, BMS) ile sağlanıyor. | **Çıkarıldı** (7→6 revizyonu). Emniyet 4 katmanlı: LIDAR <1m fren + watchdog + acil buton + BYS heartbeat. |

## Korunan/Yeniden Eklenen Sınıflar

### `stop_sign` — YENİ gerekçe (ilk ADR'da çıkarılmıştı)

Şartname §6.10 satır 814-815 (birebir alıntı):
> "Dik eğim aşamasında rampa çıkılırken ve inilirken rampa üzerindeki işaretli yerlerde (**'stop' ifadeleri ile gösterilmiştir**) araç tamamen durdurulacak, en az 2 s beklendikten sonra harekete devam ettirilecektir."

**Şekil-1 kuşbakışı parkur görseli** (`/tmp/sartname_images/img-029.png` incelemesi):
- Etap 8 başında kırmızı yuvarlak içinde "stop" yazısı
- Etap 10 başında kırmızı yuvarlak içinde "stop" yazısı (etap 9 = atış bölgesi, iki dik eğim arasında)

Yani "stop ifadeleri" = **yazılı/görsel STOP tabelası**, yalnızca zemin işareti değil.

### `stage_sign` — Şartname §6.2 birebir

Satır 735-737:
> "Parkur kenarında her aşamayı belirtmek üzere Şekil-3'e benzer, yazı tipi olarak 'Arial Black' kullanan, **dış çapı 60 cm olan tabelalar** bulunacaktır. Otonom görevlerde yarışmacılar **bu tabelaları tanıyarak ilgili parkura geldiklerini algılayacaktır.**"

**Şekil-2 örnek görseli** (`/tmp/sartname_images/img-032.png`): Kırmızı yuvarlak çerçeve + siyah Arial Black büyük "8" sayısı.

**Pipeline**: YOLO stage_sign tespit → bbox crop → OCR (Tesseract `--psm 10` veya 11-sınıflı küçük CNN) → `/fsm/current_stage`.

## GÖRSEL AYIRT ETME — KRİTİK

**`stage_sign` ve `stop_sign` görsel olarak benzer**: ikisi de kırmızı yuvarlak çerçeveli.

| Özellik | stage_sign | stop_sign |
|---------|------------|-----------|
| Çerçeve | Kırmızı yuvarlak, 60 cm | Kırmızı yuvarlak, muhtemelen daha küçük |
| İçerik | Büyük Arial Black **SAYI** (1-11) | Küçük **"stop" YAZISI** |
| Konum | Her etap başında (parkur kenarı) | Sadece etap 8, 10 (rampa üstü/girişi) |

**Roboflow etiketlemede dikkat**:
1. İki sınıfı karıştırma — hem yüksek bbox precision, hem doğru class label lazım
2. Yakın mesafede hem "stop" hem stage numarası görünebilir → ikisini de etiketle
3. Numaralar içinde "10, 11" iki hane — küçük bbox'ta OCR zor, mesafe/çözünürlük testi yap

## Sınıf Hedef Örnek Sayıları

| ID | Sınıf | Hedef | Kaynak |
|----|-------|-------|--------|
| 0 | cone | 600+ | FSOCO public + 536 HEIC |
| 1 | stage_sign | **800+** | Custom çekim: 11 sayı × A3 print × 5 mesafe × 4 açı × 3 ışık (~660) + augment |
| 2 | stop_sign | **400+** | Custom çekim: "stop" yazılı kırmızı yuvarlak print × 5 mesafe × 4 açı (yuvarlak şekil, sekizgen değil) |
| 3 | target | 800+ | Custom A3 hedef seansı |
| 4 | barrier | 200+ | 536 HEIC içinde + 100 ek çekim |
| 5 | moving_obstacle | 400+ | Custom video frame extract |

**Toplam**: ~3200 görsel (7-sınıflı planda ~3500 idi; person çıkarılınca 300 azaldı, 9-sınıflı ilk planda ~3800).

## DUR-KALK Mantığı (ÇİFT TETİK)

```python
# src/ika_fsm/state_machine.py - pseudo
# Etap 8 veya 10 içindeyken çift tetik:

if current_stage in (8, 10):
    stop_detected_yolo  = 'stop_sign' in recent_detections
    ramp_detected_imu   = imu_pitch_abs > 15.0
    position_near_stop  = abs(odom.distance - expected_stop_pos) < 1.0

    # Herhangi 2 kaynak doğrularsa DUR
    confidence = sum([stop_detected_yolo, ramp_detected_imu, position_near_stop])
    if confidence >= 2:
        apply_brake()
        wait(2.0)
        release_brake()
```

**Avantaj**: Tek kaynak arıza ihtimali sıfırlanır (YOLO kaçırırsa IMU yakalar, IMU titrerse YOLO teyit eder).

## Sonuçlar

**Pozitif**
- Her sınıf şartname satır numarası + Şekil referansıyla savunulabilir
- 3 gereksiz sınıf düştü (speed/direction/ramp_sign) → dataset yükü azaldı
- Stage_sign eklendi (şartname zorunlu, önceki listede atlanmıştı)
- DUR-KALK çift tetik (YOLO + IMU + odom) güvenilirliği artırıyor
- Daha az sınıf = sınıf başına daha fazla örnek = **mAP daha yüksek**

**Negatif / risk**
1. **TYF tutarsızlığı**: TYF (31 Mart) 9 sınıf vaat etti, şimdi 6.
   → **Azaltma**: KTR §5'te açıklama notu, "şartname §6 nesne envanteri ile birebir uyum için revize; person sınıfı §7.8 hardware güvenlik donanımı ile karşılandığı için çıkarıldı".
2. **stage_sign + stop_sign görsel benzerliği** → YOLO karıştırabilir.
   → **Azaltma**: Etiketleme kalite kuralı + confusion matrix analizi + gerekirse post-processing (stage_sign bbox'ta sayı OCR çıkıyorsa stage_sign, çıkmıyorsa stop_sign).
3. **stop_sign için public data az** (Türkiye'de kırmızı yuvarlak + "stop" yazılı standart trafik tabelası yok, 8'li DUR var).
   → **Azaltma**: Custom çekim ağırlıklı, A4 print + Şekil-1'den türetilmiş sentetik.
4. **Hakem heyeti sürpriz tabela koyabilir**.
   → **Azaltma**: Mimari modüler, yeni sınıf eklemek ~1 günde yapılabilir.

## Alternatifler (reddedildi)

- **9 sınıfı koru (TYF sadık)**: TYF uyumlu kalır ama 3 sınıf (speed/direction/ramp) için boşa veri toplama riski + dataset dengesizliği artar. Reddedildi.
- **6 sınıf (stop_sign çıkarılmış ilk ADR-002)**: Şartname Şekil-1 gerçeği ile uyumsuz (farklı 6 sınıf listesi idi). **Aynı gün revize edildi** (7'ye çıkıldı, sonra person çıkarılarak tekrar 6'ya düşüldü ama farklı 6).
- **7 sınıf (person korunmuş)**: Otonom araç best-practice diye eklenmişti. Şartnamede zorunluluk yok, parkur §6.13+6.15 ile izole, §7.8 hardware güvenlik (acil durdurma + BYS) yeterli. LIDAR + watchdog ile insan da obstacle layer'da yakalanır. Reddedildi (7→6).
- **stop_sign için sadece IMU+odom (dataset'te yok)**: Şartname "stop ifadeleri ile gösterilmiştir" açıkça yazılı tabela diyor, görmezden gelmek juri savunmasında zayıf. Reddedildi.

## Bağlı dökümanlar

- `datasets/ika_dataset.yaml` — 6 sınıf
- `docs/decisions/ADR-001-single-yolo-model.md` — tek model
- `src/ika_perception/sign_reader.py` — stage_sign OCR + stop_sign template match
- `src/ika_fsm/state_machine.py` — DUR-KALK çift tetik (YOLO + IMU + odom)
- KTR §5 "Algoritma Tasarımı" — bu ADR'a referans
- Şekil-1 (parkur kuşbakışı) — şartname sayfa 12, `img-029.png`
- Şekil-2 (aşama tabelası örneği) — şartname sayfa 13, `img-032.png`
