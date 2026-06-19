# ika_msgs

Projeye özel ROS 2 `msg` tanımları. (Henüz `srv`/`action` tanımı yoktur.)

## Mesaj durumu (dürüst envanter)

Tip-güvenli mesaj mimarisi **kademeli geçiştedir**. Şu an üretimde yalnızca
`SystemStatus` kullanılır; diğer 5 mesaj tanımlı ancak henüz hiçbir node'a
bağlanmamıştır (yol haritası). Bu yüzden raporlarda "tam tip-güvenli mesaj
mimarisi" iddiası kurulmaz — gerçek durum aşağıdadır.

| Mesaj | Durum | Bugün üretimde kullanılan | Geçiş planı |
|---|---|---|---|
| `SystemStatus` | **AKTİF** | `/system_status` (sensor_health → BYS) | — |
| `MotorCommand` | roadmap | `cmd_vel → Float32MultiArray /motor_cmd` | teleop_bridge'i tipli mesaja taşı |
| `MotorFeedback` | roadmap | firmware `/motor_feedback` (custom payload) | firmware + köprü tipli mesaja geçince |
| `ShootCommand` | roadmap | `Bool /shoot` + dahili durum | atış komutunu tipli mesaja taşı |
| `SignDetection` | roadmap | `String /sign/command` | sign_reader çıktısını tipleştir |
| `VehicleState` | roadmap | `String /fsm/state` | FSM durumunu tipleştir |

**Karar:** Roadmap mesajları **silinmez** (tip-güvenli geçişin hedef
sözleşmesidir) ama yarış-kritik yolda kullanılmadıkları için "kullanımda"
sayılmazlar. Her biri ilgili node tipli mesaja taşındığında bu tablo
güncellenir.
