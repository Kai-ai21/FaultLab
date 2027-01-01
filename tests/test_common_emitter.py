"""Tests circuit 4. ngspice is checked against textbook formulas that do not use ngspice."""

from itertools import product
from random import Random

import pytest

from circuits.common_emitter import COMMON_EMITTER
from circuits.model import Circuit
from circuits.tolerance import vary_parts
from faults.common_emitter import COMMON_EMITTER_FAULTS
from faults.model import Fault, FaultType, add_fault
from simulator.ngspice import dc_voltages, measure_waves

R1_OPEN, R2_OPEN, CE_OPEN, Q1_OPEN = (
    Fault(name, FaultType.OPEN) for name in ("R1", "R2", "CE", "Q1")
)

# Textbook values for a small transistor that carries about 1 mA
VBE = 0.65  # volts from BASE to EMITTER when it is on
BETA = 150  # collector current / base current. The datasheet allows 70 to 300
EARLY = 74  # volts, from the datasheet. It sets how much signal Q1 itself loses
THERMAL = 0.02585  # volts, at 27 C

# R1 and R2 act like one 2.105 V source behind one 8.25k resistor.
DIVIDER = 12 * 10 / 57
BASE_CURRENT = (DIVIDER - VBE) / (47_000 * 10_000 / 57_000 + (BETA + 1) * 1_000)
EMITTER = (BETA + 1) * BASE_CURRENT * 1_000
COLLECTOR = 12 - BETA * BASE_CURRENT * 4_700
HEALTHY_BIAS = {"BASE": EMITTER + VBE, "EMITTER": EMITTER, "COLLECTOR": COLLECTOR}

# With R2 open, too much base current flows. Q1 is fully on (saturated): only about 0.1 V is
# left across it, and EMITTER comes from adding up the currents through RC and R1 into RE.
STUCK_ON = ((12 - 0.1) / 4_700 + (12 - 0.7) / 47_000) / (1 / 1_000 + 1 / 4_700 + 1 / 47_000)

BIAS_WITH_FAULT = {
    R1_OPEN: {"BASE": 0.0, "EMITTER": 0.0, "COLLECTOR": 12.0},  # nothing switches Q1 on
    R2_OPEN: {"BASE": STUCK_ON + 0.7, "EMITTER": STUCK_ON, "COLLECTOR": STUCK_ON + 0.1},
    CE_OPEN: HEALTHY_BIAS,  # a capacitor blocks steady current, so losing it changes nothing
    Q1_OPEN: {"BASE": DIVIDER, "EMITTER": 0.0, "COLLECTOR": 12.0},  # no current through Q1
}

# Gain = the resistance the signal meets at COLLECTOR / the resistance at EMITTER
SMALL_RE = THERMAL / (EMITTER / 1_000)  # the emitter's own resistance, about 19 ohms
Q1_LOSS = EARLY / (BETA * BASE_CURRENT)
HEALTHY_GAIN = 1 / (1 / 4_700 + 1 / 10_000 + 1 / Q1_LOSS) / SMALL_RE
GAIN_WITHOUT_CE = 1 / (1 / 4_700 + 1 / 10_000) / (1_000 + SMALL_RE)


def gain(circuit: Circuit) -> float:
    """How many times bigger the wave at OUT is than the wave at VIN."""
    waves = measure_waves(circuit)
    return waves["OUT"].peak_to_peak / waves["VIN"].peak_to_peak


def check_bias(circuit: Circuit, expected: dict[str, float]):
    voltages = dc_voltages(circuit)
    assert voltages["VCC"] == pytest.approx(12.0)
    assert voltages["OUT"] == pytest.approx(0.0, abs=0.001)  # C2 blocks the steady voltage
    for point, volts in expected.items():
        # A real transistor is not exactly the textbook one, so the match is close, not exact.
        assert voltages[point] == pytest.approx(volts, rel=0.03, abs=0.01), point


def test_healthy_bias():
    check_bias(COMMON_EMITTER, HEALTHY_BIAS)


def test_healthy_gain():
    assert gain(COMMON_EMITTER) == pytest.approx(HEALTHY_GAIN, rel=0.1)


def test_collector_goes_down_when_base_goes_up():
    """This is why the output wave is upside down. R2 1% high lifts BASE a little."""
    higher_base = COMMON_EMITTER.with_value("R2", 10_100.0)

    before, after = dc_voltages(COMMON_EMITTER), dc_voltages(higher_base)

    assert after["BASE"] > before["BASE"]
    assert after["COLLECTOR"] < before["COLLECTOR"]


def test_every_fault_has_an_expected_bias():
    assert set(COMMON_EMITTER_FAULTS) == set(BIAS_WITH_FAULT)


@pytest.mark.parametrize("fault, expected", BIAS_WITH_FAULT.items(), ids=str)
def test_faulty_bias(fault, expected):
    check_bias(add_fault(COMMON_EMITTER, fault), expected)


def test_faulty_gains():
    assert gain(add_fault(COMMON_EMITTER, CE_OPEN)) == pytest.approx(GAIN_WITHOUT_CE, rel=0.05)
    assert gain(add_fault(COMMON_EMITTER, R2_OPEN)) < 1  # fully on, so it cannot amplify
    for fault in (R1_OPEN, Q1_OPEN):  # fully off, so almost nothing comes out
        assert gain(add_fault(COMMON_EMITTER, fault)) < 0.001


def diagnose(circuit: Circuit) -> Fault | None:
    """Name the fault from the bias and the gain alone. None means healthy."""
    bias = dc_voltages(circuit)
    if bias["BASE"] < 1:
        return R1_OPEN
    if bias["EMITTER"] < 0.5:
        return Q1_OPEN
    if bias["COLLECTOR"] - bias["EMITTER"] < 1:
        return R2_OPEN
    if gain(circuit) < 50:
        return CE_OPEN
    return None


# These four resistors set the bias, so every mix of 5% low and 5% high is tried.
@pytest.mark.parametrize("factors", list(product([0.95, 1.05], repeat=4)), ids=str)
def test_every_fault_can_be_told_apart_when_parts_vary(factors):
    varied = COMMON_EMITTER
    for name, factor in zip(("R1", "R2", "RC", "RE"), factors):
        varied = varied.with_value(name, varied.part(name).value * factor)

    assert diagnose(varied) is None
    for fault in COMMON_EMITTER_FAULTS:
        assert diagnose(add_fault(varied, fault)) == fault


def test_healthy_parts_vary_by_at_most_5_percent():
    rng = Random(1)
    for _ in range(200):
        varied = vary_parts(COMMON_EMITTER, rng)
        for name in ("V1", "V2", "Q1"):
            assert varied.part(name) == COMMON_EMITTER.part(name)
        for name in ("R1", "R2", "RC", "RE", "RL", "C1", "C2", "CE"):
            normal = COMMON_EMITTER.part(name).value
            assert varied.part(name).value != normal
            assert varied.part(name).value == pytest.approx(normal, rel=0.05)


@pytest.mark.parametrize(
    "fault_type, factor", [(FaultType.SHORT, None), (FaultType.WRONG_VALUE, 2)]
)
def test_a_transistor_can_only_be_open(fault_type, factor):
    with pytest.raises(ValueError):
        add_fault(COMMON_EMITTER, Fault("Q1", fault_type, factor))
