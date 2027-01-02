"""Tests that the 6 MCP tools never show a player the hidden fault.

The tests talk to the tools the way an AI does, through an MCP client.
"""

import ast
import asyncio
import json
import sys
from pathlib import Path
from random import Random

import pytest
from mcp import Client, StdioServerParameters

import server.meter
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType
from server.game import CIRCUITS, MEASUREMENT_LIMIT, Round
from server.mcp_server import create_server
from simulator.ngspice import SimulationError

ROOT = Path(__file__).parent.parent

MEASURING_TOOLS = {"measure_voltage", "measure_waveform", "measure_resistance"}
FREE_TOOLS = {"get_schematic", "simulate_guess", "submit_diagnosis"}

# Every name a measurement may send back. A new one must be checked here first.
MEASUREMENT_KEYS = {
    "point", "red", "black", "ohms", "dc_volts", "average_volts", "lowest_volts",
    "highest_volts", "peak_to_peak_volts", "frequency_hz", "one_input_cycle_volts",
    "measurements_left",
}  # fmt: skip

# Calls that must fail. What they say may depend on the circuit, never on the fault.
MISTAKES = [
    ("measure_voltage", {"point": "NOWHERE"}),
    ("measure_waveform", {"point": "D9"}),
    ("measure_resistance", {"a": "OUT", "b": "OUT"}),
    ("measure_resistance", {"a": "OUT"}),
    ("simulate_guess", {"part": "X1", "fault_type": "open"}),
    ("simulate_guess", {"part": "V1", "fault_type": "open"}),
    ("simulate_guess", {"part": "V1", "fault_type": "broken"}),
    ("submit_diagnosis", {"part": "X1", "fault_type": "open", "reason": ""}),
    ("no_such_tool", {}),
]


def call_all(game: Round, calls: list) -> list:
    """Make these calls through MCP. Return everything that the AI would receive."""

    async def play():
        async with Client(create_server(game)) as client:
            return [await client.call_tool(name, arguments) for name, arguments in calls]

    return [result.model_dump(mode="json") for result in asyncio.run(play())]


def rounds(name: str) -> list[Round]:
    """One round for each fault in this circuit. The healthy parts are the same in all of them."""
    circuit, faults = CIRCUITS[name]
    return [Round(circuit, fault, Random(1)) for fault in faults]


def all_equal(items: list) -> bool:
    return all(item == items[0] for item in items)


def test_there_are_exactly_6_tools():
    async def names():
        async with Client(create_server(rounds("voltage_divider")[0])) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    assert asyncio.run(names()) == MEASURING_TOOLS | FREE_TOOLS


@pytest.mark.parametrize("name", CIRCUITS)
def test_only_the_symptom_in_the_schematic_depends_on_the_fault(name):
    schematics = []
    for game in rounds(name):
        schematic = call_all(game, [("get_schematic", {})])[0]["structured_content"]
        symptom = schematic.pop("symptom")
        assert not any(digit in symptom for digit in "123456789")
        schematics.append(schematic)
    assert all_equal(schematics)


@pytest.mark.parametrize("name", CIRCUITS)
def test_mistakes_say_the_same_whatever_the_fault_is(name):
    replies = [call_all(game, MISTAKES) for game in rounds(name)]
    assert all(reply["is_error"] for reply in replies[0])
    assert all_equal(replies)


@pytest.mark.parametrize("name", CIRCUITS)
def test_a_guess_gives_the_same_readings_if_it_is_right_or_wrong(name):
    fault = CIRCUITS[name][1][0]  # right in the first round, wrong in all the others
    guess = [("simulate_guess", {"part": fault.part, "fault_type": fault.type.value})]
    replies = [call_all(game, guess) for game in rounds(name)]
    assert not replies[0][0]["is_error"]
    assert all_equal(replies)


@pytest.mark.parametrize("name", CIRCUITS)
def test_submitting_says_the_same_if_the_answer_is_right_or_wrong(name):
    fault = CIRCUITS[name][1][0]
    answer = {"part": fault.part, "fault_type": fault.type.value, "reason": "my evidence"}
    games = rounds(name)
    replies = [call_all(game, [("submit_diagnosis", answer)]) for game in games]
    assert {game.score.right for game in games} == {True, False}
    assert all_equal(replies)


