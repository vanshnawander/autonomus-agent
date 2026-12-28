"""Full fan speed while a research run uses this machine's GPU.

Works through the ``cooler_boost`` switch of the ``msi-ec`` driver, which
``scripts/setup_fan_control.sh`` installs on MSI laptops. Without that switch,
or without permission to write it, nothing happens and the laptop's own fan
control stays in charge, as it does whenever the boost is off.
"""
from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Callable, Optional

from .config import settings

log = logging.getLogger(__name__)

SWITCH = Path("/sys/devices/platform/msi-ec/cooler_boost")
_HWMON = Path("/sys/class/hwmon")
_CHECK_EVERY_S = 5.0
# Experiments start one process after another; do not toggle in the gaps.
_KEEP_ON_S = 60.0


def gpu_pids() -> Optional[set[int]]:
    """Processes computing on an NVIDIA GPU, or None when it cannot be told."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {int(line) for line in out.split() if line.isdigit()}


def belongs_to_run(pid: int, root: Path) -> bool:
    """Does this process work in, or run a program from, the run folder?"""
    for link in ("cwd", "exe"):
        try:
            if Path(f"/proc/{pid}/{link}").resolve().is_relative_to(root):
                return True
        except OSError:
            continue
    return False


def fan_speeds() -> list[int]:
    speeds = []
    for path in sorted(_HWMON.glob("hwmon*/fan*_input")):
        try:
            speeds.append(int(path.read_text()))
        except (OSError, ValueError):
            continue
    return [speed for speed in speeds if speed > 0]


class FanControl:
    """Turns the boost on for run processes, and off again only if it turned it on."""

    def __init__(
        self,
        switch: Path = SWITCH,
        root: Optional[Path] = None,
        marker: Optional[Path] = None,
        pids: Callable[[], Optional[set[int]]] = gpu_pids,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.switch = switch
        self.root = (root or settings.workspace_root).resolve()
        # Survives a crash of the server, so that the next start can turn it off.
        self.marker = marker or settings.config_dir / "gpu_fan_on"
        self._pids = pids
        self._clock = clock
        self._last_use: Optional[float] = None
        self._in_use = False
        self._stop = Event()
        self._lock = Lock()
        self._thread: Optional[Thread] = None

    # ------------------------------------------------------------- switch

    def _read(self) -> Optional[bool]:
        try:
            return self.switch.read_text().strip() == "on"
        except OSError:
            return None

    def _write(self, on: bool) -> bool:
        try:
            self.switch.write_text("on" if on else "off")
        except OSError as exc:
            log.warning("fan boost could not be turned %s: %s", "on" if on else "off", exc)
            return False
        return True

    # -------------------------------------------------------------- logic

    def tick(self) -> None:
        with self._lock:
            boosted = self._read()
            if boosted is None:
                return
            if self.marker.exists() and not boosted:
                # Someone turned it off by hand. Leave it off until the GPU was idle.
                self.marker.unlink(missing_ok=True)
            pids = self._pids() if settings.gpu_fan_boost else set()
            if pids is None:
                return  # unknown: keep the present state
            now = self._clock()
            if any(belongs_to_run(pid, self.root) for pid in pids):
                self._last_use = now
                if not self._in_use:
                    self._in_use = True
                    if not boosted:
                        self.marker.parent.mkdir(parents=True, exist_ok=True)
                        self.marker.touch()
                        if not self._write(True):
                            self.marker.unlink(missing_ok=True)
                return
            waiting = self._last_use is not None and now - self._last_use < _KEEP_ON_S
            if waiting and settings.gpu_fan_boost:
                return
            self._in_use = False
            self._release()

    def _release(self) -> None:
        if self.marker.exists() and self._write(False):
            self.marker.unlink(missing_ok=True)

    def status(self) -> dict:
        boosted = self._read()
        return {
            "available": boosted is not None,
            "enabled": settings.gpu_fan_boost,
            "boosted": bool(boosted),
            "automatic": self.marker.exists(),
            "rpm": fan_speeds(),
        }

    # ------------------------------------------------------------- thread

    def start(self) -> None:
        if self._thread is None and self.switch.exists():
            self._thread = Thread(target=self._loop, name="fan-control", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - cooling must never stop the server
                log.exception("fan control failed")
            self._stop.wait(_CHECK_EVERY_S)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)
            with self._lock:
                self._release()
