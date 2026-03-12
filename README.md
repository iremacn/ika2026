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

## Dokümanlar

- Git kuralları ve akış: `docs/git-kurallari.md`

## Branch Stratejisi (Basitleştirilmiş GitFlow)

- `main`: Stabil. Doğrudan push **yasak**.
- `develop`: Aktif geliştirme.
- `feature/*`: Özellik/bugfix/refactor.
- `hotfix/*`: Main'deki kritik düzeltmeler (main'den açılır, main+develop'a merge).
- `release/*`: Stabilizasyon (sadece version bump + bugfix).

## Commit Mesaj Formatı

Commit mesajı:

`[paket] kısa açıklama`

Kurallar:
- Türkçe yazın
- İlk satır max 72 karakter
- Atomic commit (tek mantıksal değişiklik)

## Hızlı Başlangıç (ROS 2 Workspace)

```bash
cd ika-2026
colcon build
colcon test
```

> Not: Bu repo Linux/Ubuntu tabanlı akışı hedefler. Windows kullanıcıları için WSL2 önerilir.

