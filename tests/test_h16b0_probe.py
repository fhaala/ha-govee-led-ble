"""Exercise the fork diagnostic CLI without connecting to Bluetooth."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest


@pytest.mark.parametrize("failed", [False, True])
def test_session_scan_exit(monkeypatch, capsys, failed):
    script = Path(__file__).parents[1] / "tools/ble/probe_h16b0_session.py"
    monkeypatch.syspath_prepend(str(script.parent))
    monkeypatch.setattr(sys, "argv", [str(script)])
    scan = AsyncMock(return_value={}, side_effect=OSError("private identifier") if failed else None)
    monkeypatch.setattr("bleak.BleakScanner.discover", scan)
    if failed:
        with pytest.raises(SystemExit) as exc:
            runpy.run_path(str(script), run_name="__main__")
        assert exc.value.code == 1
    else:
        runpy.run_path(str(script), run_name="__main__")
    scan.assert_awaited_once()
    captured = capsys.readouterr()
    assert "private identifier" not in captured.out + captured.err
    report = json.loads(captured.out)
    if failed:
        assert report["error"] == "OSError"
        assert report["stage"] == "scan"
    else:
        assert report["matching_devices"] == 0
