# Protocol — communicatie en aansturing Budget Energie / Budget Thuis thuisbatterij

> [!CAUTION]
> **Gebruik op eigen risico.** Deze documentatie is uitsluitend bedoeld voor technisch onderzoek aan je eigen apparatuur. Het wijzigen of onderscheppen van verkeer of firmware kan in strijd zijn met voorwaarden van je leverancier en garantie beïnvloeden. De auteur is nergens verantwoordelijk voor.

> Technische samenvatting van hoe de **Zendure SolarFlow 800 Pro 2** met Budget Thuis-firmware via MQTT met de Budget-cloud praat, hoe laden/ontladen wordt aangestuurd en hoe `dev/debug` en OTA werken. Alle serienummers, deviceKeys, MAC-adressen, domeinnamen en inloggegevens zijn geanonimiseerd.

---

## De keten in het kort

De accu is een **Zendure SolarFlow 800 Pro 2** met Budget Thuis-firmware (bediend via de Budget Thuis Thuisbatterij-app). In een analyse-opstelling kan een lokale MQTT-proxy (MITM) tussen de accu en de Budget-cloud worden geplaatst om het verkeer mee te lezen:

| Schakel | Rol | Voorbeeldadres |
|---|---|---|
| Accu | Zendure SolarFlow 800 Pro 2, Budget-firmware | `192.168.8.100` |
| Router | Lokale router (bijv. OpenWrt / GL.iNet): wifi, DNS-override, DNAT, egress-regels | `192.168.8.1` |
| Proxy | Lokale MITM-proxy op server | `192.168.1.50:8883` |
| Budget-cloud | Officiële MQTT-broker van Budget Thuis | `mqtt-prod.battery.budgetthuis.nl:8883` |

Kerngegevens van een accu (terug te vinden via `GET http://<BATTERIJ-IP>/properties/report`):

- `deviceSn`: bijv. `EOD1XXXXXXXXXXX`
- `productKey`: `nVyeqM` *(gelijk voor Budget Thuis SolarFlow 800 Pro 2 units)*
- `deviceId` (`deviceKey`): 8-tekens unieke ID, bijv. `aBcDeFgH`
- `product`: `solarFlow800Pro2`

Deze waarden komen terug in alle MQTT-topics en commando's.

---

## Hoe een MQTT-proxy ertussen gezet kan worden

Het via Bluetooth-provisioning meegeven van een eigen MQTT-adres (`iotUrl`) **werkt niet** bij de Budget Thuis-firmware: de firmware negeert het meegegeven `iotUrl` en valt terug op de ingebouwde broker (`mqtt-prod.battery.budgetthuis.nl`).

Twee methoden die wél werken:

1. **Omleiding op de router (DNAT + DNS):**
   - **DNS-override**: een eigen domeinnaam (bijv. `mqtt.example.org`) wijst lokaal naar de proxy (`192.168.1.50`).
   - **DNAT**: de router vangt uitgaand verkeer van de accu op poort `8883` en stuurt dit naar de proxy (`192.168.1.50:8883`).
   - **Optionele egress-regels**: alleen NTP (`udp/123`) en MQTT (`tcp/8883`) toestaan blokkeert directe logging naar Aliyun, maar let op dat dit ook HTTPS/HTTP firmware-downloads blokkeert.
2. **Direct omzetten via `dev/debug` (`debug_num: 5`):**
   - Via het `dev/debug`-commando `MQTT.SetConfig` (zie hieronder) kan de broker direct in NVS (`bt-nvs`) worden aangepast.

---

## MQTT-verbinding en beveiliging

De accu praat met de cloud via **MQTT over TLS 1.2** op poort `8883`:

- **Geen SNI:** de accu stuurt bij de TLS-handshake geen servernaam mee.
- **Geen cert-hostname verificatie:** de firmware bevat een publieke CA-bundle (o.a. ISRG/Let's Encrypt, DigiCert), maar controleert de hostnaam niet en gebruikt geen client-certificaat. Daardoor accepteert de accu een geldig publiek TLS-certificaat (bijv. Let's Encrypt voor een eigen domeinnaam).
- **Broker-login:** de firmware gebruikt statische, gedeelde broker-credentials (`CONFIG_BT_MQTT_USERNAME` / `CONFIG_BT_MQTT_PASSWORD` in `sdkconfig`), identiek voor Budget-accu's. Er is geen per-bericht handtekening; isolatie tussen toestellen gebeurt via de broker-ACL op topicniveau.

