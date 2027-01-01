import json
import numpy as np
import tensorflow as tf
from pathlib import Path

FEATURES = ["temperature", "humidity", "button", "potenciometer"]
WINDOW = 3
OUTPUT = "sensors-autoencoder.tflite"

# Read samples
rows = []
with open("sensors-samples.json", "r", encoding="utf-8") as samples:
    for line in samples:
        line = line.strip()
        if not line:
            continue
        rows.append([float(json.loads(line)[sensor]) for sensor in FEATURES])

# Normalize sensors
X = np.array(rows)
mean = X.mean(axis=0)
std = np.maximum(X.std(axis=0), 1e-2)
Xnormalized = (X - mean) / std

# BGroup into windows
n_windows = len(Xnormalized) - WINDOW + 1
windows = np.array([Xnormalized[start : start + WINDOW] for start in range(n_windows)])

# Autoencoder model
inp = tf.keras.Input(shape=(WINDOW, len(FEATURES)))
x = tf.keras.layers.Flatten()(inp)
x = tf.keras.layers.Dense(16, activation="relu")(x)
x = tf.keras.layers.Dense(8, activation="relu")(x)
x = tf.keras.layers.Dense(16, activation="relu")(x)
x = tf.keras.layers.Dense(WINDOW * len(FEATURES))(x)
out = tf.keras.layers.Reshape((WINDOW, len(FEATURES)))(x)

# Trainingn
model = tf.keras.Model(inp, out)
model.compile(optimizer="adam", loss="mse")
model.fit(windows, windows, epochs=40, batch_size=32, verbose=0)

# Set anomaly 99.5 percentile
recon = model.predict(windows, verbose=0)
mse = np.mean((windows - recon) ** 2, axis=(1, 2))
threshold = float(np.quantile(mse, 0.995) * 1.5)

# Save the model
converter = tf.lite.TFLiteConverter.from_keras_model(model)
tflite_model = converter.convert()
with open(OUTPUT, "wb") as f:
    f.write(tflite_model)

# Write config file
config = {
    "sensors": FEATURES,
    "model": {
        "path": "/etc/kvmd/" + OUTPUT,
        "threads": 2,
        "window_size": int(WINDOW),
        "scaler_mean": mean.tolist(),
        "scaler_std": np.maximum(np.asarray(std), np.array([20.0, 50.0, 0.0, 0.0])).tolist(),
        "anomaly_threshold": float(max(round(float(threshold), 4), 50)),
        "poll_interval": 1,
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