# Üç AI Araştırma Raporu — Kıyaslama, Analiz ve Eleştiri

> Kaynaklar: `docs/claude_rapor.md`, `docs/gemini_araştırma.md`, `docs/gpt_araştırma.md`
> (üçü de TEKNOFEST 2026 İKA için uluslararası UGV yarışma kıyaslaması yapıyor).
> Bu doküman: raporların ne dediği + birbiriyle ve **bizim gerçek projemizle**
> kıyası + hangi öneriler iyi/eksik/gereksiz + net hüküm + raporlara eleştiri.
> Yöntem: 2026 şartnamesi (`docs/YARISMA_ISABET_RAPORU.md`) ve kod envanteri
> (`docs/YAZILIM_ENVANTERI.md`) ile çapraz kontrol. Tarih: 2026-06-19.

## 1. Her rapor ne demeye çalışıyor?

**`claude_rapor.md` — "Puan matematiğine göre öncelik yap."** En sağlam, en
yarışmaya özgü. Tez: iki koşu toplandığı için **süre 100p + koni 50p + kayar
engel 50p + atış iç-daire 50p** puanın çoğunu belirler → mühendisliğin ~%70'i
buraya; 5'er puanlık arazi etaplarına ekstra yatırma. Uluslararası reçeteleri
birebir eşliyor (Formula Student Delaunay+Pure Pursuit, RoboMaster auto-aim,
F1Tenth). Net keep/change/add tablosu. Dürüst caveat'lar (Jetson 8GB
kanıtlanmadı, servo çözünürlüğü atış darboğazı, ArUco muhtemelen yasak).

**`gpt_araştırma.md` — "Mimariyi değiştirme, son %20'yi bitir."** En disiplinli,
en düşük riskli. Tez: omurga doğru; fark **kalibrasyon + saha kanıtı +
deterministik davranış + benchmark**'tan gelir. Somut Nav2 reçetesi: Regulated
Pure Pursuit + Rotation Shim + Collision Monitor + **polygon footprint**
(robot_radius=0.55 yerine). "Şampiyonluğu **en az sürpriz** kazanır."

**`gemini_araştırma.md` — "Standartlarla şampiyon ol, büyük değişiklik yap."**
En akademik, en iddialı, **en riskli**. Standart yığını (ISO 2768, IPC-A-610,
IP68 — çoğu mekanik). Büyük değişiklikler önerir: x86 i7 PC ekle (çift
bilgisayar), FusionCore kütüphanesi, MPPI+VAR+Mahalanobis, ViSP, YOLOv11/v26,
ArUco hedef. İyi fikirler de var ama **bir plan olarak takip edilemez** (§6).

## 2. Üçünün HEMFİKİR olduğu (yüksek güven sinyali)

Üç bağımsız AI aynı noktaya işaret ediyorsa güçlü sinyaldir; bunlar bizim
isabet raporumuzla da örtüşüyor:

- ✅ **Omurga doğru**: ROS 2 Humble + Nav2 + dual-EKF + YOLO/TensorRT + micro-ROS güvenlik katmanı
- ⚠️ **#1 eksik: kalibrasyon** (3 kamera intrinsic + LIDAR-kamera extrinsic)
- ⚠️ **TensorRT `.engine`** üretilmeli (.pt fallback ~15 FPS yavaş)
- ⚠️ **IMU/GPS sürücü node'ları kodlanmamış** (BNO085/ZED-F9P)
- ⚠️ **Gerçek sorun algoritma değil, saha kanıtı** (benchmark/FPS/VRAM/latency)
- 💡 **Smac Hybrid-A\*** (footprint-aware) > NavFn; **polygon footprint** > robot_radius
- 💡 **Kayar engel: öngörülü zamanlama** (dur-bekle değil, faz tahmini)

## 3. Çeliştikleri + kararım

| Konu | claude | gpt | gemini | **Karar** |
|---|---|---|---|---|
| Jetson 8GB | koru, ölç (OOM riski) | koru | **yetersiz → x86 PC ekle** | **claude/gpt haklı.** PC eklemek pahalı/geç/gereksiz; çözüm tek-süreç + INT8 + MAXN |
| YOLO sürümü | v8'de kal | — | **v11/v26** | **v8'de kal.** Yeniden eğitim maliyeti; **YOLOv26 yok** (halüsinasyon) |
| Atış hedefi | YOLO+HSV (ArUco yasak) | — | **ArUco/AprilTag** | **claude haklı + şartnameden doğrulandı**: hedef A3 + eş-merkezli kırmızı çember, marker YOK → **ArUco şartname-dışı** |
| Yerel kontrolcü | MPPI+Pure Pursuit | **RPP+Rotation Shim** | MPPI+VAR | **gpt haklı.** RPP-önce, düşük risk; MPPI compute riski |
| EKF | dual-EKF | dual-EKF | **FusionCore'a geç** | **dual-EKF'de kal** (standart + konsensüs); FusionCore niş, geç-dönem risk |

