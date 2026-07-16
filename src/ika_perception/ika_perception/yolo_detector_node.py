"""
YOLOv8 Nesne Algilama Node'u — Multi-Model Loader

17 sinif (Hikmet'in egittigi 3 modelin birlesimi):
  cone, barrier,
  sign_01..sign_11, sign_11_end, sign_stop,
  slider, target

Sartname §6.2: her etap icin "giris" + "bitis" (uzeri kirmizi cizgili) tabelasi
var — Hikmet sadece sign_11_end ayri egitmis (etap 11 bitisi = yaris sonu).
'slider' = §6.8 kayar engel (moving_obstacle Turkce karsiligi).

Mimari: 3 paralel model
  cone_best.pt     : cone uzman modeli (1 sinif)
  barrier_best.pt  : barrier uzman modeli (1 sinif)
  best-3.pt        : genel model (15 sinif — tum tabelalar + slider + target)

Her frame icin tum modeller sirayla cagrilir, sonuclar birlestirilir.
Eksik .pt dosyalari baslangicta uyari ile atlanir (graceful skip).

Ciktilar:
  /detections                    (vision_msgs/Detection2DArray)
  /perception/detection_image    (gorsellestirme)
  /perception/obstacle_cloud     (PointCloud2 - Nav2 costmap)
  /perception/obstacle_points    (PointCloud2 alias - Algoritma Listesi)

TensorRT: model yolu .engine olursa otomatik kullanilir; yoksa ayni isimli
.pt dosyasina fallback yapilir.
Hedef: 55-60 FPS Jetson Orin Nano (VeriSeti Rehber sec.7.3).
"""

import os
import struct

import cv2

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, PointCloud2, PointField, CameraInfo
from std_msgs.msg import Header, Int32
from cv_bridge import CvBridge

try:
    from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False


# 17 sinif — Hikmet'in egittigi 3 modelin birlesimi (cone + barrier + best-3)
# Tabelalar §6.2 mantigi: 11 etap, sign_NN giris + sign_11_end bitis.
CLASS_NAMES = [
    "cone",         # §6.7 Trafik konisi (Asama 5)
    "barrier",      # §6.1 Yol kenari bariyer
    "sign_01", "sign_02", "sign_03", "sign_04", "sign_05",
    "sign_06", "sign_07", "sign_08", "sign_09", "sign_10",
    "sign_11",      # §6.2 Etap girisi tabelalari (Arial Black 60cm)
    "sign_11_end",  # §6.2 Etap 11 bitisi (uzeri kirmizi cizgili) = yaris sonu
    "sign_stop",    # §6.10 Rampa stop isareti (Asama 8, 10)
    "slider",       # §6.8 Kayar engel = moving_obstacle (kamera dogrulama)
    "target",       # §6.9 A3 atis hedefi (Asama 9)
]

# Nav2 costmap'e eklenen fiziksel engel siniflari.
# Tabelalar (sign_*) FSM tetikleyicidir, costmap'e girmez.
# target atis hedefidir, engel degil.
# slider (kayar engel) costmap'e girer — LIDAR tracker primary, kamera redundant.
OBSTACLE_CLASSES = {"cone", "barrier", "slider"}


def _parse_model_spec(spec: str):
    """\"path:cls1,cls2\" -> (path, [cls1, cls2])"""
    if ":" not in spec:
        raise ValueError(f"Model spec format hatali (path:cls1,cls2,...): {spec}")
    path, cls_str = spec.split(":", 1)
    classes = [c.strip() for c in cls_str.split(",") if c.strip()]
    return path.strip(), classes


def _fallback_model_path(path: str):
    """TensorRT engine yoksa ayni isimli .pt dosyasina dus."""
    root, ext = os.path.splitext(path)
    if ext != ".engine":
        return None
    fallback = root + ".pt"
    return fallback if os.path.exists(fallback) else None


def _normalize_class_name(name: str) -> str:
    """Model ic sinif adini ADR-004 kanonik adina indirger.

    cone_best.pt (temp/duba_egitim, Roboflow) ic adi 'Duba' — normalizasyon
    + duba->cone eslemesi olmadan 'duba' CLASS_NAMES'te bulunamaz, id_map bos
    kalir ve koni modeli KOMPLE atlanirdi (koni slalom = pas gecilemez etap).
    """
    n = name.strip().lower()
    # Roboflow 'Duba' koni modeli (temp/duba_egitim): ic sinif adi 'Duba'
    # -> kanonik 'cone'. Aksi halde 'duba' CLASS_NAMES'te olmadigindan model
    # atlanir (koni katmani calismaz).
    if n == "duba":
        return "cone"
    return n


