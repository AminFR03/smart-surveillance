"""Moniteur MQTT lisible pour la démo (terminal 4).

python simulation/mqtt_monitor.py
python simulation/mqtt_monitor.py --host 192.168.1.10 --site parking-nord
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fog_edge.mqtt_monitor import run  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="broker MQTT")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--site", default="parking-nord")
    args = parser.parse_args()
    run(args.host, args.port, args.site)
