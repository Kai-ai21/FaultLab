"""Turns a circuit into a netlist, runs ngspice and reads the voltages back."""

import re
import subprocess
import tempfile
from pathlib import Path

from circuits.model import Circuit

TIMEOUT_SECONDS = 10


class SimulationError(Exception):
    """The simulation failed.

    The message never says why, because ngspice's own text can contain the faulty part.
    That text is in `details`, which is for server logs only. Never show it to a player.
    """

    def __init__(self, details: str):
        super().__init__("The circuit could not be simulated")
        self.details = details


def to_netlist(circuit: Circuit) -> str:
    """Write the circuit in ngspice's language, one line per part."""
    parts = [f"{p.name} {p.node_a} {p.node_b} {p.value!r}" for p in circuit.parts]
    wanted = " ".join(f"v({point})" for point in circuit.test_points)
    lines = [
        circuit.name,  # ngspice always reads the first line as a title
        *parts,
        ".control",
        "set numdgt=10",
        "op",  # operating point: the steady DC voltages
        f"print {wanted}",
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def dc_voltages(circuit: Circuit) -> dict[str, float]:
    """Return the DC voltage at every test point, measured against ground."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "circuit.cir"
        file.write_text(to_netlist(circuit))
        try:
            # -b: run once and exit. -n: ignore the user's own ngspice settings.
            result = subprocess.run(
                ["ngspice", "-n", "-b", str(file)],
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise SimulationError("ngspice took too long") from None

    output = result.stdout + result.stderr
    if result.returncode != 0:
        raise SimulationError(output)

    # ngspice prints lines like "v(out) = 7.5000000000e+00", always in lower case
    found = dict(re.findall(r"^v\((\w+)\) = (\S+)", result.stdout, re.MULTILINE))
    try:
        return {point: float(found[point.lower()]) for point in circuit.test_points}
    except (KeyError, ValueError):
        raise SimulationError(output) from None
