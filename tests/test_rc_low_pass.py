"""Tests circuit 2. The expected sizes were worked out by hand with the filter formula."""

from random import Random

import pytest

from circuits.rc_low_pass import RC_LOW_PASS
from circuits.tolerance import vary_parts
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType, add_fault
from faults.rc_low_pass import RC_LOW_PASS_FAULTS
from simulator.ngspice import dc_voltages, wave_amplitudes

# OUT = VIN / sqrt(1 + x^2), where x = 2 x pi x 1600 Hz x R1 x C1. Healthy x = 1.0053.
HEALTHY_OUT = 0.7052
OUT_WITH_FAULT = {
    Fault("C1", FaultType.OPEN): 1.0,  # nothing pulls the wave down, so all of it passes
    Fault("C1", FaultType.SHORT): 0.0,  # OUT is joined to ground
    Fault("R1", FaultType.WRONG_VALUE, 2): 0.4453,  # x = 2.0106
    Fault("R1", FaultType.WRONG_VALUE, 0.5): 0.8935,  # x = 0.5027
    Fault("C1", FaultType.WRONG_VALUE, 2): 0.4453,  # same x as R1 doubled
    Fault("C1", FaultType.WRONG_VALUE, 0.5): 0.8935,  # same x as R1 halved
}


def test_healthy_wave():
    expected = {"VIN": 1.0, "OUT": HEALTHY_OUT}

    assert wave_amplitudes(RC_LOW_PASS) == pytest.approx(expected, abs=0.001)


def test_wave_is_centred_on_zero_volts():
    assert dc_voltages(RC_LOW_PASS) == pytest.approx({"VIN": 0.0, "OUT": 0.0})


def test_every_fault_has_a_hand_worked_size():
    assert set(RC_LOW_PASS_FAULTS) == set(OUT_WITH_FAULT)


@pytest.mark.parametrize("fault, expected", OUT_WITH_FAULT.items(), ids=str)
def test_faulty_waves(fault, expected):
    sizes = wave_amplitudes(add_fault(RC_LOW_PASS, fault))

    assert sizes["VIN"] == pytest.approx(1.0, abs=0.001)
    assert sizes["OUT"] == pytest.approx(expected, abs=0.001)


@pytest.mark.parametrize("factor", [0.95, 1.05])
def test_healthy_variation_never_looks_like_a_fault(factor):
    """R1 and C1 both 5% low (OUT 0.741) or both 5% high (OUT 0.670) are the worst cases."""
    varied = RC_LOW_PASS
    for name in ("R1", "C1"):
        varied = varied.with_value(name, varied.part(name).value * factor)

    assert 0.66 < wave_amplitudes(varied)["OUT"] < 0.75
    for fault in RC_LOW_PASS_FAULTS:
        out = wave_amplitudes(add_fault(varied, fault))["OUT"]
        assert out < 0.50 or out > 0.87


def test_healthy_parts_vary_by_at_most_5_percent():
    rng = Random(1)
    for _ in range(200):
        varied = vary_parts(RC_LOW_PASS, rng)
        assert varied.part("V1") == RC_LOW_PASS.part("V1")
        for name in ("R1", "C1"):
            normal = RC_LOW_PASS.part(name).value
            assert varied.part(name).value != normal
            assert varied.part(name).value == pytest.approx(normal, rel=0.05)


def test_a_steady_circuit_has_no_wave_to_measure():
    with pytest.raises(ValueError):
        wave_amplitudes(VOLTAGE_DIVIDER)
