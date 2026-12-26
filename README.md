# Budget Energie / Budget Thuis — Zendure SolarFlow 800 Pro 2 & P1 Meter

> [!CAUTION]
> **WAARSCHUWING — VOLLEDIG OP EIGEN RISICO!**
>
> - Het uitvoeren van de instructies, scripts of custom firmware in deze repository is **100% op eigen risico**.
> - Het flashen van andere firmware op je thuisbatterij of P1-meter kan leiden tot een **onbruikbaar apparaat (bricken)**, dataverlies of een defecte werking.
> - Het aanpassen van de firmware of het loskoppelen van de Budget Energie / Budget Thuis-cloud kan **in strijd zijn met de voorwaarden van Budget Energie / Budget Thuis** en kan gevolgen hebben voor je contract, ondersteuning en **garantie**.
> - **De auteur is nergens verantwoordelijk of aansprakelijk voor** — niet voor schade aan apparatuur, verlies van garantie, contractuele gevolgen of welke andere schade dan ook.
> - Deze repository bevat **geen** eigendomsrechtelijk beschermde firmware-binaries (`.bin`, `.apk`). Je haalt officiële firmware zelf op via je eigen Zendure-account.

---

## Overzicht

<p align="center">
  <img src="docs/images/zendure-app-resultaat.png" width="300" alt="Resultaat in de Zendure-app: SolarFlow 800 Pro en geëmuleerde Homewizard P1">
</p>

De thuisbatterij van **Budget Energie / Budget Thuis** is hardwarematig een **Zendure SolarFlow 800 Pro 2** met een aangepaste Budget Thuis-build van dezelfde `zenSDK`-firmware op de ESP32-C3 communicatiemodule. De meegeleverde groene P1-dongle is hardwarematig een **Smart Gateways P1 Meter (ESP32-D0WD-V3 + CP2102 USB-C)** waarop standaard ESPHome draait.

Deze repository documenteert:
1. **[Budget Thuis MQTT- & RPC-protocol](docs/protocol.md)** — hoe de Budget Thuis-batterij communiceert, hoe aansturing en `dev/debug` werken en hoe OTA verloopt.
2. **[Firmware-analyse & verschillen](docs/firmware-analyse.md)** — wat er in de officiële Zendure `ESP32 v3.0.25`-firmware zit t.o.v. de Budget Thuis `1.0.4`/`1.0.6`-variant, plus de specificaties van `OTA.StartHttp` en `check_ota_by_ver`.
3. **Batterij aanmelden bij Zendure & firmware ophalen** — via [`scripts/zendure_bind_and_download.py`](scripts/zendure_bind_and_download.py).
4. **Officiële Zendure ESP32-firmware flashen via lokaal HTTP RPC** — via [`scripts/update_solarflow_esp32.py`](scripts/update_solarflow_esp32.py).
5. **[P1-meter ombouwen naar ESPHome HomeWizard P1-emulator](docs/p1-meter-esphome.md)** — backup maken, custom firmware ([`p1-meter-esphome/`](p1-meter-esphome/)) compileren/flashen en koppelen in Zendure HEMS.

---

## Stappenplan (kort overzicht)

### Stap 1 — Serienummer (`sn`) en `deviceKey` achterhalen
Zolang de batterij nog op de Budget Thuis-firmware draait, kun je zijn lokale IP-adres opzoeken in je router en rechtstreeks opvragen:
```bash
curl http://<BATTERIJ-IP>/properties/report
```
Noteer uit de JSON-output:
- `sn` (bijv. `EOD1XXXXXXXXXXX`)
- `deviceId` / `dk` (de 8-tekens `deviceKey`, bijv. `aBcDeFgH`)

*(Tip: ook via `GET http://<BATTERIJ-IP>/rpc?method=Device.GetStatus` zie je `sn`, `dk`, `pk` en alle huidige moduleversies.)*

---

### Stap 2 — Batterij aanmelden bij je Zendure-account & officiële firmware downloaden
Omdat een Budget Thuis-batterij nog niet aan je officiële Zendure-account gekoppeld staat, geeft de Zendure-app standaard een lege lijst terug. Met [`scripts/zendure_bind_and_download.py`](scripts/zendure_bind_and_download.py) kun je hem eerst via Zendure's `device/network/btBind`-endpoint aan je eigen Zendure-account koppelen en direct alle officiële SolarFlow 800 Pro 2 firmware-modules downloaden:

