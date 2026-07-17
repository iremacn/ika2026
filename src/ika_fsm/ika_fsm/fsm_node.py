"""
IKA 2026 - Ana Durum Makinesi (FSM) Node'u

Sartname 2026 §1.1: yalnizca iki final kosusu vardir -> (1) Manuel (uzaktan-
kontrollu) ve (2) Tam-Otonom (otonom surus + OTONOM ATIS). Yari-otonom mod /
atisi operatore devir YOKTUR; otonom kosu atisi da otonom yapar. Ayrica ana
parkurdan ayri 30 m hizlanma gorevi (§6.11).

Top-level state'ler:
  BASLANGIC_KONTROL → Sensor/Motor/Batarya/Baglanti check
  BEKLEME_IDLE      → Mod secimi bekleme
  MANUEL_MOD        → 1. Kosu - tam operator kontrolu (ELRS)
  TAM_OTONOM        → 2. Kosu - resmi otonom kosu (alt state machine, otonom atis)
  ACIL_DURDURMA     → Emergency stop (her yerden)

TAM_OTONOM alt durumlari:
  SERIT_TAKIP, ENGEL_ALGILAMA, TABELA_OKUMA, RAMPA_MODU, ATIS_MODU, HIZLANMA

Gecis tetikleyicileri:
  - IMU pitch > 15° → RAMPA_MODU
  - YOLOv8 "target" class → ATIS_MODU
  - YOLOv8/LIDAR engel (cone, barrier, slider) → ENGEL_ALGILAMA
  - /sign/command (parkur_sign, stop) → TABELA_OKUMA
  - Emergency button → ACIL_DURDURMA
  - /run_mode (String) → "manuel"/"tam_otonom"
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool, Float32, Float32MultiArray, Int32
from geometry_msgs.msg import PoseArray, PoseStamped, Twist
from sensor_msgs.msg import Imu
from nav_msgs.msg import Odometry, Path

import math
from collections import deque
from enum import Enum, auto

try:
    from vision_msgs.msg import Detection2DArray
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

try:
    from ika_msgs.msg import SystemStatus
    _HAS_SYSTEM_STATUS = True
except ImportError:
    _HAS_SYSTEM_STATUS = False

import time


class State(Enum):
    # Top-level
    BASLANGIC_KONTROL = auto()
    BEKLEME_IDLE = auto()
    MANUEL_MOD = auto()
    TAM_OTONOM = auto()
    ACIL_DURDURMA = auto()
    YARIS_TAMAMLANDI = auto()  # sign_11_end algilandi — fren kilitli, terminal
    # Gorev fazi (sartname 6.1 figuru): ana parkur etap 1-10 + dama desenli
    # bitisle biter; 11 tabelasi AYRI hizlanma parkurundadir. Ana parkur
    # bitince arac burada bekler (fren kilitli, duyuru yayinda); operator
    # araci hizlanma parkuruna tasiyip start_sprint verir.
    ANA_PARKUR_TAMAMLANDI = auto()

    # TAM_OTONOM alt-state'leri (substates)
    SERIT_TAKIP = auto()
    ENGEL_ALGILAMA = auto()
    TABELA_OKUMA = auto()
    RAMPA_MODU = auto()
    ATIS_MODU = auto()
    HIZLANMA = auto()


# Hangi alt-state hangi top-level moda ait
TAM_OTONOM_SUBSTATES = {
    State.SERIT_TAKIP, State.ENGEL_ALGILAMA, State.TABELA_OKUMA,
    State.RAMPA_MODU, State.ATIS_MODU, State.HIZLANMA,
}
AUTONOMOUS_STATES = {
    State.TAM_OTONOM,
    *TAM_OTONOM_SUBSTATES,
}

# Brake politikasi (audit_2026-05-16.md P0 fix):
# Teensy boot'ta fren AKTIF, FSM acikça birakmazsa arac hareket etmez.
# State giris action'lari `_change_state`'te bu set'lere bakarak fren ayarlar.
#
# MOVING: arac hareket halinde olmali -> brake(False)
# STOPPED: arac duruyor olmali -> brake(True)
# (RAMPA_MODU ve ENGEL_ALGILAMA'da brake handler'lar dinamik yonetiyor;
#  ATIS_MODU sartname §6.10 sabit duruşta otonom atis -> stopped sayilir.)
MOVING_STATES = {
    State.MANUEL_MOD,
    State.TAM_OTONOM,
    State.SERIT_TAKIP,
    State.HIZLANMA,
    State.TABELA_OKUMA,
}
STOPPED_STATES = {
    State.BASLANGIC_KONTROL,
    State.BEKLEME_IDLE,
    State.ACIL_DURDURMA,
    State.YARIS_TAMAMLANDI,
    State.ANA_PARKUR_TAMAMLANDI,
    State.ATIS_MODU,
}

# Etap-bazli "hazirlikli surus" hizi (km/h). Zorlu zemin etaplarinda arac
# uygun hizla girsin. /fsm/speed_limit_kmh -> speed_limit_adapter -> Nav2
# max_vel_x. Etap tabelasi (sign_N) gelince yayinlanir.
#   etap 1 = su gecisi   -> momentum (islak zemin + cukurdan cikis)
#   etap 2 = cakilli yol -> dikkatli (kaymayi azalt)
#   etap 4 = dik engel   -> momentum (engeli asmak icin)
#
# !!! SAHA ONCESI DOGRULA (2026-07-08 denetimi): resmi sartname etap
# listesinde (docs/YARISMA_ISABET_RAPORU.md tablo 1) etap 4 = TUMSEK,
# dik engel = etap 7. Bu harita sim dunyasindaki dizilime gore tune edildi.
# Gercek parkurda tumsege 2.5 m/s momentumla girmek -5 ceza riskidir;
# tabela numaralari sahada teyit edilip gerekirse {4} -> {7} tasinmali.
STAGE_SPEED_KMH = {
    1: 9.0,   # ~2.5 m/s momentum
    2: 5.0,   # ~1.4 m/s dikkatli
    4: 9.0,   # ~2.5 m/s momentum
    5: 5.0,   # ~1.4 m/s koni slalomu (§6.7): dar geçit. Nav2/DWB yuksek hizda
              # (2.0 m/s) her koninin onunde uzun yorunge simule edip yuksek-
              # maliyet inflation'a takilir -> koni basina 'dur-don-ilerle'.
              # Dusuk hizda yorunge kisalir, gecitten AKICI suzulur (gercek+sim
              # ayni; hassasiyet etabi hiz degil). Kayar engel (etap 6) ayri.
    6: 5.0,   # ~1.4 m/s kayar engel: kutu DUVARDA GIZLIYKEN bile temkinli
              # gir — kutu hic gorulmeden etaba girilirse tepki payi kalsin
}
DEFAULT_STAGE_SPEED_KMH = 7.2   # ~2.0 m/s (normal surus)


class StartupCheck(Enum):
    """BASLANGIC_KONTROL alt akis - ardisik kontroller."""
    SENSOR = auto()
    MOTOR = auto()
    BATTERY = auto()
    CONNECTION = auto()
    DONE = auto()


class FSMNode(Node):
    """Ana otonom surusu durum makinesi."""

    def __init__(self):
        super().__init__("fsm_node")

        # Parametreler
        self.declare_parameter("ramp_pitch_threshold_deg", 15.0)
        self.declare_parameter("ramp_stop_duration_sec", 2.0)
        # Rampa 2sn duruş SONRASI nazik kalkış: FSM ileri hizi yumusak rampalar
        # (Nav2'ye birakmaz). Geri kaymayi ve patinaji onler. 0.8 m/s^2 egimde
        # tekerlegin grip'ten hizli donmesini engeller (kayma esiginin altinda).
        self.declare_parameter("ramp_restart_accel_mps2", 0.8)
        self.declare_parameter("ramp_restart_max_vel_mps", 1.2)
        # Nazik kick suresi: 2sn durus sonrasi FSM bu kadar sure DUZ ileri hiz
        # verir (geri kaymayi onle + hareketi baslat), sonra Nav2'ye birakir.
        # Nav2 merkezli global yolu takip edip araci ORTALAYARAK tepeye surer
        # (roll-heuristik yerine guvenilir yol-takibi -> capraz cikma cozulur).
        self.declare_parameter("ramp_kick_duration_sec", 0.8)
        # --- Dik egim (sartname §6.10): kopru = cikis rampasi + duz tepe +
        # inis rampasi. Durus stop TABELASINDA (zaman degil). Yukari/asagi
        # anti-kayma FIZIGI farkli: yukari=geri kayma (nazik itis), asagi=
        # kacus (hiz siniri). Pitch ISARETI yon belirler. ---
        # Inis rampasinda kacisi (yercekimi ileri ceker) onleyen tavan hiz.
        # Nav2 asagi rampada hizlanmaya calisirsa FSM bu tavana kirpar.
        self.declare_parameter("ramp_descend_max_vel_mps", 1.0)
        # Atis pitch kapisi: ATIS_MODU'na sadece IMU DUZ iken girilir (egik
        # aracta nisan bozulur). |pitch| bu esikten kucukse "duz" sayilir.
        self.declare_parameter("shoot_flat_pitch_deg", 7.5)
        # ATIS MERKEZINE ILERLE: arac rampa tepesine cikinca (IMU duzlesince)
        # HEMEN atis yaparsa GERIDE (duzluk kenarinda) kalir. Once duzlukte
        # bu mesafe kadar ilerleyip MERKEZE gelsin, sonra atis. Ayni zamanda
        # "duzlestiginden emin ol": bu mesafe boyunca pitch DUZ kalmali (bir
        # anlik gurultu tetiklemesin). Kisa duzluk (~1.4m) icin ~0.6m ~merkez.
        self.declare_parameter("shoot_center_dist_m", 0.6)
        # RAMPA ORTASINA ILERLE: stop tetiklendiginde arac RAMPA GIRISINDE
        # (on teker rampada, arka duz) durmasin — rampanin ORTASINA kadar
        # tirman/in, ORADA dur. Rampa girisinden bu mesafe gidilene kadar
        # sign/pending stop ERTELENIR. Saha ayari: 0 -> dipte durur (on rampa,
        # arka duz); 1.5 -> tepeye tasip durur (on duz, arka rampa). 0.75 =
        # ikisinin ortasi (rampa gercek ortasi). Rampa boyuna gore ince ayar.
        self.declare_parameter("ramp_stop_climb_dist_m", 0.75)
        # EMNIYET FALLBACK: rampadayken stop tabelasi GORULMEZSE (YOLO miss/
        # occlusion) arac durmadan gecmesin. Rampaya girisden bu mesafe
        # gidildigi halde hala stop gelmediyse EMNIYET durusu yap (>=2 sn).
        # climb_dist'ten BUYUK olmali (once ortada dur, olmazsa emniyet).
        self.declare_parameter("ramp_safety_stop_dist_m", 4.0)
        self.declare_parameter("shoot_max_attempts", 3)
        self.declare_parameter("startup_check_timeout_sec", 10.0)
        self.declare_parameter("detections_topic", "/detections")
        self.declare_parameter("detection_confidence_threshold", 0.5)
        self.declare_parameter("target_class", "target")
        self.declare_parameter("obstacle_classes", ["cone", "barrier", "slider"])
        # KONI KAPISI: koni slalomu (etap mo_stage-1) kayar engel (mo_stage)
        # ile mekansal ortustugunde, onde/yanda kalan koni kayar engel doluluk
        # kapilarini kirletir. mo_cone_clear_sec: on-YOLO son bu kadar saniyede
        # koni gormediyse kayar engel alt-FSM'i acilir.
        self.declare_parameter("cone_class", "cone")
        self.declare_parameter("mo_cone_clear_sec", 1.5)
        self.declare_parameter("startup_checks_enabled", True)
        # HIZLANMA (sartname §6.11) zaman puanli: en yuksek puan icin
        # 11->11_end arasi (parkur olcumu ~30.85 m) EN HIZLI gecilir.
        # Geometri: 11_end'den parkur sonuna ~9.77 m durma alani var.
        # v_max=5.5 + decel=2.5 -> durma ~6 m, parkur sonuna ~3.7 m guvenlik
        # payi (11_end'i net gecer, disari CIKMAZ). Bkz. arbiter clamp 6.0.
        # 30.0 -> 33.0: gercek 11->11_end mesafesi ~30.85 m. Mesafe fren'i
        # EMNIYET (11_end kacirilirsa); normal bitis 11_end tabelasidir.
        # Bu yuzden esik gercek mesafenin biraz USTUNDE -> once tabela tetikler,
        # ancak 11_end hic gorulmezse ~33 m'de guvenle durur.
        self.declare_parameter("sprint_distance_m", 33.0)
        self.declare_parameter("sprint_max_speed_mps", 5.5)
        # Hizli cikis: 5.5 m/s'ye ~2.2 s'de ulasir (0-5.5 arasi ~6.7 m yol).
        self.declare_parameter("sprint_acceleration_mps2", 2.5)
        self.declare_parameter("sprint_timeout_sec", 20.0)
        self.declare_parameter("sprint_stop_hold_sec", 2.0)
        # 11_END'I GECME GARANTISI: bitis tetiklenince HEMEN yavaslamaz;
        # tabelayi net gecmek icin bu mesafeyi tam hizda gider, SONRA decel'e
        # gecer. Arac boylece 11_end hizasini kesin gecmis olur.
        self.declare_parameter("sprint_pass_margin_m", 2.0)
        # GUVENLI DURUS: gec-marj sonrasi hizi bu ivmeyle rampali dusur
        # (kademeli fren, fren cozulu kalir -> tekerlek serbest yavaslar).
        # 2.5 m/s^2: 5.5 m/s'den ~2.2 s / ~6.05 m'de durur. |v|<esik -> fren.
        self.declare_parameter("sprint_decel_mps2", 2.5)
        self.declare_parameter("sprint_stop_speed_eps_mps", 0.15)
        # P1-8: atis kamerasi olurse shooting node COMPLETED yayinlamaz;
        # FSM ATIS_MODU'da sonsuz kalmasin (3 deneme x 8s + marj).
        self.declare_parameter("atis_timeout_sec", 30.0)
        # Ana parkur bitis tetigi: etap 10'dayken rotanin SON noktasina bu
        # mesafeden yakin varilinca ANA_PARKUR_TAMAMLANDI (dama desenli
        # bitis cizgisinin konum karsiligi; ayri algi sinifi gerektirmez).
        self.declare_parameter("ana_finish_dist_m", 1.5)
        # --- Kayar engel (sartname §6.8, etap mo_stage) pozisyon-tabanli ----
        # Tracker'in hiz-filtreli Bool'u bu etapta TERS calisir (ego-hiz
        # baglasimi): arac kutuya suruste kutunun gorunur hizi ~arac hizi
        # (pencere disi) -> ONDE kutu varken durmaz/carpar; arac yavasken
        # yandan cikan kutu gercek hiziyla gorunur -> gecis bolgesinde
        # gereksiz durur ve carpilir. Bu yuzden FSM etap mo_stage'de yalniz
        # hiz-FILTRESIZ konum kanalini kullanir (/perception/moving_obstacle/
        # box) ve karari kutunun POZISYONUYLA verir:
        #   yolda + onumuzde  -> mo_wait_x_m'e kadar sokul, orada DUR
        #   yolda + YANIMIZDA -> ASLA durma, derhal kacinarak gec
        #   yol disi/gorunmez -> kisa teyit + koridor yonune hizalan + gec
        # Gecis: boost hizi + kutunun ciktigi tarafin TERSINE hafif S-manevra.
        self.declare_parameter("moving_obstacle_stage", 6)
        self.declare_parameter("mo_road_half_width_m", 2.0)
        # Kutunun kayma ekseni boyunca yari boyu (1.0m kutu -> 0.5). 'Tamamen
        # yol disi' karari kutu MERKEZI degil kutu UCU ile verilir: merkez
        # yol_yarim + yari_boy'dan uzak olmali. Kenarinda gorunen kutu 'yolda'
        # sayilir -> arac bekler (erken commit + geri donen kutuya carpma fixi).
        self.declare_parameter("mo_box_half_len_m", 0.5)
        # Kutu bu mesafeden YAKINDA ve onumuzde+yoldaysa ENGEL_ALGILAMA'ya
        # gir (dur + gozle + gec). 6.0 -> 3.0: DAYANIKLILIK. sign_06 erken
        # tetiklenirse (koni 5. etabi kayar engelin onunde), arac 6'ya gecmis
        # ama henuz koni bolgesindeyken kutuyu 6 m oteden gorup konilerin
        # icinde DURUYORDU. 3.0 ile kutu uzaktayken FSM devralmaz -> Nav2
        # konilerden normal gecer; arac ancak kutuya 3 m kala durup gecisi
        # yapar. 3 m yeterli gozlem payi: arac ~1.4 m/s, mo_wait_x=1.0 ->
        # 3 m'de gorup 1 m'de durur (~1.4 s), kutu (0.2 m/s) ~0.3 m kayar.
        self.declare_parameter("mo_engage_x_m", 3.0)
        # Bekleme cizgisi: kutuya ~1 m kala DUZ dur, kutuyu LIDAR'la izle.
        self.declare_parameter("mo_wait_x_m", 1.0)
        # ONGORULU GECIS (gozlem stratejisi): yarismada kutunun sag mi sol mu
        # duvardan cikacagi BILINMIYOR. Arac bekleme cizgisinde kutuyu izler;
        # kutu yol disina cikarken kaybolursa cikis TARAFI ve cikis |lat|
        # esigi OGRENILIR (mo_exit_lat). Sonraki cevrimde kutu o cikisa dogru
        # ilerleyip esige go_margin kala geldiginde arac kutunun TAM cikmasini
        # beklemeden gecer: kutu disari yonelirken pencere en genistir (donmek
        # icin once cikisa varip geri gelmesi gerekir). lat_vel_min: 'disari
        # yoneldi' saymak icin gereken min yanal hiz (gurultu esigi).
        self.declare_parameter("mo_go_margin_m", 0.6)
        self.declare_parameter("mo_lat_vel_min_mps", 0.05)
        # Erken gecis (ongorulu + cikista-commit) MUTLAK tabani: kutu merkez
        # cizgiden en az bu kadar uzaklasmadan erken gecis BASLAMAZ.
        # 1.3 -> 1.5: saha geri bildirimi 'kutu araca hala biraz yakinken
        # gecti' — +0.2 m taban, commit'i ~1 sn geciktirir ama gecis aninda
        # kutu gozle gorulur sekilde daha uzakta olur (hizalanma + dash
        # baslangici sirasinda kutu ~1.7-1.8'e ilerlemis olur; kacinma
        # manevrasi da ters yone ~0.3-0.5 m ekler). Fizik: 1.5'ten ani
        # donuste serit kenari (1.5-0.7)/0.2 = 4 s uzakta, gecis ~1.5 s.
        self.declare_parameter("mo_go_min_lat_m", 1.5)
        # CIKIS GOZLEMI mantiklilik filtresi: kutu ancak merkez cizgiden en
        # az bu kadar uzakta kaybolursa 'yol disina cikti' sayilir. Saha
        # gozlemi (log |lat|~1.12): kutu YOLUN ICINDEYKEN algi bir anligina
        # dusebiliyor (frenleme sonrasi pitch -> scan_pitch_gate kare atlar
        # / cluster bozulur); bu 'cikis' sanilip 0.8s kisa teyitle gecilince
        # geri donen kutu araca carpti. Ic kaybolmalar artik SUPHELI sayilir
        # -> 3s uzun teyit (algi dusmesiyse kutu 1sn'de geri gorunur).
        self.declare_parameter("mo_exit_min_lat_m", 1.5)
        # KAYBOLMA YONU ogrenme suresi: kutu bundan uzun gorunmez kalirsa
        # gercek cikistir (yakin-uc donus kaybolmasi 1-2 sn'de geri gorunur).
        # Yon ogrenilince: (a) kutu O YONE giderken gorunur halde bile
        # ongorulu commit baslar; (b) o yonde kaybolma 0.4s hizli pencere
        # acar. Ters yonden (kaybolma yonunden geri) gelen kutuda hicbir
        # commit yolu acilmaz.
        self.declare_parameter("mo_exit_learn_sec", 2.5)
        self.declare_parameter("mo_creep_speed_mps", 0.9)
        # Kutu cizgisine yaklasma hizi — creep ile AYNI (0.9). Kutu gorunse
        # de (creep) bir an gorunmese de (approach) arac ayni sakin hizla
        # sokulur; farkli hizlar 'engele dogru aniden hizlandi' gorunumu
        # veriyordu. Hizli olan TEK sey kutuya mo_commit_x_m kala verilen
        # gercek gecis dash'idir. Commit'in yakindan verilmesi uzaktan kor
        # dash'in (duvara tasma / kutuya varamama) yapisal cozumudur.
        self.declare_parameter("mo_approach_speed_mps", 0.9)
        self.declare_parameter("mo_commit_x_m", 2.0)
        self.declare_parameter("mo_box_fresh_sec", 0.6)
        # Iki kademeli 'yol bos' teyidi:
        #  confirm: kutu son gorusunde TAMAMEN yol disindaydi -> kisa teyit.
        #  long   : kutu YOLDAYKEN gorunmez oldu -> buyuk ihtimal duvara
        #           yaklasip LIDAR cluster'i duvarla birlesti (genislik
        #           filtresi eledi), kutu FIZIKSEL olarak hala yolda olabilir.
        #           Uzun teyit: geri donuyorsa bu surede yeniden gorunur ve
        #           arac beklemeye doner; gercekten ciktiysa guvenle gecilir.
        #           (0.6s kisa teyitle commit -> donen kutu araca carpiyordu.)
        # confirm 0.8 -> 0.4: kesinligi artik hat-doluluk (occ) kapisi
        # sagliyor; teyit yalniz flicker debounce. Kutu 'tamamen cikti'
        # ANLASILDIGI anda gecilsin (kullanici istegi: fazladan bekleme yok).
        self.declare_parameter("mo_clear_confirm_sec", 0.4)
        self.declare_parameter("mo_clear_long_sec", 3.0)
        # cross hizi 2.6 -> 2.3: normal (~2.0) ile eski boost arasi; donuse
        # tasma sikayetine karsi daha kontrollu gecis.
        self.declare_parameter("mo_cross_speed_mps", 2.3)
        # Gecis mesafesi: kutu cizgisini ~0.6 m gecince Nav2'ye don (saha
        # geri bildirimi 'fazla ileri gidiyor', iki kez kisaltildi).
        # past altina inme: aracin ARKASI da cizgiyi bosaltmali (~0.5 m).
        self.declare_parameter("mo_cross_past_m", 0.6)
        self.declare_parameter("mo_cross_dist_min_m", 1.2)
        self.declare_parameter("mo_cross_dist_max_m", 2.2)
        self.declare_parameter("mo_cross_timeout_sec", 4.0)
        self.declare_parameter("mo_align_tol_deg", 5.0)
        self.declare_parameter("mo_align_kp", 1.8)
        self.declare_parameter("mo_align_max_omega", 0.9)
        self.declare_parameter("mo_evade_deg", 10.0)
        self.declare_parameter("mo_evade_dist_m", 1.5)
        self.declare_parameter("mo_heading_kp", 1.2)
        self.declare_parameter("mo_heading_max_omega", 0.6)
        # Diskalifiye supabi: kutu hic 'yol disi' olmuyorsa sonsuz bekleme
        # yerine bu sure sonunda kutu uzak yandayken gecise izin ver.
        self.declare_parameter("mo_max_wait_sec", 40.0)
        # --- Kayar engel COMMIT/DASH carpma kapisi (§6.8 carpma fixi) ----
        # Eski commit kapisi (_mo_line_occupied) kutunun BAYAT (donmus) konumu
        # etrafinda ±0.8 m tarardi; kutu farkli ileri mesafede geri girdiginde
        # 'yol bos' sanip commit ediyordu, ardindan KOR dash kutuya giriyordu
        # (saha gozlemi: commit -> carpma). Cift kat kapi:
        #   (1) Commit kapisi CANLI ileri koridoru tarar: aracin onunde
        #       mo_path_reach icinde, merkez cizgiye mo_path_half yakinda taze
        #       ham kume varsa gecis BASLAMAZ.
        self.declare_parameter("mo_path_reach_m", 2.5)
        self.declare_parameter("mo_path_half_m", 1.0)
        self.declare_parameter("mo_path_min_m", -0.3)
        #   (2) Dash guvenlik agi: KOR gecis sirasinda ARAC-frame on konide
        #       taze engel belirirse (geri donen kutu / yanlis commit) CARPMA
        #       yerine dur + yeniden bekle. Arac-frame (koridor-merkez degil):
        #       dash S-kacinma ile merkezden kayabilir, gercek risk BURUN onu.
        self.declare_parameter("mo_dash_abort_dist_m", 1.4)
        self.declare_parameter("mo_dash_abort_half_m", 0.6)
        self.declare_parameter("mo_dash_abort_min_m", -0.1)
        #   (3) GECIS ZAMANLAMASI = kutunun PARKUR DISINA CIKIS ANI (kullanici
        #       stratejisi). Kayar engel bir tarafa gidip parkur DISINA cikar;
        #       gecis SADECE kutu o tarafa dogru (DISARI) gidip cikis sinirini
        #       (mo_exit_boundary) astigi ILK anda verilir. Merkeze donen /
        #       cikis sinirini asmayan (o taraftan cikmiyor) / gorunmeyen kutuda
        #       gecis YOK. Cikis tarafi her etap 6 gecisinde YENIDEN tespit
        #       edilir (kural durumsuz: her cevrim kutu kendini kanitlar).
        #       Sinir >= arac+kutu acikligi + gecis boyunca kutu yolu ~
        #       0.9 + 0.2*1s ~ 1.1; 1.15 pay birakir. Bekleme cizgisinde arac
        #       DURDUGU icin kutunun yanal hizi (yon) guvenilirdir.
        # Olcum (sim etap-6, §6.8 kutu): kutu, cikis tarafindaki parkur
        # DUVARINA (teknofest_parkur_u mesh'i, lat~1.35) girerken LIDAR'da
        # duvarla birlesip GOLGELENIYOR; strict takip kutuyu tam 1.18'de
        # kaybediyor. Eski 1.2 esigi kutunun dURUST tepesinin 2 cm ustunde
        # kaldigindan birincil karar (_mo_cross_is_safe) hic tetiklenemiyor,
        # gecis yalniz birlesik/hayalet kumeyle TESADUFEN oluyordu. Kutu
        # 1.00->1.18 KESINTISIZ ve DISARI dogru izlendigi (olculdu) ve karar
        # aninda hala disari gittigi (gercek tepe 3.3 m'ye, gorunmese de) icin
        # 1.15 hem dURUST kutuyla tetiklenir hem guvenlik payini korur.
        self.declare_parameter("mo_exit_boundary_m", 1.15)
        # --- DIK EGIM ITISI (tabela 9 civari rampa; etap penceresi 8-9) ----
        # LIDAR on/asagi montaja alininca (0.635m) dik egimin yuzeyi tarama
        # duzlemini TABANA yakin keser -> Nav2 costmap'te tam bir 'duvar'
        # gorur ve rampaya yaklasmayi reddeder (eski yuksek montaj tepeyi
        # siyiriyordu -> engel gec/az gorunuyordu, arac dalabiliyordu).
        # Gercek aracta da ayni olacak. Cozum 'lidari o bolgede tamamen yok
        # say' DEGIL (gercek engellere de kor kalinir); SINIRLI istisna:
        # bu etaplarda arac DUZ zeminde stall olursa (Nav2 rampayi duvar
        # sanip cakildi) FSM rota yonunde momentum itisi yapar; mesafe/sure
        # tavaniyla biter, etap basina bir kez. Rampanin ustunde pitch-gate
        # (tarama bastirma) + RAMPA_MODU (iki fazli kalkis) zaten devralir.
        # Pencere {8,9}: rampa TABANINA varildiginda etap tabelasi henuz
        # 9'a donmemis olabilir (tabela rampadan sonra/ustunde).
        self.declare_parameter("dik_assist_stages", [8, 9])
        self.declare_parameter("dik_assist_stall_speed_mps", 0.15)
        self.declare_parameter("dik_assist_stall_sec", 2.0)
        # ERKEN DEVRALMA: rampa dibinde STOP tabelasi DUZ zeminde gorulunce
        # (pending_ramp_stop) rampa hemen ondedir. LIDAR rampayi 'duvar'
        # sanip Nav2 planner cakilinca varsayilan recovery araci ~90 derece
        # DONDURUYORDU (saha/sim: 'kafa karismasi'). Bu sinyal varken normal
        # 2 sn stall'i bekleme; kisa pencerede devral -> FSM /cmd_vel/safety'yi
        # Nav2 donmeye baslamadan once ele gecirir (BT'den Spin ayrica
        # cikarildi; bu, zamanlama bosluguna karsi ikinci kat emniyet).
        self.declare_parameter("dik_assist_preempt_stall_sec", 0.4)
        # Itis (= rampaya giris) hizi: rampa hizlariyla uyumlu YUMUSAK deger.
        # 2.0 iken (normal seyir) erken-devralma itisi araci rampaya cok hizli
        # sokuyordu (saha/sim gozlemi). Itisin tek isi Nav2'nin 'duvar'
        # korkusunu asip araci rampaya BINDIRMEK; momentum gereksiz. 1.0 m/s
        # ramp_descend_max_vel (1.0) / ramp_restart_max_vel (1.2) ile ayni
        # bantta -> kontrollu giris; ustunu RAMPA_MODU (iki fazli) devralir.
        self.declare_parameter("dik_assist_speed_mps", 1.0)
        self.declare_parameter("dik_assist_dist_m", 6.0)
        self.declare_parameter("dik_assist_timeout_sec", 6.0)
        # Burun kalkinca itisi BITIR: arac rampaya bindi, pitch-gate zaten
        # taramalari bastiriyor (LIDAR artik duvar uretmez), gerisi normal
        # akis (pitch 15 dereceyi gecince RAMPA_MODU). 'done' ISARETLENMEZ:
        # Nav2 yamacta tekrar cakilirsa itis yeniden tetiklenebilsin.
        self.declare_parameter("dik_assist_exit_pitch_deg", 8.0)
        # Yanal kapi: arac rota cizgisinden bu kadar UZAKSA itis reddedilir
        # (koru itis duvara tirmanmakla biter). Rota koridor-3'te tek uzun
        # segment; erken tetikle arac egime hizali girer, lat kucuk kalir.
        self.declare_parameter("dik_assist_lat_gate_m", 1.5)
        # Egiklik kapisi: |pitch| bu esigin ustundeyken gelen etap tabelasi
        # BEKLETILIR, arac duzlesince uygulanir (su gecisi cikisi/rampada
        # hiz limiti degisimi momentumu kesmesin). Normal suruste pitch
        # gurultusu ~1-2 derece; su cukuru/rampa cikisi bariz asar.
        self.declare_parameter("sign_hold_pitch_deg", 5.0)

        self.ramp_pitch_thresh = math.radians(
            self.get_parameter("ramp_pitch_threshold_deg").value
        )
        self.ramp_stop_duration = self.get_parameter("ramp_stop_duration_sec").value
        self.ramp_restart_accel = float(
            self.get_parameter("ramp_restart_accel_mps2").value)
        self.ramp_restart_max_vel = float(
            self.get_parameter("ramp_restart_max_vel_mps").value)
        self.ramp_kick_duration = float(
            self.get_parameter("ramp_kick_duration_sec").value)
        self.ramp_descend_max_vel = float(
            self.get_parameter("ramp_descend_max_vel_mps").value)
        self.shoot_flat_pitch = math.radians(
            float(self.get_parameter("shoot_flat_pitch_deg").value))
        self.shoot_center_dist = float(
            self.get_parameter("shoot_center_dist_m").value)
        self.ramp_stop_climb_dist = float(
            self.get_parameter("ramp_stop_climb_dist_m").value)
        self.ramp_safety_stop_dist = float(
            self.get_parameter("ramp_safety_stop_dist_m").value)
        self.shoot_max_attempts = self.get_parameter("shoot_max_attempts").value
        self.detection_conf_thresh = self.get_parameter(
            "detection_confidence_threshold").value
        self.target_class = self.get_parameter("target_class").value
        self.obstacle_classes = set(self.get_parameter("obstacle_classes").value)
        self.cone_class = self.get_parameter("cone_class").value
        self.mo_cone_clear_sec = float(
            self.get_parameter("mo_cone_clear_sec").value)
        self.sprint_distance_m = float(
            self.get_parameter("sprint_distance_m").value)
        self.sprint_max_speed_mps = float(
            self.get_parameter("sprint_max_speed_mps").value)
        self.sprint_acceleration_mps2 = float(
            self.get_parameter("sprint_acceleration_mps2").value)
        self.sprint_timeout_sec = float(
            self.get_parameter("sprint_timeout_sec").value)
        self.atis_timeout_sec = float(
            self.get_parameter("atis_timeout_sec").value)
        self.sprint_stop_hold_sec = float(
            self.get_parameter("sprint_stop_hold_sec").value)
        self.sprint_decel_mps2 = float(
            self.get_parameter("sprint_decel_mps2").value)
        self.sprint_stop_speed_eps = float(
            self.get_parameter("sprint_stop_speed_eps_mps").value)
        self.sprint_pass_margin_m = float(
            self.get_parameter("sprint_pass_margin_m").value)
        self.mo_stage = int(self.get_parameter("moving_obstacle_stage").value)
        self.mo_road_half = float(
            self.get_parameter("mo_road_half_width_m").value)
        self.mo_box_half_len = float(
            self.get_parameter("mo_box_half_len_m").value)
        self.mo_engage_x = float(self.get_parameter("mo_engage_x_m").value)
        self.mo_wait_x = float(self.get_parameter("mo_wait_x_m").value)
        self.mo_go_margin = float(self.get_parameter("mo_go_margin_m").value)
        self.mo_lat_vel_min = float(
            self.get_parameter("mo_lat_vel_min_mps").value)
        self.mo_go_min_lat = float(
            self.get_parameter("mo_go_min_lat_m").value)
        self.mo_exit_min_lat = float(
            self.get_parameter("mo_exit_min_lat_m").value)
        self.mo_exit_learn = float(
            self.get_parameter("mo_exit_learn_sec").value)
        self.mo_creep_speed = float(
            self.get_parameter("mo_creep_speed_mps").value)
        self.mo_approach_speed = float(
            self.get_parameter("mo_approach_speed_mps").value)
        self.mo_commit_x = float(self.get_parameter("mo_commit_x_m").value)
        self.mo_box_fresh_sec = float(
            self.get_parameter("mo_box_fresh_sec").value)
        self.mo_clear_confirm = float(
            self.get_parameter("mo_clear_confirm_sec").value)
        self.mo_clear_long = float(
            self.get_parameter("mo_clear_long_sec").value)
        self.mo_cross_speed = float(
            self.get_parameter("mo_cross_speed_mps").value)
        self.mo_cross_past = float(self.get_parameter("mo_cross_past_m").value)
        self.mo_cross_dist_min = float(
            self.get_parameter("mo_cross_dist_min_m").value)
        self.mo_cross_dist_max = float(
            self.get_parameter("mo_cross_dist_max_m").value)
        self.mo_cross_timeout = float(
            self.get_parameter("mo_cross_timeout_sec").value)
        self.mo_align_tol = math.radians(
            float(self.get_parameter("mo_align_tol_deg").value))
        self.mo_align_kp = float(self.get_parameter("mo_align_kp").value)
        self.mo_align_max_omega = float(
            self.get_parameter("mo_align_max_omega").value)
        self.mo_evade_rad = math.radians(
            float(self.get_parameter("mo_evade_deg").value))
        self.mo_evade_dist = float(self.get_parameter("mo_evade_dist_m").value)
        self.mo_heading_kp = float(self.get_parameter("mo_heading_kp").value)
        self.mo_heading_max_omega = float(
            self.get_parameter("mo_heading_max_omega").value)
        self.mo_max_wait = float(self.get_parameter("mo_max_wait_sec").value)
        self.mo_path_reach = float(self.get_parameter("mo_path_reach_m").value)
        self.mo_path_half = float(self.get_parameter("mo_path_half_m").value)
        self.mo_path_min = float(self.get_parameter("mo_path_min_m").value)
        self.mo_dash_abort_dist = float(
            self.get_parameter("mo_dash_abort_dist_m").value)
        self.mo_dash_abort_half = float(
            self.get_parameter("mo_dash_abort_half_m").value)
        self.mo_dash_abort_min = float(
            self.get_parameter("mo_dash_abort_min_m").value)
        self.mo_exit_boundary = float(
            self.get_parameter("mo_exit_boundary_m").value)
        self.ana_finish_dist = float(
            self.get_parameter("ana_finish_dist_m").value)
        self.dik_stages = {
            int(s) for s in self.get_parameter("dik_assist_stages").value}
        self.dik_stall_speed = float(
            self.get_parameter("dik_assist_stall_speed_mps").value)
        self.dik_stall_sec = float(
            self.get_parameter("dik_assist_stall_sec").value)
        self.dik_preempt_stall_sec = float(
            self.get_parameter("dik_assist_preempt_stall_sec").value)
        self.dik_speed = float(self.get_parameter("dik_assist_speed_mps").value)
        self.dik_dist = float(self.get_parameter("dik_assist_dist_m").value)
        self.dik_timeout = float(
            self.get_parameter("dik_assist_timeout_sec").value)
        self.dik_exit_pitch = math.radians(
            float(self.get_parameter("dik_assist_exit_pitch_deg").value))
        self.dik_lat_gate = float(
            self.get_parameter("dik_assist_lat_gate_m").value)
        self.sign_hold_pitch = math.radians(
            float(self.get_parameter("sign_hold_pitch_deg").value))

        # Durum
        self.startup_checks_enabled = bool(
            self.get_parameter("startup_checks_enabled").value)
        self.state = (
            State.BASLANGIC_KONTROL
            if self.startup_checks_enabled else State.BEKLEME_IDLE
        )
        self.prev_state = None
        self.run_mode = None  # "manuel" / "tam_otonom"
        self.stop_latched = False   # yazilimsal 'stop' kilidi (K2 e-stop)
        self.state_start_time = self.get_clock().now()

        # BASLANGIC_KONTROL alt-akis
        self.startup_step = StartupCheck.SENSOR
        self.battery_ok = False
        self.motors_ok = False
        self.connection_ok = False

        # Sensor verileri
        self.current_pitch = 0.0
        self.current_roll = 0.0
        self.emergency_active = False
        self.sign_command = ""
        self.obstacle_detected = False
        self.yolo_obstacle_detected = False
        # Son koni gorulme ani (KONI KAPISI): kayar engel alt-FSM'i koniler
        # temizlenene kadar geciktirilir (bkz. _cones_recently_seen).
        self.last_cone_time = None
        self.moving_obstacle_detected = False
        self.target_detected = False
        self.target_sequence_completed = False
        # Atis merkezine ilerleme: arac duzlestigi (IMU duz + target) ANDAKI
        # konum. Buradan shoot_center_dist ilerleyince ATIS_MODU. None =
        # henuz duzlesme baslamadi/pitch tekrar bozuldu (yeniden say).
        self.shoot_flat_start_pos = None
        self.sensors_ok = False
        self.autonomy_enabled = True
        # /motor_feedback recency (audit P1.6): bir kez gorulup unutulmasin
        self.last_motor_feedback_time = None
        self.declare_parameter("motor_feedback_timeout_sec", 1.0)
        self.motor_feedback_timeout = float(
            self.get_parameter("motor_feedback_timeout_sec").value)
        self.shoot_count = 0
        self.shoot_completed = False  # shooting node atis bitirdi sinyali

        # Rampa DUR-KALK state
        self.ramp_stopped = False
        self.ramp_stop_start = None
        self.ramp_stop_completed = False
        self.ramp_restart_start = None   # nazik kalkis rampasi baslangici
        # Rampa yonu: +1 yukari (pitch+), -1 asagi (pitch-). Girisde pitch
        # isaretinden belirlenir; kalkis/surus anti-kayma bunu kullanir.
        self.ramp_dir = 0
        self.ramp_entry_pos = None       # rampaya giris konumu (fallback mesafe)
        self.ramp_stop_reason = None     # "tabela" | "emniyet" (log/tani)
        # BEKLEYEN RAMPA STOP: stop tabelasi rampanin UZERINDE ama arac onu
        # rampaya girmeden (duz zeminde) gorup durursa YANLIS yerde durur
        # (saha gozlemi: rampa oncesi duruyor, rampada durmuyordu). Tum stop'lar
        # dik egim rampasindadir -> duz zeminde gorulen stop BEKLETILIR, arac
        # rampaya girip egilince (RAMPA_MODU) uygulanir.
        self.pending_ramp_stop = False
        self.current_stage = 0
        self.odom_position = None
        self.odom_yaw = None
        self.odom_wz = 0.0
        self.sprint_start_position = None
        self.sprint_stop_start = None
        # Guvenli durus fazi: 11_end/mesafe bitisinde hiz rampali dusurulur.
        # sprint_decel_active True iken her dongude hiz azaltilir; sprint_cmd_v
        # son yayinlanan hizdir (rampa buradan devam eder).
        self.sprint_decel_active = False
        self.sprint_cmd_v = 0.0
        # 11_end GECME fazi: bitis tetiklenince once bu konumdan pass_margin
        # kadar TAM HIZDA gidilir (tabelayi net gec), sonra decel baslar.
        self.sprint_pass_start_pos = None

        # Kayar engel gecis durumu (etap mo_stage)
        self.mo_box_pos = None             # kutunun son konumu (x,y base_link)
        self.mo_box_seen = None            # son gorulme zamani
        self.mo_box_world = None           # kutunun DUNYA (odom) konumu
        self.mo_reference_yaw = None       # koridor yonu (kutu gorunmeden once)
        self.mo_reference_pos = None       # koridor merkez cizgisi ankraji
        self.mo_lat_hist = deque(maxlen=20)  # (t, lat) kutu gorunurken izleme
        self.mo_exit_lat = {}              # ogrenilen cikis esigi {taraf: |lat|}
        self.mo_vanish_exit = False        # son kaybolma bir CIKIS gozlemi mi
        self.mo_cands_world = []           # ham kumeler (dunya) — hat doluluk
        self.mo_cands_seen = None          # son aday yayini zamani
        self.mo_at_line = False            # bekleme cizgisine oturuldu mandali
        self.mo_line_clear_since = None    # cizgide 'hat bos' debounce'i
        self.mo_line_world = None          # kilitli hat istasyonu (dunya)
        self.mo_line_stage = None          # kilidin ait oldugu etap
        self.mo_exit_side = None           # ogrenilen kaybolma yonu (+sol/-sag)
        self.mo_vanish_lat = None          # son kaybolma anindaki lat
        self.mo_vanish_vel = None          # son kaybolma anindaki yanal hiz
        self.mo_occ_hist = deque(maxlen=15)  # ham iscgal izleme (t, lat)
        self.route_points = []             # /route rotasi (koridor ekseni kaynagi)

        # Sprint bitis tabelasi (11_end) HIZLANMA sirasinda goruldu mu —
        # gorulduyse sprint YARIS_TAMAMLANDI ile biter (teyitli bitis).
        self.sprint_end_sign_seen = False

        # Egiklikte bekletilen etap tabelasi (arac duzlesince uygulanir)
        self.pending_sign = None

        # Dik egim itisi durumu (tabela 9 civari rampa)
        self.odom_speed = 0.0              # anlik ileri hiz (stall tespiti)
        self.dik_assist_active = False
        self.dik_assist_start_pos = None
        self.dik_assist_start_time = None
        self.dik_stall_since = None
        self.dik_assist_done_stage = None  # etap basina bir kez
        self.mo_clear_since = None         # 'yol bos' teyit penceresi
        self.mo_crossing = False           # True: gecise commit edildi
        self.mo_cross_start_pos = None
        self.mo_cross_start_time = None
        self.mo_cross_target = 0.0         # gecis mesafe hedefi (m)
        self.mo_evade_sign = 0.0           # kacinma yonu (+sol / -sag / 0 duz)
        self.mo_cross_done_stage = None    # tamamlanan etap (re-trigger engeli)

        # --- Subscribers ---
        self.create_subscription(Imu, "/imu/data", self._imu_cb, 10)
        self.create_subscription(Odometry, "/odometry/filtered", self._odom_cb, 10)
        self.create_subscription(String, "/sign/command", self._sign_cb, 10)
        self.create_subscription(Bool, "/emergency_stop", self._emergency_cb, 10)
        self.create_subscription(String, "/fsm/command", self._command_cb, 10)
        self.create_subscription(String, "/run_mode", self._run_mode_cb, 10)
        self.create_subscription(String, "/shoot/status", self._shoot_status_cb, 10)
        self.create_subscription(Bool, "/autonomy_enable", self._autonomy_cb, 10)
        self.create_subscription(Bool, "/perception/moving_obstacle/detected",
                                 self._moving_obstacle_cb, 10)
        # Hiz-filtresiz kutu konumu (etap mo_stage kararlarinin tek kaynagi)
        self.create_subscription(
            PoseStamped, "/perception/moving_obstacle/box",
            self._mo_box_cb, 10)
        # Ham kume adaylari (gevsek genislik): 'kutu hatti dolu mu' guvenlik
        # kontrolu. Kutu ince plaka; capraz bakista dar kenari strict
        # filtreden kacar — bu kanal kacirmaz.
        self.create_subscription(
            PoseArray, "/perception/moving_obstacle/candidates",
            self._mo_cands_cb, 10)
        # Rota (nav2_route_follower /route): kayar engel gecisinde koridor
        # EKSENI buradan alinir. Aracin kendi yaw'i referans alinirsa yamuk
        # gelen arac yamuk 'hizali' sanilir -> dash duvara gider.
        self.create_subscription(Path, "/route", self._route_cb, 10)
        # Teensy /motor_feedback Float32MultiArray[5]: [4] = watchdog_ok flag
        self.create_subscription(
            Float32MultiArray, "/motor_feedback", self._motor_feedback_cb, 10)
        # /system_status sensor_health'ten gelir; battery + connection heartbeat
        # iki amac birden: (1) SystemStatus.battery_ok BATTERY check kaynagi,
        # (2) son mesajin recency'si CONNECTION check (Jetson alive proxy).
        self.system_status_battery_ok = False
        self.system_status_seen = False
        self.system_status_last_time = None
        self.declare_parameter("system_status_timeout_sec", 2.0)
        self.system_status_timeout = float(
            self.get_parameter("system_status_timeout_sec").value)
        if _HAS_SYSTEM_STATUS:
            self.create_subscription(
                SystemStatus, "/system_status",
                self._system_status_cb, 10)
        else:
            self.get_logger().warn(
                "ika_msgs SystemStatus yok - BATTERY/CONNECTION check'leri "
                "system_status_timeout_sec sonra startup_timeout'a dusecek")
        if _HAS_VISION_MSGS:
            self.create_subscription(
                Detection2DArray,
                self.get_parameter("detections_topic").value,
                self._detections_cb,
                10,
            )
        else:
            self.get_logger().warn(
                "vision_msgs yok - FSM /detections aboneligi devre disi. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )

        # --- Publishers ---
        self.state_pub = self.create_publisher(String, "/fsm/state", 10)
        self.stage_pub = self.create_publisher(Int32, "/fsm/current_stage", 10)
        # Nihai /cmd_vel'i ika_control/cmd_vel_arbiter yayinlar. FSM yalniz
        # durus veya hizlanma gibi yuksek oncelikli override komutu uretir.
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel/safety", 10)
        self.brake_pub = self.create_publisher(Bool, "/brake/command", 10)
        self.shoot_pub = self.create_publisher(Bool, "/shoot/trigger", 10)
        # TYF sec.4.3 madde 11: hiz tabelasi -> Nav2 max_velocity guncelleme
        # FSM bu topic'i yayinlar; controller tarafi (Nav2 adapter) consume eder.
        self.speed_limit_pub = self.create_publisher(
            Float32, "/fsm/speed_limit_kmh", 10)
        # Aktif hiz limiti (None = limit yok). Sign reader -> FSM -> publish.
        self.active_speed_limit_kmh = None

        # FSM loop (20 Hz)
        self.create_timer(0.05, self._fsm_loop)

        # Startup timer
        self.startup_timer = self.create_timer(
            self.get_parameter("startup_check_timeout_sec").value,
            self._startup_timeout,
        )
        if not self.startup_checks_enabled:
            self.startup_timer.cancel()

        self.get_logger().info(f"FSM node started. State: {self.state.name}")

    # ============================================================
    # Callbacks
    # ============================================================
    def _imu_cb(self, msg: Imu):
        # Quaternion → pitch/roll
        q = msg.orientation
        sinr = 2.0 * (q.w * q.x + q.y * q.z)
        cosr = 1.0 - 2.0 * (q.x * q.x + q.y * q.y)
        self.current_roll = math.atan2(sinr, cosr)

        sinp = 2.0 * (q.w * q.y - q.z * q.x)
        self.current_pitch = math.asin(max(-1.0, min(1.0, sinp)))

        self.sensors_ok = True  # IMU verisi geliyor

    def _odom_cb(self, msg: Odometry):
        self.odom_position = (
            float(msg.pose.pose.position.x),
            float(msg.pose.pose.position.y),
        )
        # Yaw (EKF fuzyonu): kayar engel gecisinde koridor yonune hizalanma
        # ve heading-hold icin. wz: donus sirasinda referans yakalamamak icin.
        q = msg.pose.pose.orientation
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.odom_yaw = math.atan2(siny, cosy)
        self.odom_wz = float(msg.twist.twist.angular.z)
        self.odom_speed = float(msg.twist.twist.linear.x)

    def _sign_cb(self, msg: String):
        # GORE V-ILERLEME KAPISI (derinlemesine savunma): parkur etaplari
        # monoton ilerler; GERI giden etap komutu kabul edilmez. Sahte/
        # yanlis siniflanmis tespit (or. YOLO'nun 7'den sonra '6 gordum'
        # demesi) etabi geriye sarmisti — kaynak ne olursa olsun (mock,
        # sign_reader, cift yayinci) FSM kendini korur.
        data = msg.data
        if data.startswith("parkur_sign:"):
            val = data.split(":", 1)[1]
            # HIZLANMA sirasinda 11_end = sprint bitis TEYIDI: tuketilir,
            # sprint sonlandirma bayragi kalkar (operator start_sprint ile
            # yetkilendirdigi icin etap kapisi aranmaz).
            if val in ("end", "11_end") and self.state == State.HIZLANMA:
                if not self.sprint_end_sign_seen:
                    self.get_logger().info(
                        "HIZLANMA: bitis tabelasi (11_end) goruldu — "
                        "sprint sonlandiriliyor")
                self.sprint_end_sign_seen = True
                return
            if val.isdigit() and int(val) < self.current_stage:
                self.get_logger().warn(
                    f"Etap GERI gidisi reddedildi: {val} < "
                    f"{self.current_stage} (sahte tespit?)",
                    throttle_duration_sec=5.0)
                return
            # FAZ KILIDI (sartname 6.1): 11 tabelasi ANA PARKURDA YOKTUR —
            # ayri hizlanma parkurunun baslangicidir. Ana parkurun ortasinda
            # (etap 1-9) gorulen '11' sahte tespittir. Etap 0 (bagimsiz
            # sprint kosusu) ve etap >= 10 (ana bitti, hizlanmaya gecildi)
            # kabul edilir.
            if val == "11" and 1 <= self.current_stage <= 9:
                self.get_logger().warn(
                    f"sign_11 reddedildi: hizlanma parkuru tabelasi, ana "
                    f"parkur ortasinda (etap {self.current_stage}) olamaz",
                    throttle_duration_sec=5.0)
                return
            # Yaris sonu (11_end) ILERLEME KAPISI: parkurun sonuna
            # gelinmeden (etap >= 10) kabul edilmez — sahte 11_end freni
            # yarisin ortasinda kilitler (YARIS_TAMAMLANDI terminaldir).
            if val in ("end", "11_end") and self.current_stage < 10:
                self.get_logger().warn(
                    f"sign_11_end reddedildi: etap {self.current_stage} "
                    "< 10 (yaris sonu olamaz, sahte tespit?)",
                    throttle_duration_sec=5.0)
                return
            # EGIKLIK KAPISI: arac egikken (su cukuru cikisi, rampa) etap
            # DEGISTIRME — komut bekletilir, arac duzlesince uygulanir
            # (_apply_pending_sign). Gerekce: etap gecisi hiz limitini
            # degistirir; su cukurundan cikarken limit dusmesi tirmanma
            # momentumunu keser. Yalnizca etap ilerlemesi bekletilir; stop
            # ve yaris-sonu komutlari ANINDA islenir (emniyet).
            if (val.isdigit()
                    and abs(self.current_pitch) >= self.sign_hold_pitch):
                self.pending_sign = data
                self.get_logger().info(
                    f"Etap tabelasi BEKLETILDI ({data}, pitch="
                    f"{math.degrees(self.current_pitch):.1f} deg) — arac "
                    "duzlesince uygulanacak",
                    throttle_duration_sec=2.0)
                return
        self.sign_command = data
        if not self.sign_command.startswith("parkur_sign:"):
            return
        stage_text = self.sign_command.split(":", 1)[1]
        if not stage_text.isdigit():
            return
        stage = int(stage_text)
        if 1 <= stage <= 11 and stage != self.current_stage:
            self.current_stage = stage
            stage_msg = Int32()
            stage_msg.data = stage
            self.stage_pub.publish(stage_msg)
            # Etap-bazli "hazirlikli surus" hizini yayinla (su/cakil/dik engel).
            speed_kmh = STAGE_SPEED_KMH.get(stage, DEFAULT_STAGE_SPEED_KMH)
            self.speed_limit_pub.publish(Float32(data=float(speed_kmh)))
            self.get_logger().info(
                f"Etap {stage}: hazirlikli surus hizi {speed_kmh:.1f} km/h")

    def _apply_pending_sign(self):
        """Egiklikte bekletilen etap tabelasini arac duzlesince uygula.

        _sign_cb'nin egiklik kapisi komutu buraya park eder; 20 Hz dongude
        pitch esigin altina inince komut ayni giristen yeniden islenir
        (tum gecerlilik kapilari tekrar calisir).
        """
        if (self.pending_sign is None
                or abs(self.current_pitch) >= self.sign_hold_pitch):
            return
        data, self.pending_sign = self.pending_sign, None
        self.get_logger().info(
            f"Bekletilen etap tabelasi uygulaniyor (arac duzlesti): {data}")
        msg = String()
        msg.data = data
        self._sign_cb(msg)

    def _emergency_cb(self, msg: Bool):
        if msg.data:
            self.emergency_active = True

    def _autonomy_cb(self, msg: Bool):
        self.autonomy_enabled = bool(msg.data)
        if not self.autonomy_enabled and self.state in AUTONOMOUS_STATES:
            self.get_logger().warn(
                "/autonomy_enable=false - otonom akis guvenli durusa aliniyor")
            self._change_state(State.ACIL_DURDURMA)

    def _moving_obstacle_cb(self, msg: Bool):
        self.moving_obstacle_detected = bool(msg.data)
        self._refresh_obstacle_flag()

    def _mo_box_cb(self, msg: PoseStamped):
        if self.odom_position is None or self.odom_yaw is None:
            return
        now = self.get_clock().now()
        bx = float(msg.pose.position.x)
        by = float(msg.pose.position.y)
        # Kutuyu gorulme ANINDAKI arac pozuyla dunya (odom) koordinatina
        # cevir: tum mesafe/yanal kararlar bu sabit noktadan, ARACTAN
        # BAGIMSIZ hesaplanir.
        cos_y = math.cos(self.odom_yaw)
        sin_y = math.sin(self.odom_yaw)
        new_world = (
            self.odom_position[0] + bx * cos_y - by * sin_y,
            self.odom_position[1] + bx * sin_y + by * cos_y,
        )
        # KIMLIK SICRAMASI REDDI (2. savunma katmani): kutu 0.2 m/s kayar;
        # taze takip varken 'kutu' bir anda uzaga isinamaz. Sicrayan olcum
        # buyuk ihtimal baska bir kumedir (duvar kirigi) — kabul edilirse
        # bekleme cizgisi kayar ve arac gercek kutunun hattina sokulur
        # (saha telemetrisi: (1.23,-1.01)->(1.48,+1.32) -> carpma).
        if self.mo_box_world is not None and self.mo_box_seen is not None:
            age = (now - self.mo_box_seen).nanoseconds / 1e9
            if age < 3.0:
                jump = math.hypot(new_world[0] - self.mo_box_world[0],
                                  new_world[1] - self.mo_box_world[1])
                if jump > 0.5 + 0.3 * age:
                    self.get_logger().warn(
                        f"[MO] kutu kimlik sicramasi REDDEDILDI "
                        f"(jump={jump:.2f} m, age={age:.1f}s)",
                        throttle_duration_sec=2.0)
                    return
        # HAT ISTASYONU KILIDI: kutunun gecis cizgisi koridor BOYUNCA
        # sabittir — kutu yalniz YANAL kayar, ileri-geri gidemez. Istasyonu
        # kilitten 0.7 m'den fazla sasan olcum kutu DEGILDIR: genisligi
        # tesadufen 0.8-1.2 bandina dusen duvar kiriklari, gecis sonrasi
        # bellek bayatken (sicrama kapisi devre disi) 'kutu' diye
        # benimseniyor, hatti aracin onune tasiyor ve arac hayalete ikinci
        # dash atip duvara sikisiyordu (saha logu 56.5-60.4).
        if self.mo_line_stage != self.current_stage:
            self.mo_line_world = None
            self.mo_line_stage = self.current_stage
            self.mo_exit_side = None   # yon ogrenmesi etapla birlikte sifirlanir
        yaw_ref = (self.mo_reference_yaw if self.mo_reference_yaw is not None
                   else self.odom_yaw)
        if self.mo_line_world is not None and yaw_ref is not None:
            ux, uy = math.cos(yaw_ref), math.sin(yaw_ref)
            st_diff = abs(ux * (new_world[0] - self.mo_line_world[0])
                          + uy * (new_world[1] - self.mo_line_world[1]))
            if st_diff > 0.7:
                self.get_logger().warn(
                    f"[MO] hat istasyonu uyusmuyor (fark={st_diff:.2f} m) "
                    "— olcum kutu degil (duvar kirigi?), REDDEDILDI",
                    throttle_duration_sec=2.0)
                return
        elif self.mo_line_world is None:
            self.mo_line_world = new_world
        self.mo_box_pos = (bx, by)
        self.mo_box_world = new_world
        self.mo_box_seen = now
        # Izleme gecmisi: kutunun yanal konumunu kaydet (cikis tarafi
        # ogrenme + 'disari yoneldi' hiz kestirimi icin).
        if self.current_stage == self.mo_stage:
            _fwd, lat = self._mo_box_axes()
            if lat is not None:
                self.mo_lat_hist.append(
                    (self.mo_box_seen.nanoseconds / 1e9, lat))
        # Tani: kutu goruluyor ama FSM etabi farkliysa gecis mantigi devrede
        # degildir. sign_06 tetigi (gercek YOLO -> sign_reader) kutu
        # koridorundan ONCE gelmeli; erken/gec ise koni<->kayar engel
        # siralamasi kayar (KONI KAPISI bunu ayrica dengeler).
        if (self.state in TAM_OTONOM_SUBSTATES
                and self.current_stage != self.mo_stage):
            self.get_logger().warn(
                f"kutu goruldu ama etap={self.current_stage} != "
                f"{self.mo_stage}: kayar engel gecis mantigi DEVRE DISI "
                "(sign_06 tetik konumu/sirasi kontrol et)",
                throttle_duration_sec=10.0)

    def _route_cb(self, msg: Path):
        self.route_points = [
            (float(p.pose.position.x), float(p.pose.position.y))
            for p in msg.poses
        ]

    def _mo_ref_from_route(self) -> bool:
        """Koridor referansini ROTADAN al (araca en yakin segmentin yonu).

        Aracin kendi duz-surus yaw'ini referans almak, koridora YAMUK girmis
        araci yamuk 'hizali' sayiyordu (referans da yamuk) -> dash duvara
        gidiyordu. Rota segmenti koridorun gercek eksenidir; anchor da rota
        uzerinde oldugundan lat olcumu gercek merkez cizgiye gore olur.
        Arac rotaya 3 m'den uzaksa (sapmis/eslesme suphesi) False doner ve
        eski duz-surus yakalama devrede kalir.
        """
        if len(self.route_points) < 2 or self.odom_position is None:
            return False
        px, py = self.odom_position
        best = None
        for (x1, y1), (x2, y2) in zip(self.route_points,
                                      self.route_points[1:]):
            dx, dy = x2 - x1, y2 - y1
            seg2 = dx * dx + dy * dy
            if seg2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg2))
            cx, cy = x1 + t * dx, y1 + t * dy
            d = math.hypot(px - cx, py - cy)
            if best is None or d < best[0]:
                best = (d, math.atan2(dy, dx), (x1, y1))
        if best is None or best[0] > 3.0:
            return False
        self.mo_reference_yaw = best[1]
        self.mo_reference_pos = best[2]
        return True

    def _route_lookahead(self, lookahead_m: float):
        """Rotada araca en yakin noktanin lookahead_m ilerisine bakan yon.

        Donus: (hedef_yaw, rotaya_yanal_sapma_m, segment_yaw) veya
        (None, None, None). Salt heading-hold yerine LOOKAHEAD hedefi:
        arac rotadan yana kaymissa (or. Nav2 kacinma denemesi sonrasi) onu
        once rota cizgisine geri HUNILER, sonra rota yonunde tasir.
        segment_yaw: rotanin o noktadaki DUZ yonu — arac zaten cizgideyken
        nisan almak yerine bu yonde itmek icin (gereksiz donusu onler).
        """
        if len(self.route_points) < 2 or self.odom_position is None:
            return None, None, None
        px, py = self.odom_position
        best = None
        for (x1, y1), (x2, y2) in zip(self.route_points,
                                      self.route_points[1:]):
            dx, dy = x2 - x1, y2 - y1
            seg2 = dx * dx + dy * dy
            if seg2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg2))
            cx, cy = x1 + t * dx, y1 + t * dy
            d = math.hypot(px - cx, py - cy)
            if best is None or d < best[0]:
                seg_len = math.sqrt(seg2)
                best = (d, cx, cy, dx / seg_len, dy / seg_len)
        if best is None:
            return None, None, None
        d, cx, cy, ux, uy = best
        tx, ty = cx + ux * lookahead_m, cy + uy * lookahead_m
        return math.atan2(ty - py, tx - px), d, math.atan2(uy, ux)

    def _mo_cands_cb(self, msg: PoseArray):
        """Ham kume adaylarini dunya koordinatina cevirip sakla.

        Bos PoseArray da gecerli veridir: 'scan islendi, hic kume yok'.
        """
        if self.odom_position is None or self.odom_yaw is None:
            return
        cos_y = math.cos(self.odom_yaw)
        sin_y = math.sin(self.odom_yaw)
        cx, cy = self.odom_position
        self.mo_cands_world = [
            (cx + p.position.x * cos_y - p.position.y * sin_y,
             cy + p.position.x * sin_y + p.position.y * cos_y)
            for p in msg.poses
        ]
        self.mo_cands_seen = self.get_clock().now()

    def _mo_box_fresh(self) -> bool:
        """Kutu su an gorunuyor sayilir mi (son yayin taze mi)?"""
        return (
            self.mo_box_seen is not None
            and (self.get_clock().now() - self.mo_box_seen).nanoseconds / 1e9
            < self.mo_box_fresh_sec
        )

    def _mo_axes_of(self, world_xy):
        """Verilen DUNYA noktasinin koridor eksen koordinatlari (fwd, lat).

        fwd: koridor yonunde aracin onune kalan mesafe (arac ilerledikce
             canli azalir). lat: koridor MERKEZ cizgisine gore yanal ofset
             (+sol) — ARACTAN bagimsiz; base_link |y| araca goreli oldugundan
             arac yol ortasinda degilken yaniltiyordu.
        """
        if world_xy is None or self.odom_position is None:
            return None, None
        yaw = (self.mo_reference_yaw if self.mo_reference_yaw is not None
               else self.odom_yaw)
        if yaw is None:
            return None, None
        ux, uy = math.cos(yaw), math.sin(yaw)
        dx = world_xy[0] - self.odom_position[0]
        dy = world_xy[1] - self.odom_position[1]
        fwd = ux * dx + uy * dy
        ax, ay = (self.mo_reference_pos if self.mo_reference_pos is not None
                  else self.odom_position)
        rx = world_xy[0] - ax
        ry = world_xy[1] - ay
        lat = ux * ry - uy * rx
        return fwd, lat

    def _mo_box_axes(self):
        """Kutunun (son gorulen dunya konumu) koridor eksen koordinatlari."""
        return self._mo_axes_of(self.mo_box_world)

    def _mo_line_occupied(self) -> bool:
        """Kutu HATTI bolgesinde HERHANGI bir LIDAR kumesi var mi?

        Genislik/hiz/kimlik filtresi YOK — saf doluluk sorusu. Kutu ince
        plaka (0.2x1.0m): arac capraz bakinca dar kenari strict genislik
        filtresinden kacar ve kutu YOLDAYKEN 'gorunmez' olur; eski surumde
        bu 'yol bos' yanilgisiyla gecis basliyor / Nav2 etrafindan dolasip
        carpiyordu. Ham kume kanali fiziksel dolulugu olcer. Aday verisi
        yok/bayat ise GUVENLI taraf secilir: DOLU say (scan kesintisi
        sirasinda gecise izin verme).
        """
        line_fwd, _ = self._mo_box_axes()
        if line_fwd is None:
            return False   # hat bilinmiyor (kutu bu etapta hic gorulmedi)
        if self.mo_cands_seen is None:
            return True    # aday verisi hic gelmedi -> korumaci
        age = (self.get_clock().now() - self.mo_cands_seen).nanoseconds / 1e9
        if age > 0.5:
            return True    # bayat (scan kesildi?) -> korumaci
        for wxy in self.mo_cands_world:
            f, lt = self._mo_axes_of(wxy)
            if f is None:
                continue
            if abs(f - line_fwd) < 0.8 and abs(lt) < 1.6:
                return True
        return False

    def _mo_path_blocked(self) -> bool:
        """Aracin CANLI ileri koridorunda (0..reach) engel var mi? (commit kapisi)

        _mo_line_occupied kutunun BAYAT konumu etrafinda tarar; kutu farkli
        ileri mesafede geri girdiginde onu kacirir. Bu kontrol aracin su an
        surecegi yolu (fwd 0..mo_path_reach, |lat|<mo_path_half) tarar: kutu
        yola geri girdiyse commit ENGELLENIR. Yol yaninda (|lat| buyuk) kutu
        bloklamaz (max-bekleme supabi ve cikis mantigi calismaya devam eder).
        Veri yok/bayat -> GUVENLI taraf: DOLU say.
        """
        if self.mo_cands_seen is None:
            return True
        if (self.get_clock().now()
                - self.mo_cands_seen).nanoseconds / 1e9 > 0.5:
            return True
        for wxy in self.mo_cands_world:
            f, lt = self._mo_axes_of(wxy)
            if f is None or lt is None:
                continue
            if self.mo_path_min < f < self.mo_path_reach \
                    and abs(lt) < self.mo_path_half:
                return True
        return False

    def _mo_block_diag(self) -> str:
        """TESHIS: commit'i bloklayan LIDAR kumelerini (hat/koridor) listele.

        'kutu hatti bolgesi DOLU' bloklamasinin sebebini ayirt eder: bloklayan
        kume KUTU mu ([MO] lat ile birlikte salinan lt) yoksa STATIK mi
        (koni/duvar -> lt zaman icinde sabit)? Salt-okunur; karar mantigini
        DEGISTIRMEZ, yalnizca hangi kumenin blokladigini gorunur kilar.
        """
        cands = self.mo_cands_world
        if not cands:
            return "cands=YOK(bayat/veri-yok)"
        line_fwd, _ = self._mo_box_axes()
        parts = []
        for wxy in cands:
            f, lt = self._mo_axes_of(wxy)
            if f is None or lt is None:
                continue
            in_line = (line_fwd is not None
                       and abs(f - line_fwd) < 0.8 and abs(lt) < 1.6)
            in_path = (self.mo_path_min < f < self.mo_path_reach
                       and abs(lt) < self.mo_path_half)
            if not (in_line or in_path):
                continue
            tag = ("hat" if in_line else "") + ("+koridor" if in_path else "")
            parts.append(f"[{tag} f={f:.2f} lt={lt:+.2f}]")
        return " ".join(parts) if parts else "bloklayan-kume-YOK(bayat?)"

    def _mo_dash_should_abort(self) -> bool:
        """KOR dash sirasinda aracin ONUNDE (arac-frame dar koni) taze engel mi?

        Koridor-merkez lat DEGIL arac yonu kullanilir: dash S-kacinma ile
        merkezden kayabilir; gercek carpma riski aracin BURNUNUN onundedir.
        Veri yok/bayat -> abort ETME (regresyon yok; dash mevcut gibi surer,
        taze veri gelince pozitif algida iptal eder).
        """
        if (self.mo_cands_seen is None or self.odom_position is None
                or self.odom_yaw is None):
            return False
        if (self.get_clock().now()
                - self.mo_cands_seen).nanoseconds / 1e9 > 0.5:
            return False
        cos_y = math.cos(self.odom_yaw)
        sin_y = math.sin(self.odom_yaw)
        px, py = self.odom_position
        for wx, wy in self.mo_cands_world:
            dx = wx - px
            dy = wy - py
            bx = cos_y * dx + sin_y * dy       # arac ileri
            by = -sin_y * dx + cos_y * dy      # arac sol
            if self.mo_dash_abort_min < bx < self.mo_dash_abort_dist \
                    and abs(by) < self.mo_dash_abort_half:
                return True
        return False

    def _mo_cross_is_safe(self) -> bool:
        """Kutu PARKUR DISINA cikiyor mu — gecis izni ani mi? (POZITIF karar)

        Kullanici stratejisi: kayar engel bir tarafa gidip parkur DISINA cikar.
        Gecis SADECE kutu o tarafa dogru (DISARI, |lat| artan) gidip cikis
        sinirini (mo_exit_boundary) astigi anda verilir. Boylece:
          - merkeze DONEN (iceri) kutuda gecilmez (yola geri giriyor),
          - cikis sinirini asmayan tarafta (o taraftan cikmiyor) gecilmez,
          - kutu gorunmuyorsa karar verilmez (bekle).
        Kural DURUMSUZ: cikis tarafi her cevrim kutunun kendisi tarafindan
        kanitlanir -> her etap 6 gecisinde otomatik yeniden tespit. Bekleme
        cizgisinde arac durdugu icin yanal hiz (yon) guvenilirdir.
        """
        if not self._mo_box_fresh():
            return False
        _fwd, lat = self._mo_box_axes()
        if lat is None:
            return False
        if abs(lat) < self.mo_exit_boundary:
            return False                      # henuz cikis sinirini asmadi
        lat_vel = self._mo_lat_velocity()
        if lat_vel is None:
            return False                      # yon bilinmiyor -> bekle
        side = 1.0 if lat > 0 else -1.0
        # Merkeze donuyorsa (iceri) gecme; DISARI/duragan (tepe) -> cikis ani.
        inward = lat_vel * side < -self.mo_lat_vel_min
        return not inward

    def _mo_line_occupant_lat(self, lat_limit: float = 2.2):
        """Hat uzerindeki ham kumenin yanal konumu (isaretli; yoksa None).

        Strict kanal kutuyu erken kaybeder (dar kenar/birlesme); ham kume
        kutuyu cikis yolculugu boyunca gorur. Bu izle kutunun DISARI dogru
        ilerledigi dogrulanip beklemeden gecilebilir (cikista-commit).
        lat_limit occupancy bolgesinden genis: cikisi sonuna dek izle.
        """
        line_fwd, _ = self._mo_box_axes()
        if line_fwd is None or self.mo_cands_seen is None:
            return None
        if (self.get_clock().now()
                - self.mo_cands_seen).nanoseconds / 1e9 > 0.5:
            return None
        best = None
        for wxy in self.mo_cands_world:
            f, lt = self._mo_axes_of(wxy)
            if f is None:
                continue
            if abs(f - line_fwd) < 0.8 and abs(lt) < lat_limit:
                if best is None or abs(lt) < abs(best):
                    best = lt
        return best

    def _mo_box_fully_out(self, lat) -> bool:
        """Kutu TAMAMEN yol disinda mi? Kutu UCU bile yolu terk etmis olmali."""
        return (lat is not None
                and abs(lat) - self.mo_box_half_len >= self.mo_road_half)

    def _mo_lat_velocity(self):
        """Kutunun yanal hizi (m/s, koridor ekseni; None = veri yetersiz).

        Izleme gecmisinden ~0.5s'lik pencereyle sonlu fark; kutu 0.2 m/s
        kaydigi icin sinyal gurultuden rahat ayrilir.
        """
        if len(self.mo_lat_hist) < 3:
            return None
        t1, l1 = self.mo_lat_hist[-1]
        for t0, l0 in reversed(self.mo_lat_hist):
            if t1 - t0 >= 0.5:
                return (l1 - l0) / (t1 - t0)
        return None

    def _motor_feedback_cb(self, msg: Float32MultiArray):
        """Teensy /motor_feedback: watchdog_ok flag'i (index 4) ile motor saglik."""
        if len(msg.data) < 5:
            return
        self.motors_ok = msg.data[4] > 0.5
        self.last_motor_feedback_time = time.monotonic()

    def _system_status_cb(self, msg):
        """sensor_health /system_status: battery_ok kaynagi + connection heartbeat."""
        self.system_status_seen = True
        self.system_status_last_time = time.monotonic()
        self.system_status_battery_ok = bool(msg.battery_ok)

    def _detections_cb(self, msg):
        """YOLO Detection2DArray sonucundan FSM tetik bayraklarini guncelle."""
        target = False
        yolo_obstacle = False
        cone_seen = False

        for det in msg.detections:
            if not det.results:
                continue
            hyp = det.results[0].hypothesis
            score = float(hyp.score)
            if score < self.detection_conf_thresh:
                continue

            cls = hyp.class_id
            if cls == self.target_class:
                target = True
            if cls == self.cone_class:
                cone_seen = True
            if cls in self.obstacle_classes:
                yolo_obstacle = True

        if cone_seen:
            self.last_cone_time = self.get_clock().now()
        self.target_detected = target
        if not target:
            self.target_sequence_completed = False
        self.yolo_obstacle_detected = yolo_obstacle
        self._refresh_obstacle_flag()

    def _refresh_obstacle_flag(self):
        self.obstacle_detected = (
            self.yolo_obstacle_detected or self.moving_obstacle_detected
        )

    def _command_cb(self, msg: String):
        """Dis komut: 'start_auto', 'start_manual', 'start_sprint', 'stop'"""
        cmd = msg.data.strip().lower()
        # ANA_PARKUR_TAMAMLANDI'dan da start_* kabul edilir: arac hizlanma
        # parkuruna elle tasindiktan sonra operator start_sprint verir.
        if cmd.startswith("start_") and self.state not in (
                State.BEKLEME_IDLE, State.ANA_PARKUR_TAMAMLANDI):
            self.get_logger().warn(
                f"{cmd} reddedildi: once baslangic kontrolleri tamamlanmali "
                f"(state={self.state.name})")
            return
        if cmd in ("start_auto", "start_tam_otonom"):
            if not self.autonomy_enabled:
                self.get_logger().warn(
                    "Otonom baslatma reddedildi: autonomy_enable=false")
                return
            self.stop_latched = False  # acik start yazilimsal stop kilidini acar
            self.run_mode = "tam_otonom"
            self._change_state(State.TAM_OTONOM)
        elif cmd == "start_manual":
            self.stop_latched = False
            self.run_mode = "manuel"
            self._change_state(State.MANUEL_MOD)
        elif cmd == "start_sprint":
            if not self.autonomy_enabled:
                self.get_logger().warn(
                    "Sprint baslatma reddedildi: autonomy_enable=false")
                return
            self.stop_latched = False
            self._change_state(State.HIZLANMA)
        elif cmd == "stop":
            # Yazilimsal stop: KILITLE. /run_mode 1 Hz periyodik yayinlandigi
            # icin (fsm_sim.launch.py) run_mode=None yetmez; kilit acilana kadar
            # _handle_idle otonoma GERI DONMEZ. Kilit yalniz acik start_*
            # komutuyla acilir (operator bilincli re-start yapmali).
            self.stop_latched = True
            self._change_state(State.BEKLEME_IDLE)

    def _run_mode_cb(self, msg: String):
        """Kumanda anahtari -> kosu modu secimi (sartname: manuel / tam_otonom).

        NOT: /run_mode 1 Hz periyodik yayinlanir; bu callback yazilimsal stop
        kilidini ACMAZ (aksi halde stop 1 sn'de eskirdi). Kilit yalniz acik
        start_* komutuyla acilir (bkz. _command_cb). ELRS/RC entegre olunca
        (K7) anahtar KENARI ile acma eklenebilir.
        """
        mode = msg.data.strip().lower()
        if mode in ("manuel", "tam_otonom"):
            self.run_mode = mode

    def _shoot_status_cb(self, msg: String):
        """Shooting node atis durumu.

        shooting_node 'COMPLETED_<n>/<m>' formatinda yayinlar (ornek:
        'COMPLETED_2/3'). FSM 'COMPLETED' veya 'FAILED_ALL' prefix
        ile esleyen her durumu atis sonu olarak kabul eder
        (audit_2026-05-16.md P1.5).
        """
        status = msg.data.strip().upper()
        if status.startswith("COMPLETED") or status == "FAILED_ALL":
            self.shoot_completed = True

    def _startup_timeout(self):
        """Startup suresi dolduysa hata durumuna gec."""
        if self.state == State.BASLANGIC_KONTROL:
            if self.startup_step == StartupCheck.DONE:
                self._change_state(State.BEKLEME_IDLE)
            else:
                self.get_logger().warn(
                    f"Startup timeout at step {self.startup_step.name} - HATA")
                self._change_state(State.ACIL_DURDURMA)
        self.startup_timer.cancel()

    def _advance_startup(self):
        """BASLANGIC_KONTROL alt-akisini sirayla ilerlet."""
        if self.startup_step == StartupCheck.SENSOR:
            if self.sensors_ok:
                self.get_logger().info("Sensor check OK")
                self.startup_step = StartupCheck.MOTOR
        elif self.startup_step == StartupCheck.MOTOR:
            # _motor_feedback_cb watchdog_ok=1 + son N saniyedeki feedback
            # zorunlu (audit P1.6). Eski feedback ile startup gecmesin.
            now = time.monotonic()
            recent = (
                self.last_motor_feedback_time is not None
                and (now - self.last_motor_feedback_time) < self.motor_feedback_timeout
            )
            if self.motors_ok and recent:
                self.get_logger().info(
                    "Motor check OK (Teensy watchdog_ok + recent feedback)")
                self.startup_step = StartupCheck.BATTERY
        elif self.startup_step == StartupCheck.BATTERY:
            # /system_status alindi mi? sensor_health publish ediyor.
            # battery_ok orada ya gercek voltage'tan ya da firmware v1
            # icin BMS donanim koruma varsayimindan gelir.
            if self.system_status_seen and self.system_status_battery_ok:
                self.battery_ok = True
                self.get_logger().info(
                    "Battery check OK (/system_status)")
                self.startup_step = StartupCheck.CONNECTION
        elif self.startup_step == StartupCheck.CONNECTION:
            # CONNECTION = sensor_health alive heartbeat. /system_status
            # son N saniye icinde geldiyse Jetson + sensor_health canli demek.
            # ELRS/Wi-Fi heartbeat ayri donanim isi (BYS), buradaki check
            # Jetson tarafi yazilim canliligi icin yeterli kabul edilir.
            now = time.monotonic()
            recent = (
                self.system_status_last_time is not None
                and (now - self.system_status_last_time) < self.system_status_timeout
            )
            if recent:
                self.connection_ok = True
                self.get_logger().info(
                    "Connection check OK (/system_status heartbeat)")
                self.startup_step = StartupCheck.DONE
        elif self.startup_step == StartupCheck.DONE:
            self._change_state(State.BEKLEME_IDLE)

    # ============================================================
    # State degisimi
    # ============================================================
    def _change_state(self, new_state: State):
        if new_state == self.state:
            return
        self.prev_state = self.state
        self.state = new_state
        self.state_start_time = self.get_clock().now()
        self.get_logger().info(
            f"State: {self.prev_state.name} → {new_state.name}"
        )

        # State giris eylemleri
        # Once brake politikasi (audit P0): hareket state'lerinde aciklikla
        # birak, durus state'lerinde aciklikla aktive et. RAMPA_MODU ve
        # ENGEL_ALGILAMA dinamik handler'lara birakilir (set'lerde yok).
        if new_state in MOVING_STATES:
            self._set_brake(False)
        elif new_state in STOPPED_STATES:
            self._set_brake(True)

        if new_state == State.ACIL_DURDURMA:
            self._stop_vehicle()
        elif new_state == State.RAMPA_MODU:
            self.ramp_stopped = False
            self.ramp_stop_start = None
            self.ramp_stop_completed = False
            self.ramp_restart_start = None
            self.ramp_stop_reason = None
            # Rampaya girince atis merkez-ilerleme sayaci anlamsiz: sifirla
            # (arac egildi -> duzlukte degil; tepeye cikinca yeniden sayilir).
            self.shoot_flat_start_pos = None
            # Rampa yonu pitch ISARETINDEN: + yukari, - asagi. Kalkis/surus
            # anti-kaymasi (yukari=geri kayma, asagi=kacus) bunu kullanir.
            self.ramp_dir = 1 if self.current_pitch >= 0 else -1
            self.ramp_entry_pos = self.odom_position   # fallback mesafe icin
            self.get_logger().info(
                f"RAMPA_MODU: {'YUKARI cikis' if self.ramp_dir > 0 else 'ASAGI inis'} "
                f"(pitch={math.degrees(self.current_pitch):.1f} deg) — stop "
                "tabelasi beklenecek")
        elif new_state == State.ATIS_MODU:
            self.shoot_count = 0
            # Bayat COMPLETED bayragi temizlenmeli: shooting/mock node status'u
            # birden fazla yayinlarsa onceki atistan kalan bayrak yeni atisi
            # tetiklemeden aninda "tamamlandi" saydirabilirdi.
            self.shoot_completed = False
            self.shoot_flat_start_pos = None   # merkeze-ilerleme sayaci sifir
            self._stop_vehicle()  # atis sirasinda arac sabit (sartname §6.4)
        elif new_state == State.HIZLANMA:
            self.sprint_start_position = self.odom_position
            self.sprint_stop_start = None
            self.sprint_end_sign_seen = False
            self.sprint_decel_active = False
            self.sprint_cmd_v = 0.0
            self.sprint_pass_start_pos = None

    def _state_duration(self) -> float:
        """Mevcut state'te gecen sure (saniye)."""
        return (self.get_clock().now() - self.state_start_time).nanoseconds / 1e9

    @staticmethod
    def _normalize_angle(a: float) -> float:
        """Aciyi [-pi, pi] araligina indirger."""
        return math.atan2(math.sin(a), math.cos(a))

    def _heading_cmd(self, linear: float, desired_yaw,
                     kp: float, max_omega: float) -> Twist:
        """desired_yaw'a P-kontrollu heading-hold komutu (None -> duz)."""
        cmd = Twist()
        cmd.linear.x = linear
        if desired_yaw is not None and self.odom_yaw is not None:
            err = self._normalize_angle(desired_yaw - self.odom_yaw)
            cmd.angular.z = max(-max_omega, min(max_omega, kp * err))
        return cmd

    # ============================================================
    # Ana FSM dongusu
    # ============================================================
    def _fsm_loop(self):
        # Acil durdurma her zaman oncelikli
        if self.emergency_active and self.state != State.ACIL_DURDURMA:
            self._change_state(State.ACIL_DURDURMA)
            return

        if not self.autonomy_enabled and self.state in AUTONOMOUS_STATES:
            self._change_state(State.ACIL_DURDURMA)
            return

        # Egiklikte bekletilen etap tabelasi (su gecisi/rampa cikisi)
        self._apply_pending_sign()

        # State publish
        state_msg = String()
        state_msg.data = self.state.name
        self.state_pub.publish(state_msg)

        # State handler
        handler = {
            State.BASLANGIC_KONTROL: self._handle_baslangic,
            State.BEKLEME_IDLE: self._handle_idle,
            State.MANUEL_MOD: self._handle_manuel,
            State.TAM_OTONOM: self._handle_tam_otonom,
            State.SERIT_TAKIP: self._handle_serit_takip,
            State.ENGEL_ALGILAMA: self._handle_engel,
            State.TABELA_OKUMA: self._handle_tabela,
            State.RAMPA_MODU: self._handle_rampa,
            State.ATIS_MODU: self._handle_atis,
            State.HIZLANMA: self._handle_hizlanma,
            State.ACIL_DURDURMA: self._handle_acil,
            State.YARIS_TAMAMLANDI: self._handle_yaris_tamamlandi,
            State.ANA_PARKUR_TAMAMLANDI: self._handle_ana_tamamlandi,
        }.get(self.state)

        if handler:
            handler()

    # ============================================================
    # State handler'lari
    # ============================================================
    def _handle_baslangic(self):
        """Sensor/Motor/Batarya/Baglanti ardisik kontrol."""
        self._advance_startup()

    def _handle_idle(self):
        """Komut bekleme - arac durur, mod secimi bekler."""
        self._stop_vehicle()
        # Yazilimsal 'stop' kilitliyse otomatik moda GECME (kilit acilana kadar).
        if self.stop_latched:
            return
        # Otomatik mod secildiyse uygun moda gec
        if self.run_mode == "tam_otonom":
            if self.autonomy_enabled:
                self._change_state(State.TAM_OTONOM)
        elif self.run_mode == "manuel":
            self._change_state(State.MANUEL_MOD)

    def _handle_manuel(self):
        """1. Kosu MANUEL: cmd_vel ELRS->teleop_bridge'den gelir, FSM karismaz."""
        pass

    def _handle_tam_otonom(self):
        """Resmi TAM_OTONOM kosusu: ilk giriste SERIT_TAKIP'a dus."""
        self._change_state(State.SERIT_TAKIP)

    def _handle_serit_takip(self):
        """Varsayilan otonom surusu. Nav2 calisir, FSM tetikleyicileri izler."""
        # ANA PARKUR BITISI (sartname 6.1): etap 10'dayken rotanin son
        # noktasina (dama desenli bitis cizgisi) varinca ana parkur biter.
        # Tam esitlik (== 10) bilincli: bagimsiz hizlanma kosusu bu koddan
        # gecmez (sprint HIZLANMA state'inde surer, SERIT_TAKIP'te degil).
        if (self.current_stage == 10 and self.route_points
                and self.odom_position is not None):
            fx, fy = self.route_points[-1]
            dist = math.hypot(fx - self.odom_position[0],
                              fy - self.odom_position[1])
            if dist <= self.ana_finish_dist:
                self.get_logger().info(
                    "ANA PARKUR TAMAMLANDI — arac beklemede (hizlanma "
                    "parkuru icin araci tasiyip start_sprint verin)")
                self._change_state(State.ANA_PARKUR_TAMAMLANDI)
                return

        # Kayar engel etabi: koridor yonunu DUZ suruste yakala + kutu yolda
        # ve ONUMUZDE ise gecis mantigina gir. Yanimizdaki/arkadaki kutu
        # tetiklemez (yanindan gecerken durmak = carpilmak).
        if self.current_stage == self.mo_stage:
            # Koridor referansi: ONCELIK ROTADA (gercek eksen — yamuk giren
            # arac gercekten duzelir). Rota yoksa eski davranis: kutu henuz
            # gorunmuyorken duz suruste yakala.
            if not self._mo_ref_from_route():
                if (not self._mo_box_fresh()
                        and self.odom_yaw is not None
                        and self.odom_position is not None
                        and abs(self.odom_wz) < 0.15):
                    self.mo_reference_yaw = self.odom_yaw
                    self.mo_reference_pos = self.odom_position
            # Tetik kutunun HATIRLANAN cizgisine dayanir (fwd stale dunya
            # konumundan da hesaplanir): kutu su an DUVARDA GIZLI olsa bile
            # arac cizgiye yaklasirken ENGEL mantigina girer -> 1 m'de durur,
            # gozlem pencerelerini isletir ("kutu parkurda degilken
            # degerlendirmeden gecme" acigi kapatildi). Kutu HIC gorulmediyse
            # dunya konumu yoktur; o durumda tek koruma etap hiz siniridir.
            fwd, lat = self._mo_box_axes()
            # Alt sinir 0.2: kutu burnumuzun dibinde bile olsa (yolda +
            # onde) FSM devralip DURDURMALI; yoksa Nav2 kutuyu statik engel
            # sanip yanindan sizmaya calisir (geri donen kutu -> carpma).
            # Gercek gecis SONRASI kutu ARKADA kalir (fwd < 0) -> yanlis
            # tetiklemez.
            if fwd is not None and 0.2 <= fwd <= self.mo_engage_x:
                # 'Gecildi' isaretliyken kutu hala ONDE ve yoldaysa gecis
                # erken bitmis demektir: bayragi sifirla, yeniden devral.
                # Ham kume kontrolu de sayilir (strict kanal kutuyu dar
                # kenardan kaybetmis olabilir).
                if (self.mo_cross_done_stage == self.current_stage
                        and ((self._mo_box_fresh()
                              and not self._mo_box_fully_out(lat))
                             or self._mo_line_occupied())):
                    self.get_logger().warn(
                        "Kutu 'gecildi' isaretliydi ama hala onde "
                        f"(fwd={fwd:.1f} m): gecis yeniden devralindi")
                    self.mo_cross_done_stage = None
                if self.mo_cross_done_stage != self.current_stage:
                    self._change_state(State.ENGEL_ALGILAMA)
                    return

        # --- DIK EGIM ITISI (tabela 9 civari): alcak LIDAR rampanin egik
        # yuzeyini 'duvar' isaretler, Nav2 yaklasmayi reddedip cakilir.
        # Stall tespit edilirse rota yonunde sinirli momentum itisi.
        if self.dik_assist_active:
            traveled = 0.0
            if self.dik_assist_start_pos and self.odom_position:
                traveled = math.hypot(
                    self.odom_position[0] - self.dik_assist_start_pos[0],
                    self.odom_position[1] - self.dik_assist_start_pos[1])
            elapsed = (self.get_clock().now()
                       - self.dik_assist_start_time).nanoseconds / 1e9
            if abs(self.current_pitch) >= self.dik_exit_pitch:
                # BURUN KALKTI: arac rampaya bindi, gorev tamam. LIDAR artik
                # duvar uretmiyor (pitch-gate); normal akis devralir (15
                # derecede RAMPA_MODU). done ISARETLENMEZ: yamacta yeniden
                # cakilirsa itis tekrar tetiklenebilir.
                self.get_logger().info(
                    f"DIK EGIM itisi bitti: burun kalkti "
                    f"(pitch={math.degrees(self.current_pitch):.1f} deg, "
                    f"yol={traveled:.1f} m) — normal akis devralir")
                self.dik_assist_active = False
            elif traveled >= self.dik_dist or elapsed >= self.dik_timeout:
                self.get_logger().info(
                    f"DIK EGIM itisi bitti (yol={traveled:.1f} m, "
                    f"sure={elapsed:.1f} s) — Nav2 devralir")
                self.dik_assist_active = False
                self.dik_assist_done_stage = self.current_stage
            else:
                # Hedef: rotanin 3 m ilerisi (LOOKAHEAD). Yana kaymis araci
                # once rota cizgisine geri huniler, sonra rampaya tasir.
                # OLU BANT: arac cizgiye <0.5 m yakinsa nisan ALMA, dogrudan
                # koridor yonunde it — cizgi yanindaki arac lookahead
                # noktasina donup geri duzeliyordu (gereksiz sallanti,
                # saha gozlemi: rampada 'hafif sola donup duzeltme').
                desired, lat_off, seg_yaw = self._route_lookahead(3.0)
                if (desired is not None and lat_off is not None
                        and lat_off < 0.5):
                    desired = seg_yaw
                if desired is None:
                    self._mo_ref_from_route()
                    desired = self.mo_reference_yaw
                err = None
                if desired is not None and self.odom_yaw is not None:
                    err = self._normalize_angle(desired - self.odom_yaw)
                if (err is not None and abs(err) > math.radians(20)
                        and traveled < 0.5):
                    # ONCE YERINDE HIZALAN: duvara donuk basilan itis araci
                    # duvara tasiyordu (saha gozlemi). Hizalanma bitmeden
                    # sayaclar baslamasin.
                    self.cmd_pub.publish(self._heading_cmd(
                        0.0, desired,
                        self.mo_align_kp, self.mo_align_max_omega))
                    self.dik_assist_start_time = self.get_clock().now()
                    self.dik_assist_start_pos = self.odom_position
                    return
                # Itis surerken pitch yukselse de RAMPA_MODU'na GECME:
                # tirmanis momentumu kesilmesin. Lookahead hedefe surus.
                self.cmd_pub.publish(self._heading_cmd(
                    self.dik_speed, desired,
                    self.mo_heading_kp, self.mo_align_max_omega))
                return
        elif (self.current_stage in self.dik_stages
                and self.dik_assist_done_stage != self.current_stage
                and abs(self.current_pitch) < self.ramp_pitch_thresh):
            desired, lat_off, _seg_yaw = self._route_lookahead(3.0)
            dev = None
            if desired is not None and self.odom_yaw is not None:
                dev = abs(self._normalize_angle(desired - self.odom_yaw))
            # Iki tetik: (a) STALL — Nav2 rampayi duvar sanip cakildi;
            # (b) SAPMA — Nav2 kacinma denemesiyle araci rota yonunden
            # 50+ derece cevirdi ve yavasladi (duvara suruklenme habercisi;
            # stall beklemeden yakala).
            suspicious = (
                abs(self.odom_speed) < self.dik_stall_speed
                or (dev is not None and dev > math.radians(50)
                    and abs(self.odom_speed) < 0.6)
            )
            # Rampa dibinde STOP DUZ zeminde bekletilmisse (pending_ramp_stop)
            # rampa hemen ondedir: Nav2 donmeye baslamadan devral (kisa
            # pencere). Aksi halde normal 2 sn stall dogrulamasi.
            stall_needed = (self.dik_preempt_stall_sec
                            if self.pending_ramp_stop else self.dik_stall_sec)
            if suspicious:
                if self.dik_stall_since is None:
                    self.dik_stall_since = self.get_clock().now()
                stalled = (self.get_clock().now()
                           - self.dik_stall_since).nanoseconds / 1e9
                if stalled >= stall_needed:
                    if lat_off is not None and lat_off > self.dik_lat_gate:
                        # Rota cizgisinden cok uzak: koru itis burada duvara
                        # tirmanmakla biter. Itme; Nav2 denemeye devam etsin.
                        pos = self.odom_position
                        self.get_logger().warn(
                            f"DIK EGIM itisi REDDEDILDI: rotadan sapma "
                            f"{lat_off:.1f} m > {self.dik_lat_gate:.1f} m — "
                            f"once rotaya donulmeli [arac=({pos[0]:.1f},"
                            f"{pos[1]:.1f}) yaw={math.degrees(self.odom_yaw):.0f} "
                            f"sapma_aci={math.degrees(dev) if dev else -1:.0f}]",
                            throttle_duration_sec=5.0)
                    else:
                        self.get_logger().warn(
                            "DIK EGIM itisi basliyor "
                            f"(sure={stalled:.1f} s, sapma_aci="
                            f"{math.degrees(dev) if dev is not None else -1:.0f} "
                            f"deg, yanal={lat_off if lat_off is not None else -1:.1f} m; "
                            f"{self.dik_speed:.1f} m/s, max {self.dik_dist:.0f} m)")
                        self.dik_assist_active = True
                        self.dik_assist_start_pos = self.odom_position
                        self.dik_assist_start_time = self.get_clock().now()
                        self.dik_stall_since = None
                        return
            else:
                self.dik_stall_since = None

        # STOP tabelasi: TUM stop'lar dik egim rampasindadir (§6.10). Arac
        # stop'u rampaya girmeden (duz) gorup DURURSA yanlis yerde durur
        # (rampa oncesi). Bu yuzden duz zeminde gorulen stop BEKLETILIR
        # (pending_ramp_stop); RAMPA_MODU'ya girince orada tuketilip
        # rampada durulur. Rampadayken gelen stop dogrudan RAMPA_MODU'ya.
        if self.sign_command.split(":")[0] == "stop":
            if abs(self.current_pitch) > self.ramp_pitch_thresh:
                # Zaten rampada: RAMPA_MODU devralsin, stop'u orada tuketsin.
                self._change_state(State.RAMPA_MODU)
                return
            # Duz zemin: stop'u beklet, DURMA. Rampaya girince uygulanacak.
            self.pending_ramp_stop = True
            self.sign_command = ""
            self.get_logger().info(
                "STOP tabelasi duz zeminde goruldu — BEKLETILDI, arac "
                "rampaya girip egilince rampada durulacak (§6.10)",
                throttle_duration_sec=3.0)
            # dusme yok; asagida rampa tespiti / normal akis surer

        # Rampa tespiti: rampadayken (pitch esik ustu) RAMPA_MODU devralir.
        # Bekleyen stop varsa RAMPA_MODU onu tuketir (sartname §6.10: durus
        # stop TABELASINDA / rampada).
        if abs(self.current_pitch) > self.ramp_pitch_thresh:
            self._change_state(State.RAMPA_MODU)
            return

        # Tabela tespiti (duz zeminde etap tabelasi vb.; stop yukarida islendi).
        if self.sign_command:
            self._change_state(State.TABELA_OKUMA)
            return
        # ATIS: (1) pitch kapisi — arac DUZ (|pitch|<esik) degilse atisa GIRME
        # (egik aracta nisan bozulur; rampa devam ediyorsa beklenir).
        # (2) MERKEZE ILERLE — duzluge cikinca HEMEN atma; duzlestigi noktadan
        # shoot_center_dist ilerleyip MERKEZE gel, sonra at (saha: arac geride
        # kaliyordu). (3) DUZ KALMA teyidi — bu mesafe boyunca pitch duz
        # kalmali; bir anlik gurultu (duzlesti sonra bozuldu) sayaci sifirlar.
        if self.target_detected and not self.target_sequence_completed:
            if abs(self.current_pitch) < self.shoot_flat_pitch:
                # Duz: merkeze ilerleme sayacini baslat/surdur.
                if self.shoot_flat_start_pos is None:
                    self.shoot_flat_start_pos = self.odom_position
                traveled = 0.0
                if (self.shoot_flat_start_pos is not None
                        and self.odom_position is not None):
                    traveled = math.hypot(
                        self.odom_position[0] - self.shoot_flat_start_pos[0],
                        self.odom_position[1] - self.shoot_flat_start_pos[1])
                if traveled >= self.shoot_center_dist:
                    self.get_logger().info(
                        f"Atis merkezine varildi (duzlukte {traveled:.2f} m, "
                        f"pitch={math.degrees(self.current_pitch):.1f} deg) — "
                        "ATIS_MODU")
                    self._change_state(State.ATIS_MODU)
                    return
                # Henuz merkeze varmadi: Nav2 ile ilerlemeye devam (dusme yok).
            else:
                # Pitch bozuldu (hala rampada / gurultu): sayaci sifirla,
                # arac gercekten duzlesip merkeze gelene kadar atis yok.
                self.shoot_flat_start_pos = None
        if self.obstacle_detected:
            # KAYAR ENGEL (LIDAR kutu tracker) YALNIZ etap mo_stage'de gercektir
            # (§6.8 kayar engel tek o koridorda). Diger etaplarda tracker'in
            # "kutu" sinyali YANILSAMADIR (dik egim duzlugundeki mesh parcasi /
            # duvar kirigi 0.8-1.2m bandinda -> sahte kutu -> ENGEL_ALGILAMA ->
            # atistan ONCE fazladan durma, saha gozlemi). Bu yuzden:
            #   - moving_obstacle YALNIZ mo_stage'de engel sayilir; disinda
            #     YOK SAYILIR. (mo_stage-1 penceresi KALDIRILDI: mo_stage-1 =
            #     koni slalomu; tracker hizi ARAC frame'inde olcuyor, arac
            #     kivrilirken statik koniler 0.10-0.50 m/s sahte hiz kazanip
            #     'kutu' sayiliyordu -> her konide gereksiz durus, sim/saha
            #     gozlemi. Kutu icin pay zaten buyuk: sign_06 tetigi kutu
            #     koridorundan cok once gelir.)
            #   - yolo_obstacle (cone/barrier gibi STATIK) HER etapta gecerli.
            near_mo_stage = self.current_stage == self.mo_stage
            # Bu dongude gecerli engel: statik YOLO her zaman; moving ancak
            # kayar engel penceresinde.
            valid_obstacle = self.yolo_obstacle_detected or (
                self.moving_obstacle_detected and near_mo_stage)
            if valid_obstacle:
                self._change_state(State.ENGEL_ALGILAMA)
                return

    def _cones_recently_seen(self) -> bool:
        """On-YOLO son mo_cone_clear_sec icinde koni gordu mu? (KONI KAPISI)

        Koni slalomu (etap mo_stage-1) ile kayar engel (mo_stage) mekansal
        ortustugunde, onde/yanda kalan son koni kayar engel box-hat/koridor
        doluluk kapilarini surekli DOLU tutar (TESHIS ile dogrulandi: sabit
        lt~1.33 kume = koni). Bu kapi, kayar engel alt-FSM'ini koniler
        temizlenene kadar geciktirir. GERCEK ARAC + SIM ayni: on kamera ileri
        bakar; arac son koniyi gecince koni gorunmez olur -> kapi acilir.
        vision_msgs yoksa last_cone_time None kalir -> kapi hic bloklamaz
        (regresyon yok).
        """
        if self.last_cone_time is None:
            return False
        dt = (self.get_clock().now() - self.last_cone_time).nanoseconds / 1e9
        return dt < self.mo_cone_clear_sec

    def _handle_engel(self):
        """Engel algilandi.

        P0-4 fail-safe: Hareketli engel (slider §6.8) yola girdiginde Nav2'nin
        her zaman taze komut uretecegine guvenmek emniyetsizdir; Nav2 gecikir
        veya durursa arac son hizini surdururdu. Bu durumda FSM aktif olarak
        guvenli durus yayinlar (arbiter onceligi: safety > navigation).
        Statik engelde (cone/barrier) Nav2 costmap kacinmasi yolu yeniden
        planlar; FSM durmaz, navigasyona birakir.
        """
        # Kayar engel etabi (gecis heniz tamamlanmadiysa): konum-tabanli
        # gecis alt-FSM'i. Tamamlandiysa standart mantik (arkada kalan kutu
        # yeniden bekleme dongusune sokmasin).
        if (self.current_stage == self.mo_stage
                and self.mo_cross_done_stage != self.current_stage):
            # KONI KAPISI (kok cozum): koni slalomu bitmeden kayar engel
            # bekleme/gecis alt-FSM'i DEVREYE GIRMEZ. Aksi halde onde/yanda
            # kalan son koni box-hat/koridor doluluk kapilarini surekli DOLU
            # tutar (TESHIS: sabit lt~1.33 kume = koni) -> her commit bloklanir,
            # arac cok gec gecer ya da carpardi. Koni gorunmuyorken ac. Bir kez
            # gecise COMMIT edildiyse (mo_crossing) koni flicker'i dash'i
            # bozmasin diye kapi baypas edilir. Kapi kapaliyken arac normal
            # surer (Nav2 koni+kutu costmap kacinmasi) — koni slalomuyla AYNI
            # guvenli davranis; kutuya carpma Nav2 costmap'i onler.
            if self._cones_recently_seen() and not self.mo_crossing:
                return
            self._handle_moving_obstacle_crossing()
            return

        if not self.obstacle_detected:
            self._change_state(State.SERIT_TAKIP)
            return

        # Hareketli engel yolda: FSM-side guvenli durus (Nav2'ye birakma).
        # (Etap mo_stage disinda gecerli; etap mo_stage yukarida ayrildi.)
        if self.moving_obstacle_detected:
            self._stop_vehicle()

    def _handle_moving_obstacle_crossing(self):
        """Kayar engel konum-tabanli gecis (etap mo_stage).

        Karar tablosu (kutu = /perception/moving_obstacle/box):
          GEC fazi (commit)      -> boost + S-kacinma, TUM algilar yok sayilir
          kutu yolda + YANDA     -> ASLA durma, derhal kacinarak gec
          kutu yolda + onde uzak -> mo_wait_x'e kadar yavas sokul
          kutu yolda + onde yakin-> koridor yonune hizalan + DUR
          kutu yol disi/gorunmez -> mo_clear_confirm teyit + hizalan + gec
        """
        now = self.get_clock().now()
        # Koridor eksenini her dongude rotadan tazele (varsa): hizalama ve
        # dash heading-hold'u yamuk gelinen yone degil GERCEK eksene kilitle.
        self._mo_ref_from_route()

        # ---- GEC fazi: commit edildi, tamamla ----
        if self.mo_crossing:
            traveled = 0.0
            if self.mo_cross_start_pos and self.odom_position:
                traveled = math.hypot(
                    self.odom_position[0] - self.mo_cross_start_pos[0],
                    self.odom_position[1] - self.mo_cross_start_pos[1],
                )
            elapsed = 0.0
            if self.mo_cross_start_time is not None:
                elapsed = (now - self.mo_cross_start_time).nanoseconds / 1e9
            # GUVENLIK AGI: kor dash sirasinda onumuze engel (geri donen kutu /
            # yanlis commit) girerse CARPMA yerine iptal et -> dur, cizgiye
            # oturmus say (sokulma acilmasin), yeniden degerlendir. Fix (1)
            # commit'i zaten CANLI yol bosken baslatir; bu, dash suresince
            # kutu geri girerse son emniyettir.
            if self._mo_dash_should_abort():
                self.get_logger().warn(
                    "GECIS IPTAL: kor dash sirasinda onde engel belirdi "
                    f"(yol={traveled:.2f}/{self.mo_cross_target:.2f} m) — "
                    "durup yeniden bekleniyor (carpma onlendi)")
                self.mo_crossing = False
                self.mo_clear_since = None
                self.mo_line_clear_since = None
                self.mo_at_line = True
                self._stop_vehicle()
                return
            if traveled >= self.mo_cross_target:
                self.get_logger().info(
                    f"Kayar engel gecisi TAMAM (yol={traveled:.2f} m, "
                    f"sure={elapsed:.1f} s) - SERIT_TAKIP")
                self.mo_crossing = False
                self.mo_cross_done_stage = self.current_stage
                self._change_state(State.SERIT_TAKIP)
                return
            if elapsed >= self.mo_cross_timeout:
                # Hedef mesafeye ULASAMADAN zaman doldu: gecis BASARISIZ
                # (blokaj/carpisma olasi). 'Gecildi' isaretlenMEZ — aksi
                # halde FSM cekilir ve Nav2 yoldaki kutunun yanindan sizmaya
                # calisir (kutunun geri donecegini bilmez -> carpma; saha
                # gozlemi). Bekleme durumuna don, durumu yeniden degerlendir.
                self.get_logger().warn(
                    f"Gecis ZAMAN ASIMI (yol={traveled:.2f}/"
                    f"{self.mo_cross_target:.2f} m): 'gecildi' sayilmadi, "
                    "bekleme durumuna donuluyor")
                self.mo_crossing = False
                self.mo_clear_since = None
                self._stop_vehicle()
                return
            # S-kacinma: ilk mo_evade_dist metrede kutunun ters tarafina,
            # sonra koridor yonune. Kutu geri gelirse ariyi acmis oluruz.
            desired = self.mo_reference_yaw
            if desired is not None and traveled < self.mo_evade_dist:
                desired = desired + self.mo_evade_sign * self.mo_evade_rad
            self.cmd_pub.publish(self._heading_cmd(
                self.mo_cross_speed, desired,
                self.mo_heading_kp, self.mo_heading_max_omega))
            return

        # Kutu bu etapta hic gorulmediyse tetik yolo statik engeldir:
        # standart davranis (Nav2 costmap kacinmasi), FSM sessiz kalir.
        if self.mo_box_seen is None:
            if not self.obstacle_detected:
                self._change_state(State.SERIT_TAKIP)
            return

        fresh = self._mo_box_fresh()
        fwd, lat = self._mo_box_axes()
        # 'Yolda': kutu TAMAMEN cikmadikca yolda sayilir (kenarinda GORUNEN
        # kutu dahil — geri donebilir, kullanici gozlemi: erken commit ->
        # donen kutuya carpma). Karar koridor merkez cizgisine gore, aracin
        # kendi konumundan BAGIMSIZ.
        on_road = fresh and not self._mo_box_fully_out(lat)

        # Hizalanma hatasi (koridor yonu)
        yaw_err = None
        if self.mo_reference_yaw is not None and self.odom_yaw is not None:
            yaw_err = self._normalize_angle(self.mo_reference_yaw - self.odom_yaw)

        # --- Tani telemetrisi (1 Hz): FSM'in kutu hakkindaki TUM inanci.
        # Sessiz dallarda (sokul/bekle) davranisi disaridan okunabilir kilar;
        # 'arac neden boyle yapti' sorusu log'dan cozulur. ---
        occ = self._mo_line_occupied()
        win = ((now - self.mo_clear_since).nanoseconds / 1e9
               if self.mo_clear_since is not None else -1.0)
        self.get_logger().info(
            "[MO] fresh=%d on_road=%d fwd=%s lat=%s occ=%d win=%.1f "
            "cands=%d exit=%s" % (
                int(fresh), int(on_road),
                f"{fwd:.2f}" if fwd is not None else "None",
                f"{lat:.2f}" if lat is not None else "None",
                int(occ), win, len(self.mo_cands_world),
                {int(k): round(v, 2) for k, v in self.mo_exit_lat.items()}),
            throttle_duration_sec=1.0)

        # NOT: eski 'kutu yanda -> kacis commit'i dali KALDIRILDI (saha
        # gozlemi: kutu ondeyken fwd<0.5'e dusunce arac kutunun seridinden
        # zorla gecmeye kalkip carpiyordu). Bekleme cizgisindeki duragan
        # araca kutu zaten ulasamaz (kendi hattinda kayar, arac hattin
        # gerisindedir) -> kutu yoldaysa MESAFE NE OLURSA OLSUN bekle.

        # --- CIZGIDE HIZLI KARAR (kullanici istegi: 4-7 tur bekleme cok
        # kati). Strict kanalin duvar yakinindaki gorunur/gorunmez flicker'i
        # klasik pencereyi surekli sifirlayip beklemeyi uzatiyordu. Cizgide
        # tek gercek kaynak HAT DOLULUGU: kutu gorunmuyor VE bolge (line
        # +-0.8, lat +-1.6) fiziksel bos -> kisa debounce -> hizalan -> GEC.
        # Fizik payi: kutu 0.2 m/s, bolge disindan serit kenarina donus
        # >=4.5 s, gecis ~1.5-2 s. Kutu GORUNURKEN bu yol kapali (kenarda
        # gorunen kutu icin bekleme kurali korunur — kullanici talebi). ---
        if self.mo_at_line:
            # Kaybolma anligi CANLI tutulur: kutu strict'te gorunurken son
            # bilinen lat/hiz surekli tazelenir; kaybolunca elde son degerler
            # kalir. (Eski yontem occ=1 iken pencere hic baslamadigindan
            # anligi hic yakalayamiyordu.)
            if fresh:
                self.mo_vanish_lat = lat
                self.mo_vanish_vel = self._mo_lat_velocity()
            # Ham iscgal izi: strict kutuyu kaybettikten sonra cikis
            # yolculugu ham kumeden takip edilir.
            olat = self._mo_line_occupant_lat()
            if fresh or olat is None:
                self.mo_occ_hist.clear()
            else:
                t_now = now.nanoseconds / 1e9
                if self.mo_occ_hist and t_now - self.mo_occ_hist[-1][0] > 1.0:
                    self.mo_occ_hist.clear()
                self.mo_occ_hist.append((t_now, olat))
            # CIKISTA-COMMIT (kullanici istegi: 'ciktigini anladigi an
            # gecsin'): kutu kaybolma yonunde, >=go_min_lat'ta ve ham izde
            # DISARI dogru ilerliyorsa pencere/doluluk BEKLEMEDEN gec.
            # Fizik: 1.3 m'den ani donuste bile serit kenari >=3 s, gecis
            # ~1.5 s. Statik duvar kirigi ilerleme testinden gecemez.
            if (not fresh and olat is not None
                    and self.mo_vanish_lat is not None
                    and self.mo_vanish_vel is not None
                    and abs(self.mo_vanish_lat) > 0.2):
                vside = math.copysign(1.0, self.mo_vanish_lat)
                outward_vanish = (self.mo_vanish_vel * vside
                                  > self.mo_lat_vel_min)
                same_side = math.copysign(1.0, olat) == vside
                prog = None
                if len(self.mo_occ_hist) >= 3:
                    t0, l0 = self.mo_occ_hist[0]
                    t1, l1 = self.mo_occ_hist[-1]
                    if t1 - t0 >= 0.4:
                        prog = (abs(l1) - abs(l0)) / (t1 - t0)
                if (outward_vanish and same_side
                        and abs(olat) >= self.mo_go_min_lat
                        and prog is not None and prog > 0.08):
                    if self.mo_exit_side is None:
                        self.mo_exit_side = vside
                        self.get_logger().info(
                            "Kayar engel KAYBOLMA YONU ogrenildi "
                            "(cikista-izleme): "
                            f"{'sol' if vside > 0 else 'sag'}")
                    if yaw_err is not None and abs(yaw_err) > self.mo_align_tol:
                        self.cmd_pub.publish(self._heading_cmd(
                            0.0, self.mo_reference_yaw,
                            self.mo_align_kp, self.mo_align_max_omega))
                        return
                    self._mo_commit(
                        now, fwd, olat,
                        reason=(f"kutu cikista (ham iz |lat|={abs(olat):.2f}"
                                f" m, hiz={prog:+.2f} m/s)"),
                        allow_occupied=True)
                    return
            if occ or fresh:
                self.mo_line_clear_since = None
            else:
                if self.mo_line_clear_since is None:
                    self.mo_line_clear_since = now
                    # Kaybolma ANINI kaydet: yon ogrenme + pencere secimi.
                    self.mo_vanish_lat = lat
                    self.mo_vanish_vel = self._mo_lat_velocity()
                clear_t = (now - self.mo_line_clear_since).nanoseconds / 1e9
                # KAYBOLMA YONU OGRENME: flicker/yakin-uc donusu 1-2 sn'de
                # geri gorunur; bundan uzun suren gorunmezlik GERCEK cikistir
                # -> kaybolma tarafini ogren (kullanici stratejisi).
                if (self.mo_exit_side is None
                        and clear_t >= self.mo_exit_learn
                        and self.mo_vanish_lat is not None
                        and abs(self.mo_vanish_lat) > 0.2):
                    self.mo_exit_side = math.copysign(1.0, self.mo_vanish_lat)
                    self.get_logger().info(
                        "Kayar engel KAYBOLMA YONU ogrenildi: "
                        f"{'sol' if self.mo_exit_side > 0 else 'sag'} "
                        f"(|lat|~{abs(self.mo_vanish_lat):.2f} m)")
                # Hizli karar (0.4s) iki kosuldan biriyle: (a) kutu gercek
                # cikisa yakin kayboldu (|lat| >= exit_min), (b) kaybolma
                # yonu OGRENILMIS ve kutu O YONE giderken kayboldu. Aksi
                # halde UZUN pencere: yakin-uc donusunden geri gelen kutu
                # bu surede yeniden gorunur, bekleme surer (saha: 'yok olup
                # geri gelirken gecmeye kalkti' fixi).
                near_exit = (lat is not None
                             and abs(lat) >= self.mo_exit_min_lat)
                vanished_to_exit = (
                    self.mo_exit_side is not None
                    and self.mo_vanish_lat is not None
                    and math.copysign(1.0, self.mo_vanish_lat)
                    == self.mo_exit_side
                    and self.mo_vanish_vel is not None
                    and self.mo_vanish_vel * self.mo_exit_side
                    > self.mo_lat_vel_min)
                need = (self.mo_clear_confirm
                        if (near_exit or vanished_to_exit)
                        else self.mo_clear_long)
                if clear_t >= need:
                    if yaw_err is not None and abs(yaw_err) > self.mo_align_tol:
                        self.cmd_pub.publish(self._heading_cmd(
                            0.0, self.mo_reference_yaw,
                            self.mo_align_kp, self.mo_align_max_omega))
                        return
                    self._mo_commit(
                        now, fwd, lat,
                        reason=(f"hat bosaldi ({clear_t:.1f}s, "
                                f"{'cikis-yakini' if near_exit else 'uzun'}"
                                " pencere, cizgi karari)"))
                    return

        # ---- Kutu yolda ve ONUMUZDE: sokul veya bekle ----
        if on_road:
            self.mo_clear_since = None
            # Diskalifiye supabi: kutu hic tamamen cikmiyorsa, uzun bekleme
            # sonrasi kutu merkez cizgiden uzak yandayken gec.
            if (self._state_duration() > self.mo_max_wait
                    and lat is not None and abs(lat) > 1.0):
                self._mo_commit(now, fwd, lat, reason="max bekleme supabi")
                return
            if (fwd is not None and fwd > self.mo_wait_x + 0.5
                    and not self.mo_at_line):
                # Bekleme cizgisine kontrollu sokul (Nav2'ye birakma:
                # costmap kutu onunde belirsiz freeze yapabiliyor).
                # mo_at_line MANDALI: cizgiye bir kez oturulduysa sokulma
                # bir daha ACILMAZ — kimlik sicramasiyla fwd'nin buyumesi
                # (hayalet kutu) araci gercek kutunun hattina surukluyordu.
                self.cmd_pub.publish(self._heading_cmd(
                    self.mo_creep_speed, self.mo_reference_yaw,
                    self.mo_heading_kp, self.mo_heading_max_omega))
                return
            self.mo_at_line = True
            # Bekleme cizgisi: once durusu koridor yonune duzelt (yamuk
            # durup yamuk yone firlamayi onler), sonra DUR ve IZLE.
            if yaw_err is not None and abs(yaw_err) > self.mo_align_tol:
                self.cmd_pub.publish(self._heading_cmd(
                    0.0, self.mo_reference_yaw,
                    self.mo_align_kp, self.mo_align_max_omega))
                return
            # BIRINCIL KARAR: kutu parkur DISINA cikis aninda (taze + cikis
            # sinirini asmis + DISARI/duragan) ise hemen gec. Merkeze donen /
            # cikmayan tarafa giden / gorunmeyen kutuda gecmez (kullanici
            # stratejisi). allow_occupied: hattaki kutu izlenen kutunun kendisi.
            if self._mo_cross_is_safe():
                exit_side = ("sol" if (lat or 0) > 0 else "sag")
                self._mo_commit(
                    now, fwd, lat,
                    reason=(f"kutu parkur disina cikiyor ({exit_side}, "
                            f"lat={lat:.2f} m)" if lat is not None
                            else "kutu parkur disina cikiyor"),
                    allow_occupied=True)
                return
            # ONGORULU GECIS: kutunun bu taraftan CIKTIGI daha once
            # gozlemlendiyse ve kutu su an o cikisa dogru ilerleyip esige
            # go_margin kala geldiyse, tam cikmasini BEKLEMEDEN gec. Kutu
            # disari yonelirken pencere en genis: donmek icin once cikisa
            # varip geri gelmesi gerekir (>=4-5 sn), gecis ~1.5 sn surer.
            lat_vel = self._mo_lat_velocity()
            if (fresh and lat is not None and lat_vel is not None
                    and fwd is not None and fwd <= self.mo_commit_x):
                side = 1.0 if lat > 0 else -1.0
                outward = lat_vel * side > self.mo_lat_vel_min
                # Cikis esigi: olculmus exit_lat varsa (>=1.5'te gorunur
                # cikis) onu kullan; yoksa KAYBOLMA YONU ogrenilmisse ve
                # kutu o yone gidiyorsa mutlak taban yeterli (kullanici
                # kurali: 'yon biliniyorsa kutu o yone giderken commit').
                # Taban 1.3: ani donuste bile serit kenari >=3 s uzakta,
                # gecis ~2 s. Ters yonden gelen kutu (outward=False) hicbir
                # kosulda tetiklemez.
                exit_lat = self.mo_exit_lat.get(side)
                go_lat = None
                if exit_lat is not None:
                    go_lat = max(exit_lat - self.mo_go_margin,
                                 self.mo_go_min_lat)
                elif (self.mo_exit_side is not None
                        and side == self.mo_exit_side):
                    go_lat = self.mo_go_min_lat
                if go_lat is not None and outward and abs(lat) >= go_lat:
                    # allow_occupied: hatti dolduran, izledigimiz ve cikisa
                    # dogru giden kutunun KENDISI — engel sayilmaz.
                    self._mo_commit(
                        now, fwd, lat,
                        reason="ongorulu: kutu kaybolma yonune gidiyor",
                        allow_occupied=True)
                    return
            self._stop_vehicle()
            return

        # ---- Kutu TAMAMEN yol disinda (gorunmuyor ya da ucu bile disari) ----
        if self.mo_clear_since is None:
            self.mo_clear_since = now
            # Kaybolma anini siniflandir + OGREN: kutu DISARI yonelirken
            # kayboldu ise bu bir CIKIS gozlemidir -> cikis tarafi ve esigi
            # kaydet (sonraki cevrimde ongorulu gecis bunu kullanir).
            lat_vel = self._mo_lat_velocity()
            self.mo_vanish_exit = False
            if lat is not None and lat_vel is not None:
                side = 1.0 if lat > 0 else -1.0
                outward = lat_vel * side > self.mo_lat_vel_min
                # Mantiklilik: yol ICINDE kaybolan kutu 'cikti' sayilMAZ
                # (algi dusmesi olabilir) -> ogrenme yok, uzun teyit.
                if outward and abs(lat) >= self.mo_exit_min_lat:
                    self.mo_exit_lat[side] = max(
                        abs(lat), self.mo_exit_lat.get(side, 0.0))
                    self.mo_vanish_exit = True
                    self.get_logger().info(
                        "Kutu CIKISI ogrenildi: taraf="
                        f"{'sol' if side > 0 else 'sag'}, "
                        f"cikis |lat|~{abs(lat):.2f} m")
                elif outward:
                    self.get_logger().warn(
                        f"Kutu yol ICINDE kayboldu (|lat|~{abs(lat):.2f} m "
                        f"< {self.mo_exit_min_lat:.1f}): cikis SAYILMADI, "
                        "uzun teyit uygulanacak (algi dusmesi suphesi)")
        cleared = (now - self.mo_clear_since).nanoseconds / 1e9

        # Kutu cizgisine henuz UZAKSAK commit ETME: temiz yolda kontrollu
        # yaklas. (Uzaktan kor dash ya donuse tasiyordu ya da kutuya
        # varamadan bitip 'gecildi' sanilarak Nav2 freeze'ine yol aciyordu.)
        # Kutu geri yola girerse on_road dali devralir (bekleme cizgisi).
        if (fwd is not None and fwd > self.mo_commit_x
                and not self.mo_at_line):
            # mo_at_line mandali burada da gecerli: cizgiye oturulduysa
            # hayalet fwd buyumesi yaklasmayi yeniden ACAMAZ.
            self.cmd_pub.publish(self._heading_cmd(
                self.mo_approach_speed, self.mo_reference_yaw,
                self.mo_heading_kp, self.mo_heading_max_omega))
            return

        # Yakiniz: teyit -> hizalan -> gec. Teyit suresi iki kademeli:
        # kutu tamamen DISARIDAYSA veya DISARI YONELIRKEN kaybolduysa (cikis
        # gozlemi) kisa; yoldayken belirsiz kaybolduysa (duvar birlesmesi
        # suphesi) uzun — geri donuyorsa bu surede yeniden gorunur ve
        # on_road dali beklemeye dondurur.
        need = (self.mo_clear_confirm
                if (self._mo_box_fully_out(lat) or self.mo_vanish_exit)
                else self.mo_clear_long)
        if cleared < need:
            self._stop_vehicle()
            return
        if yaw_err is not None and abs(yaw_err) > self.mo_align_tol:
            self.cmd_pub.publish(self._heading_cmd(
                0.0, self.mo_reference_yaw,
                self.mo_align_kp, self.mo_align_max_omega))
            return
        self._mo_commit(
            now, fwd, lat,
            reason=("tamamen yol disinda gorunuyor" if fresh
                    else f"gorunmuyor ({cleared:.1f}s)"))

    def _mo_commit(self, now, fwd, lat, reason: str, allow_occupied=False):
        """Gecise commit: kacinma yonu + mesafe hedefi belirle, GEC fazina gec.

        fwd: kutu cizgisine kalan ileri mesafe; lat: kutunun koridor merkez
        cizgisine gore yanal ofseti (kacinma yonu bunun tersine kurulur).
        allow_occupied: SADECE ongorulu yol icin — hatti dolduran, izlenen
        ve cikisa dogru gittigi dogrulanmis kutunun kendisidir.
        """
        # SON KAPI: hat bolgesi fiziksel olarak doluysa gecis BASLAMAZ.
        # Strict kanal kutuyu kaybetmis olabilir (dar kenar gorunumu, duvar
        # birlesmesi, scan kesintisi) — ham kume kontrolu son sozu soyler.
        # _mo_line_occupied bayat kutu konumuna sabittir; _mo_path_blocked
        # aracin CANLI ileri koridorunu tarar (kutu farkli mesafede geri
        # girdiyse bunu yakalar — bayat-anchor kacirmasi = carpma fixi).
        if not allow_occupied and (self._mo_line_occupied()
                                   or self._mo_path_blocked()):
            self.get_logger().warn(
                f"COMMIT ENGELLENDI ({reason}): kutu hatti bolgesi DOLU "
                f"(ham kume kontrolu) — beklemeye devam | TESHIS "
                f"{self._mo_block_diag()}",
                throttle_duration_sec=2.0)
            self._stop_vehicle()
            return
        # CIKIS-ANI KAPISI (TUM commit yollari icin, tek dogruluk kaynagi):
        # kutu parkur DISINA cikmiyorsa (taze+cikis sinirini asmis+DISARI
        # degil) hicbir yol gecis baslatamaz. Bu, zaman-bazli 'gorunmuyor Xs',
        # max-bekleme VE eski sezgisel (allow_occupied) yollari da kapsar ->
        # kutu araca gelirken / donerken commit imkansiz.
        if not self._mo_cross_is_safe():
            self.get_logger().warn(
                f"COMMIT ENGELLENDI ({reason}): kutu parkur disina cikis "
                "aninda degil (yaklasan/merkeze donen/gorunmuyor) — "
                "beklemeye devam", throttle_duration_sec=2.0)
            self._stop_vehicle()
            return
        # Kacinma: kutunun oldugu/ciktigi tarafin TERSI.
        if lat is not None and abs(lat) > 0.2:
            self.mo_evade_sign = -math.copysign(1.0, lat)
        else:
            self.mo_evade_sign = 0.0
        # Hedef: kutu cizgisine kalan mesafe + gecis payi (sinirli).
        x_ref = fwd
        if x_ref is None or not math.isfinite(x_ref):
            x_ref = self.mo_wait_x
        self.mo_cross_target = max(
            self.mo_cross_dist_min,
            min(self.mo_cross_dist_max, x_ref + self.mo_cross_past))
        self.mo_crossing = True
        self.mo_cross_start_pos = self.odom_position
        self.mo_cross_start_time = now
        self.mo_clear_since = None
        self.mo_line_clear_since = None
        self.mo_at_line = False   # mandal: gecis basladi, sokulma serbest
        side_txt = ("sol" if self.mo_evade_sign < 0
                    else "sag" if self.mo_evade_sign > 0 else "orta")
        self.get_logger().info(
            f"Kayar engel gecisine COMMIT ({reason}); kutu={side_txt}, "
            f"kacinma={math.degrees(self.mo_evade_sign * self.mo_evade_rad):+.0f}"
            f" deg, hedef={self.mo_cross_target:.1f} m, "
            f"hiz={self.mo_cross_speed:.1f} m/s")

    def _handle_tabela(self):
        """Tabela okundu - komutu isle."""
        if not self.sign_command:
            self._change_state(State.SERIT_TAKIP)
            return

        parts = self.sign_command.split(":")
        sign_type = parts[0] if len(parts) > 0 else ""
        sign_value = parts[1] if len(parts) > 1 else ""

        if sign_type == "stop":
            # Rampa stop isareti (sartname 6.10) - en az 2 saniye dur.
            # P1-6: cmd_vel=0 tek basina egimli rampada kaymayi onlemez;
            # YARIS_TAMAMLANDI dalindaki gibi mekanik fren de uygulanmali.
            self._stop_vehicle()
            self._set_brake(True)
            if self._state_duration() > 2.0:
                self.sign_command = ""
                self._change_state(State.SERIT_TAKIP)

        elif sign_type == "parkur_sign":
            # Parkur asama tabelasi (sartname 6.2)
            # "11_end" = sign_11_end (etap 11 bitis, uzeri kirmizi). Eski
            # "end" degeri de kabul (backward-compat).
            if sign_value in ("end", "11_end"):
                # Etap 11 bitisi (uzeri kirmizi cizgili) = yaris sonu
                self.get_logger().info(
                    "Etap 11 bitis tabelasi algilandi — YARIS TAMAMLANDI"
                )
                self.sign_command = ""
                self._stop_vehicle()
                self._set_brake(True)
                self._change_state(State.YARIS_TAMAMLANDI)
                return
            self.get_logger().info(f"Parkur etap tabelasi: {sign_value}")
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

        elif sign_type == "speed_limit":
            # TYF sec.4.3 madde 11: hiz tabelasi -> Nav2 max_velocity guncelleme
            try:
                kmh = float(sign_value)
            except ValueError:
                kmh = None
            if kmh is not None and 1.0 <= kmh <= 80.0:
                self.active_speed_limit_kmh = kmh
                msg = Float32()
                msg.data = kmh
                self.speed_limit_pub.publish(msg)
                self.get_logger().info(f"Hiz limiti uygulandi: {kmh} km/h")
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

        else:
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

    def _handle_rampa(self):
        """Dik egim (kopru, %45): cikis rampasi / duz tepe / inis rampasi.

        Sartname §6.10: rampa uzerindeki 'stop' tabelalarinda TAM DUR, en az
        2 sn bekle, sonra devam (yapmayan puan alamaz). Durus stop TABELASINDA
        (zaman-tabanli DEGIL). Yon pitch isaretinden:
          YUKARI (ramp_dir>0): risk geri kayma -> nazik ileri kick + Nav2.
          ASAGI  (ramp_dir<0): risk kacus -> hiz-SINIRLI surus (yercekimi
                               ileri ceker; Nav2 hizlanirsa FSM tavana kirpar).
        EMNIYET FALLBACK: stop tabelasi hic gelmezse (YOLO miss), rampaya
        girisden ramp_safety_stop_dist gidilince EMNIYET durusu yapilir.
        Fazlar: SUR -> (stop tabelasi|fallback) DUR -> >=2 sn -> KALK -> SUR...
        """
        # Egim normallesti -> serit takibe don (tepe veya rampa dibi).
        if abs(self.current_pitch) < self.ramp_pitch_thresh * 0.5:
            self._set_brake(False)
            self._change_state(State.SERIT_TAKIP)
            return

        # --- FAZ: DURUYOR, 2 sn bekle, sonra kalkis ---
        if self.ramp_stopped and self.ramp_stop_start:
            # Bekleme boyunca override taze tut (arbiter Nav2'ye kaymasin).
            self._stop_vehicle()
            self._set_brake(True)
            wait_time = (self.get_clock().now()
                         - self.ramp_stop_start).nanoseconds / 1e9
            if wait_time >= self.ramp_stop_duration:
                self._set_brake(False)
                self.get_logger().info(
                    f"RAMPA: 2 sn bekleme tamam ({self.ramp_stop_reason}) — "
                    f"{'nazik ileri kalkis' if self.ramp_dir > 0 else 'hiz-sinirli inis'}")
                self.ramp_stopped = False
                self.ramp_stop_start = None
                self.ramp_stop_completed = True
                self.ramp_restart_start = self.get_clock().now()
            return

        # --- FAZ: DUR TETIGI — stop tabelasi / BEKLEYEN stop / emniyet fallback ---
        if not self.ramp_stop_completed and not self.ramp_stopped:
            # stop kaynagi: (a) su an gelen stop komutu, (b) duz zeminde
            # gorulup BEKLETILEN stop (arac simdi rampada -> uygula).
            stop_by_sign = (self.sign_command.split(":")[0] == "stop"
                            or self.pending_ramp_stop)
            traveled = 0.0
            if self.ramp_entry_pos is not None and self.odom_position is not None:
                traveled = math.hypot(
                    self.odom_position[0] - self.ramp_entry_pos[0],
                    self.odom_position[1] - self.ramp_entry_pos[1])
            # RAMPA ORTASI: sign/pending stop rampa GIRISINDE degil, ORTAYA
            # (climb_dist) varinca uygulanir (on-teker-rampada durus fixi).
            stop_ready = traveled >= self.ramp_stop_climb_dist
            stop_by_fallback = traveled >= self.ramp_safety_stop_dist
            if (stop_by_sign and stop_ready) or stop_by_fallback:
                self.ramp_stop_reason = (
                    "stop tabelasi" if (stop_by_sign and stop_ready)
                    else "EMNIYET fallback")
                if stop_by_sign and stop_ready:
                    self.sign_command = ""       # stop komutu tuketildi
                    self.pending_ramp_stop = False   # bekleyen stop tuketildi
                self._stop_vehicle()
                self._set_brake(True)
                self.ramp_stopped = True
                self.ramp_stop_start = self.get_clock().now()
                self.get_logger().info(
                    f"RAMPA: DUR ({self.ramp_stop_reason}, yol={traveled:.1f} m) "
                    "— fren aktif, 2 sn bekleniyor")
                return
            # Henuz stop yok: rampada SUR. Yon-farkli:
            if self.ramp_dir < 0:
                # ASAGI: yercekimi kacusu -> hiz-sinirli ileri (FSM surer).
                cmd = Twist()
                cmd.linear.x = self.ramp_descend_max_vel
                cmd.angular.z = 0.0
                self.cmd_pub.publish(cmd)
            # YUKARI: yayin yok -> Nav2 tork/yol-takibi ile tirmanir.
            return

        # --- FAZ: KALKIS (2 sn durus SONRASI) ---
        if self.ramp_stop_completed:
            if self.ramp_dir < 0:
                # ASAGI kalkis: geri kayma yok; kacusu onlemek icin hiz-sinirli
                # surus (yercekimi ileri iter, ileri kick GEREKMEZ). Rampa
                # dibine (pitch normal) varinca ustteki if SERIT_TAKIP'e gecer.
                cmd = Twist()
                cmd.linear.x = self.ramp_descend_max_vel
                cmd.angular.z = 0.0
                self.cmd_pub.publish(cmd)
                return
            # YUKARI kalkis: iki faz (geri kayma + patinaj onleme).
            #  Faz 1 (kick ~0.8sn): FSM DUZ ileri hizi rampalar (/cmd_vel/safety
            #    onceliklidir) -> geri kaymayi onle, hareketi baslat.
            #  Faz 2: FSM yayin yapmaz -> Nav2 merkezli yol-takibi tepeye surer.
            if self.ramp_restart_start is None:
                self.ramp_restart_start = self.get_clock().now()
            elapsed = (self.get_clock().now()
                       - self.ramp_restart_start).nanoseconds / 1e9
            if elapsed < self.ramp_kick_duration:
                vel = min(self.ramp_restart_max_vel,
                          self.ramp_restart_accel * elapsed)
                cmd = Twist()
                cmd.linear.x = vel
                cmd.angular.z = 0.0
                self.cmd_pub.publish(cmd)
            # else: yayin yok -> Nav2 devralir, ortalayarak surer

    def _handle_atis(self):
        """Atis modu: shooting node 3 deneme retry'i kendi yonetir."""
        # Atis bittiginde shooting node /shoot/status COMPLETED yayinlar
        if self.shoot_completed:
            self.get_logger().info("Atis tamamlandi - serit takibe don")
            self.shoot_completed = False
            self.target_sequence_completed = True
            self.target_detected = False
            self._change_state(State.SERIT_TAKIP)
            return

        # P1-8: shooting node kamera olur/deadlock olursa COMPLETED hic gelmez
        # ve arac ATIS_MODU'da sonsuz kilitlenir (parkurda durur -> diskalifiye).
        # FSM-side backstop: timeout asilinca atis iptal, abort yayinla, devam et.
        if self._state_duration() > self.atis_timeout_sec:
            self.get_logger().warn(
                f"ATIS timeout ({self.atis_timeout_sec:.0f}s) - shooting node "
                "COMPLETED yayinlamadi (kamera/deadlock?), atis iptal edilip "
                "parkura devam ediliyor")
            abort_msg = Bool()
            abort_msg.data = False  # shooting node'u disarm et (lazer guvenli)
            self.shoot_pub.publish(abort_msg)
            self.target_sequence_completed = True
            self.target_detected = False
            self._change_state(State.SERIT_TAKIP)
            return

        # Bir kez tetikle (idempotent: shooting node armed'i kontrol eder)
        if self._state_duration() < 0.2:
            shoot_msg = Bool()
            shoot_msg.data = True
            self.shoot_pub.publish(shoot_msg)
            self.get_logger().info("ATIS sekansi baslatildi")

    def _handle_hizlanma(self):
        """En yuksek hizda ivmelen; 11_end'i GEC, sonra RAMPALI guvenli durus.

        Fazlar:
          1  ivmelen (sprint_max_speed'e cik).
          1.5 11_end goruldu -> tabelayi NET gecmek icin pass_margin kadar
             TAM HIZDA git (arac 11_end hizasini kesin gecsin).
          2  decel: hizi rampali sifira dusur (fren cozulu, tekerlek serbest).
          3  dur + fren + bekleme -> YARIS_TAMAMLANDI (11_end) / IDLE (mesafe).
        Ani v=0 + fren YOK: guvenli, savurmayan durus.
        """
        if self.odom_position is None:
            self._stop_vehicle()
            self._set_brake(True)
            return
        if self.sprint_start_position is None:
            self.sprint_start_position = self.odom_position
            self.state_start_time = self.get_clock().now()
            self._set_brake(False)

        # --- FAZ 3: durdu, bekle, sonra terminal/idle ---
        if self.sprint_stop_start is not None:
            self._stop_vehicle()
            self._set_brake(True)
            stopped_for = (
                self.get_clock().now() - self.sprint_stop_start
            ).nanoseconds / 1e9
            if stopped_for >= self.sprint_stop_hold_sec:
                # 11_end goruldu ise yaris resmi olarak bitti (terminal);
                # gorulmediyse (mesafe/timeout bitisi) operatore don.
                if self.sprint_end_sign_seen:
                    self._change_state(State.YARIS_TAMAMLANDI)
                else:
                    self._change_state(State.BEKLEME_IDLE)
            return

        # --- FAZ 1.5: 11_END'I GEC — tabelayi net gecmek icin pass_margin
        # kadar TAM HIZDA git, sonra decel'e gec. (Sadece 11_end tetigi;
        # mesafe/timeout bitisinde bu faz atlanir, dogrudan decel.)
        if self.sprint_pass_start_pos is not None:
            passed = math.hypot(
                self.odom_position[0] - self.sprint_pass_start_pos[0],
                self.odom_position[1] - self.sprint_pass_start_pos[1])
            if passed >= self.sprint_pass_margin_m:
                self.sprint_pass_start_pos = None
                self.sprint_decel_active = True
                self.get_logger().info(
                    f"11_end gecildi ({passed:.2f} m) — guvenli (rampali) "
                    f"durus basliyor (v={self.sprint_cmd_v:.2f} m/s, "
                    f"decel={self.sprint_decel_mps2:.1f} m/s^2)")
            else:
                # Tabelayi gecerken TAM HIZ koru (ivme zaten tavanda).
                cmd = Twist()
                cmd.linear.x = self.sprint_cmd_v
                cmd.angular.z = 0.0
                self.cmd_pub.publish(cmd)
                return

        # --- FAZ 2: guvenli (rampali) durus — hiz kademeli sifira iner ---
        if self.sprint_decel_active:
            # Fren COZULU kalsin ki tekerlek serbestce yavaslasin (NC fren
            # ani kilitlerdi = ani durus). dt sabit: FSM loop 20 Hz (0.05 s).
            self.sprint_cmd_v = max(
                0.0, self.sprint_cmd_v - self.sprint_decel_mps2 * 0.05)
            if self.sprint_cmd_v <= self.sprint_stop_speed_eps:
                # Yeterince yavasladi: tam dur + fren + bekleme fazina gec.
                self.sprint_cmd_v = 0.0
                self._stop_vehicle()
                self._set_brake(True)
                self.sprint_stop_start = self.get_clock().now()
                self.get_logger().info("HIZLANMA guvenli durus tamam: "
                                       "arac durdu, fren aktif")
                return
            cmd = Twist()
            cmd.linear.x = self.sprint_cmd_v
            cmd.angular.z = 0.0
            self.cmd_pub.publish(cmd)
            return

        # --- FAZ 1: ivmelen; bitis kosulunda RAMPALI DURUSA gec ---
        distance = math.hypot(
            self.odom_position[0] - self.sprint_start_position[0],
            self.odom_position[1] - self.sprint_start_position[1],
        )
        if self.sprint_end_sign_seen:
            # 11_end goruldu: ANI durma YOK. Once tabelayi NET gec (FAZ 1.5:
            # pass_margin kadar tam hizda), sonra rampali durus. Boylece
            # arac 11_end hizasini kesin gecmis olur (kullanici istegi).
            self.sprint_pass_start_pos = self.odom_position
            self.get_logger().info(
                f"HIZLANMA bitti (11_end tabelasi): mesafe={distance:.2f} m; "
                f"tabela GECILIYOR ({self.sprint_pass_margin_m:.1f} m tam "
                f"hiz), sonra guvenli durus")
            return
        if (distance >= self.sprint_distance_m
                or self._state_duration() >= self.sprint_timeout_sec):
            # 11_end GORULMEDI (mesafe/timeout emniyet bitisi): gecilecek
            # tabela yok, dogrudan rampali durusa gec.
            self.sprint_decel_active = True
            self.get_logger().info(
                f"HIZLANMA bitti (mesafe/sure): mesafe={distance:.2f} m; "
                f"guvenli (rampali) durus basliyor (v={self.sprint_cmd_v:.2f} "
                f"m/s, decel={self.sprint_decel_mps2:.1f} m/s^2)")
            return

        self.sprint_cmd_v = min(
            self.sprint_max_speed_mps,
            self.sprint_acceleration_mps2 * self._state_duration(),
        )
        cmd = Twist()
        cmd.linear.x = self.sprint_cmd_v
        cmd.angular.z = 0.0
        self.cmd_pub.publish(cmd)

    def _handle_acil(self):
        """Acil durdurma - motorsuz, frenli."""
        self._stop_vehicle()
        self._set_brake(True)

    def _handle_yaris_tamamlandi(self):
        """Etap 11 bitis tabelasi sonrasi terminal durum: arac kilitli durur."""
        self._stop_vehicle()
        self._set_brake(True)

    def _handle_ana_tamamlandi(self):
        """Ana parkur bitti: frenli bekleme. Operator araci hizlanma
        parkuruna tasir ve start_sprint verir (_command_cb kabul eder)."""
        self._stop_vehicle()
        self._set_brake(True)

    # ============================================================
    # Yardimci fonksiyonlar
    # ============================================================
    def _stop_vehicle(self):
        cmd = Twist()
        self.cmd_pub.publish(cmd)

    def _set_brake(self, engage: bool):
        msg = Bool()
        msg.data = engage
        self.brake_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = FSMNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
