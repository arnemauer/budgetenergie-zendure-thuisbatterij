# P1-meter ombouwen naar ESPHome (HomeWizard P1-emulator voor Zendure)

> [!CAUTION]
> **Gebruik op eigen risico.** Maak altijd eerst een volledige flash-backup voordat je alternatieve firmware op je P1-dongle flasht. Sluit de dongle tijdens het flashen **nooit** tegelijk op de slimme meter én op USB-C aan. De auteur is nergens verantwoordelijk voor.

---

## 1. Hardware van de Budget Thuis P1-dongle

De meegeleverde groene Budget Thuis P1-dongle is van binnen een **Smart Gateways P1 Meter (ESP32)**:

- **MCU:** `ESP32-D0WD-V3` (`esp32dev`, 4 MB flash)
- **USB-serial chip:** Silicon Labs **`CP2102`** met **USB-C**-poort (rechtstreeks te flashen vanaf je PC, zonder losse FTDI-adapter)
- **P1 UART RX-pin:** **`GPIO18`**, `115200` baud (8N1, `rx_buffer_size: 3000`, **`inverted: true`** voor DSMR 4/5; voor oudere DSMR 2/3 meters `9600` baud 7E1)
- **Status-LED:** `GPIO2`
- **Setup-knop:** `GPIO0`

Op de dongle draait af-fabriek zelf ook ESPHome (geconfigureerd op de Budget Thuis MQTT-broker).

---

## 2. Waarom HomeWizard P1-emulatie?

De officiële Zendure SolarFlow 800 Pro 2 (`3.0.25`) ondersteunt lokaal via LAN o.a. HomeWizard P1 (`HWE-P1`), Shelly Pro 3EM / 3EM en EverHome EcoTracker.

**HomeWizard P1 (Local API v1)** is veruit de schoonste keuze om op ESPHome te emuleren:
- **Geen HomeWizard-account of cloud nodig** — de Zendure-app ontdekt hem 100% lokaal via mDNS (`_hwenergy._tcp`, poort `80`, `product_type=HWE-P1`, `api_enabled=1`, `path=/api/v1`).
- **Geen token nodig** — de SolarFlow 800 Pro 2 pollt rechtstreeks `GET http://<P1-IP>/api/v1/data` over je lokale netwerk.

---

## 3. Stap-voor-stap: Backup maken, compileren en flashen

### Stap A — Volledige 4 MB flash-backup maken (sterk aanbevolen!)
1. Haal de P1-dongle uit de slimme meter.
2. Sluit hem met een **USB-C datakabel** aan op je PC en zoek de COM-poort (Windows) of `/dev/ttyUSB0` (Linux/macOS) op van de `Silicon Labs CP210x USB to UART Bridge`.
3. Lees de volledige 4 MB flash uit:
   ```bash
   uv run --with esptool esptool --chip esp32 --port COM6 --baud 460800 read-flash 0 0x400000 smartgateways_p1_backup.bin
   ```
   *(Vervang `COM6` door jouw eigen poort. Terugzetten naar de originele firmware kan later altijd weer met `write-flash 0 smartgateways_p1_backup.bin`.)*

### Stap B — Configureren
Ga naar de map [`p1-meter-esphome/`](../p1-meter-esphome/):
1. Kopieer `secrets.yaml.example` naar `secrets.yaml` en vul je eigen 2,4 GHz Wi-Fi SSID en wachtwoord in.
2. Pas in [`homewizard_p1_emu.yaml`](../p1-meter-esphome/homewizard_p1_emu.yaml) eventueel `hw_serial` aan naar een unieke 12-tekens hex-code (bijv. het MAC-adres van je ESP32 zonder dubbele punten).
3. **1-fase slimme meter?** Laat dan `active_power_l1`/`l2`/`l3` gerust weg onder `homewizard_p1_emu:` — het component zet dan automatisch `active_power_l1_w = active_power_w` en `l2/l3 = 0`.
4. **Vast IP-adres aanbevolen:** geef de P1-meter een vaste DHCP-lease in je router in **hetzelfde subnet** als je SolarFlow 800 Pro 2.

### Stap C — Compileren en flashen via USB-C
```bash
cd p1-meter-esphome
uv run --python 3.12 --with esphome esphome run homewizard_p1_emu.yaml --device COM6
```
*(Latere aanpassingen kun je draadloos via ESPHome OTA flashen met `--device <P1-IP>`.)*

### Stap D — Live testen in de meterkast
1. Koppel de USB-C-kabel los en prik de dongle in de **P1-poort** van je slimme meter.
2. Open in je browser:
   - `http://<P1-IP>/` → normale ESPHome webinterface met live sensoren (`Net Active Power`, `Power Delivered`, `Power Returned`, `Voltage L1/L2/L3`, `Current L1/L2/L3`, `Energy Import/Export T1/T2`).
   - `http://<P1-IP>/api` → controleer `"product_type":"HWE-P1"` en `"api_version":"v1"`.
   - `http://<P1-IP>/api/v1/data` → controleer actuele `active_power_w` (positief = afname, negatief = teruglevering).

> [!WARNING]
> **Let op bij slimme meters met DSMR 5.5:** In de praktijk is gebleken dat deze Smart Gateways ESP32 P1-dongle op een slimme meter met **DSMR 5.5** soms **niet opstart**, terwijl andere P1-meters op diezelfde slimme meter vlekkeloos werken. Gebruik in dat geval een externe **5V USB-C voeding** op de dongle (of een ander P1-bordje).

---

## 4. Koppelen in de Zendure-app (eerst HEMS activeren!)

> [!IMPORTANT]
> Bij **Apparaat toevoegen → Derde partij** is `Homewizard P1` niet altijd zichtbaar. Voeg hem daarom toe **vanuit HEMS**:

1. Zorg dat je telefoon, de **SolarFlow 800 Pro 2** en de **ESPHome P1-meter** op **hetzelfde lokale Wi-Fi-subnet** zitten.
2. Open de **Zendure-app** en **activeer eerst HEMS** (maak een HEMS-energiesysteem aan met je SolarFlow 800 Pro 2).
3. Kies **binnen HEMS** voor **Slimme meter / Apparaat toevoegen** → selecteer **`Homewizard P1`**.
4. De app vindt je geëmuleerde `P1 Meter` automatisch via mDNS (`_hwenergy._tcp`) en koppelt hem direct aan je energiesysteem.
5. Zodra hij gekoppeld is, verschijnt `Homewizard P1` met het actuele vermogen in Watt op het startscherm van de Zendure-app en stuurt HEMS de SolarFlow 800 Pro 2 lokaal aan.