### Aanmelden (CONNECT-volgorde)

Bij elke aanmelding doorloopt de accu:

1. **TLS-verbinding** — TCP naar de broker op poort `8883`.
2. **MQTT CONNECT** — `client-id = <deviceKey>`, gedeelde gebruiker/wachtwoord, `clean session = 1`, `keepalive = 30 s`, MQTT 3.1.1.
3. **CONNACK** (`rc=0x00`, Accepted).
4. **SUBSCRIBE** op zijn eigen downlink: `iot/<productKey>/<deviceKey>/#`.
5. **Eerste PUBLISH** (`messageId: 1`) op `/<productKey>/<deviceKey>/properties/report` met `deviceId`, `productKey` en serienummer.
6. **Tijdsynchronisatie** — PUBLISH op `.../time-sync`, cloud antwoordt op `iot/.../time-sync/reply`.
7. **Boot-event** — PUBLISH op `.../event/error`.
8. **Toestand** — reeks `properties/report` + één retained `firmware/report`.
9. **Onderhoud** — `PINGREQ` + doorlopend `properties/report`.

---

## MQTT-topics en berichtsoorten

De topics hebben de vorm `iot/<productKey>/<deviceKey>/...` (omlaag, cloud → accu) en `/<productKey>/<deviceKey>/...` (omhoog, accu → cloud):

| Topic | Richting | Inhoud |
|---|---|---|
| `properties/report` | accu → cloud | Statusrapport: SoC, vermogen, spanningen, temperaturen, limieten |
| `properties/write` | cloud → accu | Aansturing: `outputLimit`, `inputLimit`, `gridOffMode` |
| `firmware/report` | accu → cloud | Module-versies (`MASTER`, `AC`, `MPPT`, `BMS`, `ESP32`); `retain=1`, elke ~5 min |
| `firmware/upgrade/progress` | accu → cloud | Voortgang van een lopende OTA |
| `/log` | accu → cloud | Logregels (incl. serienummer en interne parameters) |
| `event/error` | accu → cloud | Foutmeldingen / boot-events |
| `time-sync` / `time-sync/reply` | beide | Tijdsynchronisatie |
| `dev/debug` / `dev/debug/reply` | beide | Debug- en configuratiecommando's (zie onder) |

### Status-eenheden in `properties/report`

- Spanningen en temperaturen in honderdsten: `BatVolt` `4924` = 49,24 V; `hyperTmp` `2971` = 29,7 °C; cel-min/max in centivolt.
- `electricLevel` / `socLevel` = %, `socSet` `1000` = 100,0 %.
- `inverseMaxPower` `800` W, `chargeMaxLimit` `1000` W.
- `batcur` `65535` = −1 (idle, 16-bit).
- Statusvlaggen: `OTAState`, `bindstate`, `IOTState`, `is_error`, plus `rssi` (wifi).

---

## Hoe Budget de accu aanstuurt

Budget stuurt de accu vanuit de cloud aan door losse eigenschappen te schrijven naar `iot/<productKey>/<deviceKey>/properties/write`. De accu bevestigt elk commando met `success: 1`.

**Belangrijkste inzicht:** de modus zelf wordt niet naar de accu gestuurd. De sturing gebeurt volledig via vermogenslimieten:

| Veld | Betekenis | Waarden |
|---|---|---|
| `outputLimit` | Gevraagd ontlaadvermogen (afgeven aan huis) | W, `0`–`800` |
| `inputLimit` | Gevraagd laadvermogen | W |
| `gridOffMode` | Het ingebouwde stopcontact | `0` = altijd aan, `1` = Eco, `2` = uit |
| `gridOffPower` | Geleverd vermogen van dat stopcontact | W |
| `acMode` | Bleef `2` bij geteste modi | (geen modeschakelaar) |
| `smartMode` | Bleef `0` bij geteste modi | (geen modeschakelaar) |

