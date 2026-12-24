"""The benchmark runs and reports on every effect."""

import re

import bench_frame
import pytest

from fauxled.effects import EFFECTS


def test_the_table_has_a_row_for_every_effect(capsys: pytest.CaptureFixture[str]) -> None:
    bench_frame.main(["--frames", "2"])
    lines = capsys.readouterr().out.splitlines()
    rows = {line[:24].strip(): re.findall(r"[\d.]+", line[24:]) for line in lines if line}

    for spec in EFFECTS.values():
        assert len(rows[spec.meta.name]) == 6  # five strip lengths, and the share of a core
    assert re.search(r"32 fixtures.*: [\d.]+ ms per frame", "\n".join(lines))


def test_the_share_of_a_core_follows_from_the_time_per_frame() -> None:
    assert bench_frame.share(ms_per_frame=2.5) == 2.5  # 10 frames of 2.5 ms are 25 ms per second
