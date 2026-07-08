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

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, PointCloud2, PointField
from std_msgs.msg import Header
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

    cone_best.pt ic adi 'Cone' (buyuk C) — normalizasyon olmadan
    'Cone' CLASS_NAMES'te bulunamaz, id_map bos kalir ve koni modeli
    KOMPLE atlanirdi (koni slalom = pas gecilemez 50 puanlik etap).
    """
    return name.strip().lower()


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

        model_specs = self.get_parameter("models").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value
        self.device = self.get_parameter("device").value
        input_topic = self.get_parameter("input_topic").value
        self.publish_viz = self.get_parameter("publish_viz").value
        self.obstacle_depth = self.get_parameter("obstacle_depth_m").value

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

        last_result = None  # gorsellestirme icin son modelin plot()'u

        # 1. faz: tum modellerin tespitlerini topla (yayinlamadan once
        # ensemble hakemligi uygulanacak).
        raw_detections = []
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
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                bbox_w = x2 - x1
                depth = max(1.0, self.obstacle_depth * (100.0 / max(bbox_w, 1.0)))
                depth = min(depth, 15.0)
                px = (cx - w / 2.0) / fx * depth
                py = (cy - h / 2.0) / fx * depth
                obstacle_points.append((depth, -px, -py))

        if detections_array is not None:
            self.detections_pub.publish(detections_array)

        if self.publish_viz and last_result is not None:
            viz_img = last_result.plot()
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
