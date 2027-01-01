"""Breaks one part of a healthy circuit."""

from dataclasses import dataclass
from enum import Enum

from circuits.model import Circuit, Part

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
    """Return a copy of the circuit with one broken part. The original is not changed."""
    part = circuit.part(fault.part)
    if not (part.is_resistor or part.is_capacitor):
        raise ValueError("Only resistors and capacitors can be broken for now")

    if fault.type is FaultType.WRONG_VALUE:
        return circuit.with_value(part.name, part.value * fault.factor)

    ohms = OPEN_OHMS if fault.type is FaultType.OPEN else SHORT_OHMS
    if part.is_resistor:
        return circuit.with_value(part.name, ohms)
    # An open or shorted capacitor stores no charge. It acts like a resistor, so swap it for one.
    return circuit.with_part(
        part.name, Part(f"R_{part.name}", part.node_a, part.node_b, ohms)
    )
