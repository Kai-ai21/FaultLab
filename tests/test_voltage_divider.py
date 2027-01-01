"""Tests circuit 1. The expected voltages were worked out by hand with the divider formula."""

from random import Random

import pytest

from circuits.model import GROUND, Circuit, Part
from circuits.tolerance import vary_parts
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType, add_fault
from faults.voltage_divider import VOLTAGE_DIVIDER_FAULTS
from simulator.ngspice import SimulationError, dc_voltages

# OUT = 12 x (R2 || RL) / (R1 + R2 || RL)
OUT_WITH_FAULT = {
    Fault("R1", FaultType.OPEN): 0.0,  # OUT is cut off from the supply
    Fault("R2", FaultType.OPEN): 10.909,  # 12 x 10k / 11k
    Fault("R1", FaultType.WRONG_VALUE, 2): 5.455,  # 12 x 1.667k / 3.667k
    Fault("R1", FaultType.WRONG_VALUE, 0.5): 9.231,  # 12 x 1.667k / 2.167k
    Fault("R2", FaultType.WRONG_VALUE, 2): 8.889,  # 12 x 2.857k / 3.857k
    Fault("R2", FaultType.WRONG_VALUE, 0.5): 5.714,  # 12 x 0.909k / 1.909k
    Fault("RL", FaultType.SHORT): 0.0,  # OUT is joined to ground
}


def test_healthy_voltages():
    assert dc_voltages(VOLTAGE_DIVIDER) == pytest.approx({"VIN": 12.0, "OUT": 7.5})


def test_every_fault_has_a_hand_worked_voltage():
    assert set(VOLTAGE_DIVIDER_FAULTS) == set(OUT_WITH_FAULT)


@pytest.mark.parametrize("fault, expected", OUT_WITH_FAULT.items(), ids=str)
def test_faulty_voltages(fault, expected):
    voltages = dc_voltages(add_fault(VOLTAGE_DIVIDER, fault))

    assert voltages["VIN"] == pytest.approx(12.0)
    assert voltages["OUT"] == pytest.approx(expected, abs=0.001)


def test_adding_a_fault_changes_only_that_part():
    broken = add_fault(VOLTAGE_DIVIDER, Fault("R1", FaultType.WRONG_VALUE, 2))

    assert broken.part("R1").value == 2_000
    assert VOLTAGE_DIVIDER.part("R1").value == 1_000
    for name in ("V1", "R2", "RL"):
        assert broken.part(name) == VOLTAGE_DIVIDER.part(name)


@pytest.mark.parametrize(
    "part, fault_type, factor",
    [
        ("R1", FaultType.WRONG_VALUE, None),
        ("R1", FaultType.WRONG_VALUE, 0),
        ("R1", FaultType.OPEN, 2),
        ("R9", FaultType.OPEN, None),
        ("V1", FaultType.OPEN, None),
    ],
)
def test_impossible_faults_are_refused(part, fault_type, factor):
    with pytest.raises(ValueError):
        add_fault(VOLTAGE_DIVIDER, Fault(part, fault_type, factor))


def test_healthy_parts_vary_by_at_most_5_percent():
    rng = Random(1)
    for _ in range(200):
        varied = vary_parts(VOLTAGE_DIVIDER, rng)
        assert varied.part("V1").value == 12.0
        for name in ("R1", "R2", "RL"):
            normal = VOLTAGE_DIVIDER.part(name).value
            assert varied.part(name).value != normal
            assert varied.part(name).value == pytest.approx(normal, rel=0.05)


def test_same_seed_gives_same_circuit():
    first = vary_parts(VOLTAGE_DIVIDER, Random(7))

    assert first == vary_parts(VOLTAGE_DIVIDER, Random(7))
    assert first != vary_parts(VOLTAGE_DIVIDER, Random(8))


def test_simulation_error_message_does_not_leak_the_circuit():
    bad = Circuit("Bad", (Part("R1", "OUT", GROUND, float("nan")),), ("OUT",))

    with pytest.raises(SimulationError) as error:
        dc_voltages(bad)

    assert str(error.value) == "The circuit could not be simulated"
    assert "r1" in error.value.details.lower()
