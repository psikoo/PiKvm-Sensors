import json
import os
import ssl
import time
import urllib.parse
import urllib.request

KVMD_USER = os.environ.get("KVMD_USER")
KVMD_PASS = os.environ.get("KVMD_PASS")
THINGSPEAK_WRITE_KEY = os.environ.get("THINGSPEAK_WRITE_KEY")

def fetch_sensors():
    req = urllib.request.Request("https://127.0.0.1/api/custom/sensors", method="GET")
    req.add_header("X-KVMD-User", KVMD_USER)
    req.add_header("X-KVMD-Passwd", KVMD_PASS)
    with urllib.request.urlopen(req, context=ssl._create_unverified_context()) as resp:
        if resp.status != 200:
            raise RuntimeError(f"sensors HTTP {resp.status}")
        payload = json.loads(resp.read().decode("utf-8", "replace"))
    return payload["data"]

def publish_thingspeak(data):
    params = {
        "api_key": THINGSPEAK_WRITE_KEY,
        "field1": data["potenciometer"],
        "field2": data["button"],
        "field3": data["light"],
        "field4": data["sound"],
        "field5": data["temperature"],
        "field6": data["humidity"],
    }
    body = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request("https://api.thingspeak.com/update", data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")

    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8", "replace").strip()
        if resp.status != 200 or text == "0":
            raise RuntimeError(f"ThingSpeak reject: HTTP {resp.status} body={text}")
        return text

def main():
    while True:
        try:
            print(f"thingspeak ok entry_id={publish_thingspeak(fetch_sensors())}", flush=True)
        except Exception as exc:
            print(f"thingspeak error: {exc}", flush=True)
        time.sleep(60)

if __name__ == "__main__":
    main()