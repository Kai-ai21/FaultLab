"""Turns a circuit into a netlist, runs ngspice and reads the measurements back."""

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from circuits.model import Circuit, Part

TIMEOUT_SECONDS = 10

# After the power comes on, capacitors need time to fill, so the first cycles are skipped.
# If the wave is still changing after that, more cycles are skipped, up to a limit.
FIRST_SETTLE_CYCLES = 10
MAX_SETTLE_CYCLES = 640
MEASURE_CYCLES = 2
STEPS_PER_CYCLE = 200

# Two looks at a wave count as equal if they differ by less than this part of its height...
SETTLED_FRACTION = 0.005
# ...or by less than this, for a point that has almost no wave.
SETTLED_VOLTS = 1e-4

# The 1N4004, a common power-supply diode. It drops about 0.7 V when current flows.
# Numbers: the model fitted to its datasheet in "Lessons in Electric Circuits", vol. 3, ch. 3,
# https://www.allaboutcircuits.com/textbook/semiconductors/chpt-3/spice-models
DIODE_MODEL = ".model D1N4004 D(IS=18.8n RS=28.6m N=2 BV=400 IBV=5u CJO=30p M=0.333)"


class SimulationError(Exception):
    """The simulation failed.

    The message never says why, because ngspice's own text can contain the faulty part.
    That text is in `details`, which is for server logs only. Never show it to a player.
    """

    def __init__(self, details: str):
        super().__init__("The circuit could not be simulated")
        self.details = details


@dataclass(frozen=True)
class Wave:
    """What a scope shows at one test point, in volts against ground."""

    average: float  # the steady DC level
    lowest: float
    highest: float

    @property
    def peak_to_peak(self) -> float:
        """The full height of the wave. On a DC supply this is called the ripple."""
        return self.highest - self.lowest


def to_netlist(circuit: Circuit, commands: list[str]) -> str:
    """Write the circuit in ngspice's language, one line per part, then what to do with it."""
    lines = [
        circuit.name,  # ngspice always reads the first line as a title
        *(_part_line(part) for part in circuit.parts),
        DIODE_MODEL,
        ".control",
        "set numdgt=10",
        *commands,
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def dc_voltages(circuit: Circuit) -> dict[str, float]:
    """Return the DC voltage at every test point, measured against ground.

    Only for circuits with a steady supply. ngspice freezes a wave at its starting value, 0 V,
    so for a rectifier this gives 0 V. Use the average from measure_waves there.
    """
    wanted = " ".join(f"v({point})" for point in circuit.test_points)
    # op = operating point: the steady DC voltages
    output = _run(to_netlist(circuit, ["op", f"print {wanted}"]))

    # ngspice prints lines like "v(out) = 7.5000000000e+00", always in lower case
    return _read(output, {point: f"v({point})" for point in circuit.test_points})


def wave_amplitudes(circuit: Circuit) -> dict[str, float]:
    """Return the size of the wave at every test point, in volts from its middle to its top."""
    return {point: wave.peak_to_peak / 2 for point, wave in measure_waves(circuit).items()}


def measure_waves(circuit: Circuit) -> dict[str, Wave]:
    """Return the wave at every test point, once the circuit has settled.

    It looks twice: after some cycles, and after twice as many. If both looks agree, the
    circuit has settled. If not, it waits longer and looks again.
    """
    settle_cycles = FIRST_SETTLE_CYCLES
    while settle_cycles <= MAX_SETTLE_CYCLES:
        early, late = _look_twice(circuit, settle_cycles)
        if all(_same_wave(early[point], late[point]) for point in circuit.test_points):
            return late
        settle_cycles *= 2
    raise SimulationError(f"still not settled after {MAX_SETTLE_CYCLES} cycles")


def _look_twice(circuit: Circuit, settle_cycles: int) -> tuple[dict[str, Wave], dict[str, Wave]]:
    """Measure the waves after settle_cycles, and again after twice as many."""
    frequency = max(part.frequency for part in circuit.parts)
    if frequency <= 0:
        raise ValueError(f"{circuit.name} has no wave to measure")

    cycle = 1 / frequency
    step = cycle / STEPS_PER_CYCLE
    starts = {"early": settle_cycles * cycle, "late": 2 * settle_cycles * cycle}
    stop = starts["late"] + MEASURE_CYCLES * cycle

    # tran = transient: follow the voltages as time passes
    commands = [f"tran {step!r} {stop!r} {starts['early']!r} {step!r}"]
    for look, start in starts.items():
        window = f"from={start!r} to={start + MEASURE_CYCLES * cycle!r}"
        for point in circuit.test_points:
            for kind in ("avg", "min", "max"):
                commands.append(f"meas tran {look}_{kind}_{point} {kind} v({point}) {window}")
    output = _run(to_netlist(circuit, commands))

    # ngspice prints lines like "late_avg_out = 1.014900e+01 from= ...", always in lower case
    def read(look: str, kind: str) -> dict[str, float]:
        return _read(output, {point: f"{look}_{kind}_{point}" for point in circuit.test_points})

    def waves(look: str) -> dict[str, Wave]:
        average, lowest, highest = read(look, "avg"), read(look, "min"), read(look, "max")
        return {
            point: Wave(average[point], lowest[point], highest[point])
            for point in circuit.test_points
        }

    return waves("early"), waves("late")


def _same_wave(early: Wave, late: Wave) -> bool:
    allowed = max(SETTLED_FRACTION * late.peak_to_peak, SETTLED_VOLTS)
    return (
        abs(early.average - late.average) <= allowed
        and abs(early.lowest - late.lowest) <= allowed
        and abs(early.highest - late.highest) <= allowed
    )


def _part_line(part: Part) -> str:
    if part.is_diode:
        return f"{part.name} {part.node_a} {part.node_b} D1N4004"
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
