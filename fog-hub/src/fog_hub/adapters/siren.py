"""Console siren adapter for local parking alarm."""

import logging

logger = logging.getLogger(__name__)


class ConsoleSiren:
    """Local alarm via console output (replace with GPIO / audio for real hardware)."""

    def activate(self, reason: str, severity: str) -> None:
        """Triggers alarm with reason and severity level."""
        # Pas d'emoji : la console Windows (cp1252) ne sait pas toujours les afficher.
        print(f"\n*** [ALARME LOCALE] {severity.upper()} : {reason} ***\n", flush=True)
        logger.warning("ALARME LOCALE déclenchée : %s (%s)", reason, severity)

    def deactivate(self) -> None:
        """Silences local alarm."""
        logger.info("Alarme locale désactivée.")
