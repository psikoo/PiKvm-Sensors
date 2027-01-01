import json
import os
import ssl
import time
import urllib.parse
import urllib.request
import numpy as np
from collections import deque
from ai_edge_litert.interpreter import Interpreter

CONFIG_PATH = "/etc/kvmd/sensors-rules.json"
KVMD_USER = os.environ.get("KVMD_USER")
KVMD_PASS = os.environ.get("KVMD_PASS")

def request(url, method):
    req = urllib.request.Request(url, method=method, data="" if method == "POST" else None)
    req.add_header("X-KVMD-User", KVMD_USER)
    req.add_header("X-KVMD-Passwd", KVMD_PASS)
    with urllib.request.urlopen(req, context=ssl._create_unverified_context()) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")

def fetch_sensors():
    status, body = request("http://127.0.0.1/api/custom/sensors", method="GET")
    if status != 200:
        raise RuntimeError(f"sensors HTTP {status}")
    return json.loads(body).get("data")

def is_pc_powered_on():
    status, body = request("http://127.0.0.1/api/atx", method="GET")
    if status != 200:
        raise RuntimeError(f"atx HTTP {status}")
    return bool(json.loads(body)["result"]["leds"]["power"])

def trigger_shutdown(button, time):
    qs = urllib.parse.urlencode({"button": button, "wait": time})
    status, _ = request(f"http://127.0.0.1/api/atx/click?{qs}", method="POST")
    return status

def load_interpreter(path, threads):
    interpreter = Interpreter(model_path=path, num_threads=threads)
    interpreter.allocate_tensors()
    return interpreter

def score_window(interpreter, window_np):
    in_detail = interpreter.get_input_details()[0]
    out_detail = interpreter.get_output_details()[0]

    x = window_np.reshape(in_detail["shape"]).astype(in_detail["dtype"])
    interpreter.set_tensor(in_detail["index"], x)
    interpreter.invoke()
    recon = interpreter.get_tensor(out_detail["index"]).reshape(window_np.shape)

    err_sq = (window_np.astype(np.float32) - recon.astype(np.float32)) ** 2
    per_sensor = np.mean(err_sq, axis=0)
    total = float(np.mean(per_sensor))
    return total, per_sensor

def main():
    interpreter = None
    loaded_model_path = None
    window = None
    anomaly_hits = 0
    last_fired = 0

    while True:
        now = time.time()
        try:
            # Load config
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            # Load model interpreter
            model_path = cfg["model"]["path"]
            model_threads = cfg["model"]["threads"]
            window_size = cfg["model"]["window_size"]
            if interpreter is None or loaded_model_path != model_path:
                interpreter = load_interpreter(model_path, model_threads)
                loaded_model_path = model_path
                window = deque(maxlen=window_size)
                anomaly_hits = 0
            # Get sensor data and apend to window after normalizing
            sensors_data = fetch_sensors()
            sample = np.array([float(sensors_data[k]) for k in cfg["sensors"]], dtype=np.float32)
            window.append((sample - cfg["model"]["scaler_mean"]) / cfg["model"]["scaler_std"])
            if len(window) < window_size:
                time.sleep(cfg["model"]["poll_interval"])
                continue
            # Score current window
            score, per_sensor = score_window(interpreter, np.stack(list(window), axis=0))
            if score >= cfg["model"]["anomaly_threshold"]:
                anomaly_hits += 1
            else:
                anomaly_hits = 0
            breakdown = ", ".join(f"{name}={val:.4f}" for name, val in zip(cfg["sensors"], per_sensor))
            print(f"score={score:.4f} [{breakdown}] hits={anomaly_hits}/{cfg["model"]["consecutive_hits"]}", flush=True)
            # Shutdown if enabled, not on cooldown and 3 anomalies are hit
            if anomaly_hits >= cfg["model"]["consecutive_hits"] and (now - last_fired) >= cfg["model"]["cooldown"]:
                if not cfg["shutdown"]["enabled"]:
                    print("> 3 anomaly hits in a row. Shutdow is disabled", flush=True)
                    anomaly_hits = 0
                elif cfg["shutdown"]["enabled"] and not is_pc_powered_on():
                    print("> 3 anomaly hits in a row. Shutdow is enabled but pc is off", flush=True)
                    anomaly_hits = 0
                else:
                    trigger_shutdown(cfg["shutdown"]["button"], cfg["shutdown"]["time"])
                    anomaly_hits = 0
                    last_fired = now
                    print("> 3 anomaly hits in a row. Shutdow is enabled and pc is on", flush=True)
                    print("> SHUTDOWN TRIGGERED", flush=True)

        except Exception as exc:
            print(f"error: {exc}", flush=True)

        time.sleep(cfg["model"]["poll_interval"])

if __name__ == "__main__":
    main()