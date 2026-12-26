# Firmware-analyse — Zendure `3.0.25` vs. Budget Thuis `1.0.4` / `1.0.6`

> [!CAUTION]
> **Gebruik op eigen risico.** Het flashen van firmware kan je apparaat beschadigen (bricken) en in strijd zijn met leveranciersvoorwaarden. De auteur is nergens verantwoordelijk voor.

---

## 1. Zelfde `zenSDK`-codebase

Uit vergelijking van de officiële Zendure SolarFlow 800 Pro 2 ESP32-C3 firmware (`3.0.25`) en de Budget Thuis ESP32-C3 firmware (`1.0.4` / `1.0.6`) blijkt dat beide direct uit **dezelfde `zenSDK`-codebase** worden gebouwd voor `CONFIG_SOLARFLOW800PRO2=y` (`ESP32-C3`). Zelfs de ingebouwde Zendure webdashboards (`/` en `/energy`) komen uit dezelfde codebase.

De verschillen zitten in compile-time `sdkconfig`-vlaggen (`CONFIG_ZEN_CLOUD_ZENDURE=y` vs. `CONFIG_ZEN_CLOUD_BUDGET_THUIS=y`) en nieuwere features/ESP-IDF in Zendure `3.0.25`:

| Onderdeel | Zendure `3.0.25` | Budget Thuis `1.0.4` / `1.0.6` |
|---|---|---|
| **Chip & formaat** | ESP32-C3 (`chip_id: 5`), ESP-IDF `v5.5.5`, `secure_version: 0` | ESP32-C3 (`chip_id: 5`), ESP-IDF `v5.5.3`, `secure_version: 0` |
| **Cloud-backend** | `CONFIG_ZEN_CLOUD_ZENDURE=y` (officiële Zendure-app & cloud) | `CONFIG_ZEN_CLOUD_BUDGET_THUIS=y` (`mqtt-prod.battery.budgetthuis.nl:8883`) |
| **Captive Portal / SoftAP** | Niet aanwezig (Wi-Fi setup via Bluetooth / Zendure-app) | Eigen SoftAP (`BudgetThuis-*` op `10.10.0.1`) met setup-pagina (`/scan`, `/connect`, `/status`) |
| **Native Home Assistant MQTT (`ha-srv`)** | **Volledig aanwezig & actief** (`homeassistant/%s/%s/config`, `sensor`, `switch`, `select`, `number`, per-pack sensoren, availability) | Backend niet meegecompileerd in `1.0.4` |
| **Lokale Energy Ledger (`/energy`)** | **Actief** (512 KB offline ringbuffer in `/littlefs/energy_ledger.bin`, JSON/CSV-export) | Uitgeschakeld |
| **Lokale HTTP API & webinterface** | `/`, `/energy`, `/properties/report`, `/properties/write`, `/rpc` (45 RPC-methodes) | Zelfde lokale HTTP-server (in `1.0.6` vereist `POST /rpc` het `"sn"`-veld in de JSON-body) |
| **Slimme meters (lokaal HEMS)** | HomeWizard P1 (API v1 & v2), Shelly Gen1 & Gen2, EverHome EcoTracker, Zendure 3CT / P1 / D0 | Niet actief voor eindgebruikers via Budget-app |
| **Vermogenslimieten (`sdkconfig`)** | Identiek (`CHARGE_MAX=1000 W`, `DISCHARGE_MAX=800 W`, 4× PV) | Identiek (`CHARGE_MAX=1000 W`, `DISCHARGE_MAX=800 W`, 4× PV) |
| **Factory-mode klikken (GPIO10)** | 5× klikken | 3× klikken |

---

## 2. De 5 losse firmware-modules van de SolarFlow 800 Pro 2

De SolarFlow 800 Pro 2 bevat vijf aparte chips met elk hun eigen firmware-bestand:

