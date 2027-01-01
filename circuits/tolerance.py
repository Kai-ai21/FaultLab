"""Makes healthy parts slightly different from their printed value, like real parts."""

from random import Random

from circuits.model import Circuit

TOLERANCE = 0.05  # 5%


def vary_parts(circuit: Circuit, rng: Random, tolerance: float = TOLERANCE) -> Circuit:
    """Move every resistor and capacitor by a random amount within the tolerance.

    The supply voltage stays exact. The same rng seed always gives the same circuit,
    so a round can be repeated.
    """
    for part in circuit.parts:
        if part.is_resistor or part.is_capacitor:
            factor = rng.uniform(1 - tolerance, 1 + tolerance)
            circuit = circuit.with_value(part.name, part.value * factor)
    return circuit
