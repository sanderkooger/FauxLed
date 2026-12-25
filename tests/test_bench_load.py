"""The measurement of the load starts a real Home Assistant and tells what a strip costs in it."""

import os
import re
from itertools import count
from pathlib import Path

import bench_load
import pytest


@pytest.mark.parametrize("case", ["none", "advice", "all"])
def test_a_run_tells_what_a_strip_costs(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    busy = case == "none"  # other programs do a lot during this run, and nothing during the others
    monkeypatch.setattr(bench_load, "_work_of_others", count(0, 1000 * busy).__next__)

    bench_load.main(["--case", case, "--fps", "5", "--seconds", "2", "--runs", "1"])

    printed = capsys.readouterr().out
    assert ("Other programs" in printed) == busy
    name, _ = bench_load.CASES[case]
    (row,) = [line for line in printed.splitlines() if line.startswith(name)]
    fps, share, *_, commands, rows, _size = re.findall(r"[\d.]+|-(?= |$)", row[len(name) :])
    assert fps == "5"
    assert 0 < float(share) < 100
    assert 20 < float(commands) <= 48  # 40 would be right, but a busy computer drops a few
    if case == "none":
        assert rows == "-"
    elif case == "advice":
        assert float(rows) < 1  # what Home Assistant stores when it starts does not count
    else:
        assert float(rows) > 40  # a state and an event for every command


def test_the_work_of_others_is_all_work_but_our_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bench_load, "STAT", tmp_path / "stat")
    assert bench_load._work_of_others() == 0  # only Linux has such a file

    a_second = os.sysconf("SC_CLK_TCK")
    idle, waiting = 5000 * a_second, 70 * a_second
    (tmp_path / "stat").write_text(f"cpu  {3000 * a_second} 0 {a_second} {idle} {waiting} 0 0 0\n")
    own = sum(os.times()[:4])
    assert bench_load._work_of_others() == pytest.approx(3001 - own, abs=0.5)
