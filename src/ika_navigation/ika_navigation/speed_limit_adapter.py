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
"""

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import Float32
from rcl_interfaces.srv import SetParameters
from rcl_interfaces.msg import ParameterValue, ParameterType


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

        # Service client - Nav2 controller_server'a parametre seti
        self.cli = self.create_client(
            SetParameters, f"{self.controller_node}/set_parameters")

        # Subscription
        self.create_subscription(
            Float32, "/fsm/speed_limit_kmh", self._speed_cb, 10)

        self.get_logger().info(
            f"SpeedLimitAdapter ready — target: {self.controller_node}, "
            f"param: {self.full_param}, default: {self.default_max_vel} m/s")

    def _speed_cb(self, msg: Float32):
        kmh = msg.data
        # km/h -> m/s
        mps = kmh / 3.6 if kmh > 0.0 else self.default_max_vel
        self._set_max_velocity(mps)
        self.get_logger().info(
            f"Hiz limiti uygulandi: {kmh:.1f} km/h = {mps:.2f} m/s")

    def _set_max_velocity(self, mps: float):
        if not self.cli.service_is_ready():
            self.get_logger().warn(
                f"{self.controller_node}/set_parameters servisi hazir degil "
                "(Nav2 baslatildi mi?)")
            return

        param = Parameter(self.full_param, Parameter.Type.DOUBLE, mps)
        req = SetParameters.Request()
        req.parameters = [param.to_parameter_msg()]

        future = self.cli.call_async(req)
        future.add_done_callback(self._set_done_cb)

    def _set_done_cb(self, future):
        try:
            res = future.result()
            if res.results and res.results[0].successful:
                self.get_logger().debug("Nav2 max_vel_x guncellendi")
            else:
                reason = res.results[0].reason if res.results else "unknown"
                self.get_logger().warn(f"Nav2 param set basarisiz: {reason}")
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
