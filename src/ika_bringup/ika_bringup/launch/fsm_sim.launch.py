from launch import LaunchDescription
from launch.actions import ExecuteProcess
from launch_ros.actions import Node


def generate_launch_description():
    """Sim icin FSM (ika_fsm) + otonom mod tetigi.

    - FSM node: startup_checks_enabled=false (sim'de Teensy motor/batarya
      feedback yok -> BASLANGIC_KONTROL atlanir, dogrudan BEKLEME_IDLE).
    - Otonom mod tetigi: /run_mode=tam_otonom + /autonomy_enable=true surekli
      yayinlanir (1 Hz) -> FSM IDLE -> TAM_OTONOM -> SERIT_TAKIP.

    On kosul: spawn + ekf + nav2 (arbiter allow_navigation_without_fsm=false ile)
    + mock_perception calisiyor olmali. FSM SERIT_TAKIP'e gecince /fsm/state
    arbiter'i yetkilendirir, Nav2 komutlari gecer.

    Kullanim (tek basina):
      ros2 launch ika_bringup fsm_sim.launch.py
    """
    use_sim = {"use_sim_time": True}

    fsm = Node(
        package="ika_fsm", executable="fsm_node", name="fsm_node",
        output="screen",
        parameters=[use_sim, {"startup_checks_enabled": False}],
    )

    # Otonom mod + otonomi izni surekli yayinla (FSM node ne zaman baslarsa
    # alsin diye 1 Hz; latch yerine tekrar yayin - basit ve saglam).
    run_mode = ExecuteProcess(
        cmd=[
            "ros2", "topic", "pub", "-r", "1", "/run_mode",
            "std_msgs/msg/String", "{data: tam_otonom}",
        ],
        output="log",
    )
    autonomy_enable = ExecuteProcess(
        cmd=[
            "ros2", "topic", "pub", "-r", "1", "/autonomy_enable",
            "std_msgs/msg/Bool", "{data: true}",
        ],
        output="log",
    )

    return LaunchDescription([fsm, run_mode, autonomy_enable])