## 4. Projemizle kıyas

**İYİ olan (zaten var, raporlar onaylıyor):** ROS2+Teensy çift katman, dual-EKF,
YOLO 3-model ensemble + .pt fallback, moving_obstacle_tracker, cmd_vel arbiter
(tek-yetkili), **bağımsız güvenlik katmanı** (firmware P0-7 — gemini'nin "izole
emniyet MCU"su + şartname §7.8 ile birebir), atış interlock, Gazebo sim+slider
plugin, FSM görev mantığı. → gpt'nin deyimiyle "birçok öğrenci ekibinin sahip
olmadığı seviye".

**EKSİK olan (raporlar haklı, hepsi saha/donanım):** kalibrasyon · TensorRT
`.engine` + Jetson FPS/VRAM · BNO085/ZED-F9P sürücüleri · **ELRS/CRSF manuel
firmware** (claude'un P0'sı — manuel koşu puanın ~yarısı!) · saha benchmark/MCAP
· gerçek GPS koordinatları.

**FAYDALI iyileştirme fikirleri (düşünülebilir, saha doğrulamasıyla):**
cone_path_planner (Delaunay+Pure Pursuit), tracker'ı Kalman+faz tahminine
yükselt, RPP+Collision Monitor, Smac Hybrid-A\*, atışta YOLO target modeli,
sprint'te traction control. *(Bu turda yalnız polygon footprint uygulandı —
düşük risk; diğerleri sim/saha doğrulaması ister.)*

**GEREKSİZ / RİSKLİ (raporlar öneriyor ama yapılmamalı):** x86 PC ekle (gemini),
FusionCore, YOLOv11/v26, ArUco hedef (şartname-dışı), ViSP, hemen MPPI, IP68/ISO
standart formalizmi (mekanik alan), Isaac NITROS (yarışa yakın riskli).

## 5. Projemiz iyi seviyede mi, geride mi? — Net hüküm

**Mimari/yazılım tasarımında İYİ seviyedeyiz — uluslararası güçlü takımlarla aynı
sınıfta, geride DEĞİLİZ.** Üç bağımsız rapor da omurgayı onaylıyor.

**Ama SAHA KANITINDA geridesiniz.** Fark "yanlış mimari" değil; **kalibrasyon +
TensorRT + IMU/GPS sürücüsü + ELRS manuel + gerçek benchmark** = "son %20
mühendislik + saha validasyonu".

**En büyük iki yarışma riski:** (1) **ELRS manuel firmware yok** → manuel koşu =
puanın yarısı risk altında; (2) **Jetson 8GB fizibilitesi ölçülmedi** (3 model +
Nav2 + SLAM eşzamanlı OOM riski).

## 6. Raporların kendine eleştiri

- **claude_rapor** (en iyi): Sağlam; transfer önerileri (Delaunay/MPPI/
  RoboMaster) "drop-in" değil ciddi iş — bunu dürüstçe kabul ediyor.
- **gpt_rapor** (en güvenli): Takvimimize en uygun. Kusur: atıf çöpü
  (`citeturn...`) ve somut kod örneği az. İçerik kusursuz.
- **gemini_rapor** (en tehlikeli): Harfiyen takip edilirse zararlı. Somut
  hatalar: **(a)** "YOLOv26" yok (halüsinasyon); **(b)** "silikon-germanyum
  kauçuk" saçma (SiGe yarı-iletkendir); **(c)** "MPPI için min 16GB RAM → x86 PC"
  abartı (MPPI Orin'de çalışır); **(d)** ArUco hedef **şartname-dışı**; **(e)**
  standartların ~%70'i mekanik (yazılım ekibi kapsamı değil). Değeri: birkaç iyi
  fikir (patinaj/ZUPT mantığı, öngörülü engel, polygon footprint) — **fikir
  madeni** olarak kullan, **plan** olarak asla.

## 7. Sonuç (tek cümle)

Üç rapor da aynı şeyi farklı tonda söylüyor: **mimari doğru; yarış mimariyi
değiştirmekle değil — kalibrasyon, ELRS manuel, TensorRT ve gerçek saha
kanıtıyla kazanılır.** gpt'nin "en az sürpriz kazanır" hükmü en doğru pusula;
gemini'yi fikir madeni olarak oku ama önerilerini şartname + maliyet süzgecinden
geçirmeden uygulama.
