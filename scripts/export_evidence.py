#!/usr/bin/env python3
"""IKA 2026 — AKV kanıt paketi export'u (rosbag -> video + manifest -> flash).

Yarış/prova sonrası kaydedilen rosbag'i hakeme teslim edilebilir bir kanıt
paketine çevirir:

  - Her kamera topic'i (/camera/*/image_raw) -> ayrı .mp4 video
  - /fsm/state gecişlerinden ETAP ZAMAN CIZELGESI (etap_timeline.txt) —
    hakem "lazım olan yeri" videoda saniyesinden bulur
  - manifest.txt: topic listesi, mesaj sayilari, sure, Hz
  - Hepsi <cikis>/kanit_<zaman>/ altina; <cikis> bir USB mount ise (orn.
    /media/ika/USB) flash cikarilip dogrudan hakeme verilir.

Kullanim:
  python3 scripts/export_evidence.py <rosbag_klasoru> [cikis_klasoru]
  # ornek:
  python3 scripts/export_evidence.py ~/bags/akv_kosu_01 /media/ika/USB

Gereksinim (ROS 2 Humble makinesi): rosbag2_py, rclpy, cv_bridge,
python3-opencv. Bu betik ROS'suz makinede import hatasi verir (beklenen).
"""

import os
import shutil
import sys
import time


def _fail(msg, code=1):
    print(f"HATA: {msg}", file=sys.stderr)
    sys.exit(code)


def _import_ros():
    """ROS bağımlılıklarını gecikmeli import et (ROS'suz makinede net hata)."""
    try:
        import cv2  # noqa: F401
        from cv_bridge import CvBridge  # noqa: F401
        import rosbag2_py  # noqa: F401
        from rclpy.serialization import deserialize_message  # noqa: F401
        from rosidl_runtime_py.utilities import get_message  # noqa: F401
        return True
    except ImportError as e:
        _fail(f"ROS 2 bağımlılığı eksik ({e}). Bu betik ros:humble makinesinde "
              "(cv_bridge, rosbag2_py, python3-opencv) çalıştırılmalı.")


def open_bag(bag_dir):
    import rosbag2_py
    reader = rosbag2_py.SequentialReader()
    storage = rosbag2_py.StorageOptions(uri=bag_dir, storage_id="")
    conv = rosbag2_py.ConverterOptions("", "")
    reader.open(storage, conv)
    types = {t.name: t.type for t in reader.get_all_topics_and_types()}
    return reader, types


def export(bag_dir, out_root):
    _import_ros()
    import cv2
    from cv_bridge import CvBridge
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message

    if not os.path.isdir(bag_dir):
        _fail(f"rosbag klasörü yok: {bag_dir}")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(out_root, f"kanit_{stamp}")
    os.makedirs(out_dir, exist_ok=True)
    print(f"Kanıt paketi -> {out_dir}")

    reader, types = open_bag(bag_dir)
    bridge = CvBridge()

    cam_topics = [t for t, ty in types.items()
                  if ty == "sensor_msgs/msg/Image" and "image_raw" in t]
    writers, frame_stamps, first_stamp = {}, {}, None
    counts = {t: 0 for t in types}
    fsm_msgtype = get_message(types["/fsm/state"]) if "/fsm/state" in types else None
    etap_timeline = []
    last_state = None

    print(f"Kamera topic'leri: {cam_topics or '(yok)'}")

    while reader.has_next():
        topic, data, t_ns = reader.read_next()
        counts[topic] = counts.get(topic, 0) + 1
        if first_stamp is None:
            first_stamp = t_ns
        # kamera -> video
        if topic in cam_topics:
            msg = deserialize_message(data, get_message(types[topic]))
            frame = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
            if topic not in writers:
                h, w = frame.shape[:2]
                safe = topic.strip("/").replace("/", "_")
                path = os.path.join(out_dir, f"{safe}.mp4")
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                writers[topic] = (cv2.VideoWriter(path, fourcc, 20.0, (w, h)), path)
                frame_stamps[topic] = []
            writers[topic][0].write(frame)
            frame_stamps[topic].append(t_ns)
        # FSM state -> etap çizelgesi
        elif topic == "/fsm/state" and fsm_msgtype is not None:
            msg = deserialize_message(data, fsm_msgtype)
            state = getattr(msg, "data", "")
            if state != last_state:
                sec = (t_ns - first_stamp) / 1e9
                etap_timeline.append((sec, state))
                last_state = state

    for topic, (w, path) in writers.items():
        w.release()
        print(f"  video: {os.path.basename(path)} ({counts.get(topic, 0)} kare)")

    dur = (max((max(v) for v in frame_stamps.values()), default=first_stamp or 0)
           - (first_stamp or 0)) / 1e9 if frame_stamps else 0.0

    # etap çizelgesi (hakem: "lazım olan yer" = etabın videodaki saniyesi)
    with open(os.path.join(out_dir, "etap_timeline.txt"), "w") as f:
        f.write("IKA 2026 AKV — Etap Zaman Çizelgesi (video saniyesi -> FSM durumu)\n")
        f.write("=" * 60 + "\n")
        for sec, state in etap_timeline:
            mm, ss = divmod(int(sec), 60)
            f.write(f"[{mm:02d}:{ss:02d}] ({sec:6.1f}s)  {state}\n")
    print(f"  etap_timeline.txt ({len(etap_timeline)} geçiş)")

    # manifest
    with open(os.path.join(out_dir, "manifest.txt"), "w") as f:
        f.write(f"IKA 2026 AKV kanıt paketi — {stamp}\n")
        f.write(f"Kaynak rosbag: {bag_dir}\n")
        f.write(f"Toplam süre: {dur:.1f} s\n\n")
        f.write("Topic mesaj sayıları:\n")
        for t in sorted(counts):
            hz = counts[t] / dur if dur > 0 else 0
            f.write(f"  {t:40s} {counts[t]:6d} msg  (~{hz:5.1f} Hz)\n")
    print(f"  manifest.txt · toplam süre {dur:.1f} s")

    # rosbag'in kendisini de kopyala (ham kanıt)
    try:
        shutil.copytree(bag_dir, os.path.join(out_dir, "rosbag"))
        print("  rosbag/ (ham kayıt kopyalandı)")
    except Exception as e:  # noqa: BLE001
        print(f"  uyarı: rosbag kopyalanamadı ({e})")

    print(f"\nTAMAM. Hakeme teslim: {out_dir}")
    print("USB'yi güvenle çıkarıp verebilirsiniz.")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        _fail("rosbag klasörü belirtilmedi.")
    bag = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/ika_kanit")
    export(bag, out)


if __name__ == "__main__":
    main()
