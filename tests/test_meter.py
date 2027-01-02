"""Tests the ohmmeter, the scope and the rounding. Expected values are worked out by hand."""

import math

import pytest

from circuits.bridge_rectifier import BRIDGE_RECTIFIER
from circuits.common_emitter import COMMON_EMITTER
from circuits.inverting_op_amp import INVERTING_OP_AMP
from circuits.rc_low_pass import RC_LOW_PASS
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType, add_fault
from server.meter import Meter, round_reading
from simulator.ngspice import dc_voltages


@pytest.mark.parametrize(
    "value, smallest, shown",
    [
        (7.4837, 0.001, 7.48),
        (-11.96, 0.001, -12.0),
        (0.0123456, 0.001, 0.012),  # never finer than 1 mV
        (0.0004, 0.001, 0.0),
        (1666.7, 0.1, 1670.0),
        (987_654.0, 0.1, 988_000.0),
        (0.0, 0.001, 0.0),
    ],
)
def test_readings_are_rounded_like_a_real_meter(value, smallest, shown):
    assert round_reading(value, smallest) == shown


def test_a_tiny_negative_voltage_shows_no_minus_sign():
    assert math.copysign(1, round_reading(-0.0004, 0.001)) == 1


@pytest.mark.parametrize(
    "circuit, red, black, expected",
    [
        (VOLTAGE_DIVIDER, "VIN", "OUT", 1_000.0),
        (VOLTAGE_DIVIDER, "OUT", "GND", 1_670.0),  # 2k and 10k side by side
        (RC_LOW_PASS, "VIN", "OUT", 1_000.0),
        (RC_LOW_PASS, "OUT", "GND", "OL"),  # a full capacitor blocks steady current
        (BRIDGE_RECTIFIER, "OUT", "GND", 1_000.0),
        (COMMON_EMITTER, "VCC", "BASE", 47_000.0),
        (COMMON_EMITTER, "BASE", "GND", 10_000.0),  # 0.1 V does not switch Q1 on
        (COMMON_EMITTER, "VCC", "GND", 57_000.0),  # R1 then R2
        (INVERTING_OP_AMP, "VIN", "MINUS", 10_000.0),
        (INVERTING_OP_AMP, "MINUS", "OUT", 100_000.0),
        (INVERTING_OP_AMP, "VCC", "VEE", "OL"),
    ],
)
def test_healthy_resistance(circuit, red, black, expected):
    ohms = Meter(circuit).ohms(red, black)
    assert ohms == (expected if expected == "OL" else pytest.approx(expected, rel=0.002))


@pytest.mark.parametrize(
    "fault, expected",
    [
        (Fault("R1", FaultType.OPEN), "OL"),
        (Fault("R1", FaultType.SHORT), 0.0),
        (Fault("R1", FaultType.WRONG_VALUE, factor=2), 2_000.0),
    ],
    ids=str,
)
def test_faulty_resistance(fault, expected):
    assert Meter(add_fault(VOLTAGE_DIVIDER, fault)).ohms("VIN", "OUT") == expected


def test_a_dc_meter_shows_the_average_of_a_wave():
    """ngspice's own DC analysis gives 0 V for a rectifier, which no real meter would show."""
    assert dc_voltages(BRIDGE_RECTIFIER)["OUT"] == pytest.approx(0, abs=0.001)
    assert Meter(BRIDGE_RECTIFIER).voltage("OUT") == pytest.approx(10.1, abs=0.2)


def test_steady_circuit_shows_a_flat_line():
    wave = Meter(VOLTAGE_DIVIDER).waveform("OUT")
    assert wave["lowest_volts"] == wave["highest_volts"] == wave["average_volts"] == 7.5
    assert wave["frequency_hz"] is None
    assert wave["one_input_cycle_volts"] == []


def test_rectifier_output_repeats_twice_per_cycle_unless_a_diode_is_open():
    broken = add_fault(BRIDGE_RECTIFIER, Fault("D1", FaultType.OPEN))
    assert Meter(BRIDGE_RECTIFIER).waveform("AC1")["frequency_hz"] == 50
    assert Meter(BRIDGE_RECTIFIER).waveform("OUT")["frequency_hz"] == 100
    assert Meter(broken).waveform("OUT")["frequency_hz"] == 50


def test_shape_shows_that_the_op_amp_flips_the_wave():
    meter = Meter(INVERTING_OP_AMP)
    shape_in, shape_out = (
        meter.waveform(point)["one_input_cycle_volts"] for point in ("VIN", "OUT")
    )
    assert len(shape_in) == len(shape_out) == 20
    assert shape_in[5] == 0.25  # a quarter of the way through, a sine wave is at its top
    assert shape_out[5] == -2.5
