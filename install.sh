#!/bin/bash

# Check for root
if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo $0 [src] [dest]" >&2
  exit 1
fi
echo "[+] Running as root"

# Install udev rule for sensors connected to usb
install -D -o root -g root -m 644 ./other/99-sensors.rules /etc/udev/rules.d/99-sensors.rules
echo "[+] Installed /etc/udev/rules.d/99-sensors.rules"

# Create a service for reading the usb
install -D -o root -g root -m 644 ./systemd/sensors-reader.py /opt/sensors/sensors-reader.py
echo "[+] Installed /opt/sensors/sensors-reader.py"
install -D -o root -g root -m 644 ./systemd/sensors-reader.service /etc/systemd/system/sensors-reader.service
echo "[+] Installed /etc/systemd/system/sensors-reader.service"

# Create a service for exposing the sensors as an http api
install -D -o root -g root -m 644 ./systemd/sensors-api.py /opt/sensors/sensors-api.py
echo "[+] Installed /opt/sensors/sensors-api.py"
install -D -o root -g root -m 644 ./systemd/sensors-api.service /etc/systemd/system/sensors-api.service
echo "[+] Installed /etc/systemd/system/sensors-api.service"

# Create a service for the edge ai anomaly detection
install -D -o root -g root -m 644 ./systemd/sensors-ai.py /opt/sensors/sensors-ai.py
echo "[+] Installed /opt/sensors/sensors-ai.py"
install -D -o root -g root -m 644 ./systemd/sensors-ai.service /etc/systemd/system/sensors-ai.service
echo "[+] Installed /etc/systemd/system/sensors-ai.service"

# Create a service for uploading the data to thinkspeak
install -D -o root -g root -m 644 ./systemd/sensors-thinkspeak.py /opt/sensors/sensors-thinkspeak.py
echo "[+] Installed /opt/sensors/sensors-thinkspeak.py"
install -D -o root -g root -m 644 ./systemd/sensors-thinkspeak.service /etc/systemd/system/sensors-thinkspeak.service
echo "[+] Installed /etc/systemd/system/sensors-thinkspeak.service"

# Inject the sensor data into the PiKVM webUI
install -D -o root -g root -m 644 ./webui/sensors.js /etc/kvmd/sensors.js
echo "[+] Installed /etc/kvmd/sensors.js"
install -D -o root -g root -m 644 ./other/loc-sensors.conf /etc/kvmd/nginx/loc-sensors.conf
echo "[+] Installed /etc/kvmd/nginx/loc-sensors.conf"
install -D -o root -g root -m 644 ./other/kvmd.ctx-server.conf /etc/kvmd/nginx/kvmd.ctx-server.conf
echo "[+] Installed /etc/kvmd/nginx/kvmd.ctx-server.conf"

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
  cp sensors-autoencoder.tflite /etc/kvmd/sensors-autoencoder.tflite
  chmod 644 /etc/kvmd/sensors-autoencoder.tflite
fi

# Rules for the edge ai detection and action
install -D -o root -g root -m 644 sensors-rules.json /etc/kvmd/sensors-rules.json
echo "[+] Installed /etc/kvmd/sensors-rules.json"

# Enable and restart services
echo "[+] Restarting services"
systemctl daemon-reload
systemctl enable sensors-reader.service
systemctl restart sensors-reader.service
systemctl enable sensors-api.service
systemctl restart sensors-api.service
systemctl enable sensors-ai.service
systemctl restart sensors-ai.service
systemctl enable sensors-thinkspeak.service
systemctl restart sensors-thinkspeak.service
systemctl reload kvmd-nginx.service
echo "[+] Done!"