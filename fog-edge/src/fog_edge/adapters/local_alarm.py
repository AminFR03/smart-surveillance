"""Local hardware and visual alarm adapters for immediate alert response."""

import importlib.util
import logging
from datetime import datetime, timezone

from fog_edge.domain.ports import LocalAlarm

logger = logging.getLogger(__name__)


class ConsoleAlarm:
    """Standard console logger alarm outputting high-visibility alerts."""

    def trigger(self, reason: str) -> None:
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        alert_msg = f"\n🚨 [ALARME LOCALE EDGE] [{ts}] : {reason} 🚨\n"
        print(alert_msg)
        logger.error(alert_msg)


class GpioAlarm:
    """Hardware buzzer / relay trigger via Raspberry Pi GPIO pin."""

    def __init__(self, pin: int = 17) -> None:
        self.pin = pin
        self._gpio_available = False

        try:
            import RPi.GPIO as GPIO  # type: ignore

            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.pin, GPIO.OUT)
            self.gpio = GPIO
            self._gpio_available = True
            logger.info("GPIO hardware alarm initialisé sur la broche BCM %d", pin)
        except (ImportError, RuntimeError):
            logger.warning("RPi.GPIO non disponible, repli sur alarme console.")

    def trigger(self, reason: str) -> None:
        ConsoleAlarm().trigger(reason)
        if self._gpio_available:
            try:
                import time

                self.gpio.output(self.pin, self.gpio.HIGH)
                time.sleep(1.0)
                self.gpio.output(self.pin, self.gpio.LOW)
            except Exception as e:
                logger.error("Erreur lors du déclenchement GPIO : %s", e)


class ScreenAlarm:
    """Visual pop-up warning on attached screen/monitor."""

    def __init__(self) -> None:
        self._cv2_available = importlib.util.find_spec("cv2") is not None

    def trigger(self, reason: str) -> None:
        ConsoleAlarm().trigger(reason)
        if self._cv2_available:
            try:
                import cv2
                import numpy as np

                alert_frame = np.zeros((300, 700, 3), dtype=np.uint8)
                alert_frame[:, :] = (0, 0, 200)  # Bright Red
                cv2.putText(
                    alert_frame,
                    "ALERTE LOCALE",
                    (50, 100),
                    cv2.FONT_HERSHEY_DUPLEX,
                    1.5,
                    (255, 255, 255),
                    3,
                )
                cv2.putText(
                    alert_frame,
                    reason[:45],
                    (50, 180),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                )
                cv2.imshow("ALARME DE PARKING", alert_frame)
                cv2.waitKey(1500)
                cv2.destroyAllWindows()
            except Exception:
                pass


def create_alarm(mode: str = "console", gpio_pin: int = 17) -> LocalAlarm:
    """Factory creating the configured local alarm adapter."""
    mode_lower = mode.strip().lower()
    if mode_lower == "gpio":
        return GpioAlarm(pin=gpio_pin)
    elif mode_lower == "screen":
        return ScreenAlarm()
    else:
        return ConsoleAlarm()
