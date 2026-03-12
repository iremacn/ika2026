# Git Kuralları ve Akış (IKA 2026)

Bu doküman, proje geliştirme sürecinde **branch stratejisi**, **commit kuralları**, **PR süreci**, **.gitignore**, **CI/CD** ve **ilk kurulum adımları** için tek kaynak dokümandır.

## 1. Repository Yapısı (Monorepo)

Takımımız tek bir repository üzerinde çalışacaktır. Bu yaklaşım, 6 kişilik bir takım için idealdir; tüm kod, konfigürasyon ve dokümantasyon merkezi bir yerde bulunur. Böylece versiyon kontrolü, kolaborasyon ve bütünlük sağlamak daha kolaydır.

**Repository adı**: `ika-2026`

### Dizin Yapısı

```
ika-2026/
  README.md
  .gitignore

  docker/                       # Docker ortamı
    Dockerfile.jetson
    docker-compose.yml

  src/                          # ROS 2 paketleri
    ika_bringup/                # Launch dosyaları, konfigürasyon
    ika_perception/             # YOLOv8, şerit tespiti
    ika_navigation/             # Nav2, SLAM, harita
    ika_fsm/                    # SMACH durum makinesi
    ika_control/                # Motor kontrol, cmd_vel
    ika_sensor/                 # Sensör sürücüleri, EKF
    ika_shooting/               # Atış kontrol sistemi
    ika_msgs/                   # Özel mesaj ve servis tanımları
    ika_description/            # URDF, mesh dosyaları

  firmware/                     # Cihaz yazılımı
    teensy/                     # PlatformIO projesi

  simulation/                   # Gazebo simülasyonu
    gazebo/                     # Dünyalar ve modeller

  datasets/                     # Eğitim verileri (Git'e konmaz)
    README.md                   # Veri seti indirme linkleri

  docs/                         # Dokümantasyon
    TYF/                        # Tasarım raporu
    KTR/                        # Kontrolör tasarım raporu
    diagrams/                   # Mimari şemaları

  scripts/                      # Kurulum ve yardımcı scriptler
    install_deps.sh
    setup_workspace.sh

  .github/workflows/            # GitHub Actions CI/CD
    build.yml
```

## 2. Branch Stratejisi (Git Flow Basitleştirilmiş)

### Branch Türleri

**main**
- Her zaman çalışan, stabil kod.
- Sadece `release/*` veya `hotfix/*` branch’lerinden merge edilir.
- **Doğrudan push yasaktır.**

**develop**
- Aktif geliştirme branch’i.
- Tüm `feature/*` branch’leri buradan açılır ve buraya merge edilir.
- Orta düzey stabilite beklenir (test edilmiş kod).

