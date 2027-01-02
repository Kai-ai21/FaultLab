"""One round of the game: a circuit, a hidden fault and a limited number of measurements."""

from dataclasses import dataclass
from functools import wraps
from random import Random
from threading import Lock

from circuits.bridge_rectifier import BRIDGE_RECTIFIER
from circuits.common_emitter import COMMON_EMITTER
from circuits.inverting_op_amp import INVERTING_OP_AMP
from circuits.model import Circuit
from circuits.rc_low_pass import RC_LOW_PASS
from circuits.tolerance import vary_parts
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.bridge_rectifier import BRIDGE_RECTIFIER_FAULTS
from faults.common_emitter import COMMON_EMITTER_FAULTS
from faults.inverting_op_amp import INVERTING_OP_AMP_FAULTS
from faults.model import Fault, FaultType, add_fault
from faults.rc_low_pass import RC_LOW_PASS_FAULTS
from faults.voltage_divider import VOLTAGE_DIVIDER_FAULTS
from server.meter import GROUND_NAME, Meter, all_readings
from server.schematic import describe_parts
from server.scoring import WRONG_VALUE_FACTORS, is_right
from simulator.ngspice import SimulationError

MEASUREMENT_LIMIT = 5

# Each circuit, with the faults the server may hide in it
CIRCUITS: dict[str, tuple[Circuit, tuple[Fault, ...]]] = {
    "voltage_divider": (VOLTAGE_DIVIDER, VOLTAGE_DIVIDER_FAULTS),
    "rc_low_pass": (RC_LOW_PASS, RC_LOW_PASS_FAULTS),
    "bridge_rectifier": (BRIDGE_RECTIFIER, BRIDGE_RECTIFIER_FAULTS),
    "common_emitter": (COMMON_EMITTER, COMMON_EMITTER_FAULTS),
    "inverting_op_amp": (INVERTING_OP_AMP, INVERTING_OP_AMP_FAULTS),
}

RULES = (
    "Exactly one part is faulty.",
    "Fault types: open (broken, no current passes), short (acts like a plain wire), "
    "wrong value (double or half the printed value), missing (a power supply gives 0 V).",
    "Healthy resistors and capacitors can be up to 5% away from their printed value.",
    "Each measurement uses 1 of your measurements, even if you repeat one.",
    "simulate_guess is free. It never says if your guess is right.",
)

# The symptom only mentions a change bigger than this, because healthy parts vary too.
CLEAR_CHANGE = 0.1


class PlayerError(Exception):
    """The player asked for something that is not possible.

    Its message is shown to the player. So it may only use the healthy circuit, the rules and
    what the player typed, never the hidden fault.
    """


@dataclass(frozen=True)
class Score:
    right: bool
    part: str
    fault_type: FaultType
    reason: str
    measurements_used: int


