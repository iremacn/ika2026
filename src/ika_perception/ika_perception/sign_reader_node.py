"""
Tabela Yorumlayici Node'u — SIRALI + MESAFELI + GECINCE-TETIKLE

YOLO detection'larini FSM komutlarina cevirir. OCR yok — 14 sinifli tabela
modeli (sign_01..sign_11, sign_11_end, sign_stop) etap numarasini ve bitis
tabelasini dogrudan saglar.

GERCEK YOLO'ya gecis problemi: kamera 3 tabelayi birden 10 m oteden gorur;
"gormek" != "varmak". Eski surum en yuksek skorlu tabelayi gorur gormez
yayinliyordu -> yanlis etap gecisleri. Cozum 3 katman (SignSequencer):

  KATMAN 1 — SIRA ONCELIGI: sartname etap sirasini garanti eder (1..11).
    Yalniz beklenen siradaki etap kabul edilir (kacirilan tabela icin
    skip_tolerance kadar ileri tolere edilir). Sirasi gelmeyen tabela
    'ileride, henuz siram degil' diye yok sayilir.
  KATMAN 2 — MESAFE KAPISI: tabela boyu bilinir; pinhole ile mesafe
    kestirilir (d = f_px * H_gercek / h_piksel). Aday ancak YAKINA gelince
    (near_dist_m) tetik adayi olur; uzak tespit sadece bilgidir.
  KATMAN 3 — GECINCE TETIKLE: etap siniri tabelanin KONUMUdur, ilk
    gorulme ani degil. Yakinlasip ARM olan tabela ya kadraj kenarina
    kayip kaybolunca ya da yakinken gorunmez olunca (hizasi gecildi)
    tetiklenir — mock'un 'gecince tetikler' semantiginin goruntu karsiligi;
    sim/mock davranisiyla birebir ayni kalir.

STOP ayri kanal: stop tabelasinin YANINDA durulur (gecilmez) -> yakinlik
tetigi + tekrar-kurma suresi (parkurda birden fazla stop var).

Subscriber:
  /detections (vision_msgs/Detection2DArray) — yolo_detector_node ciktisi
  /camera/front/camera_info (sensor_msgs/CameraInfo) — odak (fx) otomatik

Yayin:
  /sign/command (String):
    "parkur_sign:N"      N = 1..11 (etap girisi)
    "parkur_sign:11_end" (etap 11 bitisi = yaris sonu)
    "stop"               (rampa stop)
"""

import re

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

try:
    from vision_msgs.msg import Detection2DArray
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

try:
    from sensor_msgs.msg import CameraInfo
    _HAS_CAMERA_INFO = True
except ImportError:
    _HAS_CAMERA_INFO = False


SIGN_RE = re.compile(r"^sign_(\d{2})$")

# sign_11_end sirada 11'den sonra gelir; ic temsili etap 12.
END_STAGE = 12


def _class_to_stage(class_id: str):
    """YOLO sinif adini sira numarasina cevir (stop haric; None = ilgisiz)."""
    if class_id == "sign_11_end":
        return END_STAGE
    m = SIGN_RE.match(class_id)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 11:
            return n
    return None


def _stage_to_command(stage: int) -> str:
    if stage == END_STAGE:
        return "parkur_sign:11_end"
    return f"parkur_sign:{stage}"


