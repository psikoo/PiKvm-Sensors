import json
import math
import os
import ssl
import time
import urllib.parse
import urllib.request

CONFIG_PATH = "/etc/kvmd/sensors-rules.json"
KVMD_USER = os.environ.get("KVMD_USER")
KVMD_PASS = os.environ.get("KVMD_PASS")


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
    return bool(payload["result"]["leds"]["power"])


def trigger_shutdown(button="power", wait=True):
    params = {"button": button}
    if wait:
        params["wait"] = "1"
    qs = urllib.parse.urlencode(params)
    status, _ = request(f"https://127.0.0.1/api/atx/click?{qs}", method="POST")
    return status


def fit_baseline(samples, min_std):
    n = len(samples)
    dims = len(samples[0])
    means = [sum(s[i] for s in samples) / n for i in range(dims)]
    stds = []
    for i in range(dims):
        var = sum((s[i] - means[i]) ** 2 for s in samples) / n
        stds.append(max(math.sqrt(var), min_std[i]))
    return means, stds


def main():
    hits = 0
    last_fired = 0.0

    print(f"Starting local AI", flush=True)

    while True:
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)

            keys = cfg["sensors"]
            poll_s = float(cfg.get("poll_interval_s", 5))
            cal_cfg = cfg.get("calibration", {})
            cal_seconds = float(cal_cfg.get("seconds", 60))
            min_samples = int(cal_cfg.get("min_samples", 8))
            min_std = cal_cfg.get("min_std", [0.5, 1.0, 0.25, 15.0])
            z_threshold = float(cal_cfg.get("z_threshold", 4.0))
            req_hits = int(cal_cfg.get("consecutive_hits", 3))
            cooldown_s = float(cal_cfg.get("cooldown_s", 240))
            s_cfg = cfg.get("shutdown", {})

            samples = []
            start = time.monotonic()
            while (time.monotonic() - start) < cal_seconds:
                try:
                    data = fetch_sensors()
                    vec = [float(data[k]) for k in keys]
                    if all(math.isfinite(v) for v in vec):
                        samples.append(vec)
                except Exception as exc:
                    print(f"cal wait: {exc}", flush=True)
                time.sleep(poll_s)

            if len(samples) < min_samples:
                print(f"calibration incomplete ({len(samples)} samples); retrying", flush=True)
                continue

            means, stds = fit_baseline(samples, min_std)
            print(f"calibrated on {len(samples)} samples: means={means} stds={stds}", flush=True)

            # Monitor until config changes (simple re-read each tick)
            while True:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                keys = cfg["sensors"]
                poll_s = float(cfg.get("poll_interval_s", 5))
                cal_cfg = cfg.get("calibration", {})
                z_threshold = float(cal_cfg.get("z_threshold", 4.0))
                req_hits = int(cal_cfg.get("consecutive_hits", 3))
                cooldown_s = float(cal_cfg.get("cooldown_s", 240))
                s_cfg = cfg.get("shutdown", {})

                try:
                    data = fetch_sensors()
                    vec = [float(data[k]) for k in keys]
                    z_scores = [abs(vec[i] - means[i]) / stds[i] for i in range(len(keys))]
                    max_z = max(z_scores)

                    if max_z >= z_threshold:
                        hits += 1
                    else:
                        hits = 0

                    print(f"max_z={max_z:.2f} hits={hits}/{req_hits}", flush=True)

                    now = time.time()
                    if hits >= req_hits and (now - last_fired) >= cooldown_s:
                        if not s_cfg.get("enabled", False):
                            print("anomaly detected; shutdown.enabled=false (dry-run)", flush=True)
                            hits = 0
                        elif s_cfg.get("require_power_led", True) and not is_pc_powered_on():
                            print("anomaly detected; PC already off (leds.power=false)", flush=True)
                            hits = 0
                        else:
                            status = trigger_shutdown(
                                button=s_cfg.get("button", "power"),
                                wait=bool(s_cfg.get("wait", True)),
                            )
                            last_fired = now
                            hits = 0
                            print(f"shutdown triggered (max_z={max_z:.2f}, http={status})", flush=True)
                except Exception as exc:
                    print(f"monitor error: {exc}", flush=True)

                time.sleep(poll_s)
        except Exception as exc:
            print(f"fatal loop error: {exc}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()