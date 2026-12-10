"""The landing check says what it does while it runs (`_run_check`)."""

from __future__ import annotations

import io
import os
import time
from pathlib import Path

from herdr_kanban.engine import _run_check


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_a_terminal_sees_every_line_of_the_check_as_it_comes(tmp_path: Path) -> None:
    out = Terminal()
    run = _run_check("echo building; echo testing >&2; exit 0", tmp_path, 60, stream=out)
    assert run.returncode == 0
    text = out.getvalue()
    assert "Running the landing check" in text
    assert "building\n" in text and "testing\n" in text


def test_elsewhere_only_progress_lines_with_the_latest_output_are_said(tmp_path: Path) -> None:
    out = io.StringIO()
    command = (
        "python3 -c \"import time; [print(f'step {i}', flush=True) or time.sleep(0.3) for i in range(5)]\""
    )
    run = _run_check(command, tmp_path, 60, stream=out, progress_seconds=0.5)
    assert run.returncode == 0
    text = out.getvalue()
    assert "Landing check still running (0 min); latest: step" in text
    assert "step 4" not in text.replace("latest: step 4", "")
    assert run.tail[-1] == "step 4"


def test_a_failing_check_keeps_its_last_lines_for_the_error(tmp_path: Path) -> None:
    run = _run_check(
        "for i in $(seq 1 50); do echo line $i; done; exit 3", tmp_path, 60, stream=io.StringIO()
    )
    assert run.returncode == 3
    assert len(run.tail) == 35
    assert run.tail[-1] == "line 50"


def test_a_check_out_of_time_is_stopped_with_what_it_started(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    command = f"sleep 30 & echo $! > {pid_file}; echo started; wait"
    began = time.monotonic()
    run = _run_check(command, tmp_path, 1, stream=io.StringIO())
    assert run.returncode is None
    assert time.monotonic() - began < 15
    assert run.tail == ["started"]
    child = int(pid_file.read_text())
    time.sleep(0.2)
    try:
        os.kill(child, 0)
        alive = Path(f"/proc/{child}/stat").read_text().split()[2] != "Z"
    except ProcessLookupError:
        alive = False
    assert not alive