| Module | Chip / rol | Voorbeeldversie |
|---|---|---|
| **ESP32** | ESP32-C3 — Wi-Fi, Bluetooth, MQTT, HEMS, lokale HTTP/RPC, OTA-coördinatie | `3.0.25` (`12313`) |
| **MASTER** | ARM GD32F305VET6 — hoofdaansturing en interne communicatie | `2.0.21` (`8213`) |
| **AC** | TI TMS320F280049C — AC-omvormer en netbeveiliging | `1.1.39` (`4391`) |
| **MPPT** | Zonnepaneel-laadregelaars | `1.1.12` (`4364`) |
| **BMS_AB2000** | Batterijbeheersysteem (BMS) | `1.1.2` (`4354`) |

Het updaten van **alleen `ESP32`** raakt de overige modules (`MASTER`, `AC`, `MPPT`, `BMS`) dus niet aan. Zodra de batterij op Zendure `3.0.25` draait en online is in de Zendure-app, biedt de app eventuele updates voor bijv. de **AC**-module (zoals bundel `V2.1.0` met `AC 1.1.39`) automatisch aan. *(Tip: zorg dat de accu ≥ 20–30% geladen is voordat je een AC-update start.)*

---

## 3. Technische details van lokaal updaten via `OTA.StartHttp`

De Budget Thuis-firmware heeft de lokale JSON-RPC methode `OTA.StartHttp` ingebouwd op `POST http://<BATTERIJ-IP>/rpc`.

### Request-formaat
```json
{
  "sn": "<JOUW-SERIENUMMER>",
  "method": "OTA.StartHttp",
  "params": {
    "id": 1,
    "protocol": "V_1",
    "moduleList": [
      {
        "module": "ESP32",
        "firmwareId": 1781,
        "version": 12313,
        "firmwareUrl": "http://zendure-app.s3.amazonaws.com/upload/.../zenSDK_solarFlow800Pro2_esp32c3_3.0.25_....bin",
        "len": 1979616,
        "sign": 45428,
        "md5": "dd919f39f4065e1fb806c6f1fe799948"
      }
    ]
  }
}
```

### Validatieregels in de firmware
1. **`sn`-controle:** op Budget Thuis `1.0.6` is `"sn"` verplicht in de JSON-body (anders `401 Invalid SN`).
2. **Verplichte velden per module:** strings `module`, `firmwareUrl`, `md5`; integers `firmwareId`, `version`, `sign`, `len`.
3. **Geen `prefetch`-object:** `params.prefetch` mag niet aanwezig zijn (geeft `400 Invalid OTA params`).
4. **Checksum (`sign`):** **CRC-16/MODBUS**. Let op: `OTA.StartHttp` byte-swapt `sign` intern (`((sign & 0xFF) << 8) | ((sign >> 8) & 0xFF)`). Voor `"ESP32"`-only updates slaat de firmware `ota_transmit` over en verifieert hij de download via **MD5**, ESP-image magic (`0xE9`), `chip_id` (`5` = ESP32-C3) en de ESP-IDF SHA-256 footer.
5. **Dual-partition rollback:** ESP-IDF dual-partition OTA met `zen_ota_mark_app_valid_cancel_rollback` zorgt ervoor dat een image die niet goed opstart automatisch terugvalt op de vorige partitie.
6. **HTTP vs. HTTPS:** De officiële Zendure S3-URL is ook bereikbaar via plain `http://` (zonder TLS-certificaatproblemen op oudere firmware), terwijl integriteit nog steeds door de MD5- en SHA-256-controles wordt gewaarborgd.

### Versiecheck (`check_ota_by_ver`)
De functie `check_ota_by_ver` vergelijkt de draaiende versie strikt met **`ota_ver > run_ver`**:
- **Upgraden** (`1.0.6` = `4102` → `3.0.25` = `12313`): `12313 > 4102` → wordt uitgevoerd (`need`).
- **Eventueel downgraden** (vanaf `3.0.25` terug naar een oudere build): een lagere `version` wordt overgeslagen (`no need`). Omdat `zendure_chip_ota.c` het tekstuele versienummer in `esp_app_desc_t` niet afdwingt (en `secure_version` `0` is), moet bij een eventuele downgrade in het JSON-manifest een kunstmatig hogere `--version` (bijv. `12314`) worden meegegeven.
