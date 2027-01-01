"""Tests circuit 5. ngspice is checked against hand formulas that do not use ngspice."""

from dataclasses import replace
from itertools import product
from random import Random

import pytest

from circuits.inverting_op_amp import INVERTING_OP_AMP
from circuits.model import Circuit
from circuits.tolerance import vary_parts
from faults.inverting_op_amp import INVERTING_OP_AMP_FAULTS
from faults.model import Fault, FaultType, add_fault
from simulator.ngspice import dc_voltages, measure_waves

RF_OPEN = Fault("RF", FaultType.OPEN)
RF_DOUBLE = Fault("RF", FaultType.WRONG_VALUE, factor=2)
RF_HALF = Fault("RF", FaultType.WRONG_VALUE, factor=0.5)
R1_DOUBLE = Fault("R1", FaultType.WRONG_VALUE, factor=2)
R1_HALF = Fault("R1", FaultType.WRONG_VALUE, factor=0.5)
PLUS_MISSING = Fault("V1", FaultType.MISSING)
MINUS_MISSING = Fault("V2", FaultType.MISSING)

# The lowest and highest voltage at OUT, worked out by hand.
# Normally OUT = -VIN x RF / R1, and VIN moves between -0.25 V and 0.25 V.
OUT_RANGE = {
    None: (-2.5, 2.5),  # 10 times bigger
    RF_OPEN: (-11.0, 11.0),  # no feedback, so OUT jumps between its two limits
    RF_DOUBLE: (-5.0, 5.0),  # 20 times bigger
    R1_HALF: (-5.0, 5.0),
    RF_HALF: (-1.25, 1.25),  # 5 times bigger
    R1_DOUBLE: (-1.25, 1.25),
    # OUT must stay 1 V away from both supplies, and one of them is now 0 V
    PLUS_MISSING: (-2.5, -1.0),
    MINUS_MISSING: (1.0, 2.5),
}


def with_fault(circuit: Circuit, fault: Fault | None) -> Circuit:
    return add_fault(circuit, fault) if fault else circuit


def with_steady_input(volts: float) -> Circuit:
    source = replace(INVERTING_OP_AMP.part("V3"), value=volts, frequency=0.0)
    return INVERTING_OP_AMP.with_part("V3", source)


def test_healthy_output_is_10_times_bigger():
    waves = measure_waves(INVERTING_OP_AMP)
    gain = waves["OUT"].peak_to_peak / waves["VIN"].peak_to_peak
    assert gain == pytest.approx(10, rel=0.001)


@pytest.mark.parametrize("volts_in, volts_out", [(0.25, -2.5), (-0.25, 2.5), (0.0, 0.0)])
def test_healthy_output_is_flipped(volts_in, volts_out):
    """A steady input shows the flip: when VIN goes up, OUT goes down."""
    voltages = dc_voltages(with_steady_input(volts_in))
    assert voltages["OUT"] == pytest.approx(volts_out, rel=0.001, abs=0.001)
    assert voltages["MINUS"] == pytest.approx(0, abs=0.001)  # the virtual ground


@pytest.mark.parametrize("volts_in, volts_out", [(5.0, -11.0), (-5.0, 11.0)])
def test_output_stops_before_the_supplies(volts_in, volts_out):
    """10 x 5 V would be 50 V, but the supplies are only 12 V."""
    assert dc_voltages(with_steady_input(volts_in))["OUT"] == pytest.approx(volts_out)


def test_no_power_means_no_output():
    dead = add_fault(add_fault(INVERTING_OP_AMP, PLUS_MISSING), MINUS_MISSING)
    wave = measure_waves(dead)["OUT"]
    assert wave.lowest == pytest.approx(0, abs=0.01)
    assert wave.highest == pytest.approx(0, abs=0.01)


def test_every_fault_has_an_expected_output():
    assert {None, *INVERTING_OP_AMP_FAULTS} == set(OUT_RANGE)


@pytest.mark.parametrize("fault, expected", OUT_RANGE.items(), ids=str)
def test_output_range(fault, expected):
    wave = measure_waves(with_fault(INVERTING_OP_AMP, fault))["OUT"]
    assert (wave.lowest, wave.highest) == pytest.approx(expected, rel=0.001)


def test_missing_supply_reads_0_volts():
    for fault, point in ((PLUS_MISSING, "VCC"), (MINUS_MISSING, "VEE")):
        assert dc_voltages(INVERTING_OP_AMP)[point] != 0
        assert dc_voltages(add_fault(INVERTING_OP_AMP, fault))[point] == 0


def test_virtual_ground_is_lost_when_rf_is_open():
    """No current flows through R1 any more, so MINUS simply follows VIN."""
    healthy = measure_waves(INVERTING_OP_AMP)["MINUS"]
    broken = measure_waves(add_fault(INVERTING_OP_AMP, RF_OPEN))["MINUS"]
    assert healthy.highest == pytest.approx(0, abs=0.001)
    assert broken.highest == pytest.approx(0.25, rel=0.01)


def diagnose(circuit: Circuit) -> set[Fault | None]:
    """Name every fault that fits the wave at OUT. {None} means healthy.

    Only RF / R1 sets the size of the wave. So RF doubled and R1 halved look the same, and
    so do RF halved and R1 doubled. Measuring the resistors is the way to separate them.
    """
    out = measure_waves(circuit)["OUT"]
    if out.highest < 0:
        return {PLUS_MISSING}
    if out.lowest > 0:
        return {MINUS_MISSING}
    if out.highest > 8:
        return {RF_OPEN}
    if out.highest > 3.5:
        return {RF_DOUBLE, R1_HALF}
    if out.highest < 1.8:
        return {RF_HALF, R1_DOUBLE}
    return {None}


# R1 and RF set the gain, so every mix of 5% low and 5% high is tried.
@pytest.mark.parametrize("factors", list(product([0.95, 1.05], repeat=2)), ids=str)
def test_fault_groups_can_be_told_apart_when_parts_vary(factors):
    varied = INVERTING_OP_AMP
    for name, factor in zip(("R1", "RF"), factors):
        varied = varied.with_value(name, varied.part(name).value * factor)

    assert diagnose(varied) == {None}
    for fault in INVERTING_OP_AMP_FAULTS:
        assert fault in diagnose(add_fault(varied, fault))


def test_healthy_resistors_vary_by_at_most_5_percent():
    rng = Random(1)
    for _ in range(200):
        varied = vary_parts(INVERTING_OP_AMP, rng)
        for name in ("V1", "V2", "V3", "U1"):
            assert varied.part(name) == INVERTING_OP_AMP.part(name)
        for name in ("R1", "RF", "RL"):
            normal = INVERTING_OP_AMP.part(name).value
            assert varied.part(name).value != normal
            assert varied.part(name).value == pytest.approx(normal, rel=0.05)


@pytest.mark.parametrize(
    "fault",
    [
        Fault("RF", FaultType.MISSING),  # only a power supply can be missing
        Fault("V3", FaultType.MISSING),  # V3 is the signal, not the power
        Fault("V1", FaultType.OPEN),
        Fault("V1", FaultType.WRONG_VALUE, factor=2),
        Fault("U1", FaultType.OPEN),
    ],
    ids=str,
)
def test_faults_that_make_no_sense_are_refused(fault):
    with pytest.raises(ValueError):
        add_fault(INVERTING_OP_AMP, fault)
