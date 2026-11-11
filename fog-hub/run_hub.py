"""Lance le fog-hub sans installation (même Python que fog-edge).

cd C:\\smart-surveillance\\fog-hub
..\\fog-edge\\.venv\\Scripts\\python.exe run_hub.py --zones-dir ..\\fog-edge\\config\\epfl
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fog_hub.main import main  # noqa: E402

if __name__ == "__main__":
    main()
