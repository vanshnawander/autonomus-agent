"""Fan boost while a run uses the GPU. A plain file stands in for the switch."""
from __future__ import annotations

import subprocess
import sys

import pytest

from orchestrator import cooling
from orchestrator.config import settings


class Bench:
    def __init__(self, tmp_path, monkeypatch):
        self.now, self.pids = 0.0, set()
        self.switch = tmp_path / "cooler_boost"
        self.switch.write_text("off\n")
        self.ours: set[int] = {1}
        monkeypatch.setattr(cooling, "belongs_to_run", lambda pid, root: pid in self.ours)
        monkeypatch.setattr(settings, "gpu_fan_boost", True)
        self.tmp_path = tmp_path
        self.fan = self.make()

    def make(self):
        return cooling.FanControl(self.switch, self.tmp_path, self.tmp_path / "marker", lambda: self.pids, lambda: self.now)

    def at(self, now, pids) -> str:
        self.now, self.pids = now, pids
        self.fan.tick()
        return self.switch.read_text().strip()


@pytest.fixture()
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def test_on_while_in_use_and_off_a_minute_later(bench):
    assert bench.at(0, set()) == "off"
    assert bench.at(5, {1}) == "on"
    assert bench.fan.status()["automatic"]
    # A gap between two experiments does not toggle the fan.
    assert bench.at(40, set()) == "on"
    assert bench.at(50, {1}) == "on"
    assert bench.at(105, set()) == "on"
    assert bench.at(111, set()) == "off"
    assert not bench.fan.status()["automatic"]


def test_other_programs_do_not_count(bench):
    assert bench.at(0, {2, 3}) == "off"


def test_a_boost_set_by_hand_is_left_alone(bench):
    bench.switch.write_text("on")
    assert bench.at(0, {1}) == "on"
    assert bench.at(500, set()) == "on"


def test_turning_it_off_by_hand_is_respected_until_the_next_use(bench):
    assert bench.at(0, {1}) == "on"
    bench.switch.write_text("off")
    assert bench.at(5, {1}) == "off"
    assert bench.at(300, set()) == "off"
    assert bench.at(305, {1}) == "on"


def test_unknown_gpu_state_changes_nothing(bench):
    assert bench.at(0, {1}) == "on"
    assert bench.at(900, None) == "on"


def test_switching_the_setting_off_releases_the_fan(bench, monkeypatch):
    assert bench.at(0, {1}) == "on"
    monkeypatch.setattr(settings, "gpu_fan_boost", False)
    assert bench.at(1, {1}) == "off"


def test_next_start_cleans_up_after_a_crash(bench):
    assert bench.at(0, {1}) == "on"
    bench.fan = bench.make()  # the old server is gone; only the marker is left
    assert bench.at(5, set()) == "off"


def test_no_switch_or_no_permission_is_harmless(bench, monkeypatch):
    bench.switch.unlink()
    bench.now, bench.pids = 0, {1}
    bench.fan.tick()
    bench.fan.start()
    assert bench.fan.status()["available"] is False and bench.fan._thread is None
    bench.switch.write_text("off")
    monkeypatch.setattr(type(bench.switch), "write_text", lambda *a, **k: (_ for _ in ()).throw(PermissionError("no")))
    bench.fan.tick()
    assert not bench.fan.status()["automatic"]


def test_stop_releases_the_fan(bench):
    bench.pids = {1}
    bench.fan.start()
    for _ in range(100):
        if bench.switch.read_text() == "on":
            break
        bench.fan._stop.wait(0.02)
    assert bench.switch.read_text() == "on"
    bench.fan.stop()
    assert bench.switch.read_text() == "off"


def test_process_is_matched_by_its_folder(tmp_path):
    inside, outside = tmp_path / "runs" / "a", tmp_path / "elsewhere"
    inside.mkdir(parents=True)
    outside.mkdir()
    for folder, expected in ((inside, True), (outside, False)):
        proc = subprocess.Popen([sys.executable, "-c", "input()"], cwd=folder, stdin=subprocess.PIPE)
        try:
            assert cooling.belongs_to_run(proc.pid, (tmp_path / "runs").resolve()) is expected
        finally:
            proc.kill()
            proc.wait()