class SignSequencer:
    """Katman 1+2+3 karar cekirdegi — saf Python, offline test edilebilir.

    update() her algilama karesinde cagrilir; yayinlanacak komutlarin
    listesini dondurur. Zaman 't' saniye cinsinden monoton olmalidir.
    """

    def __init__(self, focal_px=293.0, sign_height_m=0.5, near_dist_m=3.0,
                 stop_dist_m=2.0, pass_confirm_sec=0.5, edge_frac=0.8,
                 min_near_frames=3, skip_tolerance=1, stop_rearm_sec=4.0,
                 image_width=640, near_dist_overrides=None, start_stage=0):
        self.focal_px = focal_px
        self.sign_height_m = sign_height_m
        self.near_dist_m = near_dist_m
        self.stop_dist_m = stop_dist_m
        self.pass_confirm_sec = pass_confirm_sec
        self.edge_frac = edge_frac
        self.min_near_frames = min_near_frames
        self.skip_tolerance = skip_tolerance
        self.stop_rearm_sec = stop_rearm_sec
        self.image_width = image_width
        # Etap-bazli yakinlik kapisi override'i (etap -> metre). Belirli
        # etaplarin ERKEN tetiklenmesi gerektiginde kullanilir. Kayar engel
        # etabi (6) kutu gorus alanina girmeden BASLAMALI (FSM'in kayar engel
        # gecis mantigi ancak current_stage==mo_stage iken devrededir; ge\c
        # tetik -> Nav2 kutuyu statik engel sanip cakisir). Bu yuzden 6 daha
        # uzaktan (tabelayi ilk net gordugu ~9 m) arm edilir. Sik tabelali
        # koridor-3 (7-10) global 3 m'de kalir; sira katmani zaten korur.
        self.near_dist_overrides = dict(near_dist_overrides or {})

        # Son tetiklenen etap. Normalde 0 (parkur basi). Ama koridor-3 test
        # kosusu (parkur:=dik) sign_07 sonrasi spawn olur -> sign_08'i sira
        # kapisiyla reddetmemek icin start_stage ile ileri kaydirilir (7).
        self.stage = int(start_stage)
        self._cands = {}          # etap -> aday izleme durumu
        self._stop_frames = 0     # stop yakinlik kare sayaci
        self._stop_last_trigger = None

    # -- yardimcilar ------------------------------------------------------
    def _near_limit(self, stage: int) -> float:
        return self.near_dist_overrides.get(stage, self.near_dist_m)

    def _distance(self, bbox_h_px: float) -> float:
        if bbox_h_px <= 1.0:
            return float("inf")
        return self.focal_px * self.sign_height_m / bbox_h_px

    def _allowed_stages(self):
        lo = self.stage + 1
        hi = min(self.stage + 1 + self.skip_tolerance, END_STAGE)
        return range(lo, hi + 1)

    # -- ana guncelleme ---------------------------------------------------
    def update(self, detections, t: float):
        """detections: [(class_id, cx_px, bbox_h_px), ...] (conf-filtreli).

        Donus: yayinlanacak komut string listesi (genelde bos ya da 1).
        """
        commands = []
        allowed = set(self._allowed_stages())
        seen_stages = set()
        stop_seen_near = False

        for class_id, cx, bbox_h in detections:
            if class_id == "sign_stop":
                if self._distance(bbox_h) <= self.stop_dist_m:
                    stop_seen_near = True
                continue
            stg = _class_to_stage(class_id)
            if stg is None or stg not in allowed:
                continue  # KATMAN 1: sirasi degil -> yok say
            seen_stages.add(stg)
            dist = self._distance(bbox_h)
            c = self._cands.setdefault(
                stg, {"near": 0, "armed": False, "last_seen": t,
                      "last_cx": cx, "last_dist": dist})
            c["last_seen"] = t
            c["last_cx"] = cx
            c["last_dist"] = dist
            if dist <= self._near_limit(stg):  # KATMAN 2: yakin mi?
                c["near"] += 1
                if c["near"] >= self.min_near_frames:
                    c["armed"] = True
            else:
                c["near"] = 0
            # ERKEN ETAP (override'li: kayar engel/dik egim hazirligi):
            # SIRADAKI etapsa GORUR GORMEZ (arm aninda) tetikle — tabelayi
            # gecmeyi bekleme. Etap ATLAMA (stage+2) sight ile yapilmaz;
            # onun icin 3b'de YAKIN-gecis kaniti gerekir (uzak YOLO
            # titremesi '7->9 atladi' vakasini uretmisti). Kenar-cikis
            # tetigi (3a) erken etaplar icin gereksiz/riskli — atlanir.
            if stg in self.near_dist_overrides:
                if c["armed"] and stg == self.stage + 1:
                    commands.append(self._trigger(stg))
                    allowed = set(self._allowed_stages())
                continue
            # KATMAN 3a: ARM'li tabela kadraj kenarina kaydi -> hizadan
            # gecis basliyor.
            half_w = self.image_width / 2.0
            if c["armed"] and abs(cx - half_w) >= self.edge_frac * half_w:
                commands.append(self._trigger(stg))
                allowed = set(self._allowed_stages())

        # KATMAN 3b: ARM'li aday bu karede GORUNMEDIYSE ve yeterince
        # suredir kayipsa -> hizasi gecildi.
        for stg in sorted(list(self._cands.keys())):
            c = self._cands.get(stg)
            if c is None or stg in seen_stages:
                continue
            if stg not in allowed:
                self._cands.pop(stg, None)
                continue
            gap = t - c["last_seen"]
            if c["armed"] and gap >= self.pass_confirm_sec:
                # Erken etapta (override) UZAK kaybolma gecis kaniti DEGIL
                # (YOLO titremesi olabilir): son gorus global yakinlik
                # esiginden uzaksa tetikleme, adayi sifirla (tekrar
                # gorununce yeniden arm olur).
                if (stg in self.near_dist_overrides
                        and c.get("last_dist", 0.0) > self.near_dist_m):
                    self._cands.pop(stg, None)
                    continue
                commands.append(self._trigger(stg))
                allowed = set(self._allowed_stages())
            elif not c["armed"] and gap >= 1.0:
                self._cands.pop(stg, None)   # uzaktan gorunup kaybolan aday

        # STOP kanali: yakinlik tetigi + tekrar-kurma (stop'ta DURULUR,
        # gecilmez; parkurda birden fazla stop tabelasi var).
        if stop_seen_near:
            rearmed = (self._stop_last_trigger is None
                       or t - self._stop_last_trigger >= self.stop_rearm_sec)
            if rearmed:
                self._stop_frames += 1
                if self._stop_frames >= self.min_near_frames:
                    self._stop_frames = 0
                    self._stop_last_trigger = t
                    commands.append("stop")
        else:
            self._stop_frames = 0

        return commands

    def _trigger(self, stage: int) -> str:
        self.stage = stage
        for s in list(self._cands.keys()):
            if s <= stage:
                self._cands.pop(s, None)
        return _stage_to_command(stage)


