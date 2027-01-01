"""How FaultLab describes a circuit: a list of parts, and the nodes they join."""

from dataclasses import dataclass, replace

GROUND = "0"  # ngspice always calls the 0 V node "0"


@dataclass(frozen=True)
class Part:
    """One part with two legs. The first letter of its name is its type, as in ngspice."""

    name: str  # "R1" is a resistor, "V1" is a voltage source
    node_a: str
    node_b: str
    value: float  # ohms for a resistor, volts for a voltage source

    @property
    def is_resistor(self) -> bool:
        return self.name.startswith("R")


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
        changed = replace(self.part(name), value=value)
        parts = tuple(changed if part.name == name else part for part in self.parts)
        return replace(self, parts=parts)
