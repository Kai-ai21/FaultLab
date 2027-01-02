"""Decides if an answer is right. Normal code does this, not an AI."""

from functools import lru_cache

from circuits.model import Circuit
from faults.model import Fault, FaultType, add_fault
from server.meter import all_readings
from simulator.ngspice import SimulationError

# A wrong part is double or half its printed value.
WRONG_VALUE_FACTORS = {"double": 2.0, "half": 0.5}

# Two readings count as the same if they differ by less than 5%, because healthy parts vary by
# that much, or by less than 5 mV.
SAME_FRACTION = 0.05
SAME_VOLTS = 0.005


def is_right(circuit: Circuit, hidden: Fault, part: str, fault_type: FaultType) -> bool:
    """Right means the same part and the same type of fault.

    Some faults cannot be told apart by any measurement. In circuit 1, R2 and RL sit side by
    side, so if either one is shorted every reading is the same. Both answers are then right.
    For a wrong value, the player does not have to say if it is double or half.
    """
    if (part, fault_type) == (hidden.part, hidden.type):
        return True
    wrong = fault_type is FaultType.WRONG_VALUE
    factors = WRONG_VALUE_FACTORS.values() if wrong else (None,)
    answers = (Fault(part, fault_type, factor) for factor in factors)
    return any(looks_the_same(circuit, hidden, answer) for answer in answers)


def looks_the_same(circuit: Circuit, first: Fault, second: Fault) -> bool:
    """True if no reading a player could take separates these two faults."""
    readings = _readings(circuit, first), _readings(circuit, second)
    if None in readings:
        return False  # we cannot show that they look the same, so they do not count as the same
    return _same(*readings)


@lru_cache(maxsize=None)  # there are only about 90 faults in total, so remember them all
def _readings(circuit: Circuit, fault: Fault) -> dict | None:
    """None if ngspice cannot simulate this fault."""
    try:
        return all_readings(add_fault(circuit, fault))
    except SimulationError:
        return None


def _same(first, second) -> bool:
    if isinstance(first, dict):
        return all(_same(first[key], second[key]) for key in first)
    if not (isinstance(first, float) and isinstance(second, float)):
        return first == second  # "OL", or None for a flat line
    return abs(first - second) <= max(
        SAME_FRACTION * max(abs(first), abs(second)), SAME_VOLTS
    )
