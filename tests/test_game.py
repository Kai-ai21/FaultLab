"""Tests the game: counting measurements, the symptom, and scoring."""

from concurrent.futures import ThreadPoolExecutor
from random import Random

import pytest

from circuits.rc_low_pass import RC_LOW_PASS
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType, add_fault
from server.game import CIRCUITS, MEASUREMENT_LIMIT, PlayerError, Round, start_round
from server.meter import Meter
from server.scoring import is_right, looks_the_same

OPEN, SHORT, WRONG = FaultType.OPEN, FaultType.SHORT, FaultType.WRONG_VALUE
R1_OPEN = Fault("R1", OPEN)
RL_SHORT = Fault("RL", SHORT)

EVERY_ROUND = [(name, fault) for name, (_, faults) in CIRCUITS.items() for fault in faults]


def new_round(fault: Fault = R1_OPEN, circuit=VOLTAGE_DIVIDER, seed: int = 1) -> Round:
    return Round(circuit, fault, Random(seed))


def every_guess(circuit):
    """Every single fault that the rules allow in this circuit."""
    for part in circuit.parts:
        for fault_type in FaultType:
            for factor in (2, 0.5) if fault_type is WRONG else (None,):
                fault = Fault(part.name, fault_type, factor)
                try:
                    add_fault(circuit, fault)
                except ValueError:
                    continue
                yield fault


def test_same_seed_gives_the_same_round():
    first, again = start_round(42), start_round(42)
    assert first.hidden_fault == again.hidden_fault
    assert first.get_schematic() == again.get_schematic()
    assert first.measure_voltage("OUT") == again.measure_voltage("OUT")


def test_random_rounds_reach_every_circuit_and_named_rounds_stay_in_one():
    circuits = {start_round(seed).get_schematic()["circuit"] for seed in range(40)}
    assert circuits == {circuit.name for circuit, _ in CIRCUITS.values()}
    for seed in range(5):
        game = start_round(seed, "rc_low_pass")
        assert game.get_schematic()["circuit"] == RC_LOW_PASS.name


def test_schematic_shows_the_printed_values_not_the_real_ones():
    parts = {part["name"]: part for part in new_round().get_schematic()["parts"]}
    assert parts["R1"] == {
        "name": "R1",
        "kind": "resistor",
        "value": "1 kohm",
        "joined_to": {"leg_1": "VIN", "leg_2": "OUT"},
    }
    assert parts["V1"]["value"] == "12 V DC"
    assert parts["V1"]["joined_to"] == {"plus": "VIN", "minus": "GND"}


def test_every_measurement_counts_and_then_they_run_out():
    game = new_round()
    game.measure_voltage("OUT")
    game.measure_waveform("OUT")
    game.measure_resistance("VIN", "OUT")
    game.measure_voltage("OUT")
    last = game.measure_voltage("OUT")
    assert last["measurements_left"] == 0
    for measure in (
        lambda: game.measure_voltage("OUT"),
        lambda: game.measure_waveform("OUT"),
        lambda: game.measure_resistance("VIN", "OUT"),
    ):
        with pytest.raises(PlayerError, match="no measurements left"):
            measure()
    assert game.measurements_used == MEASUREMENT_LIMIT


def test_free_tools_and_mistakes_use_no_measurement():
    game = new_round()
    game.get_schematic()
    game.simulate_guess("R1", OPEN)
    for mistake in (
        lambda: game.measure_voltage("BASE"),
        lambda: game.measure_voltage("GND"),
        lambda: game.measure_resistance("OUT", "out"),
        lambda: game.simulate_guess("R9", OPEN),
        lambda: game.simulate_guess("R1", WRONG),  # double or half?
        lambda: game.simulate_guess("R1", OPEN, "double"),
        lambda: game.simulate_guess("V1", OPEN),
        lambda: game.submit_diagnosis("R1", FaultType.MISSING, "a guess"),
    ):
        with pytest.raises(PlayerError):
            mistake()
    assert game.measurements_used == 0
    assert game.score is None  # a mistake in submit_diagnosis does not end the round


def test_calls_at_the_same_moment_cannot_pass_the_limit():
    game = new_round()

    def measure(_):
        try:
            return game.measure_resistance("VIN", "OUT")
        except PlayerError:
            return None

    with ThreadPoolExecutor(10) as pool:
        readings = list(pool.map(measure, range(10)))
    assert sum(reading is not None for reading in readings) == MEASUREMENT_LIMIT