Bij een verandering rampt de cloud `outputLimit` geleidelijk op (bijv. `0 → ~287 → ~573 → 800 W`). Voorbeeld-payload:

```json
{"properties":{"acMode":2,"outputLimit":800,"inputLimit":0,"smartMode":0}}
```

De cloud herhaalt zijn sturing ongeveer **elke 15 minuten**, ook als er niets verandert.

### Zelf aansturen via MQTT (indien op Budget-firmware)

**Ontladen / laden:**
```json
{"timestamp":1700000000,"messageId":1,"deviceId":"<deviceKey>","properties":{"outputLimit":800,"inputLimit":0}}
```

**Ingebouwde stopcontact:**
```json
{"properties":{"gridOffMode":0,"smartMode":0}}
```

---

## Lokale webconsole en `dev/debug`-commando's

Naast de cloud zijn er twee wegen naar de accu op de Budget Thuis-firmware:

1. **Lokale webconsole** op `http://<BATTERIJ-IP>/`:
   - `GET /properties/report`
   - `GET /rpc?method=Device.GetStatus|MQTT.GetStatus|HA.Mqtt.GetStatus|OTA.GetStatus|WiFi.GetConfig|System.GetMemory|Config.GetZenSdkconfig`
   - `POST /rpc` met JSON-body `{"sn": "<deviceSn>", "method": "...", "params": {...}}` (o.a. `WiFi.SetConfig`, `HA.Mqtt.SetConfig`, `OTA.StartHttp`, `OTA.GetStatus`)

2. **`dev/debug`-commando's over MQTT** (`bt_handle_debug` in Budget-firmware):
   - Commando-topic: `iot/<productKey>/<deviceKey>/dev/debug`
   - Reply-topic: `/<productKey>/<deviceKey>/dev/debug/reply`
   - Dispatcht op een top-level integer `debug_num`:

| `debug_num` | Actie | Reply |
|---|---|---|
| `1` | Reboot (~500 ms vertraging) | — |
| `2` | OTA (leest top-level `otaData`) | Voortgang via `firmware/upgrade/progress` |
| `3` | `MQTT.GetStatus` | `{connected: bool}` |
| `4` | `MQTT.GetConfig` | `{host, port, username, password}` |
| `5` | `MQTT.SetConfig` (leest object `params`) | `{success: bool}` |

`SetConfig` schrijft `host`, `port`, `username` en `password` naar NVS (namespace `bt-nvs`) en herstart MQTT.

> **Failsafe:** na 15 mislukte verbindingen (`CONFIG_BT_MQTT_MAX_CONNECT_FAIL=15`) wist de accu de `bt-nvs`-override en valt automatisch terug op de standaard Budget-broker.

---

## Firmware, OTA en versie-encoding

- **Versie-encoding:** `major * 4096 + minor * 256 + patch`.
  - Voorbeelden: `4096` = `1.0.0`, `4100` = `1.0.4`, `4102` = `1.0.6`, `12313` = `3.0.25`.
- **Budget Thuis OTA over MQTT (`debug_num: 2`):**
  ```json
  {
    "debug_num": 2,
    "otaData": {
      "code": 200,
      "success": true,
      "data": {
        "id": 1,
        "protocol": "mqtt",
        "moduleList": [
          {
            "firmwareId": 1,
            "module": "ESP32",
            "version": 4100,
            "firmwareUrl": "https://<storage-host>/.../zenSDK_solarFlow800Pro2_budgetThuis_esp32c3_1.0.4.bin",
            "len": 1994784,
            "sign": 35086,
            "md5": "2b54894ede89596b8b03029f88604107"
          }
        ]
      }
    }
  }
  ```
- **Broker-ACL:** hoewel de MQTT-inloggegevens gedeeld zijn, beperkt de broker-ACL lees- en schrijfrechten tot het eigen toestel (wildcard-subscribes leveren geen data van andere toestellen op).
