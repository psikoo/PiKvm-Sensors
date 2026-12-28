import json
import os
import ssl
import time
import urllib.parse
import urllib.request

KVMD_USER = os.environ.get("KVMD_USER")
KVMD_PASS = os.environ.get("KVMD_PASS")

OPERATORS = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    "==": lambda a, b: a == b,
}

def request(url, method):
    req = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
    if KVMD_USER:
        req.add_header("X-KVMD-User", KVMD_USER)
        req.add_header("X-KVMD-Passwd", KVMD_PASS)
    with urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")

def fetch_sensors():
    status, body = request("https://127.0.0.1/api/custom/sensors", method="GET")
    if status != 200:
        raise RuntimeError(f"sensors HTTP {status}")
    payload = json.loads(body)
    if isinstance(payload, dict) and payload.get("stale"):
        raise RuntimeError(f"sensors stale (age_s={payload.get('age_s')})")
    data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
    if not isinstance(data, dict):
        raise RuntimeError("invalid sensor payload")
    return data

def is_pc_powered_on():
    status, body = request("https://127.0.0.1/api/atx", method="GET")
    if status != 200:
        raise RuntimeError(f"atx HTTP {status}")
    payload = json.loads(body)
    leds = payload.get("result", {}).get("power", {}).get("leds", {})
    return bool(leds.get("power"))

def trigger_shutdown():
    qs = urllib.parse.urlencode({"button": "power", "wait": "1"})
    status, _ = request(f"https://127.0.0.1/api/atx/click?{qs}", method="POST")
    return status

def main():
    last_fired = 0

    while True:
        now = time.time()
        try:
            with open("/etc/kvmd/sensors-rules.json", "r", encoding="utf-8") as f:
                rules = json.load(f).get("rules", [])
            data = fetch_sensors()

            if (now - last_fired) >= 240:
                for rule in rules:
                    operator_fn = OPERATORS.get(rule.get("op"))
                    field = rule.get("field")
                    target = rule.get("value")
                    if operator_fn is None or field not in data:
                        continue

                    value = data[field]
                    try:
                        matched = bool(operator_fn(value, target))
                    except (TypeError, ValueError):
                        matched = False

                    if matched:
                        if not is_pc_powered_on():
                            print(f"rule {field} {rule['op']} {target} matched, but ATX connection is off, skipping", flush=True)
                            break

                        status = trigger_shutdown()
                        last_fired = now
                        print(f"shutdown triggered by {field} {rule['op']} {target} (http={status})", flush=True)
                        break
        except Exception as exc:
            print(f"error: {exc}", flush=True)
        time.sleep(5)

if __name__ == "__main__":
    main()