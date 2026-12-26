#!/usr/bin/env python3
"""
Lokale HTTP JSON-RPC OTA-updater voor Zendure SolarFlow 800 Pro 2 (ESP32-C3).

Gebruikt de ingebouwde lokale RPC-endpoints van de batterij:
  POST http://<batterij-ip>/rpc  {"sn": "...", "method": "OTA.StartHttp", "params": ...}
  POST http://<batterij-ip>/rpc  {"sn": "...", "method": "OTA.GetStatus"}

Standaard serveert het script het lokale .bin-bestand via een tijdelijke HTTP-server
op je eigen LAN, of geef --url mee (bijv. de officiële Zendure S3-URL via http://).

Gebruik op eigen risico!

Voorbeelden:
  # Veilige pre-flight check zonder te flashen:
  uv run --with requests python scripts/update_solarflow_esp32.py --ip 192.168.1.100 --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin --dry-run

  # Flashen via lokale LAN HTTP-server (poort 8088):
  uv run --with requests python scripts/update_solarflow_esp32.py --ip 192.168.1.100 --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin

  # Flashen via expliciete HTTP-URL (bijv. Zendure S3 over http://):
  uv run --with requests python scripts/update_solarflow_esp32.py --ip 192.168.1.100 --firmware ./solarflow800pro2_fw/ESP32_v3.0.25.bin --url http://zendure-app.s3.amazonaws.com/...
"""

import argparse
import functools
import hashlib
import http.server
import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import requests

DEFAULT_FW_PATH = Path("./solarflow800pro2_fw/ESP32_v3.0.25.bin")


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    return crc


def parse_esp32c3_image(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 256:
        raise ValueError(f"Firmwarebestand te klein ({len(data)} bytes)")
    magic = data[0]
    chip_id = struct.unpack_from("<H", data, 12)[0]
    if magic != 0xE9:
        raise ValueError(f"Ongeldige ESP image magic {hex(magic)} (verwacht 0xe9)")
    if chip_id != 5:
        raise ValueError(f"Onverwacht ESP chip_id {chip_id} (verwacht 5 = ESP32-C3)")

    app_ver = ""
    proj = ""
    idf_ver = ""
    idx = data.find(struct.pack("<I", 0xABCD5432))
    if idx != -1:
        app_ver = data[idx + 16 : idx + 48].split(b"\x00", 1)[0].decode("utf-8", "replace")
        proj = data[idx + 48 : idx + 80].split(b"\x00", 1)[0].decode("utf-8", "replace")
        idf_ver = data[idx + 112 : idx + 144].split(b"\x00", 1)[0].decode("utf-8", "replace")

    return {
        "path": path.resolve(),
        "len": len(data),
        "md5": hashlib.md5(data).hexdigest(),
        "crc16_modbus": crc16_modbus(data),
        "project": proj,
        "app_version": app_ver,
        "idf_version": idf_ver,
    }


def version_str_to_int(ver_str: str) -> int | None:
    """Converteer 'major.minor.patch' -> (major << 12) | (minor << 8) | patch."""
    parts = ver_str.strip().split(".")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        maj, minor, patch = (int(p) for p in parts)
        return (maj << 12) | (minor << 8) | patch
    return None


def detect_lan_ip(target_ip: str) -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_ip, 80))
        return s.getsockname()[0]
    finally:
        s.close()


def fetch_sn(ip: str) -> str | None:
    resp = requests.get(f"http://{ip}/properties/report", timeout=6.0)
    if resp.ok:
        return resp.json().get("sn")
    return None


def rpc_call(
    ip: str,
    method: str,
    params: dict | None = None,
    sn: str | None = None,
    timeout: float = 8.0,
) -> tuple[int, dict | str]:
    url = f"http://{ip}/rpc"
    body: dict = {"method": method}
    if sn:
        body["sn"] = sn
    if params is not None:
        body["params"] = params
    resp = requests.post(url, json=body, timeout=timeout)
    try:
        return resp.status_code, resp.json()
    except Exception:
        return resp.status_code, resp.text


class QuietFileHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"  [http-srv] {self.address_string()} - {fmt % args}", flush=True)


def start_local_http_server(directory: Path, bind_host: str, port: int) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietFileHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer((bind_host, port), handler)
    actual_port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, actual_port


def extract_esp32_running_ver(status_resp, ver_resp) -> int | None:
    for resp in (ver_resp, status_resp):
        if not isinstance(resp, dict):
            continue
        for key in ("modules", "versions"):
            items = resp.get(key) or (resp.get("data", {}).get(key) if isinstance(resp.get("data"), dict) else None) or []
            for m in items:
                if isinstance(m, dict) and m.get("module") == "ESP32":
                    v = m.get("version")
                    if isinstance(v, int):
                        return v
                    if isinstance(v, str):
                        parsed = version_str_to_int(v)
                        if parsed is not None:
                            return parsed
        fw = resp.get("firmware") or resp.get("fwVer")
        if isinstance(fw, str):
            parsed = version_str_to_int(fw)
            if parsed is not None:
                return parsed
    return None