# Ensemble hakemligi: tek-sinif uzman modeller (cone/barrier) kirmizi
# cerceveli etap tabelalarinda YUKSEK guvenli sahte pozitif uretiyor
# (2026-07-08 gercek foto testi: etap tabelasi -> 'Cone' 0.88-0.90 +
# 'barrier' 0.79-0.82; best-3 ayni kutuda tabelayi 0.94-0.99 ile gordu).
# Tabela fiziksel engel degildir: ortusme varsa tabela/hedef kazanir,
# engel tespiti costmap'e ve FSM'e gitmez. Gercek duba/bariyer tabela
# kutusuyla ortusmeyecegi icin etkilenmez.
SUPPRESSOR_CLASSES = frozenset(
    c for c in CLASS_NAMES if c.startswith("sign_")
) | {"target"}
SUPPRESSIBLE_CLASSES = frozenset({"cone", "barrier"})


def _overlap_ratio(box, ref_box):
    """box'un ref_box ile kesisen alaninin box alanina orani (0..1)."""
    ix1 = max(box[0], ref_box[0])
    iy1 = max(box[1], ref_box[1])
    ix2 = min(box[2], ref_box[2])
    iy2 = min(box[3], ref_box[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])
    if area <= 0.0:
        return 0.0
    return inter / area


def _suppress_sign_overlaps(detections, overlap_thresh=0.5):
    """Tabela/hedef kutusuyla ortusen cone/barrier tespitlerini ele.

    detections: [(cls_name, conf, x1, y1, x2, y2), ...]
    Kural: cone/barrier kutusunun alaninin >= overlap_thresh'i bir
    tabela/target kutusunun icindeyse sahte pozitif sayilir ve elenir.
    """
    suppressors = [d for d in detections if d[0] in SUPPRESSOR_CLASSES]
    if not suppressors:
        return detections
    kept = []
    for det in detections:
        if det[0] in SUPPRESSIBLE_CLASSES and any(
                _overlap_ratio(det[2:6], s[2:6]) >= overlap_thresh
                for s in suppressors):
            continue
        kept.append(det)
    return kept


