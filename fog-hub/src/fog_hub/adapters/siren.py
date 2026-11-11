"""Console siren adapter for local parking alarm."""

import logging

logger = logging.getLogger(__name__)


class ConsoleSiren:
    """Local alarm via console output (replace with GPIO / audio for real hardware)."""

    def activate(self, reason: str, severity: str) -> None:
        """Triggers alarm with reason and severity level."""
        marker = "🚨" if severity == "critical" else "⚠️"
        print(f"\n{marker} [ALARME LOCALE] {severity.upper()} — {reason} {marker}\n")
        logger.warning("ALARME LOCALE déclenchée : %s (%s)", reason, severity)

    def deactivate(self) -> None:
        """Silences local alarm."""
        logger.info("Alarme locale désactivée.")

