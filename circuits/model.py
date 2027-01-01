"""How FaultLab describes a circuit: a list of parts, and the nodes they join."""

from dataclasses import dataclass, replace

GROUND = "0"  # ngspice always calls the 0 V node "0"


@dataclass(frozen=True)
class Part:
    """One part. The first letter of its name is its type, as in ngspice.

    Every part has two legs, except a transistor, which has a third one: its base.
    """

    # "R1" is a resistor, "C1" a capacitor, "D1" a diode, "Q1" a transistor, "V1" a voltage source
    name: str
    node_a: str  # for a diode, current can only flow from node_a to node_b
    node_b: str  # for a transistor, node_a is the collector and node_b is the emitter
    # ohms, farads or volts. For a wave, volts from the middle to the top. Diodes and
    # transistors have none
    value: float | None = None
    frequency: float = 0.0  # hertz, only for a voltage source. 0 means a steady voltage
    base: str | None = None  # only for a transistor: the node its base is joined to

    @property
    def is_resistor(self) -> bool:
        return self.name.startswith("R")

    @property
    def is_capacitor(self) -> bool:
        return self.name.startswith("C")

    @property
    def is_diode(self) -> bool:
        return self.name.startswith("D")

    @property
    def is_transistor(self) -> bool:
        return self.name.startswith("Q")


@dataclass(frozen=True)
class Circuit:
    """A circuit cannot be changed after it is made. Edits return a new copy."""

    name: str
    parts: tuple[Part, ...]
    test_points: tuple[str, ...]  # the nodes a player may measure

    def part(self, name: str) -> Part:
        for part in self.parts:
            if part.name == name:
                return part
        raise ValueError(f"{self.name} has no part called {name}")

    def with_value(self, name: str, value: float) -> "Circuit":
        """Return a copy of this circuit where one part has a new value."""
        return self.with_part(name, replace(self.part(name), value=value))

    def with_part(self, name: str, new_part: Part) -> "Circuit":
        """Return a copy of this circuit where one part is swapped for another."""
        old_part = self.part(name)
        parts = tuple(new_part if part == old_part else part for part in self.parts)
        return replace(self, parts=parts)