```bash
# 1. Koppel batterij aan je Zendure-account en download alle firmware-modules:
uv run --with requests --with cryptography python scripts/zendure_bind_and_download.py \
  --sn <JOUW-SN> \
  --device-key <JOUW-DEVICE-KEY> \
  --out-dir ./solarflow800pro2_fw
```
*(Je wordt interactief gevraagd om je Zendure e-mailadres en wachtwoord, of je zet ze via `ZENDURE_ACCOUNT` / `ZENDURE_PASSWORD`.)*

Het script downloadt o.a. `ESP32_v3.0.25.bin` (met `intVersion: 12313`) en print de officiële Zendure S3-URL, MD5 en CRC-16/MODBUS.

> Zie [`docs/firmware-analyse.md`](docs/firmware-analyse.md) voor een volledig overzicht van de verschillen tussen de Budget Thuis-variant (`1.0.4`/`1.0.6`) en de officiële Zendure-variant (`3.0.25`), waaronder **native Home Assistant MQTT Auto-Discovery** en de **lokale Energy Ledger**.

---

### Stap 3 — Officiële Zendure ESP32-firmware uploaden naar de batterij
Met [`scripts/update_solarflow_esp32.py`](scripts/update_solarflow_esp32.py) stuur je een `OTA.StartHttp`-commando naar de lokale HTTP RPC-server (`POST http://<BATTERIJ-IP>/rpc`) van de batterij.

> **Let op:** Zorg ervoor dat de batterij óf internettoegang heeft (voor de directe HTTP S3-URL) óf bij jouw laptop op poort `8088` kan (voor de lokale LAN HTTP-server).

```bash
# Eerst veilig testen zonder te flashen (pre-flight check):
uv run --with requests python scripts/update_solarflow_esp32.py \
  --ip <BATTERIJ-IP> \
  --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin \
  --dry-run

# Flashen via lokale LAN HTTP-server op je eigen PC (poort 8088):
uv run --with requests python scripts/update_solarflow_esp32.py \
  --ip <BATTERIJ-IP> \
  --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin

# Of direct vanaf een HTTP-URL (bijv. officiële Zendure S3-URL over http://):
uv run --with requests python scripts/update_solarflow_esp32.py \
  --ip <BATTERIJ-IP> \
  --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin \
  --url http://zendure-app.s3.amazonaws.com/upload/.../zenSDK_solarFlow800Pro2_esp32c3_3.0.25_....bin
```

Na het bereiken van `CHECKED` → `SUCCEEDED` herstart de batterij in de officiële Zendure `3.0.25`-firmware.

#### Na de herstart: Wi-Fi instellen in de Zendure-app
1. Open de **Zendure-app** bij de batterij in de buurt.
2. Stel via Bluetooth opnieuw je **2,4 GHz Wi-Fi-netwerk** in (kies hetzelfde netwerk/subnet als waar je P1-meter op zit!).
3. De batterij komt daarna online in de Zendure-app mét lokaal webdashboard (`http://<NIEUWE-IP>/` en `/energy`) en native Home Assistant MQTT.
4. Optioneel: als de Zendure-app daarna nog een bundel-update aanbiedt (zoals `V2.1.0` voor de **AC-omvormerchip**, bijv. `1.1.36` → `1.1.39`), kun je die gewoon vanuit de app installeren zodra de accu voldoende geladen is (≥ 20–30%).

---

### Stap 4 — Budget Thuis P1-meter ombouwen naar ESPHome (HomeWizard P1-emulator)
De groene Budget Thuis P1-dongle is een **Smart Gateways ESP32 P1-meter** (`ESP32-D0WD-V3` + `CP2102` USB-C). In [`p1-meter-esphome/`](p1-meter-esphome/) staat een compleet ESPHome-project dat deze dongle ombouwt tot een **HomeWizard P1 (`HWE-P1`, Local API v1)**-emulator — inclusief de normale ESPHome webinterface op `/` én mDNS `_hwenergy._tcp` voor automatische herkenning door Zendure.

**Korte stappen (volledige uitleg in [`docs/p1-meter-esphome.md`](docs/p1-meter-esphome.md)):**
1. Haal de P1-dongle uit de slimme meter en sluit hem met een **USB-C datakabel** aan op je PC.
2. **Maak altijd eerst een volledige 4 MB flash-backup** zodat je later terug kunt:
   ```bash
   uv run --with esptool esptool --chip esp32 --port <COM-OF-TTY> --baud 460800 read-flash 0 0x400000 smartgateways_p1_backup.bin
   ```
