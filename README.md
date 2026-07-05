# ika-2026 (Monorepo)

Bu repository, IKA TEKNOFEST 2026 projesi için **tek repo (monorepo)** yaklaşımıyla tasarlanmıştır.
Kod, konfigürasyon ve dokümantasyon tek yerde tutulur.

## Klasör Yapısı (Özet)

- `docker/`: Docker ortamı (Jetson dahil)
- `src/`: ROS 2 paketleri
- `firmware/`: Cihaz yazılımı (Teensy/PlatformIO)
- `simulation/`: Gazebo simülasyonu
- `datasets/`: Eğitim verileri (**Git'e konmaz**, linkler `datasets/README.md`)
- `docs/`: Dokümantasyon (TYF/KTR/diagramlar)
- `scripts/`: Kurulum ve yardımcı scriptler
- `.github/workflows/`: GitHub Actions CI/CD

## Branch Stratejisi

- `main`: Stabil entegrasyon branch'i; yarışa yakın dönemde herkes testten
  önce `git pull` çeker.
- `feature/*`: Büyük işler için branch + PR + squash merge.
- Rutin küçük işler yerelde branch'ten squash-merge ile `main`'e iner.

Detay: `CLAUDE.md` → Git Stratejisi.

## Commit Mesaj Formatı

Commit mesajı:

`[paket] kısa açıklama`

Kurallar:
- Türkçe yazın
- İlk satır max 72 karakter
- Atomic commit (tek mantıksal değişiklik)

## Hızlı Başlangıç (ROS 2 Workspace)

```bash
cd ika2026
colcon build
colcon test
```

## Simülasyon

```bash
# Gazebo: parkur mesh'i + kayar engel + araç modeli
ros2 launch ika_bringup spawn_ika_car.launch.py
```

Detay: `simulation/gazebo/README.md`.

> Not: Bu repo Linux/Ubuntu tabanlı akışı hedefler. Windows kullanıcıları için WSL2 önerilir.

