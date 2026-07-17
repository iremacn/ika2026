# Sim'de YOLO Zinciri — Üç Seviyeli Plan (2026-07-08)

> **Bağlam:** "Simülasyonda YOLO da koşmalı mı?" tartışmasının (Yasin ↔
> Metehan, 8 Temmuz) çözümü. İki taraf farklı katmanlarda haklı:
> sim'de YOLO **doğruluğu** ölçülmez (domain farkı: ışık/gölge/texture) —
> ama mock perception `yolo_detector`'ı bypass ettiği için **entegrasyon**
> (model yükleme, sınıf eşleme, QoS, Hz, costmap beslemesi) sim'de hiç test
> edilmiyordu. Kanıt: `cone_best.pt`'nin iç sınıf adı `'Cone'` olduğu için
> koni tespiti aylardır tamamen ölüydü ve mock'lu sim bunu asla
> yakalayamazdı (2026-07-08 denetiminde bulundu, normalizasyonla düzeltildi).
>
> İlke: **sim'de doğruluk değil entegrasyon kanıtlanır; doğruluk kanıtı
> yalnız gerçek araç + sahadır.**

> **DURUM GÜNCELLEMESİ (2026-07-16): BU PLAN BÜYÜK ÖLÇÜDE AŞILDI.**
> Seviye 1 (pipeline smoke) yapıldı ve ÖTESİNE geçildi: `mock_perception` +
> `mock_objects_*.yaml` KALDIRILDI; sim'de algı TAMAMEN gerçek YOLO'ya
> devredildi. `autonomous_parkur.launch.py run_fsm:=true run_yolo:=true` →
> yolo_detector + sign_reader + cone_lidar_marker FSM'i ve Nav2'yi DOĞRUDAN
> besler (artık `_yolo` gözlem kanalı / mock besleme YOK). Etap tabelaları +
> atış hedefi ana parkur MESH'ine gömülü fiziksel objelerdir; araç parkuru
> gerçek YOLO ile tamamlar (koni + tabela + hedef). Yalnız ATIŞ `mock_shoot`
> ile simüle. NOT: cone_best modelinin iç sınıf adı `'Duba'`dır ('Cone' değil);
> yolo_detector `duba→cone` eşlemesiyle düzeltir. Seviye 2 (billboard)
> GEREKSİZDİR (tabela/hedef zaten mesh'te — bkz. `make_billboards.py` başlığı).
> Aşağıdaki üç-seviyeli içerik TARİHSEL bağlamdır. Açık kalan: algı DOĞRULUĞU
> (domain farkı) + gerçek-araç saha kanıtı.

## Seviye 1 — YOLO pipeline smoke (BUGÜN yapılır, ~30 dk)

> Not: Aşağıdaki "gözlem kanalı / mock besler" tanımı TARİHSELDİR; mock
> kaldırıldıktan sonra gerçek `yolo_detector` çıkışları canonical topic'lerle
> DOĞRUDAN FSM + Nav2'yi besler.

Gerçek `yolo_detector` sim kamerasında gözlem kanalı olarak koşar; FSM'i
beslemez (mock beslemeye devam eder), çıkışları `_yolo` son ekli
topic'lere gider — çakışma ve costmap kirlenmesi yok.

```bash
ros2 launch ika_bringup autonomous_parkur.launch.py \
    parkur:=ana run_route:=true run_fsm:=true run_yolo:=true
```

Kabul kriterleri (tespit BEKLENMEZ — pipeline ayakta mı?):

- [ ] Node loglarında 3 model de yüklendi; `SINIF UYUMSUZLUGU` yok
- [ ] `ros2 topic list | grep detections_yolo` → topic mevcut
- [ ] `ros2 topic hz /camera/front/image_raw` sıfır değil (kamera akıyor)
- [ ] Node ayakta kalıyor (crash/exception yok), CPU yükü not edilir

## Seviye 2 — Domain köprüsü (opsiyonel, yarım-1 gün; P0'ların ÖNÜNE GEÇMEZ)

### 2a. Billboard yöntemi (önerilen)

Dataset'teki **gerçek** tabela/duba fotoğrafları sim'de düz plakalara
texture olarak basılır → YOLO eğitildiği görüntünün aynısını görür →
kamera→YOLO→sign_reader→FSM zinciri sim'de gerçekten uçtan uca kapanır.

```bash
# 1) Fotoğrafları topla (dosya adı = sınıf adı): sign_01.jpg, cone.jpg ...
mkdir billboard_kaynak && cp <gercek_fotolar> billboard_kaynak/

# 2) Modelleri üret + mock konumlarına <include> snippet'i al
python3 scripts/make_billboards.py --images billboard_kaynak \
    --out simulation/gazebo/models \
    --from-mock src/ika_perception/config/mock_objects_ana_parkur.yaml \
    > billboards_include.snippet

# 3) Snippet'i sliding_obstacle.world'e (</world> öncesi) yapıştır.
#    Billboard'larda collision YOK — LIDAR/costmap etkilenmez, salt görsel.
```

Bu kurulumla Seviye 1 koşusunda `/detections_yolo`'da gerçek tespitler
beklenir; `sign_reader`'ı `--ros-args -r /detections:=/detections_yolo`
ile ayrıca koşup `/sign/command` çıktısı da gözlemlenebilir.

### 2b. Sim-only mini model (alternatif)

`scripts/gazebo_synth_dataset.py` Gazebo'dan otomatik bbox'lı frame üretir;
~500 sim frame ile eğitilen "sim-only" ağırlık, kod yolunu bire bir aynı
tutarak "model sim objesini tanımıyor" değişkenini ortadan kaldırır.
Ağırlık dosyası yarış modeliyle KARIŞTIRILMAZ (örn. `models/sim_only.pt`,
gitignore'lu).

## Seviye 3 — Gerçek kanıt (AKV'nin asıl işi; yerine geçilemez)

- [ ] Dataset elle kontrol (duba/tabela etiketleri — Yasin'in önerisi)
- [ ] Gerçek tabelalarla `scripts/test_yolo_real_photos.py`
- [ ] Araç üstünde `docs/ZINCIR_TEST_PLANI.md` rosbag + rqt_graph paketi
- [ ] Jetson'da 3 model + Nav2 + SLAM eşzamanlı FPS/VRAM (tegrastats)

## Öncelik

AKV'ye 12 gün (20 Temmuz). Sıralama: **P0'lar (ELRS manuel, kalibrasyon,
TensorRT engine, Jetson ölçümü) > Seviye 1 (ucuz sigorta) > Seviye 3
kanıt paketi > Seviye 2 (vakit kalırsa)**. Jürinin isteyeceği kanıt gerçek
araç koşusudur; sim YOLO işi onun yanına konur, yerine değil.
