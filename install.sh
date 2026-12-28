#!/bin/bash

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo $0 [src] [dest]" >&2
  exit 1
fi

install -D -o root -g root -m 644 ./other/99-sensors.rules /etc/udev/rules.d/99-sensors.rules
echo "Installed /etc/udev/rules.d/99-sensors.rules"

install -D -o root -g root -m 644 ./systemd/sensors-reader.py /opt/sensors/sensors-reader.py
echo "Installed /opt/sensors/sensors-reader.py"
install -D -o root -g root -m 644 ./systemd/sensors-reader.service /etc/systemd/system/sensors-reader.service
echo "Installed /etc/systemd/system/sensors-reader.service"

install -D -o root -g root -m 644 ./systemd/sensors-api.py /opt/sensors/sensors-api.py
echo "Installed /opt/sensors/sensors-api.py"
install -D -o root -g root -m 644 ./systemd/sensors-api.service /etc/systemd/system/sensors-api.service
echo "Installed /etc/systemd/system/sensors-api.service"

install -D -o root -g root -m 644 ./systemd/sensors-ai.py /opt/sensors/sensors-ai.py
echo "Installed /opt/sensors/sensors-ai.py"
install -D -o root -g root -m 644 ./systemd/sensors-ai.service /etc/systemd/system/sensors-ai.service
echo "Installed /etc/systemd/system/sensors-ai.service"

install -D -o root -g root -m 644 ./systemd/sensors-rules.json /etc/kvmd/sensors-rules.json
echo "Installed /etc/kvmd/sensors-rules.json"

install -D -o root -g root -m 644 ./webui/sensors.js /etc/kvmd/sensors.js
echo "Installed /etc/kvmd/sensors.js"

install -D -o root -g root -m 644 ./other/loc-sensors.conf /etc/kvmd/nginx/loc-sensors.conf
echo "Installed /etc/kvmd/nginx/loc-sensors.conf"

install -D -o root -g root -m 644 ./other/kvmd.ctx-server.conf /etc/kvmd/nginx/kvmd.ctx-server.conf
echo "Installed /etc/kvmd/nginx/kvmd.ctx-server.conf"

systemctl daemon-reload
systemctl enable --now sensors-reader.service
systemctl restart --now sensors-reader.service
systemctl enable --now sensors-api.service
systemctl restart --now sensors-api.service
systemctl enable --now sensors-ai.service
systemctl restart --now sensors-ai.service
systemctl reload kvmd-nginx.service