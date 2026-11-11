"""Caméra virtuelle 2 : rejoue eval/videos/cam02.mp4 comme la caméra cam-02 du parking.

Lancer seule :      python simulation/camera_02.py
Les 3 ensemble :    python simulation/main.py
Options :           python simulation/camera_02.py --help
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fog_edge.virtual_cameras import camera_process, parse_options  # noqa: E402

CAMERA_ID = "cam-02"

if __name__ == "__main__":
    options = parse_options(description=__doc__)
    sys.exit(camera_process(CAMERA_ID, options))
