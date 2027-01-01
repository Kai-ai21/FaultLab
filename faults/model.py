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
    MISSING = "missing"  # only for a power supply: it gives 0 V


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
    if fault.type is FaultType.MISSING:
        if not part.is_power_supply:
            raise ValueError("Only a power supply can be missing")
        return circuit.with_value(part.name, 0.0)
    if part.is_power_supply:
        raise ValueError("A power supply can only be missing")
    if not (part.is_resistor or part.is_capacitor or part.is_diode or part.is_transistor):
        raise ValueError("The input signal and the op-amp cannot be broken")
    if part.is_transistor and fault.type is not FaultType.OPEN:
        raise ValueError("A transistor can only be open for now")

    if fault.type is FaultType.WRONG_VALUE:
        if part.is_diode:
            raise ValueError("A diode has no value to get wrong")
        return circuit.with_value(part.name, part.value * fault.factor)

    ohms = OPEN_OHMS if fault.type is FaultType.OPEN else SHORT_OHMS
    if part.is_resistor:
        return circuit.with_value(part.name, ohms)
    # An open or shorted capacitor stores no charge, and an open or shorted diode no longer
    # picks a direction. Both act like a resistor, so swap the part for one.
    # An open transistor is dead: almost no current flows from collector to emitter, and its
    # base is joined to nothing. So it also becomes a resistor, from collector to emitter.
    return circuit.with_part(
        part.name, Part(f"R_{part.name}", part.node_a, part.node_b, ohms)
    )