class YoloDetectorNode(Node):
    def __init__(self):
        super().__init__("yolo_detector")

        # Varsayilan ADR-004 ensemble; launch/config bunu .engine yollarıyla override edebilir.
        self.declare_parameter("models", [
            "models/cone_best.pt:cone",
            "models/barrier_best.pt:barrier",
            (
                "models/best-3.pt:"
                "sign_01,sign_02,sign_03,sign_04,sign_05,sign_06,"
                "sign_07,sign_08,sign_09,sign_10,sign_11,sign_11_end,"
                "sign_stop,slider,target"
            ),
        ])
        self.declare_parameter("confidence_threshold", 0.5)
        self.declare_parameter("device", "0")
        self.declare_parameter("input_topic", "/camera/front/image_raw")
        self.declare_parameter("publish_viz", True)
        self.declare_parameter("obstacle_depth_m", 5.0)
        # KONI KATMANI (§6.7): 2B LIDAR koniyi UCTAN (kucuk kesit) gorur veya
        # kisa koniyi tarama duzleminin altinda birakip HIC gormez; tek nokta
        # isaretlenirse planlayici tabana sokulur. Cozum: koni tespitini
        # costmap'e taban capinda DIK BIR SILINDIR olarak bas -> yatay taban
        # diski (ileri x yanal, yaricap ~0.20 m; §6.7 konisi ~40 cm taban) +
        # yer temasindan koni tepesine dikey kolon. Dikey kolon SART: tek
        # yer-seviyesi disk (odom z~0) nav2 min_obstacle_height=0 sinirinda
        # kalip hafif pitch'te (slalom civari rampa ±8°) filtreleniyor ->
        # koni isaretlenmiyor, arac konilere daliyordu. Kolon her zaman
        # bandin ORTASINA en az bir seviye dusurur.
        self.declare_parameter("cone_base_radius_m", 0.20)
        self.declare_parameter("cone_disc_step_m", 0.05)  # ~costmap cozunurlugu
        self.declare_parameter("cone_height_m", 0.50)     # dikey kolon boyu
        self.declare_parameter("cone_z_step_m", 0.20)     # kolon dusey adimi
        # KONI ETAP KAPISI: koni fiziksel olarak SADECE etap 5 (slalom §6.7)
        # bulunur. Diger etaplarda 'koni' tespiti cogunlukla etap tabelasi
        # sahte-pozitifidir. Ancak tabelasiz karede koni GERCEK olabilir ->
        # kapi yalniz karede TABELA/HEDEF VARKEN bastirir (kullanici istegi:
        # 'tabelasiz yerde koni gorursen bozma'). FSM /fsm/current_stage
        # yayinlamiyorsa (stage=None) kapi kapali kalir (koniye dokunma).
        self.declare_parameter("cone_stage", 5)
        # YER-DUZLEMI PROJEKSIYONU: koni/engel bbox ALT kenari yere degdigi
        # icin, gercek kamera ic parametreleri (camera_info) + kamera yer
        # yuksekligi ile engelin GERCEK yer konumu bulunur. Eski 'fx=w' +
        # bbox-genislik derinligi cok kaba idi (fx=640 iken gercek ~293 -> 2.2x
        # yanal hata; disk konileri yanlis yere isaretliyordu -> base kacinmasi
        # calismiyordu). Kamera yatay (URDF rpy 0) + yer duz varsayimi.
        # Yukseklik: base_link 0.395 m + kamera z 0.14 m = 0.535 m.
        self.declare_parameter("camera_ground_height_m", 0.535)
        self.declare_parameter("camera_info_topic", "/camera/front/camera_info")
        self.declare_parameter("obstacle_max_fwd_m", 15.0)
        # KONI BULUTU KAPISI: monokuler yer-projeksiyonu (asagida) duz-zemin +
        # KALIBRE intrinsic + yatay-kamera varsayar; gercek aracta (kalibrasyon
        # yok, hizlanma/frende pitch, cakil/egim) koniyi yanlis yere isaretler.
        # Koni konumu artik cone_lidar_marker'dan (LIDAR olcumu) gelir. Bu bayrak
        # KAPALI: koni /detections'ta kalir (marker'in bearing kapisini besler)
        # ama yolo monokuler koni diski costmap'e BASILMAZ. barrier/slider
        # etkilenmez. Kalibre kamera + sabit zeminde True yapip fallback yapilabilir.
        self.declare_parameter("emit_cone_obstacle", False)

        model_specs = self.get_parameter("models").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value
        self.device = self.get_parameter("device").value
        input_topic = self.get_parameter("input_topic").value
        self.publish_viz = self.get_parameter("publish_viz").value
        self.obstacle_depth = self.get_parameter("obstacle_depth_m").value
        # Koni taban diski ofsetleri (yatay grid, yaricap icinde) — bir kez hesapla.
        self._cone_disc = self._make_disc_offsets(
            float(self.get_parameter("cone_base_radius_m").value),
            float(self.get_parameter("cone_disc_step_m").value))
        # Dikey kolon seviyeleri (yer ustu yukseklikler): ilk adimdan koni
        # boyuna kadar. Tabani yerde birakmayip ilk seviyeyi z_step'ten
        # baslatiyoruz ki band merkezine otursun.
        self._cone_z_levels = self._make_column_levels(
            float(self.get_parameter("cone_height_m").value),
            float(self.get_parameter("cone_z_step_m").value))
        self.get_logger().info(
            f"Koni katmani: taban diski {len(self._cone_disc)} nokta x "
            f"{len(self._cone_z_levels)} dusey seviye "
            f"(yaricap {self.get_parameter('cone_base_radius_m').value} m, "
            f"boy {self.get_parameter('cone_height_m').value} m)")
        self.cone_stage = int(self.get_parameter("cone_stage").value)
        self.current_stage = None  # /fsm/current_stage gelene kadar kapi kapali
        self.cam_h = float(self.get_parameter("camera_ground_height_m").value)
        self.obstacle_max_fwd = float(
            self.get_parameter("obstacle_max_fwd_m").value)
        self.emit_cone_obstacle = bool(
            self.get_parameter("emit_cone_obstacle").value)
        # camera_info gelene kadar None -> crude fallback kullanilir.
        self._cam_fx = self._cam_fy = self._cam_cx = self._cam_cy = None

        self.bridge = CvBridge()

        # Modelleri yukle (eksikleri atla)
        # _models: list of (model, local_id_to_global_name_map, path)
        self._models = []
        self._load_models(model_specs)

        if not self._models:
            self.get_logger().error(
                "Hicbir YOLO modeli yuklenemedi — perception inference devre disi."
            )

        # I/O
        # P0-3: Kamera surucu/Gazebo BEST_EFFORT yayinlar; RELIABLE abone QoS
        # uyusmazligi nedeniyle hic frame almaz. sensor_data profili zorunlu.
        self.create_subscription(
            Image, input_topic, self._image_cb, qos_profile_sensor_data
        )
        # Koni etap kapisi icin FSM etap no (yoksa None -> kapi kapali).
        self.create_subscription(
            Int32, "/fsm/current_stage", self._stage_cb, 10)
        # Kamera ic parametreleri (yer-duzlemi projeksiyonu icin).
        self.create_subscription(
            CameraInfo, self.get_parameter("camera_info_topic").value,
            self._caminfo_cb, 10)
        self.det_pub = self.create_publisher(Image, "/perception/detection_image", 5)
        self.cloud_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_cloud", 5
        )
        self.cloud_alias_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_points", 5
        )
        if _HAS_VISION_MSGS:
            self.detections_pub = self.create_publisher(
                Detection2DArray, "/detections", 5
            )
        else:
            self.detections_pub = None
            self.get_logger().warn(
                "vision_msgs yok - /detections yayini atlanacak. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )

        loaded = ", ".join(os.path.basename(p) for _, _, p in self._models)
        self.get_logger().info(
            f"YOLOv8 multi-model: [{loaded}] conf={self.conf_thresh} "
            f"device={self.device} sinif={len(CLASS_NAMES)}"
        )

    def _load_models(self, specs):
        try:
            from ultralytics import YOLO
        except ImportError:
            self.get_logger().error(
                "ultralytics paketi yok — pip install ultralytics"
            )
            return

        for spec in specs:
            try:
                path, class_names = _parse_model_spec(spec)
            except ValueError as e:
                self.get_logger().warn(str(e))
                continue

            model_path = path
            if not os.path.exists(model_path):
                fallback = _fallback_model_path(model_path)
                if fallback:
                    self.get_logger().warn(
                        f"TensorRT engine yok, PyTorch .pt fallback kullaniliyor: "
                        f"{model_path} -> {fallback}"
                    )
                    model_path = fallback
                else:
                    self.get_logger().warn(
                        f"Model dosyasi yok, atlaniyor: {model_path} "
                        f"(siniflar: {class_names})"
                    )
                    continue

            try:
                model = YOLO(model_path)
                if not model_path.endswith((".engine", ".onnx")):
                    model.to(self.device)
            except Exception as e:
                self.get_logger().error(f"Model yuklenemedi {model_path}: {e}")
                continue

            # P1-3: id_map'i modelin GERCEK names sirasindan kur, config string
            # sirasina KOR guvenme. ultralytics box.cls modelin kendi names
            # index'ini dondurur; config sirasi != model.names ise tum tabelalar
            # sessizce yanlis siniflanir (yanlis FSM etap gecisi, uyari yok).
            # model.names varsa otorite alip config ile karsilastir; okunamazsa
            # (bazi .engine) config sirasina dus ama dogrulanamadigini belirt.
            id_map = {}
            model_names = getattr(model, "names", None)
            if model_names:
                for native_id, mname in model_names.items():
                    normalized = _normalize_class_name(mname)
                    if normalized in CLASS_NAMES:
                        id_map[int(native_id)] = normalized
                    else:
                        self.get_logger().warn(
                            f"Model '{model_path}' sinifi '{mname}' CLASS_NAMES'te "
                            "yok — atlandi")
                declared = {_normalize_class_name(c) for c in class_names}
                actual = {
                    _normalize_class_name(m) for m in model_names.values()
                }
                if declared != actual:
                    self.get_logger().error(
                        f"SINIF UYUMSUZLUGU {model_path}: config={sorted(declared)} "
                        f"!= model.names={sorted(actual)}. Tabela etiketleri yanlis "
                        "olabilir — config'i model ile hizalayin."
                    )
            else:
                self.get_logger().warn(
                    f"{model_path}: model.names okunamadi, config sirasina "
                    "guveniliyor (dogrulanamadi)."
                )
                for local_id, cname in enumerate(class_names):
                    normalized = _normalize_class_name(cname)
                    if normalized in CLASS_NAMES:
                        id_map[local_id] = normalized
                    else:
                        self.get_logger().warn(
                            f"Bilinmeyen sinif '{cname}' ({model_path}) — atlandi"
                        )

            if not id_map:
                self.get_logger().warn(
                    f"Gecerli sinif yok, model atlandi: {model_path}")
                continue

            self._models.append((model, id_map, model_path))

    @staticmethod
    def _make_disc_offsets(radius, step):
        """Yaricap icinde yatay (ileri, yanal) grid ofsetleri — koni taban diski.

        costmap cozunurlugu (~step) araligiyla dolu bir disk uretir; boylece
        obstacle_layer koni tabanini SUREKLI (delikli degil) engel isaretler.
        """
        if radius <= 0.0 or step <= 0.0:
            return [(0.0, 0.0)]
        n = int(radius / step)
        r2 = radius * radius
        offs = [
            (i * step, j * step)
            for i in range(-n, n + 1)
            for j in range(-n, n + 1)
            if (i * step) ** 2 + (j * step) ** 2 <= r2
        ]
        return offs or [(0.0, 0.0)]

    @staticmethod
    def _make_column_levels(height, step):
        """Koni dikey kolonu icin yer ustu yukseklik seviyeleri.

        step'ten baslar, height'e kadar step araligiyla ilerler (en az bir
        seviye). Amac: yatay taban diskini birden fazla yukseklige koyarak
        costmap yukseklik-bandi (min_obstacle_height ~0) filtresini guvenle
        asmak; koni her cevrimde en az bir seviyeyle isaretlenir.
        """
        if height <= 0.0 or step <= 0.0:
            return [step if step > 0.0 else 0.10]
        levels = []
        z = step
        while z <= height + 1e-6:
            levels.append(round(z, 3))
            z += step
        return levels or [step]

    def _stage_cb(self, msg: Int32):
        self.current_stage = int(msg.data)

    def _caminfo_cb(self, msg: CameraInfo):
        # K = [fx 0 cx; 0 fy cy; 0 0 1]. NOT: msg.k ROS2'de numpy dizisi;
        # 'if msg.k' AMBIGUOUS hatasi verir (node coker) -> len ile kontrol.
        if len(msg.k) >= 9 and msg.k[0] > 0.0:
            first = self._cam_fx is None
            self._cam_fx = float(msg.k[0])
            self._cam_fy = float(msg.k[4])
            self._cam_cx = float(msg.k[2])
            self._cam_cy = float(msg.k[5])
            if first:
                self.get_logger().info(
                    f"camera_info alindi: fx={self._cam_fx:.1f} "
                    f"fy={self._cam_fy:.1f} cx={self._cam_cx:.1f} "
                    f"cy={self._cam_cy:.1f} -> yer-projeksiyonu AKTIF")

    def _ground_project(self, u, v):
        """Yer-duzlemi projeksiyonu: engel TABAN pikseli (u,v) -> arac-onu
        (fwd, lat) metre. Kamera YATAY + yer DUZ + engel yerde varsayimi.

        Kamera-govde cercevesi (camera_front_link): x ileri, y sol, z yukari.
        Yerde bir nokta (F ileri, L sol) => optik: derinlik=F, sag=-L, asagi=H.
          (v-cy)/fy = H/F        -> F = H*fy/(v-cy)   (v>cy: ufuk altinda)
          (u-cx)/fx = -L/F       -> L = -F*(u-cx)/fx
        camera_info yoksa None (crude fallback devreye girer).
        """
        if self._cam_fx is None:
            return None
        denom = v - self._cam_cy
        if denom <= 1e-3:                 # ufuk ustunde -> yerde degil
            return None
        fwd = self.cam_h * self._cam_fy / denom
        if not (0.0 < fwd <= self.obstacle_max_fwd):
            fwd = min(max(fwd, 0.0), self.obstacle_max_fwd)
        lat = -fwd * (u - self._cam_cx) / self._cam_fx
        return fwd, lat

    @staticmethod
    def _draw_labeled_box(img, x1, y1, x2, y2, text, color):
        """Ultralytics .plot() gorunumune benzer etiketli kutu (cv2).

        Kutu + USTUNDE dolu etiket zemini + beyaz metin. Tabela .plot() stiliyle
        tutarli; renk sinifa gore (koni/barrier ayrilir).
        """
        p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
        cv2.rectangle(img, p1, p2, color, 2, cv2.LINE_AA)
        (tw, th), base = cv2.getTextSize(
            text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ly1 = p1[1] - th - base - 2      # etiket zemini kutunun USTUNDE
        if ly1 < 0:                      # tasarsa kutunun ICINE al
            ly1 = p1[1] + 2
        cv2.rectangle(img, (p1[0], ly1),
                      (p1[0] + tw + 2, ly1 + th + base + 2), color, -1)
        cv2.putText(img, text, (p1[0] + 1, ly1 + th + 1),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
                    cv2.LINE_AA)

    def _image_cb(self, msg: Image):
        if not self._models:
            return

        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception as e:
            self.get_logger().error(f"Image conversion failed: {e}")
            return

        h, w = cv_image.shape[:2]
        fx = w  # basit pinhole

        obstacle_points = []
        detections_array = Detection2DArray() if self.detections_pub else None
        if detections_array is not None:
            detections_array.header = msg.header

        # 1. faz: tum modellerin tespitlerini topla (yayinlamadan once
        # ensemble hakemligi uygulanacak).
        raw_detections = []
        # Tabela/hedef viz'i icin son modelin (best-3) ultralytics .plot()
        # ciktisi taban alinir (eski guzel tasarim); koni/barrier ustune cizilir.
        last_result = None
        for model, id_map, _path in self._models:
            results = model.predict(
                cv_image, conf=self.conf_thresh, verbose=False, imgsz=640
            )
            if not results:
                continue
            result = results[0]
            last_result = result
            boxes = result.boxes
            if boxes is None:
                continue

            for box in boxes:
                local_cls_id = int(box.cls[0])
                if local_cls_id not in id_map:
                    continue
                cls_name = id_map[local_cls_id]
                conf = float(box.conf[0])
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].cpu().numpy())
                raw_detections.append((cls_name, conf, x1, y1, x2, y2))

        # 2. faz: tabela/hedef kutusuyla ortusen cone/barrier sahte
        # pozitiflerini ele (bkz. _suppress_sign_overlaps docstring'i).
        filtered = _suppress_sign_overlaps(raw_detections)
        dropped = len(raw_detections) - len(filtered)
        if dropped:
            self.get_logger().debug(
                f"Tabela ortusmesi: {dropped} cone/barrier tespiti elendi")

        # KONI ETAP KAPISI (kullanici istegi): etap 5 (slalom) DISINDA ve
        # karede TABELA/HEDEF varken koni tespitlerini dusur (tabela sahte-
        # pozitifi). Etap 5'te, tabelasiz karede, veya stage bilinmiyorsa
        # (None) DOKUNMA -> tabelasiz yerde gercek koni bozulmaz.
        if (self.current_stage is not None
                and self.current_stage != self.cone_stage
                and any(c in SUPPRESSOR_CLASSES for c, *_ in filtered)):
            n0 = len(filtered)
            filtered = [d for d in filtered if d[0] != "cone"]
            if len(filtered) != n0:
                self.get_logger().debug(
                    f"Koni etap kapisi: etap={self.current_stage}!="
                    f"{self.cone_stage} + tabela var -> {n0 - len(filtered)} "
                    "koni bastirildi (gormemis gibi)")

        for cls_name, conf, x1, y1, x2, y2 in filtered:
            if detections_array is not None:
                det = Detection2D()
                det.header = msg.header
                det.bbox.center.position.x = float((x1 + x2) / 2.0)
                det.bbox.center.position.y = float((y1 + y2) / 2.0)
                det.bbox.size_x = float(x2 - x1)
                det.bbox.size_y = float(y2 - y1)
                hyp = ObjectHypothesisWithPose()
                hyp.hypothesis.class_id = cls_name
                hyp.hypothesis.score = conf
                det.results.append(hyp)
                detections_array.detections.append(det)

            if cls_name in OBSTACLE_CLASSES:
                # Koni monokuler bulutu KAPALI (emit_cone_obstacle=False):
                # konumu cone_lidar_marker LIDAR'dan verir. Koni yine yukarida
                # /detections'a eklendi (marker bearing kapisini besler).
                if cls_name == "cone" and not self.emit_cone_obstacle:
                    continue
                u = (x1 + x2) / 2.0
                gp = self._ground_project(u, y2)   # bbox ALTI = yer temasi
                if gp is not None:
                    fwd, lat = gp
                    up = -self.cam_h               # yer seviyesi (govde z)
                else:
                    # FALLBACK (camera_info yok): eski kaba pinhole.
                    cy = (y1 + y2) / 2.0
                    bbox_w = x2 - x1
                    depth = min(15.0, max(
                        1.0, self.obstacle_depth * (100.0 / max(bbox_w, 1.0))))
                    fwd = depth
                    lat = -(u - w / 2.0) / fx * depth
                    up = -(cy - h / 2.0) / fx * depth
                if cls_name == "cone":
                    # KONI: taban capinda DIK SILINDIR (yatay taban diski x
                    # dikey kolon) -> arac koninin ucuna degil tabanina gore
                    # kacinir. 'up' yer temasi seviyesi; kolon yer ustu
                    # seviyelere kopyalanir. Dikey kolon costmap yukseklik-
                    # bandi filtresini asar (bkz. cone_height_m yorumu) -> koni
                    # her cevrimde guvenle isaretlenir (eskiden tek yer-seviyesi
                    # disk sinirdan filtrelenip koni kayboluyordu).
                    for hz in self._cone_z_levels:
                        zc = up + hz
                        for ddx, ddy in self._cone_disc:
                            obstacle_points.append((fwd + ddx, lat + ddy, zc))
                else:
                    obstacle_points.append((fwd, lat, up))

        if detections_array is not None:
            self.detections_pub.publish(detections_array)

        if self.publish_viz:
            # TABELA/HEDEF: ultralytics .plot() ciktisi taban alinir (eski
            # guzel tasarim — etiket + guven + renkli kutu). KONI/BARRIER ayri
            # modellerden geldigi ve .plot() son modeli (best-3) cizdigi icin
            # bunlar viz'de yoktu; taban goruntunun USTUNE cizilir.
            viz_img = last_result.plot() if last_result is not None \
                else cv_image.copy()
            for cls_name, conf, x1, y1, x2, y2 in filtered:
                if cls_name not in ("cone", "barrier"):
                    continue  # tabela/hedef zaten .plot() ile cizildi
                # Tabela stiliyle ayni etiketli-kutu gorunumu, farkli renk:
                # koni turuncu, barrier kirmizi (BGR).
                color = (0, 140, 255) if cls_name == "cone" else (0, 0, 255)
                self._draw_labeled_box(
                    viz_img, x1, y1, x2, y2, f"{cls_name} {conf:.2f}", color)
            viz_msg = self.bridge.cv2_to_imgmsg(viz_img, "bgr8")
            viz_msg.header = msg.header
            self.det_pub.publish(viz_msg)

        if obstacle_points:
            cloud_msg = self._make_pointcloud(obstacle_points, msg.header)
            self.cloud_pub.publish(cloud_msg)
            self.cloud_alias_pub.publish(cloud_msg)

    def _make_pointcloud(self, points, header):
        msg = PointCloud2()
        msg.header = Header()
        msg.header.stamp = header.stamp
        # URDF frame adi: camera_front_link (ika_description/urdf/ika_car.urdf.xacro).
        # Nav2 obstacle_layer bu frame'i TF zincirinde arar; uyumsuzluk
        # cloud'larin sessizce dusurulmesine yol acar.
        msg.header.frame_id = "camera_front_link"
        msg.height = 1
        msg.width = len(points)
        msg.fields = [
            PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
            PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
            PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
        ]
        msg.is_bigendian = False
        msg.point_step = 12
        msg.row_step = msg.point_step * len(points)
        msg.is_dense = True

        buf = bytearray()
        for x, y, z in points:
            buf += struct.pack("fff", x, y, z)
        msg.data = bytes(buf)
        return msg


def main(args=None):
    rclpy.init(args=args)
    node = YoloDetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