3. Kopieer `p1-meter-esphome/secrets.yaml.example` naar `p1-meter-esphome/secrets.yaml` en vul je 2,4 GHz Wi-Fi-gegevens in. Pas optioneel `hw_serial` in `homewizard_p1_emu.yaml` aan naar een unieke 12-tekens hex-code (bijv. het MAC-adres van je ESP32 zonder dubbele punten).
4. Compileer en flash via USB-C:
   ```bash
   cd p1-meter-esphome
   uv run --python 3.12 --with esphome esphome run homewizard_p1_emu.yaml --device <COM-OF-TTY>
   ```
5. Prik de dongle in de P1-poort van je slimme meter en controleer in je browser:
   - `http://<P1-IP>/` → normale ESPHome webinterface met live sensoren
   - `http://<P1-IP>/api` → `{"product_type":"HWE-P1",...,"api_version":"v1"}`
   - `http://<P1-IP>/api/v1/data` → live 1-fase / 3-fase vermogens (`active_power_w`: positief = afname, negatief = teruglevering)

> [!WARNING]
> **DSMR 5.5 voeding/opstartprobleem:** Uit de praktijk blijkt dat deze Smart Gateways ESP32 P1-dongle op sommige slimme meters met **DSMR 5.5** niet opstart (ook al werken andere P1-meters op diezelfde meter vlekkeloos). Sluit in dat geval een aparte **5V USB-C voeding** aan op de dongle (of gebruik een andere P1-meter die wel opstart op jouw slimme meter).

---

### Stap 5 — De P1-meter koppelen in Zendure (eerst HEMS activeren!)
> [!IMPORTANT]
> **`Homewizard P1` staat niet altijd direct zichtbaar onder het algemene tabblad *Apparaat toevoegen → Derde partij*!** Koppel hem daarom via **HEMS**:

1. Zorg dat je telefoon, de **SolarFlow 800 Pro 2** en de **ESPHome P1-meter** op **hetzelfde lokale Wi-Fi-subnet** zitten (de Zendure-firmware controleert expliciet of de meter in hetzelfde subnet zit).
2. Open de **Zendure-app** en **activeer eerst HEMS** (maak een HEMS-energiesysteem aan met je SolarFlow 800 Pro 2).
3. Ga **binnen HEMS** naar **Apparaat / Slimme meter toevoegen** en kies **`Homewizard P1`**.
4. De Zendure-app scant lokaal op je netwerk via mDNS (`_hwenergy._tcp`), vindt je geëmuleerde `P1 Meter` (`HWE-P1`) en koppelt deze zonder HomeWizard-account of cloud.
5. De SolarFlow 800 Pro 2 pollt daarna lokaal `http://<P1-IP>/api/v1/data` voor nul-op-de-meter en slim laden/ontladen.

---

## Structuur van deze repository

| Pad | Beschrijving |
|---|---|
| [`docs/protocol.md`](docs/protocol.md) | Technische analyse van de Budget Thuis MQTT-, `dev/debug`- en OTA-communicatie |
| [`docs/firmware-analyse.md`](docs/firmware-analyse.md) | Vergelijking Zendure `3.0.25` vs. Budget Thuis `1.0.4`/`1.0.6`, `OTA.StartHttp` en `check_ota_by_ver` |
| [`docs/p1-meter-esphome.md`](docs/p1-meter-esphome.md) | Uitgebreide handleiding voor de Smart Gateways ESP32 P1-meter, backup, ESPHome en Zendure HEMS |
| [`scripts/zendure_bind_and_download.py`](scripts/zendure_bind_and_download.py) | Batterij koppelen aan Zendure-account (`btBind`) en officiële firmware downloaden |
| [`scripts/update_solarflow_esp32.py`](scripts/update_solarflow_esp32.py) | Lokale HTTP RPC OTA-updater (`OTA.StartHttp` + `OTA.GetStatus`) |
| [`scripts/zendure_ble_wifi.py`](scripts/zendure_ble_wifi.py) | Helper-script voor BLE Wi-Fi provisioning |
| [`p1-meter-esphome/`](p1-meter-esphome/) | Custom ESPHome-component (`homewizard_p1_emu`) + configuratie voor de Smart Gateways ESP32 P1-meter |

## Dankwoord & referenties
- Het RSA-ondertekeningsmechanisme van de Zendure Cloud API in `scripts/zendure_bind_and_download.py` is gebaseerd op het onderzoek uit [pulsarz/hyper2000-mqtt-fix](https://github.com/pulsarz/hyper2000-mqtt-fix) (MIT).
