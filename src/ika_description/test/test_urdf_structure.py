"""ika_description URDF/xacro yapisal dogrulama testleri.

ROS gerektirmez (saf XML + metin kontrolu); macOS/CI'da `pytest` ile kosar.
Amac: gercek-arac minimal TF modelinin (kok + sensor frame'leri + pan/tilt +
4 tekerlek) sessizce bozulmamasini garanti etmek. §14.9 — testi yoktu.

NOT: Bu URDF *gercek arac* icin minimal TF modelidir; Gazebo'nun ayrintili
modeli (diff_drive eklentisi dahil) simulation/gazebo/models/ika_car
altindadir. Bu yuzden burada diff_drive eklentisi BEKLENMEZ. Tekerlekler
`xacro:wheel` makrosuyla uretilir; ham metinde link adlari makro cagrilari
olarak gorunur (xacro genislemeden once).
"""
import os
import xml.etree.ElementTree as ET

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_URDF = os.path.join(_HERE, "..", "urdf", "ika_car.urdf.xacro")

# Ham xacro'da ACIKCA tanimli (makro disi) zorunlu frame'ler (CLAUDE.md).
_BEKLENEN_LINKLER = [
    "base_link",          # kok frame
    "camera_front_link",  # on kamera (serit/tabela)
    "camera_rear_link",   # arka kamera
    "aim_pan_link",       # atis pan ekseni
    "camera_aim_link",    # nisan kamerasi (pan->tilt ucu)
    "laser_link",         # RPLIDAR
    "imu_link",           # BNO085
    "gps_link",           # ZED-F9P
]


def _urdf_metni() -> str:
    assert os.path.exists(_URDF), f"URDF bulunamadi: {_URDF}"
    with open(_URDF, encoding="utf-8") as f:
        return f.read()


def _urdf_agaci() -> ET.Element:
    return ET.fromstring(_urdf_metni())


def test_xacro_xml_iyi_bicimli():
    """xacro dosyasi iyi-bicimli XML olmali (parse hatasi = bozuk model)."""
    try:
        _urdf_agaci()
    except ET.ParseError as e:
        pytest.fail(f"URDF/xacro iyi-bicimli XML degil: {e}")


def test_robot_adi():
    """Kok eleman <robot name='ika_car'> olmali."""
    kok = _urdf_agaci()
    assert kok.tag == "robot"
    assert kok.get("name") == "ika_car"


@pytest.mark.parametrize("link", _BEKLENEN_LINKLER)
def test_zorunlu_frame_var(link):
    """Her zorunlu TF frame'i (makro disi) URDF'te tanimli olmali."""
    adlar = {el.get("name") for el in _urdf_agaci().findall("link")}
    assert link in adlar, f"Eksik frame: {link}"


def test_dort_tekerlek_makrosu():
    """4 cekisli tahrik: 4 adet xacro:wheel instantiation olmali."""
    # xacro namespace'i nedeniyle metin uzerinden say (parse sonrasi macro
    # cagrilari namespace'li tag olarak kalir; en sade kontrol metin sayimi).
    metin = _urdf_metni()
    wheel_cagrilari = metin.count("xacro:wheel prefix=")
    assert wheel_cagrilari == 4, \
        f"4 tekerlek (xacro:wheel) beklenir, bulunan: {wheel_cagrilari}"


def test_pan_tilt_eklemleri_revolute():
    """Atis pan/tilt mekanizmasi iki revolute eklem olmali (limitli)."""
    eklemler = {j.get("name"): j.get("type")
                for j in _urdf_agaci().findall("joint")}
    assert eklemler.get("aim_pan_joint") == "revolute", \
        "aim_pan_joint revolute olmali (pan ekseni)"
    assert eklemler.get("aim_tilt_joint") == "revolute", \
        "aim_tilt_joint revolute olmali (tilt ekseni)"


def test_sabit_sensor_eklemleri():
    """Kamera/LIDAR/IMU/GPS frame'leri base_link'e sabit baglanmali."""
    sabit_beklenen = {
        "camera_front_joint", "camera_rear_joint",
        "laser_joint", "imu_joint", "gps_joint",
    }
    eklemler = {j.get("name"): j for j in _urdf_agaci().findall("joint")}
    for ad in sabit_beklenen:
        assert ad in eklemler, f"Eksik eklem: {ad}"
        assert eklemler[ad].get("type") == "fixed", \
            f"{ad} 'fixed' olmali"
        parent = eklemler[ad].find("parent")
        assert parent is not None and parent.get("link") == "base_link", \
            f"{ad} parent'i base_link olmali"
