# Mimari Diyagramlar

IKA 2026 yazılım sisteminin C4 model + algoritma akış diyagramları.

## Diyagramlar

| # | Dosya | Açıklama | Format |
|---|-------|----------|--------|
| 01 | [System Context](01_System_Context.png) | Operatör, Hakem, GNSS, Parkur, GCS, Acil Stop ile İKA etkileşimi | PUML (C4) |
| 02 | [Container](02_Container_Architecture.png) | Jetson, Teensy, BYS, sensörler, motor sürücü konteyner mimarisi | PUML (C4) |
| 03 | [Component Jetson ROS2](03_Component_Jetson_ROS2.png) | Jetson üzerindeki ROS 2 node'ları ve veri akışı | PUML (C4) |
| 04 | [Component Teensy](04_Component_Teensy_Firmware.png) | Teensy firmware bileşenleri (PID, watchdog, ISR) | PUML (C4) |
| 05 | [Main FSM](05_Main_System_FSM.png) | Ana durum makinesi — 3 koşu modu + alt state'ler | Mermaid |
| 06 | [Atış Algoritması](06_Algo_Autonomous_Shooting.png) | Otonom atış akış diyagramı (PID + 1sn timer) | Mermaid |
| 07 | [Rampa DUR-KALK](07_Algo_Ramp_StopGo.png) | IMU pitch>15° → 2sn dur → kalk | Mermaid |
| 08 | [Startup Sequence](08_Sequence_Startup.png) | Sistem başlatma + micro-ROS handshake + 100Hz döngü | Mermaid |
| 09 | [Safety/BYS](09_Safety_Critical_Logic.png) | Donanımsal AND kapısı + bağımsız güvenlik devresi | Mermaid |

## Kaynak Dosyalar

`source/` dizininde PlantUML (`.puml`) ve Mermaid (`.mmd`) kaynak kodları.

### Düzenleme

PlantUML için:
```bash
plantuml source/01_System_Context.puml -o ../
```

Mermaid için (mmdc):
```bash
mmdc -i source/05_Main_System_FSM.mmd -o 05_Main_System_FSM.png
```
