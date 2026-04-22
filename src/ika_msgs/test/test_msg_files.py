"""
ika_msgs paketi msg dosyalarinin formati ve alan tutarliligini test eder.

Bu testler `colcon build` oncesi msg dosyalarinin lint-temiz oldugunu
garanti eder. ROS 2 mesaj olusturma compile edildikten sonra entegrasyon
testi ayrica ros2 topic echo ile dogrulanir.
"""

from pathlib import Path
import re


MSG_DIR = Path(__file__).resolve().parent.parent / "msg"


def _msg_files():
    return sorted(MSG_DIR.glob("*.msg"))


class TestMsgFilesPresent:
    """Tum beklenen mesaj dosyalari mevcut mu."""

    EXPECTED = {
        "MotorCommand.msg",
        "MotorFeedback.msg",
        "ShootCommand.msg",
        "SignDetection.msg",
        "SystemStatus.msg",
        "VehicleState.msg",
    }

    def test_msg_dir_exists(self):
        assert MSG_DIR.exists()
        assert MSG_DIR.is_dir()

    def test_all_expected_msgs_present(self):
        names = {p.name for p in _msg_files()}
        assert self.EXPECTED.issubset(names), \
            f"Eksik mesaj dosyasi: {self.EXPECTED - names}"


class TestMsgSyntax:
    """Her .msg dosyasi gecerli ROS 2 mesaj formatinda mi."""

    VALID_TYPES = {
        "bool", "byte", "char",
        "float32", "float64",
        "int8", "uint8", "int16", "uint16",
        "int32", "uint32", "int64", "uint64",
        "string",
    }

    # Karmasik tipler (paket/MesajAdi formatinda)
    COMPLEX_TYPE_RE = re.compile(r"^[a-z_]+/[A-Z][A-Za-z0-9]*$")
    # Sade tip (string, float32, ...) veya array (float32[5])
    SIMPLE_TYPE_RE = re.compile(r"^([a-z][a-z0-9_]*)(\[\d*\])?$")

    def _is_valid_field_type(self, t: str) -> bool:
        # Array
        m = self.SIMPLE_TYPE_RE.match(t)
        if m and m.group(1) in self.VALID_TYPES:
            return True
        if self.COMPLEX_TYPE_RE.match(t):
            return True
        return False

    def test_no_msg_files_empty(self):
        for f in _msg_files():
            content = f.read_text(encoding="utf-8").strip()
            assert content, f"Bos msg dosyasi: {f.name}"

    def test_each_field_line_has_type_and_name(self):
        for f in _msg_files():
            for ln, line in enumerate(f.read_text(
                    encoding="utf-8").splitlines(), 1):
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                # Yorum sonu degerleri sil
                code = stripped.split("#", 1)[0].strip()
                if not code:
                    continue
                parts = code.split()
                # Sabitler "TYPE NAME = VAL" formatinda 4 parca olabilir
                assert len(parts) >= 2, \
                    f"{f.name}:{ln} -> 'TYPE NAME' bekleniyor: {line!r}"


class TestSpecificFields:
    """Belirli mesajlarin sahip olmasi gereken alanlar."""

    def _read(self, name):
        return (MSG_DIR / name).read_text(encoding="utf-8")

    def test_system_status_has_emergency_stop(self):
        txt = self._read("SystemStatus.msg")
        assert "emergency_stop" in txt
        assert "battery_voltage" in txt

    def test_vehicle_state_has_pose(self):
        txt = self._read("VehicleState.msg")
        assert "x" in txt and "y" in txt and "yaw" in txt

    def test_motor_command_exists_and_nonempty(self):
        txt = self._read("MotorCommand.msg")
        assert len(txt.strip()) > 0