class SignReaderNode(Node):
    def __init__(self):
        super().__init__("sign_reader")

        self.declare_parameter("detections_topic", "/detections")
        self.declare_parameter("confidence_threshold", 0.6)
        # cooldown_sec: ESKI parametre — sirali mimaride kullanilmiyor
        # (sira sayaci tekrarlari yapisal olarak engeller). Param dosyalari
        # kirilmasin diye deklarasyon korunuyor.
        self.declare_parameter("cooldown_sec", 3.0)
        # --- SignSequencer parametreleri ---
        # focal_px: on kamera yatay odak (piksel). 0 -> camera_info'dan
        # otomatik alinir (onerilen). Varsayilan sim on kamerasi:
        # fx = (640/2)/tan(95deg/2) ~ 293.
        self.declare_parameter("focal_px", 0.0)
        self.declare_parameter("camera_info_topic", "/camera/front/camera_info")
        # !!! SAHA: gercek etap tabelasinin FIZIKSEL yuksekligi (m) sartname/
        # olcumle teyit edilip guncellenmeli — mesafe kapisinin olcegi buna
        # bagli (yanlis boy = yanlis mesafe = yanlis tetik noktasi).
        self.declare_parameter("sign_height_m", 0.5)
        # Yakinlik kapisi: koridor 3'te tabelalar 1.36 m arayla — esik
        # tabela araligindan buyukse bile SIRA katmani yanlis etapa izin
        # vermez; yine de gecis noktasi hassasiyeti icin 3.0 m secildi.
        self.declare_parameter("near_dist_m", 3.0)
        # Etap-bazli erken tetik override'i: "etap:metre" listesi.
        # Ornek ["6:9.0"] -> etap 6 tabelasi 9 m'den arm edilir (kayar engel
        # haz\irligi kutu gorunmeden baslasin). ROS dict desteklemedigi icin
        # string listesi olarak alinir; koridor-3 sik tabelalar override'siz
        # kalir (global near_dist_m gecerli).
        self.declare_parameter("near_dist_overrides", [""])
        self.declare_parameter("stop_dist_m", 2.0)
        self.declare_parameter("pass_confirm_sec", 0.5)
        self.declare_parameter("edge_frac", 0.8)
        self.declare_parameter("min_near_frames", 3)
        self.declare_parameter("skip_tolerance", 1)
        self.declare_parameter("stop_rearm_sec", 4.0)
        self.declare_parameter("image_width", 640)
        # Baslangic etabi: koridor-3 test kosusu (parkur:=dik) sign_07
        # sonrasi spawn olur; 0'da baslarsa sign_08'i sira kapisiyla
        # reddeder. Bu test icin 7 verilir (sign_08 SIRADAKI etap olur).
        self.declare_parameter("start_stage", 0)

        det_topic = self.get_parameter("detections_topic").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value

        focal = float(self.get_parameter("focal_px").value)
        self._focal_from_info = focal <= 0.0
        overrides = self._parse_near_overrides(
            self.get_parameter("near_dist_overrides").value)
        self.seq = SignSequencer(
            focal_px=focal if focal > 0.0 else 293.0,
            sign_height_m=float(self.get_parameter("sign_height_m").value),
            near_dist_m=float(self.get_parameter("near_dist_m").value),
            stop_dist_m=float(self.get_parameter("stop_dist_m").value),
            pass_confirm_sec=float(
                self.get_parameter("pass_confirm_sec").value),
            edge_frac=float(self.get_parameter("edge_frac").value),
            min_near_frames=int(self.get_parameter("min_near_frames").value),
            skip_tolerance=int(self.get_parameter("skip_tolerance").value),
            stop_rearm_sec=float(self.get_parameter("stop_rearm_sec").value),
            image_width=int(self.get_parameter("image_width").value),
            near_dist_overrides=overrides,
            start_stage=int(self.get_parameter("start_stage").value),
        )
        if self.seq.stage:
            self.get_logger().info(
                f"Baslangic etabi={self.seq.stage} (koridor-3 test kosusu)")
        if overrides:
            self.get_logger().info(
                f"Etap-bazli erken tetik override: {overrides}")

        self.sign_pub = self.create_publisher(String, "/sign/command", 10)

        if not _HAS_VISION_MSGS:
            self.get_logger().error(
                "vision_msgs yok — sign_reader devre disi. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )
            return

        self.create_subscription(
            Detection2DArray, det_topic, self._det_cb, 10
        )
        self._info_sub = None
        if self._focal_from_info and _HAS_CAMERA_INFO:
            self._info_sub = self.create_subscription(
                CameraInfo,
                self.get_parameter("camera_info_topic").value,
                self._info_cb, 10)

        self.get_logger().info(
            "Sign reader (SIRALI+MESAFELI+GECINCE) baslatildi. "
            f"Topic: {det_topic} conf>={self.conf_thresh} "
            f"focal={'auto' if self._focal_from_info else self.seq.focal_px} "
            f"tabela_boy={self.seq.sign_height_m} m "
            f"yakin<{self.seq.near_dist_m} m"
        )

    def _info_cb(self, msg):
        """camera_info'dan fx + goruntu genisligi — BIR KEZ alinir.

        Abonelik ilk gecerli mesajdan sonra kapatilir; onceki surum her
        mesajda log basip terminali boguyordu (saha geri bildirimi).
        """
        fx = float(msg.k[0]) if len(msg.k) >= 1 else 0.0
        if fx > 0.0:
            self.seq.focal_px = fx
            self.seq.image_width = int(msg.width)
            self._focal_from_info = False
            self.get_logger().info(
                f"camera_info alindi: fx={fx:.1f} px, w={msg.width}")
            if self._info_sub is not None:
                self.destroy_subscription(self._info_sub)
                self._info_sub = None

    def _det_cb(self, msg):
        t = self.get_clock().now().nanoseconds / 1e9
        dets = []
        for det in msg.detections:
            if not det.results:
                continue
            hyp = det.results[0].hypothesis
            if float(hyp.score) < self.conf_thresh:
                continue
            dets.append((
                hyp.class_id,
                float(det.bbox.center.position.x),
                float(det.bbox.size_y),
            ))
        # TANI LOGU (1 Hz): ne gorundu, kac m, arm durumu, ne bekleniyor.
        # 'Tabelayi gordu ama etap ilerlemedi' vakalarini teshis eder.
        sign_dets = [d for d in dets if d[0] != "sign_stop"]
        if sign_dets:
            allowed = list(self.seq._allowed_stages())
            parts = []
            for cid, cx, bh in sign_dets:
                stg = _class_to_stage(cid)
                d = self.seq._distance(bh)
                arm = self.seq._cands.get(stg, {}).get("armed", False) \
                    if stg is not None else False
                near = self.seq._cands.get(stg, {}).get("near", 0) \
                    if stg is not None else 0
                parts.append(
                    f"{cid}(d={d:.1f}m cx={cx:.0f} near={near} "
                    f"arm={'Y' if arm else 'N'})")
            self.get_logger().info(
                f"[SIGN] gorunen={parts} beklenen_etap={allowed} "
                f"son_etap={self.seq.stage}",
                throttle_duration_sec=1.0)
        for cmd in self.seq.update(dets, t):
            out = String()
            out.data = cmd
            self.sign_pub.publish(out)
            self.get_logger().info(
                f"Sign yayinlandi: {cmd} (etap={self.seq.stage})")

    @staticmethod
    def _parse_near_overrides(raw):
        """['6:9.0', '3:5'] -> {6: 9.0, 3: 5.0}. Bos/hatali ogeler atlanir."""
        out = {}
        for item in (raw or []):
            item = str(item).strip()
            if not item or ":" not in item:
                continue
            stg_s, dist_s = item.split(":", 1)
            try:
                out[int(stg_s)] = float(dist_s)
            except ValueError:
                continue
        return out

    @staticmethod
    def _class_to_command(class_id: str):
        """YOLO sinif adini /sign/command formatina cevir (geri uyum API)."""
        if class_id == "sign_stop":
            return "stop"
        stg = _class_to_stage(class_id)
        if stg is not None:
            return _stage_to_command(stg)
        return None


def main(args=None):
    rclpy.init(args=args)
    node = SignReaderNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
