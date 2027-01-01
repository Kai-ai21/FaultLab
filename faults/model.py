"""Breaks one part of a healthy circuit."""

from dataclasses import dataclass
from enum import Enum

from circuits.model import Circuit

OPEN_OHMS = 1e9  # a broken part: almost no current can pass
SHORT_OHMS = 1e-3  # almost a plain wire


class FaultType(Enum):
    OPEN = "open"
    SHORT = "short"
    WRONG_VALUE = "wrong value"


@dataclass(frozen=True)
class Fault:
    part: str
    type: FaultType
    factor: float | None = None  # only for WRONG_VALUE: 2 means double the value

    def __post_init__(self):
        if self.type is FaultType.WRONG_VALUE:
            if self.factor is None or self.factor <= 0:
                raise ValueError("A wrong value fault needs a factor above 0")
        elif self.factor is not None:
            raise ValueError("Only a wrong value fault has a factor")


def add_fault(circuit: Circuit, fault: Fault) -> Circuit:
    """Return a copy of the circuit with one broken resistor. The original is not changed."""
    part = circuit.part(fault.part)
    if not part.is_resistor:
        raise ValueError("Only resistors can be broken for now")

    if fault.type is FaultType.OPEN:
        value = OPEN_OHMS
    elif fault.type is FaultType.SHORT:
        value = SHORT_OHMS
    else:
        value = part.value * fault.factor
    return circuit.with_value(part.name, value)
