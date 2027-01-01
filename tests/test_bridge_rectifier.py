"""Tests circuit 3. ngspice is checked against a simple calculation that does not use ngspice."""

from math import cos, exp, pi
from random import Random

import pytest

from circuits.bridge_rectifier import BRIDGE_RECTIFIER
from circuits.model import GROUND, Circuit, Part
from circuits.tolerance import vary_parts
from faults.bridge_rectifier import BRIDGE_RECTIFIER_FAULTS
from faults.model import Fault, FaultType, add_fault
from simulator import ngspice
from simulator.ngspice import SimulationError, measure_waves

D1_OPEN, D2_OPEN, D3_OPEN, D4_OPEN = (Fault(f"D{n}", FaultType.OPEN) for n in (1, 2, 3, 4))
C1_OPEN = Fault("C1", FaultType.OPEN)
C1_DOUBLE = Fault("C1", FaultType.WRONG_VALUE, 2)
C1_HALF = Fault("C1", FaultType.WRONG_VALUE, 0.5)


def simple_output(farads: float, both_halves: bool = True) -> tuple[float, float]:
    """Work out the average and ripple of OUT, if every diode drops exactly 0.73 V.

    OUT follows the AC wave near its top. In between, C1 drains through RL, so OUT falls by
    the RC discharge formula. With one diode open, only every second half of the AC arrives.
    """
    steps = 10_000
    seconds = 0.02 / steps  # one 50 Hz cycle, starting at a peak
    left = exp(-seconds / (1_000 * farads)) if farads else 0.0  # the part of OUT left after a step
    out, outs = 12 - 2 * 0.73, []
    for step in range(steps):
        ac = 12 * cos(2 * pi * 50 * step * seconds)
        if both_halves:
            ac = abs(ac)
        out = max(out * left, ac - 2 * 0.73, 0.0)
        outs.append(out)
    return sum(outs) / steps, max(outs) - min(outs)


OUT_WITH_FAULT = {
    D1_OPEN: simple_output(100e-6, both_halves=False),
    D2_OPEN: simple_output(100e-6, both_halves=False),
    D3_OPEN: simple_output(100e-6, both_halves=False),
    D4_OPEN: simple_output(100e-6, both_halves=False),
    C1_OPEN: simple_output(0),  # nothing smooths the bumps, so OUT drops to 0 V between them
    C1_DOUBLE: simple_output(200e-6),
    C1_HALF: simple_output(50e-6),
}


def check_out(circuit, expected):
    average, ripple = expected
    out = measure_waves(circuit)["OUT"]
    # A real diode's drop changes a little with the current, so the match is close, not exact.
    assert out.average == pytest.approx(average, rel=0.03)
    assert out.peak_to_peak == pytest.approx(ripple, abs=0.1)


def test_healthy_output():
    check_out(BRIDGE_RECTIFIER, simple_output(100e-6))


def test_every_fault_has_an_expected_output():
    assert set(BRIDGE_RECTIFIER_FAULTS) == set(OUT_WITH_FAULT)


@pytest.mark.parametrize("fault, expected", OUT_WITH_FAULT.items(), ids=str)
def test_faulty_outputs(fault, expected):
    check_out(add_fault(BRIDGE_RECTIFIER, fault), expected)


def diagnose(circuit: Circuit) -> Fault | None:
    """Name the fault from the three waves alone. None means healthy.

    A working D1 stops AC1 from rising far above OUT, and a working D3 stops AC1 from falling
    far below ground. D2 and D4 do the same for AC2. So a wave that goes too far names the diode.
    """
    waves = measure_waves(circuit)
    for point, top_diode, bottom_diode in (("AC1", D1_OPEN, D3_OPEN), ("AC2", D2_OPEN, D4_OPEN)):
        if waves[point].lowest < -1.5:
            return bottom_diode
        if waves[point].highest > 12:
            return top_diode
    ripple = waves["OUT"].peak_to_peak
    if ripple > 5:
        return C1_OPEN
    if ripple > 1.15:
        return C1_HALF
    if ripple < 0.6:
        return C1_DOUBLE
    return None


@pytest.mark.parametrize("c1_factor", [0.95, 1.05])
@pytest.mark.parametrize("rl_factor", [0.95, 1.05])
def test_every_fault_can_be_told_apart_when_parts_vary(c1_factor, rl_factor):
    varied = BRIDGE_RECTIFIER.with_value("C1", 100e-6 * c1_factor)
    varied = varied.with_value("RL", 1_000 * rl_factor)

    assert diagnose(varied) is None
    for fault in BRIDGE_RECTIFIER_FAULTS:
        assert diagnose(add_fault(varied, fault)) == fault


def test_healthy_parts_vary_by_at_most_5_percent():
    rng = Random(1)
    for _ in range(200):
        varied = vary_parts(BRIDGE_RECTIFIER, rng)
        for name in ("V1", "D1", "D2", "D3", "D4"):
            assert varied.part(name) == BRIDGE_RECTIFIER.part(name)
        for name in ("C1", "RL"):
            normal = BRIDGE_RECTIFIER.part(name).value
            assert varied.part(name).value != normal
            assert varied.part(name).value == pytest.approx(normal, rel=0.05)


def test_a_diode_has_no_wrong_value():
    with pytest.raises(ValueError):
        add_fault(BRIDGE_RECTIFIER, Fault("D1", FaultType.WRONG_VALUE, 2))


# R1 x C1 = 1 second, which is 50 cycles, so 10 cycles are not enough to settle.
SLOW_CIRCUIT = Circuit(
    name="Slow filter",
    parts=(
        Part("V1", "VIN", GROUND, 12.0, frequency=50.0),
        Part("R1", "VIN", "OUT", 10_000.0),
        Part("C1", "OUT", GROUND, 100e-6),
    ),
    test_points=("VIN", "OUT"),
)


def test_measurement_waits_for_a_slow_capacitor():
    out = measure_waves(SLOW_CIRCUIT)["OUT"]

    # After 10 cycles the average is still 0.031 V. Once settled it must be 0 V.
    assert out.average == pytest.approx(0, abs=0.001)
    assert out.peak_to_peak == pytest.approx(0.0764, abs=0.001)  # 2 x 12 / (2 x pi x 50 x 1)


def test_measurement_gives_up_if_the_circuit_never_settles(monkeypatch):
    monkeypatch.setattr(ngspice, "MAX_SETTLE_CYCLES", 10)

    with pytest.raises(SimulationError) as error:
        measure_waves(SLOW_CIRCUIT)

    assert str(error.value) == "The circuit could not be simulated"
