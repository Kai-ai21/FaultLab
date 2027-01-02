"""How FaultLab describes a circuit: a list of parts, and the nodes they join."""

from dataclasses import dataclass, replace

GROUND = "0"  # ngspice always calls the 0 V node "0"


@dataclass(frozen=True)
class Part:
    """One part. The first letter of its name is its type, as in ngspice.

    Every part has two legs, except a transistor, which has three, and an op-amp, which has five.
    """

    # "R1" is a resistor, "C1" a capacitor, "D1" a diode, "Q1" a transistor, "V1" a voltage
    # source, "U1" an op-amp
    name: str
    node_a: str  # for a diode, current can only flow from node_a to node_b
    # for a transistor, node_a is the collector and node_b is the emitter
    # for an op-amp, node_a is the + input and node_b is the - input
    node_b: str
    # ohms, farads or volts. For a wave, volts from the middle to the top. Diodes,
    # transistors and op-amps have none
    value: float | None = None
    frequency: float = 0.0  # hertz, only for a voltage source. 0 means a steady voltage
    base: str | None = None  # only for a transistor: the node its base is joined to
    # only for an op-amp: the nodes its output and its two power pins are joined to
    output: str | None = None
    plus_supply: str | None = None
    minus_supply: str | None = None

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

    @property
    def is_op_amp(self) -> bool:
        return self.name.startswith("U")

    @property
    def is_voltage_source(self) -> bool:
        return self.name.startswith("V")

    @property
    def is_power_supply(self) -> bool:
        """A steady voltage source. A source with a frequency is the signal, not the power."""
        return self.is_voltage_source and not self.frequency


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
