(for i in $(seq 1 600); do
    cat /run/arduino-sensors.json
    echo ""
    sleep 5
done) > sensor_samples.json

python3 train.py
cp sensor_autoencoder.tflite /etc/kvmd/sensor_autoencoder.tflite
chmod 644 /etc/kvmd/sensor_autoencoder.tflite
systemctl restart sensors-ai.service