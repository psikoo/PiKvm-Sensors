import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path
import serial

PORT_PATH = "/dev/arduino-sensors"
BAUD_RATE = 115200
STATE_PATH = Path("/run/arduino-sensors.json")
STALE_AFTER_S = 5.0

running = True

def handle_signal(signum, _frame):
    global running
    running = False


def log(obj: dict):
    obj.setdefault("pc_ts", time.time())
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

def write_file(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".sensors.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

def open_serial():
    while running:
        if not Path(PORT_PATH).exists():
            time.sleep(5.0)
            continue
        try:
            ser = serial.Serial(port=PORT_PATH, baudrate=BAUD_RATE, timeout=1.0, write_timeout=1.0, exclusive=True)
            ser.reset_input_buffer()
            log({"event": "connected", "port": PORT_PATH, "baud": BAUD_RATE})
            return ser
        except (serial.SerialException, OSError):
            time.sleep(5.0)

def main():
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    while running:
        port = open_serial()
        while running:
            try:
                raw = port.readline()
            except (serial.SerialException, OSError) as err:
                log({"event": "read_error", "error": str(err)})
                break
            if not raw:
                continue

            try:
                payload = json.loads(raw.decode("utf-8", errors="replace").strip())
            except Exception as err:
                continue

            write_file(STATE_PATH, payload)
            log({"event": "sample", **payload})
        port.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())