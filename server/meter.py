"""The multimeter and the scope. They turn exact ngspice numbers into what a real meter shows.

Rounding matters for fairness too. In circuit 1, R1 open and RL shorted both give about 0 V at
OUT, but ngspice sees 20 microvolts for one and 12 for the other. A player who saw those exact
numbers could read the answer from them. A real meter shows 0 V both times, and so does this one.
"""

import math
from functools import cached_property
from itertools import combinations

from circuits.model import GROUND, Circuit
from simulator.ngspice import Wave, dc_voltages, measure_waves, resistance

GROUND_NAME = "GND"  # what players call ngspice's node "0"

DIGITS = 3  # the meter shows 3 digits, like 7.48 V or 1.02 kilo-ohms
SMALLEST_VOLTS = 0.001
SMALLEST_OHMS = 0.1
MOST_OHMS = 20e6  # above this, a meter cannot read the resistance
TOO_HIGH = "OL"  # "over limit", which is what a real meter shows then

# A wave counts as repeating if it differs by less than this part of its height.
REPEAT_FRACTION = 0.05


def round_reading(value: float, smallest: float) -> float:
    """Keep 3 digits, and nothing finer than the smallest step the meter can show."""
    if value == 0:
        return 0.0
    step = max(10.0 ** (math.floor(math.log10(abs(value))) - DIGITS + 1), smallest)
    decimals = max(0, -math.floor(math.log10(step)))
    # Adding 0.0 turns -0.0 into 0.0. Otherwise the minus sign would show that a tiny
    # voltage is there, and which way it points.
    return round(round(value / step) * step, decimals) + 0.0


class Meter:
    """Measures one circuit. The same class reads the hidden circuit and a player's guess."""

    def __init__(self, circuit: Circuit):
        self._circuit = circuit

    @cached_property
    def _waves(self) -> dict[str, Wave]:
        if self._input_frequency:
            return measure_waves(self._circuit)
        # No wave comes in, so a scope shows a flat line at every point.
        return {
            point: Wave(average=volts, lowest=volts, highest=volts)
            for point, volts in dc_voltages(self._circuit).items()
        }

    @property
    def _input_frequency(self) -> float:
        return max(part.frequency for part in self._circuit.parts)

    def voltage(self, point: str) -> float:
        """DC volts against ground. On a wave, a DC meter shows the average."""
        return _volts(self._waves[point].average)

    def waveform(self, point: str) -> dict:
        """What a scope shows at one point, against ground."""
        wave = self._waves[point]
        frequency = self._frequency(wave)
        return {
            "average_volts": _volts(wave.average),
            "lowest_volts": _volts(wave.lowest),
            "highest_volts": _volts(wave.highest),
            "peak_to_peak_volts": _volts(wave.peak_to_peak),
            "frequency_hz": frequency,
            "one_input_cycle_volts": [_volts(volts) for volts in wave.samples] if frequency else [],
        }

    def ohms(self, red: str, black: str) -> float | str:
        """Resistance between two points with the power off. "OL" means too high to read."""
        ohms = resistance(self._circuit, _node(red), _node(black))
        return TOO_HIGH if ohms > MOST_OHMS else round_reading(ohms, SMALLEST_OHMS)

    def _frequency(self, wave: Wave) -> float | None:
        """None for a flat line.

        A bridge rectifier turns both halves of the input upwards, so its output repeats twice
        in every input cycle. That is why the two halves of the samples are compared.
        """
        if _volts(wave.peak_to_peak) == 0:
            return None
        half = len(wave.samples) // 2
        allowed = REPEAT_FRACTION * wave.peak_to_peak
        pairs = zip(wave.samples[:half], wave.samples[half:])
        repeats_twice = all(abs(first - second) <= allowed for first, second in pairs)
        return self._input_frequency * (2 if repeats_twice else 1)


def _volts(value: float) -> float:
    return round_reading(value, SMALLEST_VOLTS)


def _node(point: str) -> str:
    return GROUND if point == GROUND_NAME else point


def all_readings(circuit: Circuit) -> dict:
    """Every reading a player could take on this circuit, except the exact shape of each wave."""
    meter = Meter(circuit)
    waveforms = {point: meter.waveform(point) for point in circuit.test_points}
    for waveform in waveforms.values():
        del waveform["one_input_cycle_volts"]
    pairs = combinations((*circuit.test_points, GROUND_NAME), 2)
    return {
        "waveforms": waveforms,
        "ohms": {f"{red} to {black}": meter.ohms(red, black) for red, black in pairs},
    }