@pytest.mark.parametrize("name", CIRCUITS)
def test_measurements_hold_only_rounded_readings(name):
    points = CIRCUITS[name][0].test_points
    calls = [(tool, {"point": point}) for point in points for tool in
             ("measure_voltage", "measure_waveform")]  # fmt: skip
    calls += [("measure_resistance", {"a": point, "b": "GND"}) for point in points]

    for fault in CIRCUITS[name][1]:
        game = Round(CIRCUITS[name][0], fault, Random(1))
        replies = []
        for start in range(0, len(calls), MEASUREMENT_LIMIT):
            game.measurements_used = 0  # this test needs more readings than a player gets
            replies += call_all(game, calls[start : start + MEASUREMENT_LIMIT])
        for reply in replies:
            reading = reply["structured_content"]
            assert set(reading) <= MEASUREMENT_KEYS
            for key, value in reading.items():
                for number in value if isinstance(value, list) else [value]:
                    if isinstance(number, float):
                        assert number == float(f"{number:.3g}"), "more than 3 digits"
                        assert str(number) != "-0.0"
                        if key.endswith("volts"):
                            assert number == round(number, 3), "finer than 1 mV"


def test_two_faults_that_both_give_0_volts_read_exactly_the_same():
    """ngspice sees 20 and 12 microvolts here. Showing them would give the answer away."""
    calls = [("measure_voltage", {"point": "OUT"}), ("measure_waveform", {"point": "OUT"})]
    faults = Fault("R1", FaultType.OPEN), Fault("RL", FaultType.SHORT)
    replies = [call_all(Round(VOLTAGE_DIVIDER, fault, Random(1)), calls) for fault in faults]
    assert replies[0][0]["structured_content"]["dc_volts"] == 0
    assert all_equal(replies)


@pytest.mark.parametrize("error", [SimulationError("R1 is 1e9"), ValueError("R1 is 1e9")])
def test_a_crash_shows_nothing_and_uses_no_measurement(monkeypatch, error):
    def crash(*_):
        raise error

    game = rounds("voltage_divider")[0]
    monkeypatch.setattr(server.meter, "resistance", crash)
    reply = call_all(game, [("measure_resistance", {"a": "VIN", "b": "OUT"})])[0]
    assert reply["is_error"]
    assert "R1" not in json.dumps(reply)
    assert "1e9" not in json.dumps(reply)
    assert game.measurements_used == 0


def test_agent_code_never_imports_the_server_side():
    """The agent may only reach the tools through MCP."""
    for file in (ROOT / "agent").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.Import):
                modules = [name.name for name in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            for module in modules:
                assert module.split(".")[0] not in {"faults", "simulator", "server"}, file


def test_a_full_round_in_a_separate_program(tmp_path):
    """The way the agent will really play: start the server, call tools, submit, leave."""
    results = tmp_path / "results.jsonl"
    command = ["-m", "server.mcp_server", "--circuit", "voltage_divider", "--seed", "7"]
    program = StdioServerParameters(
        command=sys.executable, args=[*command, "--results", str(results)], cwd=ROOT
    )

    async def play(calls):
        async with Client(program) as client:
            return [await client.call_tool(name, arguments) for name, arguments in calls]

    measure = ("measure_resistance", {"a": "VIN", "b": "OUT"})
    answer = {"part": "R1", "fault_type": "wrong value", "reason": "R1 reads about 2 kohm"}
    replies = asyncio.run(play([measure, ("submit_diagnosis", answer)]))
    asyncio.run(play([measure]))  # leaves without an answer

    assert not any(reply.is_error for reply in replies)
    assert replies[0].structured_content["ohms"] == pytest.approx(2_000, rel=0.06)
    finished, unfinished = map(json.loads, results.read_text().splitlines())
    assert finished["right"] and finished["answered"]
    assert finished["measurements_used"] == 1
    assert finished["hidden_part"] == "R1"
    assert not unfinished["right"] and not unfinished["answered"]
