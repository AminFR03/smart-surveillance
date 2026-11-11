"""Régénère contracts/openapi.yaml à partir du code FastAPI.

    cd cloud-api && python scripts/export_openapi.py
"""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from alerts_api.config import Settings
from alerts_api.main import create_app

TARGET = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
HEADER = (
    "# Généré par cloud-api/scripts/export_openapi.py — ne pas modifier à la main.\n"
    "# Toute modification passe par une PR approuvée par P1, P2 et P3.\n"
)


def main() -> None:
    spec = create_app(Settings()).openapi()
    body = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=100)
    TARGET.write_text(HEADER + body, encoding="utf-8")
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
