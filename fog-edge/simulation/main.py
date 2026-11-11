"""Lance les 3 caméras virtuelles en même temps, chacune dans son propre processus.

    python simulation/main.py                 # caméras visibles dans le dashboard
    python simulation/main.py --windows       # + une fenêtre OpenCV par caméra
    python simulation/main.py --loop          # vidéos en boucle
    python simulation/main.py --cameras cam-01 cam-02 --videos-dir ../eval/videos/airtlab

Les 3 vidéos démarrent ensemble (barrière de synchronisation, une fois YOLO chargé partout).
Ctrl+C arrête proprement les 3 caméras.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fog_edge.main import configure_logging  # noqa: E402
from fog_edge.virtual_cameras import (
    launch_cameras,
    parse_options,
)  # noqa: E402

if __name__ == "__main__":
    configure_logging()
    options = parse_options(description=__doc__)
    sys.exit(launch_cameras(list(options.cameras), options))