def main():
    parser = argparse.ArgumentParser(
        description="Update SolarFlow 800 Pro 2 ESP32 firmware via lokaal HTTP RPC (OTA.StartHttp)."
    )
    parser.add_argument("--ip", required=True, help="IP-adres van de SolarFlow 800 Pro 2 op je LAN")
    parser.add_argument("--sn", default=None, help="Serienummer van de batterij (wordt anders automatisch uitgelezen)")
    parser.add_argument(
        "--firmware",
        type=Path,
        default=DEFAULT_FW_PATH,
        help=f"Pad naar het ESP32-C3 .bin-bestand (default: {DEFAULT_FW_PATH})",
    )
    parser.add_argument(
        "--version",
        type=int,
        default=None,
        help="Optioneel: overschrijf integer-versie in OTA-manifest (moet > huidige versie zijn)",
    )
    parser.add_argument("--firmware-id", type=int, default=1781, help="firmwareId in OTA-manifest (default: 1781)")
    parser.add_argument("--url", default=None, help="Expliciete firmwareUrl (bijv. http://...) i.p.v. lokale LAN-server")
    parser.add_argument("--port", type=int, default=8088, help="Poort voor lokale HTTP-server (default: 8088)")
    parser.add_argument("--lan-ip", default=None, help="Overschrijf lokaal PC LAN-IP voor firmwareUrl")
    parser.add_argument("--dry-run", action="store_true", help="Alleen pre-flight checks uitvoeren, niet flashen")
    parser.add_argument("--yes", action="store_true", help="Bevestigingsvraag overslaan")
    args = parser.parse_args()

    if not args.firmware.is_file():
        print(f"FOUT: Firmwarebestand niet gevonden: {args.firmware}", file=sys.stderr)
        sys.exit(1)

    fw = parse_esp32c3_image(args.firmware)
    ota_version = args.version or version_str_to_int(fw["app_version"])
    if not ota_version:
        print("FOUT: Kon integer-versie niet bepalen; geef --version expliciet mee.", file=sys.stderr)
        sys.exit(1)

    print("=== Firmware Image ===", flush=True)
    print(f"  Bestand    : {fw['path']}")
    print(f"  Project    : {fw['project']} v{fw['app_version']} (ESP-IDF {fw['idf_version']})")
    print(f"  Grootte    : {fw['len']} bytes")
    print(f"  MD5        : {fw['md5']}")
    print(f"  CRC16      : {fw['crc16_modbus']} ({hex(fw['crc16_modbus'])})")
    print(f"  OTA versie : {ota_version}")

    print(f"\n=== Pre-flight check op batterij ({args.ip}) ===", flush=True)
    sn = args.sn
    if not sn:
        try:
            sn = fetch_sn(args.ip)
            print(f"  SN automatisch uitgelezen via /properties/report: {sn}", flush=True)
        except Exception as e:
            print(f"  Waarschuwing: kon SN niet uitlezen via /properties/report: {e}", flush=True)

    try:
        st_status, dev_status = rpc_call(args.ip, "Device.GetStatus", sn=sn)
        print(f"  Device.GetStatus ({st_status}): {json.dumps(dev_status, ensure_ascii=False)}", flush=True)
    except Exception as e:
        print(f"FOUT: Kan http://{args.ip}/rpc niet bereiken: {e}", file=sys.stderr)
        sys.exit(1)

    st_sys, sys_status = rpc_call(args.ip, "Sys.GetStatus", sn=sn)
    print(f"  Sys.GetStatus    ({st_sys}): {json.dumps(sys_status, ensure_ascii=False)}", flush=True)

    st_ver, dev_ver = rpc_call(args.ip, "Device.GetVer", sn=sn)
    if st_ver == 200:
        print(f"  Device.GetVer    ({st_ver}): {json.dumps(dev_ver, ensure_ascii=False)}", flush=True)

    run_ver = extract_esp32_running_ver(dev_status, dev_ver if st_ver == 200 else None)
    if run_ver is not None:
        print(f"  Huidige ESP32 intVersion: {run_ver}", flush=True)
        if ota_version <= run_ver:
            print(
                f"  WAARSCHUWING: check_ota_by_ver vereist ota_ver ({ota_version}) > run_ver ({run_ver})! "
                f"Gebruik --version {run_ver + 1} als je bewust wilt downgraden/forceren.",
                file=sys.stderr,
                flush=True,
            )

    st_ota, ota_stat = rpc_call(args.ip, "OTA.GetStatus", sn=sn)
    print(f"  OTA.GetStatus    ({st_ota}): {json.dumps(ota_stat, ensure_ascii=False)}", flush=True)
    if isinstance(ota_stat, dict) and ota_stat.get("otaStarted"):
        print("FOUT: Er loopt al een OTA-update op de batterij!", file=sys.stderr)
        sys.exit(1)

    httpd = None
    if args.url:
        fw_url = args.url
    else:
        lan_ip = args.lan_ip or detect_lan_ip(args.ip)
        if not args.dry_run:
            httpd, actual_port = start_local_http_server(fw["path"].parent, "0.0.0.0", args.port)
        else:
            actual_port = args.port
        fw_url = f"http://{lan_ip}:{actual_port}/{fw['path'].name}"

    params = {
        "id": 1,
        "protocol": "V_1",
        "moduleList": [
            {
                "module": "ESP32",
                "firmwareId": args.firmware_id,
                "version": ota_version,
                "firmwareUrl": fw_url,
                "len": fw["len"],
                "sign": fw["crc16_modbus"],
                "md5": fw["md5"],
            }
        ],
    }

    req_body = {"method": "OTA.StartHttp", "params": params}
    if sn:
        req_body["sn"] = sn

    print("\n=== OTA.StartHttp Payload ===", flush=True)
    print(json.dumps(req_body, indent=2), flush=True)

    if args.dry_run:
        print("\n[dry-run] Geen OTA-commando verstuurd.")
        return

    if not args.yes:
        ans = input(
            f"\nTyp 'YES' om het flashen van {fw['path'].name} (v{fw['app_version']}) naar {args.ip} te starten: "
        ).strip()
        if ans != "YES":
            print("Afgebroken.")
            if httpd:
                httpd.shutdown()
            return

    print(f"\nVersturen OTA.StartHttp naar http://{args.ip}/rpc ...", flush=True)
    st_start, resp_start = rpc_call(args.ip, "OTA.StartHttp", params=params, sn=sn, timeout=15.0)
    print(
        f"  Antwoord ({st_start}): "
        f"{json.dumps(resp_start, ensure_ascii=False) if isinstance(resp_start, dict) else resp_start}",
        flush=True,
    )
    if st_start not in (200, 202):
        print("FOUT: Batterij weigerde OTA.StartHttp.", file=sys.stderr)
        if httpd:
            httpd.shutdown()
        sys.exit(1)

    print("\nOTA-voortgang volgen...", flush=True)
    saw_disconnect = False
    deadline = time.time() + 300
    try:
        while time.time() < deadline:
            time.sleep(2.0)
            try:
                st, cur = rpc_call(args.ip, "OTA.GetStatus", sn=sn, timeout=4.0)
                if isinstance(cur, dict):
                    step = cur.get("currentStepText") or cur.get("currentStep")
                    prog = cur.get("totalProgress")
                    act_prog = cur.get("activeProgress")
                    act_stat = cur.get("activeStatusText") or cur.get("activeStatus")
                    act_rx = cur.get("activeReceivedLength")
                    fail = cur.get("failReasonText") or cur.get("failReason")
                    started = cur.get("otaStarted")
                    print(
                        f"  [{time.strftime('%H:%M:%S')}] started={started} step={step} "
                        f"total={prog}% active={act_prog}% rx={act_rx} status={act_stat} fail={fail}",
                        flush=True,
                    )
                    if fail and str(fail) not in ("NO_FAIL", "0", "None"):
                        print(f"FOUT: OTA mislukt met reden: {fail}", file=sys.stderr, flush=True)
                        break
                    if saw_disconnect and not started:
                        break
                else:
                    print(f"  [{time.strftime('%H:%M:%S')}] HTTP {st}: {cur}", flush=True)
            except requests.RequestException:
                if not saw_disconnect:
                    print(
                        f"  [{time.strftime('%H:%M:%S')}] Batterij niet bereikbaar (herstart waarschijnlijk in nieuwe firmware)...",
                        flush=True,
                    )
                    saw_disconnect = True
                else:
                    print(f"  [{time.strftime('%H:%M:%S')}] Wachten op herverbinding...", flush=True)

        if saw_disconnect:
            time.sleep(2.0)
            for meth in ("Device.GetVer", "Device.GetStatus", "Sys.GetStatus"):
                try:
                    st_new, resp_new = rpc_call(args.ip, meth, sn=sn, timeout=6.0)
                    print(f"\nNa reboot {meth} ({st_new}):", flush=True)
                    print(json.dumps(resp_new, indent=2, ensure_ascii=False), flush=True)
                except Exception as e:
                    print(f"\nNa reboot {meth} niet bereikbaar (stel Wi-Fi evt. opnieuw in via BLE): {e}", flush=True)
    except KeyboardInterrupt:
        print("\nVolgen gestopt.")
    finally:
        if httpd:
            httpd.shutdown()


if __name__ == "__main__":
    main()
