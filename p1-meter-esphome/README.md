# ESPHome HomeWizard P1 Emulator

Custom ESPHome-firmware voor de **Smart Gateways ESP32 P1-meter** (meegeleverd bij Budget Energie / Budget Thuis) die zich op je LAN voordoet als een officiële **HomeWizard Wi-Fi P1 Meter (`HWE-P1`, Local API v1)** voor Zendure HEMS — naast de normale ESPHome webinterface op `/` en Home Assistant API.

Zie [`../docs/p1-meter-esphome.md`](../docs/p1-meter-esphome.md) voor de volledige handleiding (backup, flashen, testen en koppelen in Zendure HEMS).

## Snelstart
1. Maak eerst een 4 MB flash-backup via USB-C:
   ```bash
   uv run --with esptool esptool --chip esp32 --port <COM-POORT> --baud 460800 read-flash 0 0x400000 smartgateways_p1_backup.bin
   ```
2. Kopieer `secrets.yaml.example` naar `secrets.yaml` en vul je 2,4 GHz Wi-Fi-gegevens in.
3. Compileer en flash:
   ```bash
   uv run --python 3.12 --with esphome esphome run homewizard_p1_emu.yaml --device <COM-POORT>
   ```

> [!WARNING]
> **DSMR 5.5 opmerking:** Deze P1-dongle start in de praktijk niet altijd op wanneer hij aangesloten wordt op een slimme meter met **DSMR 5.5**, terwijl andere P1-meters op diezelfde meter wel vlekkeloos werken. Probeer in dat geval externe **5V USB-C voeding** op de dongle.
