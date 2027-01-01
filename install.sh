#!/bin/bash

# Check for root
if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root" >&2
  exit 1
fi
echo "[+] Running as root"

ins() {
  install -D -o root -g root -m 644 "$1" "$2"
  echo "[+] Installed" "$2"
}

sysd() {
  systemctl enable $1
  systemctl restart $1
  echo "[+] Started" "$1"
}

# Install udev rule for sensors connected to usb
ins ./other/99-sensors.rules /etc/udev/rules.d/99-sensors.rules

# Create a service for reading the usb
ins ./systemd/sensors-reader.py /opt/sensors/sensors-reader.py
ins ./systemd/sensors-reader.service /etc/systemd/system/sensors-reader.service

# Create a service for exposing the sensors as an http api
ins ./systemd/sensors-api.py /opt/sensors/sensors-api.py
ins ./systemd/sensors-api.service /etc/systemd/system/sensors-api.service

# Create a service for the edge ai anomaly detection
ins ./systemd/sensors-ai.py /opt/sensors/sensors-ai.py
ins ./systemd/sensors-ai.service /etc/systemd/system/sensors-ai.service

# Create a service for uploading the data to thinkspeak
ins ./systemd/sensors-thinkspeak.py /opt/sensors/sensors-thinkspeak.py
ins ./systemd/sensors-thinkspeak.service /etc/systemd/system/sensors-thinkspeak.service

# Inject the sensor data into the PiKVM webUI
ins ./webui/sensors.js /etc/kvmd/sensors.js
ins ./other/loc-sensors.conf /etc/kvmd/nginx/loc-sensors.conf
ins ./other/kvmd.ctx-server.conf /etc/kvmd/nginx/kvmd.ctx-server.conf

# Train the edge ai if needed
if [ -f "/etc/kvmd/sensors-autoencoder.tflite" ]; then
  echo "[+] No training needed"
else
  echo "[+] Started edge ai training"
  echo "[+] Collecting samples"
  for i in $(seq 1 60); do cat /run/arduino-sensors.json; echo ""; echo -ne "    $i/60\r" >&2; sleep 1; done > sensors-samples.json
  cp sensors-samples.json training/sensors-samples.json
  echo "[+] Training model"
  python3 ./training/training.py
  ins sensors-autoencoder.tflite /etc/kvmd/sensors-autoencoder.tflite
fi

# Rules for the edge ai detection and action
ins sensors-rules.json /etc/kvmd/sensors-rules.json

# Enable and restart services
echo "[+] Restarting services"
systemctl daemon-reload
sysd sensors-reader.service
sysd sensors-api.service
sysd sensors-ai.service
sysd sensors-thinkspeak.service
systemctl restart sensors-thinkspeak.service
systemctl reload kvmd-nginx.service
echo "[+] Done!"