from collections import deque
import json
import os
import ssl
import time
import urllib.parse
import urllib.request
import numpy as np

try:
    from ai_edge_litert.interpreter import Interpreter
except ImportError:
    from tflite_runtime.interpreter import Interpreter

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


def load_interpreter(model_path, num_threads):
    interp = Interpreter(model_path=model_path, num_threads=num_threads)
    interp.allocate_tensors()
    return interp


def score_window(interp, window_np):
    in_detail = interp.get_input_details()[0]
    out_detail = interp.get_output_details()[0]

    x = window_np.reshape(in_detail["shape"]).astype(in_detail["dtype"])
    interp.set_tensor(in_detail["index"], x)
    interp.invoke()
    recon = interp.get_tensor(out_detail["index"]).reshape(window_np.shape)

    # Mean squared reconstruction error across the window
    return float(np.mean((window_np.astype(np.float32) - recon.astype(np.float32)) ** 2))


def main():
    interpreter = None
    loaded_model_path = None
    window = None
    anomaly_hits = 0
    last_fired = 0.0

    while True:
        now = time.time()
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)

            sensor_keys = cfg["sensors"]
            m_cfg = cfg["model"]
            s_cfg = cfg.get("shutdown", {})

            model_path = m_cfg["path"]
            win_size = int(m_cfg.get("window_size", 12))
            mean = np.array(m_cfg["scaler_mean"], dtype=np.float32)
            std = np.maximum(np.array(m_cfg["scaler_std"], dtype=np.float32), 1e-6)
            threshold = float(m_cfg.get("anomaly_threshold", 2.5))
            req_hits = int(m_cfg.get("consecutive_hits", 3))
            cooldown_s = float(m_cfg.get("cooldown_s", 240))

            if interpreter is None or loaded_model_path != model_path:
                interpreter = load_interpreter(model_path, int(m_cfg.get("num_threads", 2)))
                loaded_model_path = model_path
                window = deque(maxlen=win_size)
                anomaly_hits = 0

            data = fetch_sensors()
            sample = np.array([float(data[k]) for k in sensor_keys], dtype=np.float32)
            norm_sample = (sample - mean) / std
            window.append(norm_sample)

            if len(window) < win_size:
                time.sleep(float(cfg.get("poll_interval_s", 5)))
                continue

            win_np = np.stack(list(window), axis=0)
            mse = score_window(interpreter, win_np)

            if mse >= threshold:
                anomaly_hits += 1
            else:
                anomaly_hits = 0

            print(f"mse={mse:.4f} hits={anomaly_hits}/{req_hits}", flush=True)

            if anomaly_hits >= req_hits and (now - last_fired) >= cooldown_s:
                if not s_cfg.get("enabled", False):
                    print("anomaly confirmed; shutdown.enabled is false (dry-run)", flush=True)
                    anomaly_hits = 0
                elif s_cfg.get("require_power_led", True) and not is_pc_powered_on():
                    print("anomaly confirmed; PC already off (leds.power=false), skipping", flush=True)
                    anomaly_hits = 0
                else:
                    status = trigger_shutdown(
                        button=s_cfg.get("button", "power"),
                        wait=bool(s_cfg.get("wait", True)),
                    )
                    last_fired = now
                    anomaly_hits = 0
                    print(f"shutdown triggered by AI anomaly (mse={mse:.4f}, http={status})", flush=True)

        except Exception as exc:
            print(f"error: {exc}", flush=True)

        time.sleep(float(cfg.get("poll_interval_s", 5)))


if __name__ == "__main__":
    main()