def _one_at_a_time(method):
    """Two calls at the same moment must not both use the last measurement."""

    @wraps(method)
    def locked(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return locked


class Round:
    """What a player can do in a round. Only these public methods may reach a player.

    `hidden_fault` and `score` are for the server. Never send them to the AI.
    """

    def __init__(self, circuit: Circuit, fault: Fault, rng: Random):
        self.hidden_fault = fault
        self.score: Score | None = None
        self.measurements_used = 0
        self._healthy = circuit  # the printed values, which is all a player may know
        self._meter = Meter(add_fault(vary_parts(circuit, rng), fault))
        self._symptom = _symptom(Meter(circuit), self._meter)
        self._lock = Lock()

    @property
    def measurements_left(self) -> int:
        return MEASUREMENT_LIMIT - self.measurements_used

    @_one_at_a_time
    def get_schematic(self) -> dict:
        return {
            "circuit": self._healthy.name,
            "parts": describe_parts(self._healthy),
            "test_points": list(self._healthy.test_points),
            "ground": GROUND_NAME,
            "symptom": self._symptom,
            "rules": list(RULES),
            "measurements_left": self.measurements_left,
        }

    @_one_at_a_time
    def measure_voltage(self, point: str) -> dict:
        self._check_can_measure()
        point = self._test_point(point)
        return self._measured({"point": point, "dc_volts": self._meter.voltage(point)})

    @_one_at_a_time
    def measure_waveform(self, point: str) -> dict:
        self._check_can_measure()
        point = self._test_point(point)
        return self._measured({"point": point, **self._meter.waveform(point)})

    @_one_at_a_time
    def measure_resistance(self, red: str, black: str) -> dict:
        self._check_can_measure()
        red, black = (self._test_point(point, or_ground=True) for point in (red, black))
        if red == black:
            raise PlayerError("Choose two different points.")
        ohms = self._meter.ohms(red, black)
        return self._measured({"red": red, "black": black, "ohms": ohms})

    @_one_at_a_time
    def simulate_guess(
        self, part: str, fault_type: FaultType, wrong_value: str | None = None
    ) -> dict:
        """Uses only the healthy circuit and the guess, so it cannot show if the guess is right."""
        self._check_not_over()
        if fault_type is FaultType.WRONG_VALUE and wrong_value not in WRONG_VALUE_FACTORS:
            raise PlayerError('For a wrong value, set wrong_value to "double" or "half".')
        if fault_type is not FaultType.WRONG_VALUE and wrong_value is not None:
            raise PlayerError('Only set wrong_value when fault_type is "wrong value".')
        factor = WRONG_VALUE_FACTORS.get(wrong_value)
        part, guessed = self._healthy_circuit_with(part, fault_type, factor)
        try:
            readings = all_readings(guessed)
        except SimulationError:
            raise PlayerError("This guess could not be simulated. Try another one.") from None
        guess = {"part": part, "fault_type": fault_type.value, "wrong_value": wrong_value}
        return {"guess": guess, "readings_if_this_were_the_fault": readings}

    @_one_at_a_time
    def submit_diagnosis(self, part: str, fault_type: FaultType, reason: str) -> dict:
        """End the round. The reply never says if the answer was right."""
        self._check_not_over()
        any_factor = 2.0 if fault_type is FaultType.WRONG_VALUE else None
        part, _ = self._healthy_circuit_with(part, fault_type, any_factor)
        right = is_right(self._healthy, self.hidden_fault, part, fault_type)
        self.score = Score(right, part, fault_type, reason, self.measurements_used)
        return {
            "message": "Your answer is saved. The round is over.",
            "measurements_used": self.measurements_used,
        }

    def _measured(self, reading: dict) -> dict:
        """Count the measurement. This comes last, so a failed one is never counted."""
        self.measurements_used += 1
        return {**reading, "measurements_left": self.measurements_left}

    def _check_not_over(self):
        if self.score:
            raise PlayerError("The round is over.")

    def _check_can_measure(self):
        self._check_not_over()
        if self.measurements_left == 0:
            raise PlayerError(
                "You have no measurements left. You can still use simulate_guess and "
                "submit_diagnosis."
            )

    def _test_point(self, name: str, or_ground: bool = False) -> str:
        allowed = [*self._healthy.test_points, *([GROUND_NAME] if or_ground else [])]
        point = name.strip().upper()
        if point not in allowed:
            raise PlayerError(f"Cannot measure at {name!r}. Choose from: {', '.join(allowed)}.")
        return point

    def _healthy_circuit_with(
        self, name: str, fault_type: FaultType, factor: float | None
    ) -> tuple[str, Circuit]:
        """Break one part of the healthy circuit, the way the player asked."""
        part = name.strip().upper()
        names = [each.name for each in self._healthy.parts]
        if part not in names:
            raise PlayerError(f"There is no part {name!r}. Choose from: {', '.join(names)}.")
        try:
            return part, add_fault(self._healthy, Fault(part, fault_type, factor))
        except ValueError as error:  # such as "Only a power supply can be missing"
            raise PlayerError(f"{part} cannot be {fault_type.value!r}. {error}.") from None


def start_round(seed: int, circuit_name: str | None = None) -> Round:
    """Pick a circuit, unless one is named, and hide a fault. The same seed repeats the round."""
    rng = Random(seed)
    circuit, faults = CIRCUITS[circuit_name or rng.choice(list(CIRCUITS))]
    return Round(circuit, rng.choice(faults), rng)


def _symptom(healthy: Meter, faulty: Meter) -> str:
    """Say in words what is wrong at OUT, like a customer would. No numbers, so it is only a hint."""
    normal, now = healthy.waveform("OUT"), faulty.waveform("OUT")
    found = []

    normal_level, level = normal["average_volts"], now["average_volts"]
    normal_size, size = normal["peak_to_peak_volts"], now["peak_to_peak_volts"]
    if abs(level - normal_level) > CLEAR_CHANGE * max(abs(normal_level), normal_size):
        if level == 0:
            found.append("OUT is at 0 V.")
        else:
            direction = "higher" if level > normal_level else "lower"
            found.append(f"The DC level at OUT is {direction} than it should be.")
    if abs(size - normal_size) > CLEAR_CHANGE * normal_size:
        if size == 0:
            found.append("There is no wave at OUT.")
        else:
            direction = "bigger" if size > normal_size else "smaller"
            found.append(f"The wave at OUT is {direction} than it should be.")
    return " ".join(found) or "OUT looks almost normal."
