"""Turns a circuit into a netlist, runs ngspice and reads the measurements back."""

import re
import subprocess
import tempfile
from pathlib import Path

from circuits.model import Circuit, Part

TIMEOUT_SECONDS = 10

# A wave needs a few cycles to become steady after the power comes on, so those are skipped.
SETTLE_CYCLES = 10
MEASURE_CYCLES = 2
STEPS_PER_CYCLE = 200


class SimulationError(Exception):
    """The simulation failed.

    The message never says why, because ngspice's own text can contain the faulty part.
    That text is in `details`, which is for server logs only. Never show it to a player.
    """

    def __init__(self, details: str):
        super().__init__("The circuit could not be simulated")
        self.details = details


def to_netlist(circuit: Circuit, commands: list[str]) -> str:
    """Write the circuit in ngspice's language, one line per part, then what to do with it."""
    lines = [
        circuit.name,  # ngspice always reads the first line as a title
        *(_part_line(part) for part in circuit.parts),
        ".control",
        "set numdgt=10",
        *commands,
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def dc_voltages(circuit: Circuit) -> dict[str, float]:
    """Return the DC voltage at every test point, measured against ground."""
    wanted = " ".join(f"v({point})" for point in circuit.test_points)
    # op = operating point: the steady DC voltages
    output = _run(to_netlist(circuit, ["op", f"print {wanted}"]))

    # ngspice prints lines like "v(out) = 7.5000000000e+00", always in lower case
    return _read(output, {point: f"v({point})" for point in circuit.test_points})


def wave_amplitudes(circuit: Circuit) -> dict[str, float]:
    """Return the size of the wave at every test point, in volts from its middle to its top."""
    frequency = max(part.frequency for part in circuit.parts)
    if frequency <= 0:
        raise ValueError(f"{circuit.name} has no wave to measure")

    cycle = 1 / frequency
    start = SETTLE_CYCLES * cycle
    stop = start + MEASURE_CYCLES * cycle
    step = cycle / STEPS_PER_CYCLE
    commands = [
        # tran = transient: follow the voltages as time passes
        f"tran {step!r} {stop!r} {start!r} {step!r}",
        # pp = peak to peak: from the bottom of the wave to its top
        *(f"meas tran pp_{point} pp v({point})" for point in circuit.test_points),
    ]
    output = _run(to_netlist(circuit, commands))

    # ngspice prints lines like "pp_out = 1.410000e+00 from= ...", always in lower case
    peak_to_peak = _read(output, {point: f"pp_{point}" for point in circuit.test_points})
    return {point: volts / 2 for point, volts in peak_to_peak.items()}


def _part_line(part: Part) -> str:
    value = repr(part.value)
    if part.frequency:
        value = f"SIN(0 {part.value!r} {part.frequency!r})"  # 0: the wave is centred on 0 V
    return f"{part.name} {part.node_a} {part.node_b} {value}"


def _run(netlist: str) -> str:
    """Run ngspice once and return everything it printed."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "circuit.cir"
        file.write_text(netlist)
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
    return output


def _read(output: str, labels: dict[str, str]) -> dict[str, float]:
    """Find the number ngspice printed after each label."""
    found = dict(re.findall(r"^(\S+)\s+=\s+(\S+)", output, re.MULTILINE))
    try:
        return {point: float(found[label.lower()]) for point, label in labels.items()}
    except (KeyError, ValueError):
        raise SimulationError(output) from None