**feature/***
- Her yeni özellik, bugfix veya refactoring için ayrı branch.
- Adlandırma: `feature/[modül]-[özellik]`
- Örnek: `feature/perception-yolov8-training`
- `develop` branch’inden açılır, `develop`’a merge edilir.

**hotfix/***
- Acil düzeltmeler (main'de bulunan kritik hata).
- `main`’den açılır ve hem `main`’e hem `develop`’a merge edilir.
- Örnek: `hotfix/lidar-driver-crash`

**release/***
- TYF, KTR veya AKV öncesi stabilizasyon.
- `develop`’den açılır.
- Sadece version bump ve bugfix yapılır, yeni feature eklenmez.
- Örnek: `release/v1.0-tyf`

### Branch Akış Diyagramı (Özet)

`main ← release ← develop ← feature`

- Feature branch’leri `develop`’den açılır, tamamlanınca `develop`’a merge edilir.
- Release gerektiğinde `develop`’den `release/*` branch’i açılır, stabilize edilip `main`’e merge edilir.
- Acil hotfix durumunda `main`’den `hotfix/*` açılır, hem `main`’e hem `develop`’a merge edilir.

## 3. Commit Kuralları

### Commit Mesajı Formatı

`[paket] kısa açıklama`

### Örnekler

- `[perception] YOLOv8 koni tespiti node eklendi`
- `[nav2] DWB local planner parametreleri güncellendi`
- `[fsm] RAMPA_MODU state eklendi`
- `[teensy] PID Kp değeri 0.8'e ayarlandı`
- `[sensor] EKF kovaryans matrisi güncellendi`
- `[bringup] robot.launch.py tüm node'ları başlatıyor`

### Commit Kuralları

1. Türkçe commit mesajı yazın (takımımız Türk).
2. İlk satır kısa ve açıklayıcı olmalı (maksimum 72 karakter).
3. Gerekirse 2. satırda daha detaylı açıklama yapın.
4. Her commit bir mantıksal değişiklik içermelidir (atomic commit).

## 4. Pull Request (PR) Süreci

### PR Adımları

1. `feature/*` branch’ta çalışın ve testler yazın.
2. Build kontrol edin: `colcon build --packages-select [paket]`
3. Testleri çalıştırın: `colcon test --packages-select [paket]`
4. PR açın: hedef `develop` ← kaynak `feature/xxx`
5. En az 1 takım üyesinden code review alın.
6. CI/CD pipeline’ı (GitHub Actions) geçip geçmediğini kontrol edin.
7. Squash merge yapın (git geçmişini temiz tutmak için).
8. Feature branch’i silin.

### Code Review Atamaları (Öneri)

- Perception (`ika_perception`) → Yasin (Nav2 etkisi)
- Navigation (`ika_navigation`) → Hikmet (perception etkisi)
- FSM (`ika_fsm`) → M. Emin (motor kontrol etkisi)
- Teensy Firmware → Berkant (FSM etkisi)
- Sensor & EKF → Yasin (Nav2 etkisi)
- Bringup & CI/CD → Herkes review’dan geçer

## 5. .gitignore Dosyası

### İçerik (Özet)

- `build/`, `install/`, `log/` (colcon çıktıları)
- `*.pyc`, `__pycache__/` (Python bytecode)
- `.vscode/`
- `*.bag`, `*.db3` (ROS kayıt dosyaları)
- `*.pt`, `*.onnx`, `*.engine` (ML modelleri)
- `datasets/raw/` (ham eğitim verisi)
- `*.mp4`, `*.avi` (videolar)
- `.env` (gizli anahtarlar)

### Neden Bu Dosyalar Yoksayılıyor?

- `build/`, `install/`, `log/`: colcon tarafından otomatik oluşturulur, geliştiriciye göre değişir.
- `*.pyc`, `__pycache__/`: derlenmiş Python bytecode dosyaları.
- `*.bag`, `*.db3`: ROS kayıtları (büyük dosyalar ve test verisi).
- `*.pt`, `*.onnx`, `*.engine`: ML modelleri çok büyük olabilir (50–500MB). Google Drive vb. yerde tutulur.
- `*.mp4`, `*.avi`: video dosyaları. Gerekirse Git LFS kullanılabilir; öncelik README’ye link eklemek.
- `.env`: ortam değişkenleri ve gizli anahtarlar. Kesinlikle Git’e konmaz.

## 6. CI/CD (GitHub Actions)

GitHub Actions, her PR açıldığında otomatik olarak kod kalitesi kontrol edilmesini sağlar. Bu, hataları erken yakalamaya ve standardı korumaya yardımcı olur.

### İş Akışı (Workflow)

**Dosya**: `.github/workflows/build.yml`

**Tetikleme**: `develop` branch’ına gelen her PR.

**Adımlar (hedef)**:
1. Ortamı kur: ROS 2 ve gerekli bağımlılıkları runner’a yükle
2. Kodu build et: `colcon build --packages-select [paketler]`
3. Testleri çalıştır: `colcon test`
4. Lint kontrol: `flake8` ile Python kod stili kontrol
5. Sonuç: Tümü geçerse ✅, aksi takdirde ❌

## 7. İlk Kurulum Adımları

Her takım üyesi projeye başlamadan önce bu adımları izlemelidir:

1. Git’i yükleyin
   - `sudo apt install git`
2. GitHub hesabı oluşturun ve SSH key ekleyin
   - `ssh-keygen -t ed25519 -C "your-email@example.com"`
   - GitHub Settings → SSH Keys’e anahtarı ekleyin
3. Repository’yi klonlayın
   - `git clone git@github.com:TAKIM/ika-2026.git`
4. Workspace’i kurun
   - `cd ika-2026 && colcon build`
5. `develop` branch’a geçin
   - `git checkout develop`
6. Kendi feature branch’inizi açın
   - `git checkout -b feature/[sizin-modulunuz]-[ozellik]`
   - Örn: `git checkout -b feature/perception-yolov8`
7. Çalışın, commit atın ve push edin
   - `git add [dosyalar]`
   - `git commit -m "[paket] açıklama"`
   - `git push origin feature/...`
8. GitHub’da PR açın
   - Hedef: `develop`, Kaynak: `feature/[sizin-branch]`

## 8. Altın Kurallar

1. `main` branch’a doğrudan push **YAPMAYINIZ**.
2. Her gün develop’dan pull alın: `git pull origin develop`
3. Büyük dosyaları Git’e koyma (model, video, ham veri). Google Drive’da tut, README’ye link ekle.
4. Commit mesajı anlamlı yazın. Belirsiz “ayarlandı/düzeltildi” gibi mesajlardan kaçının.
5. Çalışmayan kodu develop’a merge etme. Kendi branch’ında test et, build+test geçtikten sonra PR aç.
6. Conflict’leri develop’da değil, feature branch’ında çöz.
7. Her hafta en az 1 PR aç.
8. `.gitignore`’u düzenli kontrol et. Yeni dosya türü eklenirse `.gitignore`’a ekle.

## Hızlı Referans Tablosu

| Komut | Açıklama |
|---|---|
| `git clone ...` | Repository’yi ilk kez indirme |
| `git checkout -b feature/...` | Yeni feature branch açma |
| `git add [dosya]` | Dosyaları staging area’ya ekleme |
| `git commit -m "[paket] ..."` | Değişiklikleri commit etme |
| `git push origin feature/...` | Branch’i GitHub’a gönderme |
| `git pull origin develop` | Develop branch’ındaki güncellemeleri alma |
| `colcon build` | Workspace’i derlemek |
| `colcon test` | Testleri çalıştırmak |
| `git merge --squash` | Commit’leri sıkıştırma (PR merge) |
| `git branch -d feature/...` | Boşa çıkan branch’i silme |

