"""Checks that the tools FaultLab needs are installed. It does not test any circuit."""

import shutil
import subprocess


def test_ngspice_is_installed_and_runs():
    assert shutil.which("ngspice"), "ngspice not found. See Setup in README.md."

    result = subprocess.run(
        ["ngspice", "--version"], capture_output=True, text=True, timeout=30
    )

    assert result.returncode == 0
    assert "ngspice" in result.stdout.lower()
