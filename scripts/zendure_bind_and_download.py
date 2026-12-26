#!/usr/bin/env python3
"""
Koppel een Zendure SolarFlow 800 Pro 2 (op basis van SN + deviceKey) aan je eigen
Zendure-account via device/network/btBind en download de officiële firmware-modules.

Gebruik op eigen risico. Geen firmware-binaries inbegrepen; dit script gebruikt de
officiële Zendure Cloud API met jouw eigen accountgegevens.

RSA request-signing gebaseerd op het open-source onderzoek in
https://github.com/pulsarz/hyper2000-mqtt-fix (MIT).

Voorbeelden:
  # Alleen gekoppelde apparaten en firmware-URL's tonen:
  uv run --with requests --with cryptography python scripts/zendure_bind_and_download.py --urls-only

  # Batterij koppelen via btBind en alle officiële firmware-modules downloaden:
  uv run --with requests --with cryptography python scripts/zendure_bind_and_download.py \
      --sn EOD1XXXXXXXXXXX --device-key aBcDeFgH --out-dir ./solarflow800pro2_fw
"""

import argparse
import base64
import getpass
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

DEFAULT_BASE_URL = "https://app.zendure.tech/v2/"
APP_VERSION = "7.3.0"

# Publieke X.509 SPKI RSA-sleutel uit de Zendure Android-app (JNIHelper.getPublicKey)
RSA_PUBLIC_KEY_B64 = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCwoqArnVK5cuSHL3t9uf3d1CGl"
    "mcaFE/NT+t84RuMfLZzfuZbmElP3XmyywvTkNUlBdr6Za2tjVKQqKo5AVV1cxVpa"
    "+GLrLpSuH4U/zeLzeKLpNy9k+B9FoLXBDT4LaJoIcj9VLhlZWMTLxVwXU5NhI/lx"
    "Wj7cK337dux7NbKltwIDAQAB"
)


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    return crc


def load_public_key():
    return serialization.load_der_public_key(base64.b64decode(RSA_PUBLIC_KEY_B64))


def sign_request(public_key, rel_path: str, ts_sec: int, app_version: str = APP_VERSION) -> str:
    path = rel_path.split("?", 1)[0].split("#", 1)[0]
    if path.startswith("tdengine/"):
        path = path[len("tdengine/") :]
    payload = f"{app_version}./{path}/{ts_sec}".encode("utf-8")
    encrypted = public_key.encrypt(payload, padding.PKCS1v15())
    return base64.b64encode(encrypted).decode("ascii")


def ensure_trailing_slash(url: str) -> str:
    return url if url.endswith("/") else url + "/"


class ZendureClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, app_version: str = APP_VERSION):
        self.base_url = ensure_trailing_slash(base_url)
        self.app_version = app_version
        self.token = ""
        self.public_key = load_public_key()
        self.session = requests.Session()

    def _headers(self, rel_path: str) -> dict:
        ts_sec = int(time.time())
        headers = {
            "Accept-Language": "en-US",
            "appVersion": self.app_version,
            "timestamps": str(ts_sec),
            "sign": sign_request(self.public_key, rel_path, ts_sec, self.app_version),
            "style": "light",
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Blade-Auth"] = f"bearer {self.token}"
        return headers

    def post(self, rel_path: str, payload=None):
        clean = rel_path.lstrip("/")
        url = self.base_url + clean
        resp = self.session.post(
            url,
            headers=self._headers(clean),
            json=payload if payload is not None else {},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code} op {url}: {resp.text}")
        data = resp.json()
        if not data.get("success", False):
            code = data.get("code")
            msg = data.get("msg") or data.get("message") or str(data)
            raise RuntimeError(f"API-fout op {clean} (code={code}): {msg}")
        return data.get("data")

    def login(self, account: str, password: str) -> dict:
        data = self.post(
            "auth/app/token",
            {
                "grantType": "password",
                "tenantId": "",
                "account": account,
                "password": password,
                "appType": "Android",
            },
        )
        if not isinstance(data, dict) or not data.get("accessToken"):
            raise RuntimeError(f"Inloggen gelukt maar geen accessToken ontvangen: {data}")
        self.token = data["accessToken"]
        if data.get("serverNodeUrl"):
            self.base_url = ensure_trailing_slash(data["serverNodeUrl"])
        return data

    def bt_bind(self, sn: str, device_key: str, name: str = "SolarFlow 800 Pro") -> dict:
        return self.post(
            "device/network/btBind",
            {"sn": sn, "deviceKey": device_key, "name": name},
        )

    def list_devices(self) -> list:
        data = self.post("productModule/device/queryDeviceListByConsumerId", {})
        return data if isinstance(data, list) else []

    def get_batch_firmware(self, device_id: int) -> dict:
        return self.post("ota/batch/firmware", {"deviceId": device_id})

    def get_single_firmware(self, device_id: int, product_type: str = "22") -> dict:
        return self.post(
            "productModule/device/getFirmwareVersion",
            {"deviceId": device_id, "productType": product_type},
        )


def download_file(url: str, dest: Path, expected_md5: str = "") -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  Downloaden -> {dest}")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        buf = bytearray()
        for chunk in r.iter_content(chunk_size=65536):
            if chunk:
                buf.extend(chunk)
    dest.write_bytes(buf)
    digest = hashlib.md5(buf).hexdigest()
    crc = crc16_modbus(buf)
    print(f"  Opgeslagen: {len(buf)} bytes (md5={digest}, crc16_modbus={crc})")
    if expected_md5 and digest.lower() != expected_md5.lower():
        raise RuntimeError(f"MD5 mismatch! verwacht={expected_md5} werkelijk={digest}")


def main():
    parser = argparse.ArgumentParser(
        description="Koppel een SolarFlow 800 Pro 2 aan je Zendure-account en download firmware."
    )
    parser.add_argument("--account", default=os.environ.get("ZENDURE_ACCOUNT", ""), help="Zendure account e-mail")
    parser.add_argument("--password", default=os.environ.get("ZENDURE_PASSWORD", ""), help="Zendure wachtwoord")
    parser.add_argument("--sn", default="", help="Serienummer van de batterij (optioneel voor btBind)")
    parser.add_argument("--device-key", default="", help="8-tekens deviceKey/deviceId (optioneel voor btBind)")
    parser.add_argument("--name", default="SolarFlow 800 Pro", help="Apparaatnaam bij koppelen")
    parser.add_argument("--device-id", type=int, default=None, help="Numeriek Zendure cloud deviceId")
    parser.add_argument("--product-type", default="22", help="ProductType (default: 22 = SolarFlow 800 Pro 2)")
    parser.add_argument("--out-dir", default="./solarflow800pro2_fw", help="Doelmap voor firmwarebestanden")
    parser.add_argument("--urls-only", action="store_true", help="Alleen metadata en URL's tonen, niet downloaden")
    args = parser.parse_args()

    account = args.account or input("Zendure account (e-mail): ").strip()
    password = args.password or getpass.getpass("Zendure wachtwoord: ")
    if not account or not password:
        sys.exit("Account en wachtwoord zijn verplicht.")

    client = ZendureClient()
    print(f"Inloggen op {client.base_url} ...")
    login_data = client.login(account, password)
    print(f"Ingelogd (serverNode={login_data.get('serverNode')}, baseUrl={client.base_url})")

    device_id = args.device_id
    product_type = args.product_type

    if args.sn and args.device_key:
        print(f"\nApparaat koppelen via device/network/btBind (sn={args.sn}) ...")
        bind_res = client.bt_bind(args.sn, args.device_key, args.name)
        print("btBind resultaat:", json.dumps(bind_res, ensure_ascii=False))
        if isinstance(bind_res, dict) and bind_res.get("deviceId") and device_id is None:
            device_id = int(bind_res["deviceId"])

    if device_id is None:
        devices = client.list_devices()
        if not devices:
            sys.exit("Geen apparaten gevonden. Geef --sn en --device-key mee om eerst te koppelen via btBind.")
        print("\nGekoppelde apparaten op dit account:")
        for idx, d in enumerate(devices):
            did = d.get("id") or d.get("deviceId")
            print(
                f"  [{idx}] id={did} | {d.get('name')} ({d.get('productName')}, "
                f"productType={d.get('productType')}, sn={d.get('snNumber')})"
            )
        raw = input("\nKies index of numeriek deviceId: ").strip()
        if not raw.isdigit():
            sys.exit(f"Ongeldige keuze: {raw}")
        val = int(raw)
        if 0 <= val < len(devices):
            chosen = devices[val]
            device_id = int(chosen.get("id") or chosen.get("deviceId"))
            product_type = str(chosen.get("productType") or product_type)
        else:
            device_id = val

    print(f"\nOphalen batch-firmware voor deviceId={device_id} ...")
    fw_items = []
    try:
        batch = client.get_batch_firmware(device_id)
        print(json.dumps(batch, indent=2, ensure_ascii=False))
        if isinstance(batch, dict) and batch.get("firmwareList"):
            fw_items.extend(batch["firmwareList"])
    except Exception as e:
        print(f"Batch-endpoint gaf fout ({e}); val terug op getFirmwareVersion...")

    print(f"\nOphalen volledige module-lijst via getFirmwareVersion (productType={product_type}) ...")
    single = client.get_single_firmware(device_id, product_type)
    print(json.dumps(single, indent=2, ensure_ascii=False))
    if isinstance(single, dict) and single.get("firmwareList"):
        fw_items = single["firmwareList"]

    seen_urls = set()
    out_dir = Path(args.out_dir)
    print("\nGevonden firmware-modules:")
    for item in fw_items:
        url = item.get("firmwareUrl") or ""
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        module = item.get("moduleName") or item.get("module") or "firmware"
        version = item.get("upgradeVersion") or item.get("version") or item.get("intVersion") or "unknown"
        md5 = item.get("md5") or ""
        print(f"- module={module} version={version} intVersion={item.get('intVersion')} md5={md5}")
        print(f"  url={url}")
        if args.urls_only:
            continue
        ext = Path(urlparse(url).path).suffix or ".bin"
        filename = f"{module}_v{version}{ext}".replace("/", "_")
        download_file(url, out_dir / filename, expected_md5=md5)


if __name__ == "__main__":
    main()
