"""
Speed Limit Adapter — FSM /fsm/speed_limit_kmh -> Nav2 controller_server max_vel_x

Akis:
  sign_reader (OCR speed_sign) -> /sign/command "speed_limit:N"
  fsm_node TABELA_OKUMA -> /fsm/speed_limit_kmh Float32 (km/h)
  bu node Float32 al -> Nav2 controller_server SetParameters
                          (FollowPath plugin, max_vel_x m/s)

Algoritma Listesi: "Hizi 2 km/s limitine dusur -> PID max_velocity guncelleme"
TYF sec.7.2: "Nav2 max_velocity ve max_rotation_vel parametreleri parkur
              asamasina gore dinamik ayarlanmaktadir"

Parametreler:
  controller_node_name (str): hedef node adi (default: /controller_server)
  controller_plugin (str):    FollowPath plugin adi (default: FollowPath)
  param_name (str):           guncellenecek param (default: max_vel_x)
  default_max_vel_mps (float): hiz limiti yokken kullanilacak (default: 3.0)

NOT: DWB'de max_vel_x tek basina yetmez; max_speed_xy toplam hizi ayrica
sinirlar (nav2_params.yaml'da 2.0). Etap hizi 2.0 m/s ustune cikacaksa
(orn. FSM STAGE_SPEED 9 km/h = 2.5 m/s) iki parametre birlikte
guncellenmelidir; bu node ikisini tek istekte set eder. Nav2 servisi heniz
hazir degilse son istenen deger bekletilir ve periyodik olarak yeniden
denenir (tek seferlik yayin kaybolmasin).
"""

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import Float32
from rcl_interfaces.srv import SetParameters


class SpeedLimitAdapter(Node):
    def __init__(self):
        super().__init__("speed_limit_adapter")

        self.declare_parameter("controller_node_name", "/controller_server")
        self.declare_parameter("controller_plugin", "FollowPath")
        self.declare_parameter("param_name", "max_vel_x")
        self.declare_parameter("default_max_vel_mps", 3.0)

        self.controller_node = self.get_parameter("controller_node_name").value
        self.plugin = self.get_parameter("controller_plugin").value
        self.param_name = self.get_parameter("param_name").value
        self.default_max_vel = self.get_parameter("default_max_vel_mps").value

        # Tam parametre yolu: ornek "FollowPath.max_vel_x"
        self.full_param = f"{self.plugin}.{self.param_name}"
        # DWB toplam-hiz siniri; max_vel_x ile birlikte guncellenmeli, yoksa
        # 2.0 m/s ustu etap hizlari sessizce kirpilir.
        self.speed_xy_param = f"{self.plugin}.max_speed_xy"

        # Service client - Nav2 controller_server'a parametre seti
        self.cli = self.create_client(
            SetParameters, f"{self.controller_node}/set_parameters")

        # Subscription
        self.create_subscription(
            Float32, "/fsm/speed_limit_kmh", self._speed_cb, 10)

        # Retry durumu: FSM limiti tek seferlik yayinlar; Nav2 o an hazir
        # degilse deger kaybolmasin diye son istenen hiz bekletilir ve timer
        # uygulanana kadar yeniden dener.
        self._desired_mps = None
        self._applied_mps = None
        self.create_timer(2.0, self._retry_pending)

        self.get_logger().info(
            f"SpeedLimitAdapter ready — target: {self.controller_node}, "
            f"params: {self.full_param}+{self.speed_xy_param}, "
            f"default: {self.default_max_vel} m/s")

    def _speed_cb(self, msg: Float32):
        kmh = msg.data
        # km/h -> m/s
        mps = kmh / 3.6 if kmh > 0.0 else self.default_max_vel
        self._desired_mps = mps
        self.get_logger().info(
            f"Hiz limiti istendi: {kmh:.1f} km/h = {mps:.2f} m/s")
        self._set_max_velocity(mps)

    def _retry_pending(self):
        if self._desired_mps is None or self._desired_mps == self._applied_mps:
            return
        self.get_logger().info(
            f"Hiz limiti {self._desired_mps:.2f} m/s henuz uygulanamadi — "
            "yeniden deneniyor")
        self._set_max_velocity(self._desired_mps)

    def _set_max_velocity(self, mps: float):
        if not self.cli.service_is_ready():
            self.get_logger().warn(
                f"{self.controller_node}/set_parameters servisi hazir degil "
                "(Nav2 baslatildi mi?) — timer yeniden deneyecek")
            return

        req = SetParameters.Request()
        req.parameters = [
            Parameter(self.full_param, Parameter.Type.DOUBLE, mps)
            .to_parameter_msg(),
            Parameter(self.speed_xy_param, Parameter.Type.DOUBLE, mps)
            .to_parameter_msg(),
        ]

        future = self.cli.call_async(req)
        future.add_done_callback(
            lambda fut, attempted=mps: self._set_done_cb(fut, attempted))

    def _set_done_cb(self, future, attempted_mps):
        try:
            res = future.result()
            if res.results and all(r.successful for r in res.results):
                self._applied_mps = attempted_mps
                self.get_logger().info(
                    f"Nav2 hiz limiti uygulandi: {attempted_mps:.2f} m/s "
                    "(max_vel_x + max_speed_xy)")
            else:
                reasons = [r.reason for r in res.results if not r.successful]
                self.get_logger().warn(
                    f"Nav2 param set basarisiz: {reasons or 'unknown'}")
        except Exception as e:
            self.get_logger().error(f"Nav2 param set exception: {e}")


def main(args=None):
    rclpy.init(args=args)
    node = SpeedLimitAdapter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
