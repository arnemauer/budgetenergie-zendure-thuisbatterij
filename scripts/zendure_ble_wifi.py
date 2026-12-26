#!/usr/bin/env python3
"""Zet een Zendure / Budget Thuisbatterij via Bluetooth (BLE GATT) op Wi-Fi.

Instellen via omgevingsvariabelen (PowerShell: $env:NAAM="waarde"):
  DEVICE_ADDRESS  Bluetooth-MAC van de batterij, bijv. AA:BB:CC:DD:EE:FF  (verplicht)
  WIFI_SSID       2,4 GHz-netwerk                                         (verplicht)
  WIFI_PASSWORD   wachtwoord van dat netwerk                              (verplicht)
  TOKEN           provisioning-token                                      (verplicht)
  IOT_URL         MQTT-adres, bijv. mqtt.example.org:8883                 (verplicht)
  AM              beveiligingstype van het netwerk; leeg = uit de wifi-scan, anders 3

Opmerking: op de Budget Thuis-firmware wordt iotUrl bij BLE-provisioning genegeerd
(zie docs/protocol.md). Op reguliere Zendure-firmware werkt BLE-provisioning met een
Zendure-token of via de officiële Zendure-app.
"""
import asyncio
import json
import os
import sys

from bleak import BleakClient

WRITE_CHAR = "0000c304-0000-1000-8000-00805f9b34fb"
NOTIFY_CHAR = "0000c305-0000-1000-8000-00805f9b34fb"
HELLO_TIMEOUT = 10
SCAN_TIMEOUT = 15
LISTEN_SECONDS = 60


def required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Stel eerst omgevingsvariabele {name} in.")
    return value


def masked(payload: dict) -> str:
    return json.dumps(
        {k: "***" if k in ("password", "token") else v for k, v in payload.items()}
    )


async def send(client: BleakClient, payload: dict) -> None:
    print("TX:", masked(payload))
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    await client.write_gatt_char(WRITE_CHAR, data.encode("utf-8"), response=True)


async def main() -> None:
    address = required("DEVICE_ADDRESS")
    ssid = required("WIFI_SSID")
    password = required("WIFI_PASSWORD")
    token = required("TOKEN")
    iot_url = required("IOT_URL")
    am = os.environ.get("AM")

    hello = asyncio.Event()
    found = asyncio.Event()
    scanned: dict[str, int] = {}

    def on_notify(_sender, data: bytearray) -> None:
        try:
            msg = json.loads(data.decode("utf-8"))
        except ValueError:
            print("RX (onvolledig of geen JSON):", bytes(data))
            return
        if not isinstance(msg, dict):
            print("RX:", msg)
            return
        print("RX:", masked(msg))
        if msg.get("method") == "BLESPP":
            hello.set()
        for net in msg.get("WiFi.list", []):
            scanned[net.get("SSID")] = net.get("AM")
        if ssid in scanned:
            found.set()

    print(f"Verbinden met {address} ...")
    async with BleakClient(
        address,
        timeout=20,
        disconnected_callback=lambda _c: print("Bluetooth-verbinding verbroken"),
    ) as client:
        print("Verbonden")
        await client.start_notify(NOTIFY_CHAR, on_notify)

        try:
            await asyncio.wait_for(hello.wait(), HELLO_TIMEOUT)
        except asyncio.TimeoutError:
            sys.exit("Geen BLESPP-bericht van de batterij ontvangen, niets ingesteld.")
        await send(client, {"method": "BLESPP_OK"})
        await send(client, {"method": "BLEControl"})
        await asyncio.sleep(1)

        await send(client, {"method": "WiFi.get", "messageId": 1})
        try:
            await asyncio.wait_for(found.wait(), SCAN_TIMEOUT)
        except asyncio.TimeoutError:
            sys.exit(f"De batterij ziet {ssid} niet in de wifi-scan, niets ingesteld.")

        await send(
            client,
            {
                "method": "token",
                "messageId": 2,
                "ssid": ssid,
                "password": password,
                "AM": int(am if am else scanned[ssid] or 3),
                "iotUrl": iot_url,
                "token": token,
            },
        )

        print(f"Verstuurd, {LISTEN_SECONDS} seconden luisteren ...")
        for _ in range(LISTEN_SECONDS):
            if not client.is_connected:
                break
            await asyncio.sleep(1)

    print("Klaar")


if __name__ == "__main__":
    asyncio.run(main())
