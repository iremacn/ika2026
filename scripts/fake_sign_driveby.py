#!/usr/bin/env python3
"""fake_sign_driveby — sign_reader katman 1+2+3 zincirinin CANLI testi.

Sahte bir surus senaryosu uretir: 3 etap tabelasi ayni anda uzaktan
gorunur, arac 1.5 m/s ile ilerledikce tabelalar buyur; sirayla hizalari
gecilir; sonda bir STOP tabelasina yaklasilir. /detections'a Detection2DArray
basar, sign_reader'i alt-surec olarak baslatir ve /sign/command ciktisini
toplayip beklenen sirayla karsilastirir.

Beklenen cikti sirasi:
  parkur_sign:1  (kaybolma tetigi)
  parkur_sign:2  (kadraj-kenari tetigi)
  parkur_sign:3  (kaybolma tetigi)
  stop           (yakinlik tetigi)

Kullanim (ROS ortami kaynakli tek komut; sim GEREKMEZ):
  python3 scripts/fake_sign_driveby.py
"""

import subprocess
import sys
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from vision_msgs.msg import (Detection2D, Detection2DArray,
                             ObjectHypothesisWithPose)

FOCAL = 293.0        # sign_reader varsayilani (camera_info yok)
SIGN_H = 0.5         # sign_reader varsayilan tabela boyu (m)
SPEED = 1.5          # sahte arac hizi (m/s)
DT = 0.1             # 10 Hz algilama
CUTOFF = 0.75        # bu mesafeden yakini 'goruntuden cikti' sayilir


def bbox_h(dist):
    return FOCAL * SIGN_H / dist


class DriveBy(Node):
    def __init__(self):
        super().__init__("fake_sign_driveby")
        self.pub = self.create_publisher(Detection2DArray, "/detections", 10)
        self.got = []
        self.create_subscription(String, "/sign/command", self._cmd_cb, 10)

    def _cmd_cb(self, msg):
        self.got.append(msg.data)
        self.get_logger().info(f">>> /sign/command: {msg.data}")

    def make_det(self, cls, cx, h):
        d = Detection2D()
        d.bbox.center.position.x = float(cx)
        d.bbox.center.position.y = 240.0
        d.bbox.size_x = float(h)          # kare kabul
        d.bbox.size_y = float(h)
        hyp = ObjectHypothesisWithPose()
        hyp.hypothesis.class_id = cls
        hyp.hypothesis.score = 0.9
        d.results.append(hyp)
        return d

    def run(self):
        # Baslangic mesafeleri (m): 3 tabela + stop ayni anda "gorunur"
        signs = {"sign_01": 8.0, "sign_02": 11.0, "sign_03": 14.0}
        stop_d = 18.0
        t = 0.0
        while t < 13.0:
            arr = Detection2DArray()
            for cls in list(signs):
                d = signs[cls] - SPEED * t
                if d <= CUTOFF:
                    continue  # hizasi gecildi, artik goruntude yok
                cx = 320.0
                if cls == "sign_02" and d < 2.0:
                    # sign_02 kadraj kenarina kayarak "gecilir" (kenar tetigi)
                    cx = 320.0 + min(1.0, (2.0 - d) / 0.8) * 280.0
                arr.detections.append(self.make_det(cls, cx, bbox_h(d)))
            ds = max(1.2, stop_d - SPEED * t)   # stop'un dibinde durulur
            if ds < 6.0:
                arr.detections.append(self.make_det("sign_stop", 320, bbox_h(ds)))
            self.pub.publish(arr)
            rclpy.spin_once(self, timeout_sec=DT)
            t += DT

        expected = ["parkur_sign:1", "parkur_sign:2", "parkur_sign:3", "stop"]
        print("\n================ SONUC ================")
        print(f"Beklenen: {expected}")
        print(f"Alinan  : {self.got}")
        ok = self.got == expected
        print("TEST:", "PASS ✓" if ok else "FAIL ✗")
        return ok


def main():
    proc = subprocess.Popen(["ros2", "run", "ika_perception", "sign_reader"])
    time.sleep(2.0)  # node ayaga kalksin
    rclpy.init()
    node = DriveBy()
    try:
        ok = node.run()
    finally:
        node.destroy_node()
        rclpy.shutdown()
        proc.terminate()
        proc.wait(timeout=5)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