def test_submitting_ends_the_round():
    game = new_round()
    game.measure_voltage("OUT")
    game.submit_diagnosis("r1", OPEN, "VIN to OUT reads OL")
    assert game.score.right
    assert game.score.measurements_used == 1
    for action in (
        lambda: game.measure_voltage("OUT"),
        lambda: game.simulate_guess("R1", OPEN),
        lambda: game.submit_diagnosis("R2", OPEN, "I changed my mind"),
    ):
        with pytest.raises(PlayerError, match="round is over"):
            action()


@pytest.mark.parametrize("name, fault", EVERY_ROUND, ids=str)
def test_every_fault_starts_a_round_with_a_clear_symptom(name, fault):
    for seed in range(3):
        symptom = new_round(fault, CIRCUITS[name][0], seed).get_schematic()["symptom"]
        assert "OUT" in symptom
        assert "almost normal" not in symptom


@pytest.mark.parametrize("name, fault", EVERY_ROUND, ids=str)
def test_the_hidden_part_and_type_are_right(name, fault):
    assert is_right(CIRCUITS[name][0], fault, fault.part, fault.type)


@pytest.mark.parametrize(
    "hidden, part, fault_type, right",
    [
        (RL_SHORT, "R2", SHORT, True),  # R2 and RL are side by side, so nothing separates them
        (RL_SHORT, "R1", OPEN, False),  # also 0 V at OUT, but the ohmmeter separates them
        (RL_SHORT, "RL", OPEN, False),
        (R1_OPEN, "R1", WRONG, False),
        (Fault("R2", WRONG, 2), "R2", WRONG, True),  # double or half is not asked
        (Fault("R2", WRONG, 2), "RL", WRONG, False),
    ],
)
def test_scoring_in_circuit_1(hidden, part, fault_type, right):
    assert is_right(VOLTAGE_DIVIDER, hidden, part, fault_type) is right


def test_resistance_separates_a_wrong_resistor_from_a_wrong_capacitor():
    """In circuit 2 both give the same wave at OUT, so only the ohmmeter can tell."""
    assert not is_right(RC_LOW_PASS, Fault("R1", WRONG, 2), "C1", WRONG)


def test_only_one_pair_of_faults_can_never_be_told_apart():
    """If a new circuit or fault adds a pair, this test shows it."""
    pairs = [
        (name, fault, guess)
        for name, fault in EVERY_ROUND
        for guess in every_guess(CIRCUITS[name][0])
        if guess != fault and looks_the_same(CIRCUITS[name][0], fault, guess)
    ]
    assert pairs == [("voltage_divider", RL_SHORT, Fault("R2", SHORT))]


# For each circuit, measurements that are enough to name any of its faults
ENOUGH = {
    "voltage_divider": [("ohms", "VIN", "OUT"), ("ohms", "OUT", "GND")],
    "rc_low_pass": [("ohms", "VIN", "OUT"), ("waveform", "OUT")],
    "bridge_rectifier": [("waveform", "AC1"), ("waveform", "AC2"), ("waveform", "OUT")],
    "common_emitter": [("voltage", "BASE"), ("voltage", "EMITTER"), ("waveform", "OUT")],
    "inverting_op_amp": [("ohms", "VIN", "MINUS"), ("waveform", "OUT")],
}


@pytest.mark.parametrize("name", CIRCUITS)
def test_the_limit_is_enough_to_name_every_fault(name):
    """Every two faults must differ by more than 10% in at least one of these readings."""
    circuit, faults = CIRCUITS[name]
    assert len(ENOUGH[name]) <= MEASUREMENT_LIMIT

    def readings(fault):
        meter = Meter(add_fault(circuit, fault))
        found = []
        for tool, *points in ENOUGH[name]:
            reading = getattr(meter, tool)(*points)
            if isinstance(reading, dict):
                del reading["one_input_cycle_volts"]
                found.extend(reading.values())
            else:
                found.append(reading)
        return found

    def differ(first, second):
        if isinstance(first, float) and isinstance(second, float):
            return abs(first - second) > 0.1 * max(abs(first), abs(second))
        return first != second

    seen = [readings(fault) for fault in faults]
    for i, first in enumerate(seen):
        for second in seen[:i]:
            assert any(differ(*pair) for pair in zip(first, second))
