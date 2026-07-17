#!/usr/bin/env python3
"""make_billboards — gercek fotograflardan Gazebo billboard modeli uretir.

KULLANIMDAN KALDIRILDI (2026-07-16): Etap tabelalari + atis hedefi artik ANA
PARKUR MESH'ine GOMULU fiziksel objelerdir ve gercek yolo_detector bunlari
sim'de dogrudan tespit eder; ayrica mock_perception ve mock_objects_*.yaml
silindi (--from-mock girdileri artik yok). Yani billboard yaklasimina gerek
kalmadi. Betik referans/tarihsel amacla tutuluyor; --from-mock ornek yollari
gecersizdir.

AMAC (docs/SIM_YOLO_ZINCIR_PLANI.md Seviye 2a): YOLO gercek fotograflarla
egitildi; Gazebo render'i baska bir goruntu dagilimi oldugu icin sim
objelerini tanimasi beklenmez. Dataset'teki GERCEK tabela/duba fotografini
sim'de duz bir plakaya texture olarak yapistirirsak model egitildigi
goruntunun aynisini gorur -> kamera -> yolo_detector -> sign_reader -> FSM
zinciri sim'de GERCEKTEN uctan uca kapanir (dogruluk degil ENTEGRASYON
kaniti).

Kullanim:
    # 1) Fotograflari bir klasore koy; dosya adi = sinif adi:
    #      billboard_kaynak/sign_01.jpg, sign_stop.png, cone.jpg ...
    python3 scripts/make_billboards.py \
        --images billboard_kaynak \
        --out simulation/gazebo/models

    # 2) (Opsiyonel) mock_objects yaml'indaki konumlara <include> uret:
    python3 scripts/make_billboards.py \
        --images billboard_kaynak \
        --out simulation/gazebo/models \
        --from-mock src/ika_perception/config/mock_objects_ana_parkur.yaml \
        --z 1.72 > billboards_include.snippet

    # 3) Snippet'i sliding_obstacle.world icine (</world> oncesi) yapistir.
    #    GAZEBO_MODEL_PATH zaten simulation/gazebo/models'i iceriyor
    #    (spawn launch'lari set ediyor).

Cikti (fotograf basina):
    <out>/billboard_<ad>/model.config
    <out>/billboard_<ad>/model.sdf              (ince kutu, static)
    <out>/billboard_<ad>/materials/scripts/billboard.material
    <out>/billboard_<ad>/materials/textures/<foto>
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

IMG_EXTS = (".jpg", ".jpeg", ".png")

MODEL_CONFIG = """<?xml version="1.0"?>
<model>
  <name>billboard_{name}</name>
  <version>1.0</version>
  <sdf version="1.6">model.sdf</sdf>
  <description>
    Gercek fotograf billboard'u (YOLO sim entegrasyon smoke'u).
    scripts/make_billboards.py ile uretildi.
  </description>
</model>
"""

MODEL_SDF = """<?xml version="1.0"?>
<sdf version="1.6">
  <model name="billboard_{name}">
    <static>true</static>
    <link name="link">
      <visual name="visual">
        <geometry>
          <box><size>0.02 {width} {height}</size></box>
        </geometry>
        <material>
          <script>
            <uri>model://billboard_{name}/materials/scripts</uri>
            <uri>model://billboard_{name}/materials/textures</uri>
            <name>Billboard/{name}</name>
          </script>
        </material>
      </visual>
      <!-- collision yok: billboard yalniz gorsel; LIDAR/costmap etkilenmez -->
    </link>
  </model>
</sdf>
"""

MATERIAL = """material Billboard/{name}
{{
  technique
  {{
    pass
    {{
      texture_unit
      {{
        texture {texture}
      }}
    }}
  }}
}}
"""

INCLUDE = (
    '    <include>\n'
    '      <uri>model://billboard_{name}</uri>\n'
    '      <name>billboard_{name}_{idx}</name>\n'
    '      <pose>{x} {y} {z} 0 0 {yaw}</pose>\n'
    '    </include>'
)


def find_images(images_dir: str) -> dict:
    """Klasordeki fotograflari {sinif_adi: dosya_yolu} olarak dondur."""
    images = {}
    for entry in sorted(os.listdir(images_dir)):
        base, ext = os.path.splitext(entry)
        if ext.lower() in IMG_EXTS:
            images[base] = os.path.join(images_dir, entry)
    return images


def write_model(out_dir: str, name: str, image_path: str,
                width: float, height: float) -> None:
    model_dir = os.path.join(out_dir, f"billboard_{name}")
    scripts_dir = os.path.join(model_dir, "materials", "scripts")
    textures_dir = os.path.join(model_dir, "materials", "textures")
    os.makedirs(scripts_dir, exist_ok=True)
    os.makedirs(textures_dir, exist_ok=True)

    texture = os.path.basename(image_path)
    shutil.copyfile(image_path, os.path.join(textures_dir, texture))

    with open(os.path.join(model_dir, "model.config"), "w") as f:
        f.write(MODEL_CONFIG.format(name=name))
    with open(os.path.join(model_dir, "model.sdf"), "w") as f:
        f.write(MODEL_SDF.format(name=name, width=width, height=height))
    with open(os.path.join(scripts_dir, "billboard.material"), "w") as f:
        f.write(MATERIAL.format(name=name, texture=texture))


def emit_includes(images: dict, mock_yaml: str, z: float, yaw: float) -> str:
    """mock_objects yaml'indaki konumlara billboard <include> uret."""
    import yaml

    with open(mock_yaml) as f:
        objects = (yaml.safe_load(f) or {}).get("objects", [])

    lines = []
    for idx, obj in enumerate(objects):
        name = obj.get("type", "")
        if name not in images:
            continue
        lines.append(INCLUDE.format(
            name=name, idx=idx, x=obj["x"], y=obj["y"], z=z, yaw=yaw))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--images", required=True,
                    help="fotograf klasoru (dosya adi = sinif adi)")
    ap.add_argument("--out", default="simulation/gazebo/models",
                    help="Gazebo model kok dizini")
    ap.add_argument("--width", type=float, default=0.6,
                    help="plaka genisligi m (sartname tabela ~60cm)")
    ap.add_argument("--height", type=float, default=0.6,
                    help="plaka yuksekligi m")
    ap.add_argument("--from-mock", default=None,
                    help="mock_objects yaml -> stdout'a <include> snippet")
    ap.add_argument("--z", type=float, default=1.72,
                    help="billboard merkez yuksekligi (dunya z; parkur "
                         "zemini ~1.10 -> 1.72 = ~60cm tabela merkezi)")
    ap.add_argument("--yaw", type=float, default=0.0,
                    help="billboard yaw (yola bakacak sekilde ayarla)")
    args = ap.parse_args()

    if not os.path.isdir(args.images):
        print(f"HATA: fotograf klasoru yok: {args.images}", file=sys.stderr)
        return 1

    images = find_images(args.images)
    if not images:
        print(f"HATA: {args.images} icinde {IMG_EXTS} yok", file=sys.stderr)
        return 1

    for name, path in images.items():
        write_model(args.out, name, path, args.width, args.height)
        print(f"model: {args.out}/billboard_{name}  <- {path}",
              file=sys.stderr)

    if args.from_mock:
        print(emit_includes(images, args.from_mock, args.z, args.yaw))

    return 0


if __name__ == "__main__":
    sys.exit(main())
