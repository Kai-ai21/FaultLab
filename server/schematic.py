"""Describes a healthy circuit in words, for a player. It is never given the faulty circuit."""

from circuits.model import GROUND, Circuit, Part
from server.meter import GROUND_NAME

PREFIXES = ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"))


def describe_parts(circuit: Circuit) -> list[dict]:
    return [_describe(part) for part in circuit.parts]


def _describe(part: Part) -> dict:
    a, b = part.node_a, part.node_b
    if part.is_resistor:
        kind, value, legs = "resistor", _with_unit(part.value, "ohm"), {"leg_1": a, "leg_2": b}
    elif part.is_capacitor:
        kind, value, legs = "capacitor", _with_unit(part.value, "F"), {"leg_1": a, "leg_2": b}
    elif part.is_diode:
        kind, value, legs = "diode", "1N4004", {"anode": a, "cathode": b}
    elif part.is_transistor:
        kind, value = "NPN transistor", "2N3904"
        legs = {"collector": a, "base": part.base, "emitter": b}
    elif part.is_op_amp:
        kind, value = "op-amp", "LM741"
        legs = {
            "plus_input": a,
            "minus_input": b,
            "output": part.output,
            "plus_supply": part.plus_supply,
            "minus_supply": part.minus_supply,
        }
    elif part.is_power_supply:
        kind, value = "power supply", f"{_with_unit(part.value, 'V')} DC"
        legs = {"plus": a, "minus": b}
    else:
        size, frequency = _with_unit(part.value, "V"), _with_unit(part.frequency, "Hz")
        kind, value = "input signal", f"{frequency} sine wave, {size} from its middle to its top"
        legs = {"plus": a, "minus": b}

    joined_to = {leg: GROUND_NAME if node == GROUND else node for leg, node in legs.items()}
    return {"name": part.name, "kind": kind, "value": value, "joined_to": joined_to}


def _with_unit(value: float, unit: str) -> str:
    """Write 4700 ohms as "4.7 kohm" and 1e-7 farads as "100 nF"."""
    for size, prefix in PREFIXES:
        if abs(value) >= size * 0.999:  # 0.999: 1e-6 may be stored as 0.99999...e-6
            break
    return f"{value / size:.4g} {prefix}{unit}"
