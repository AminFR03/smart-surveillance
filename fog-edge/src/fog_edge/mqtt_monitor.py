"""Moniteur MQTT lisible pour la démo : ce que les caméras envoient au fog-hub, en un tableau.

    python simulation/mqtt_monitor.py

Écoute surveillance/{site}/# et affiche chaque seconde, par caméra : état (online/offline),
messages par seconde, personnes et véhicules vus, numéros de piste, et les derniers
candidats (fast_arms, person_down...) envoyés au hub.
"""

import json
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

VEHICLES = {"car", "truck", "bus", "motorcycle"}
RATE_WINDOW_S = 3.0

GREEN, RED, YELLOW, BOLD, DIM, RESET = (
    "\033[32m",
    "\033[31m",
    "\033[33m",
    "\033[1m",
    "\033[2m",
    "\033[0m",
)


@dataclass
class CameraView:
    camera_id: str
    online: Optional[bool] = None
    persons: int = 0
    vehicles: int = 0
    track_ids: list[str] = field(default_factory=list)
    arrivals: deque[float] = field(default_factory=deque)
    total: int = 0

    def rate(self, now: float) -> float:
        while self.arrivals and now - self.arrivals[0] > RATE_WINDOW_S:
            self.arrivals.popleft()
        return len(self.arrivals) / RATE_WINDOW_S


@dataclass
class Candidate:
    at: str
    camera_id: str
    kind: str
    wrist_speed: float


class MonitorState:
    """Thread-safe summary of the MQTT traffic (filled by the MQTT thread, read by the screen)."""

    def __init__(self, max_candidates: int = 6) -> None:
        self.cameras: dict[str, CameraView] = {}
        self.candidates: deque[Candidate] = deque(maxlen=max_candidates)
        self.alerts = 0
        self._lock = threading.Lock()

    def on_message(
        self, topic: str, payload: bytes, now: Optional[float] = None
    ) -> None:
        now = time.monotonic() if now is None else now
        parts = topic.split("/")
        if len(parts) != 4 or parts[0] != "surveillance":
            return
        source, kind = parts[2], parts[3]
        try:
            data: Any = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = payload.decode("utf-8", errors="replace").strip()
        with self._lock:
            if kind == "tracks" and isinstance(data, dict):
                self._on_tracks(source, data, now)
            elif kind == "status":
                self._on_status(data)
            elif kind == "candidates" and isinstance(data, dict):
                self.candidates.appendleft(
                    Candidate(
                        at=datetime.now().strftime("%H:%M:%S"),
                        camera_id=str(data.get("camera_id", source)),
                        kind=str(data.get("type", "?")),
                        wrist_speed=float(
                            data.get("features", {}).get("wrist_speed_max", 0.0) or 0.0
                        ),
                    )
                )
            elif kind == "alerts":
                self.alerts += 1

    def _camera(self, camera_id: str) -> CameraView:
        return self.cameras.setdefault(camera_id, CameraView(camera_id))

    def _on_tracks(self, source: str, data: dict[str, Any], now: float) -> None:
        camera = self._camera(str(data.get("camera_id", source)))
        tracks = data.get("tracks", [])
        camera.persons = sum(1 for t in tracks if t.get("label") == "person")
        camera.vehicles = sum(1 for t in tracks if t.get("label") in VEHICLES)
        camera.track_ids = [
            f"#{t.get('track_id')}"
            + ("" if t.get("label") == "person" else f"({t.get('label')})")
            for t in tracks
        ]
        camera.online = True if camera.online is None else camera.online
        camera.arrivals.append(now)
        camera.total += 1

    def _on_status(self, data: Any) -> None:
        if isinstance(data, dict):
            camera_id, state = data.get("camera_id"), data.get("state")
        else:
            camera_id, state = None, data
        if camera_id:
            self._camera(str(camera_id)).online = state == "online"

    def render(self, broker: str, site: str, now: Optional[float] = None) -> str:
        now = time.monotonic() if now is None else now
        with self._lock:
            lines = [
                f"{BOLD}MQTT en direct{RESET} — surveillance/{site}/#   "
                f"{DIM}(broker {broker}){RESET}   {datetime.now():%H:%M:%S}",
                "",
                f"{BOLD}{'Caméra':8} {'État':10} {'Msg/s':>6} {'Personnes':>10} "
                f"{'Véhicules':>10}  Pistes suivies{RESET}",
            ]
            if not self.cameras:
                lines.append(f"{DIM}  en attente des caméras…{RESET}")
            for camera_id in sorted(self.cameras):
                camera = self.cameras[camera_id]
                rate = camera.rate(now)
                if camera.online is False:
                    state = f"{RED}○ offline{RESET} "
                elif rate == 0:
                    state = f"{YELLOW}● silence{RESET} "
                else:
                    state = f"{GREEN}● online{RESET}  "
                ids = " ".join(camera.track_ids[:8]) or "—"
                lines.append(
                    f"{camera_id:8} {state} {rate:6.1f} {camera.persons:10d} "
                    f"{camera.vehicles:10d}  {ids}"
                )
            lines += ["", f"{BOLD}Derniers candidats envoyés au hub{RESET} (QoS 1) :"]
            if not self.candidates:
                lines.append(f"{DIM}  aucun (normal sans --pose){RESET}")
            for c in self.candidates:
                color = RED if c.kind in ("fast_arms", "person_down") else YELLOW
                lines.append(
                    f"  {c.at}  {c.camera_id}  {color}{c.kind:13}{RESET}"
                    f" vitesse poignets {c.wrist_speed:.1f}"
                )
            total = sum(c.total for c in self.cameras.values())
            lines += [
                "",
                f"{DIM}{total} messages de pistes reçus · Ctrl+C pour quitter{RESET}",
            ]
            return "\n".join(lines)


def run(host: str, port: int, site: str, refresh_s: float = 1.0) -> None:
    import paho.mqtt.client as mqtt
    from paho.mqtt.enums import CallbackAPIVersion

    os.system("")  # active les couleurs ANSI dans la console Windows
    state = MonitorState()
    client = mqtt.Client(
        CallbackAPIVersion.VERSION2, client_id=f"demo-monitor-{os.getpid()}"
    )
    topic = f"surveillance/{site}/#"

    def on_connect(c: mqtt.Client, _u: Any, _f: Any, _rc: Any, _p: Any) -> None:
        c.subscribe(topic, qos=1)

    def on_message(_c: mqtt.Client, _u: Any, msg: mqtt.MQTTMessage) -> None:
        state.on_message(msg.topic, bytes(msg.payload))

    client.on_connect = on_connect
    client.on_message = on_message
    try:
        client.connect(host, port, keepalive=30)
    except OSError as exc:
        raise SystemExit(
            f"Broker MQTT injoignable sur {host}:{port} ({exc}). Lancer : docker start mosquitto"
        ) from exc
    client.loop_start()
    try:
        while True:
            print("\033[2J\033[H" + state.render(f"{host}:{port}", site), flush=True)
            time.sleep(refresh_s)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()
