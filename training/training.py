import json
import numpy as np
import tensorflow as tf
from pathlib import Path

FEATURES = ["temperature", "humidity", "button", "potenciometer"]
WINDOW = 10
OUTPUT = "sensors-autoencoder.tflite"

rows = []
with open("sensors-samples.json", "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        data = obj.get("data", obj)
        if all(isinstance(data.get(k), (int, float)) for k in FEATURES):
            rows.append([float(data[k]) for k in FEATURES])

X = np.array(rows, dtype=np.float32)
mean = X.mean(axis=0)
std = np.maximum(X.std(axis=0), 1e-6)
Xn = (X - mean) / std

windows = np.array([Xn[i:i + WINDOW] for i in range(len(Xn) - WINDOW + 1)], dtype=np.float32)

inp = tf.keras.Input(shape=(WINDOW, len(FEATURES)))
x = tf.keras.layers.Flatten()(inp)
x = tf.keras.layers.Dense(16, activation="relu")(x)
x = tf.keras.layers.Dense(8, activation="relu")(x)
x = tf.keras.layers.Dense(16, activation="relu")(x)
x = tf.keras.layers.Dense(WINDOW * len(FEATURES))(x)
out = tf.keras.layers.Reshape((WINDOW, len(FEATURES)))(x)

model = tf.keras.Model(inp, out)
model.compile(optimizer="adam", loss="mse")
model.fit(windows, windows, epochs=40, batch_size=32, verbose=0)

# Pick a starting threshold above normal reconstruction error (tune after dry-run)
recon = model.predict(windows, verbose=0)
mse = np.mean((windows - recon) ** 2, axis=(1, 2))
threshold = float(np.quantile(mse, 0.995) * 1.5)

converter = tf.lite.TFLiteConverter.from_keras_model(model)
tflite_model = converter.convert()
with open(OUTPUT, "wb") as f:
    f.write(tflite_model)

std_floored = np.maximum(np.asarray(std), np.array([20.0, 50.0, 0.0, 0.0]))

config = {
    "sensors": FEATURES,
    "model": {
        "path": "/etc/kvmd/" + OUTPUT,
        "threads": 2,
        "window_size": int(WINDOW),
        "scaler_mean": mean.tolist(),
        "scaler_std": std_floored.tolist(),
        "anomaly_threshold": float(max(round(float(threshold), 4), 50)),
        "poll_interval": 5,
        "consecutive_hits": 3,
        "cooldown": 240,
    },
    "shutdown": {
        "enabled": False,
        "button": "power",
        "time": 1,
    },
}
Path("sensors-rules.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")