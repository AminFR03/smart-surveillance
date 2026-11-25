"""Lance UN nœud fog-edge (un PC) : ses caméras, son heartbeat, et la reprise des caméras
d'un nœud en panne.

Sur 3 PC (le broker Mosquitto tourne sur le PC du fog-hub, ici 192.168.1.10) :
    PC1 : python simulation/node.py --node edge-1 --backup cam-02 cam-03 --loop --mqtt-host 192.168.1.10 --stream-host 0.0.0.0
    PC2 : python simulation/node.py --node edge-2 --backup cam-01 cam-03 --loop --mqtt-host 192.168.1.10 --stream-host 0.0.0.0
    PC3 : python simulation/node.py --node edge-3 --backup cam-01 cam-02 --loop --mqtt-host 192.168.1.10 --stream-host 0.0.0.0

Sur un seul PC (test) : les 3 commandes dans 3 terminaux, sans --mqtt-host ni --stream-host.
Ctrl+C arrête le nœud ; fermer la fenêtre du terminal = panne brutale.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fog_edge.node import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
