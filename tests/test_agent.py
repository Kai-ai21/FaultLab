"""Tests the agent's main loop with fake AIs, so they are free and need no API key."""

import asyncio
import json
from random import Random

import pytest
from mcp import Client

from agent.fake_model import FakeModel
from agent.loop import LAST_TURN, START, USE_A_TOOL, play_round
from agent.model import Note, Reply, ToolCall, ToolResult
from agent.play import CIRCUITS as CIRCUIT_NAMES
from agent.play import play, play_many
from agent.trace import Trace, as_text, read_trace
from circuits.voltage_divider import VOLTAGE_DIVIDER
from faults.model import Fault, FaultType
from server.game import CIRCUITS, MEASUREMENT_LIMIT, Round
from server.mcp_server import create_server

R1_DOUBLED = Fault("R1", FaultType.WRONG_VALUE, 2)

LOOK = ToolCall("look", "get_schematic")
MEASURE = ToolCall("measure", "measure_resistance", {"a": "VIN", "b": "OUT"})
ANSWER = ToolCall(
    "answer",
    "submit_diagnosis",
    {"part": "R1", "fault_type": "wrong value", "reason": "R1 reads about 2 kohm"},
)


class ScriptedModel:
    """Gives these replies in order, then repeats the last one. Remembers all that it was sent."""

    name = "scripted"
    input_price, output_price = 1.0, 10.0  # US dollars for 1 million tokens

    def __init__(self, *replies):
        self.replies = replies
        self.seen = []

    async def reply(self, instructions, tools, messages):
        self.seen.append((instructions, tools, messages))
        reply = self.replies[min(len(self.seen), len(self.replies)) - 1]
        if isinstance(reply, BaseException):
            raise reply
        return reply


def calls(*tool_calls, text="") -> Reply:
    return Reply(text, tool_calls, input_tokens=100, output_tokens=10)


@pytest.fixture
def game():
    return Round(VOLTAGE_DIVIDER, R1_DOUBLED, Random(1))


@pytest.fixture
def trace(tmp_path):
    return Trace(tmp_path / "trace.jsonl")


def run(game, model, trace, **options):
    async def go():
        async with Client(create_server(game)) as client:
            return await play_round(client, model, trace, **options)

    return asyncio.run(go())


def results_in(messages) -> list[ToolResult]:
    return [message for message in messages if isinstance(message, ToolResult)]


def test_the_loop_runs_tools_until_the_ai_answers(game, trace):
    model = ScriptedModel(calls(LOOK), calls(MEASURE), calls(ANSWER))
    summary = run(game, model, trace)

    assert summary.answered and summary.turns == 3
    assert (summary.input_tokens, summary.output_tokens) == (300, 30)
    assert summary.usd == pytest.approx(300 * 1 / 1e6 + 30 * 10 / 1e6)
    assert game.score.right
    assert game.score.measurements_used == 1


def test_each_turn_the_ai_gets_the_whole_round_so_far(game, trace):
    first, second = calls(LOOK), calls(MEASURE)
    model = ScriptedModel(first, second, calls(ANSWER))
    run(game, model, trace)

    assert model.seen[0][2] == [START]
    last = model.seen[2][2]
    look, measure = results_in(last)
    assert last == [START, first, look, second, measure]
    assert (look.call_id, measure.call_id) == ("look", "measure")
    assert json.loads(measure.text)["ohms"] == pytest.approx(2_000, rel=0.06)


def test_the_turn_limit_stops_an_ai_that_never_answers(game, trace):
    model = ScriptedModel(calls(LOOK))
    summary = run(game, model, trace, max_turns=4)

    assert not summary.answered
    assert summary.turns == len(model.seen) == 4
    assert game.score is None
    warned = [LAST_TURN in messages for _, _, messages in model.seen]
    assert warned == [False, False, False, True]
    assert read_trace(trace.path)[-1]["ending"] == "out of turns"


def test_an_answer_on_the_last_turn_still_counts(game, trace):
    assert run(game, ScriptedModel(calls(LOOK), calls(ANSWER)), trace, max_turns=2).answered
    assert game.score.right


def test_a_limit_below_1_is_refused(game, trace):
    with pytest.RaisesGroup(ValueError, flatten_subgroups=True):  # MCP wraps errors in groups
        run(game, ScriptedModel(calls(ANSWER)), trace, max_turns=0)


def test_an_ai_that_only_talks_is_told_to_use_a_tool(game, trace):
    model = ScriptedModel(Reply("I think it is R1."), calls(ANSWER))
    assert run(game, model, trace).answered
    assert model.seen[1][2][-1] == USE_A_TOOL


def test_the_ai_can_fix_its_mistakes(game, trace):
    wrong_point = ToolCall("1", "measure_voltage", {"point": "NOWHERE"})
    no_such_part = ToolCall(
        "2", "submit_diagnosis", {"part": "R9", "fault_type": "open", "reason": ""}
    )
    no_such_tool = ToolCall("3", "open_the_answer", {})
    model = ScriptedModel(calls(wrong_point, no_such_part, no_such_tool), calls(ANSWER))

    assert run(game, model, trace).turns == 2  # the refused answer did not end the round
    errors = results_in(model.seen[1][2])
    assert len(errors) == 3 and all(error.is_error for error in errors)
    assert "Choose from: VIN, OUT" in errors[0].text
    assert game.score.right and game.measurements_used == 0


def test_the_ai_cannot_take_extra_measurements(game, trace):
    model = ScriptedModel(calls(*[MEASURE] * (MEASUREMENT_LIMIT + 1)), calls(ANSWER))
    run(game, model, trace)
    errors = [result.is_error for result in results_in(model.seen[1][2])]
    assert errors == [False] * MEASUREMENT_LIMIT + [True]
    assert game.score.measurements_used == MEASUREMENT_LIMIT


def test_nothing_runs_after_the_answer(game, trace):
    model = ScriptedModel(calls(ANSWER, MEASURE))
    assert run(game, model, trace).turns == 1
    assert game.measurements_used == 0


def test_the_trace_has_every_step_in_order(game, trace):
    model = ScriptedModel(
        calls(LOOK, text="First I look."), Reply("Hmm."), calls(MEASURE, ANSWER)
    )
    run(game, model, trace)
    steps = read_trace(trace.path)

    assert [step["step"] for step in steps] == [
        "start", "note", "ai", "tool", "ai", "note", "ai", "tool", "tool", "end",
    ]  # fmt: skip
    assert steps[0]["instructions"] == model.seen[0][0]
    assert steps[2]["text"] == "First I look."
    assert steps[7]["call"]["arguments"] == {"a": "VIN", "b": "OUT"}
    assert json.loads(steps[7]["result"]["text"])["ohms"] == pytest.approx(2_000, rel=0.06)
    assert steps[-1]["ending"] == "answered"
    assert steps[-1]["usd"] == pytest.approx(0.0004)

    story = as_text(steps)
    assert "AI: First I look." in story
    assert "measure_resistance(a='VIN', b='OUT')" in story


def test_if_the_ai_service_fails_the_trace_is_kept_without_the_error_message(game, trace):
    model = ScriptedModel(calls(MEASURE), ConnectionError("bad key: my-secret-key"))
    with pytest.RaisesGroup(ConnectionError, flatten_subgroups=True):
        run(game, model, trace)

    steps = read_trace(trace.path)
    assert [step["step"] for step in steps] == ["start", "note", "ai", "tool", "end"]
    assert steps[-1]["ending"] == "stopped by ConnectionError"
    assert "my-secret-key" not in trace.path.read_text()


def test_two_rounds_never_share_a_trace_file(trace):
    with pytest.raises(FileExistsError):
        Trace(trace.path)


@pytest.mark.parametrize("circuit", CIRCUITS)
def test_the_fake_ai_plays_a_full_round_against_the_real_server_program(circuit, tmp_path):
    summary, path = asyncio.run(play(FakeModel(), 7, circuit, tmp_path))
    assert summary.answered

    steps = read_trace(path)
    assert steps[0]["seed"] == 7 and steps[0]["circuit_option"] == circuit
    assert not any(step["result"]["is_error"] for step in steps if step["step"] == "tool")
    score = json.loads((tmp_path / "results-fake.jsonl").read_text())
    assert (score["seed"], score["circuit_option"]) == (7, circuit)
    assert score["answered"] and score["measurements_used"] == 1


def test_the_ai_gets_only_the_instructions_the_tools_and_the_tool_replies(tmp_path):
    """With the seed, someone could work out the fault. So the AI must not see that either."""
    seed = 8675309
    model = ScriptedModel(calls(LOOK, MEASURE), Reply("Hmm."), calls(ANSWER))
    _, path = asyncio.run(play(model, seed, "voltage_divider", tmp_path))

    sent = repr(model.seen)
    for secret in (str(seed), "hidden_", "results-", str(tmp_path), path.name):
        assert secret not in sent
    from_tools = [
        step["result"]["text"] for step in read_trace(path) if step["step"] == "tool"
    ]
    for _, _, messages in model.seen:
        for message in messages:
            assert (
                message in model.replies
                or (isinstance(message, Note) and message in (START, USE_A_TOOL))
                or message.text in from_tools
            )


def test_the_agent_knows_the_name_of_every_circuit():
    """It has its own list, because it may not import the server's."""
    assert CIRCUIT_NAMES == tuple(CIRCUITS)


def test_many_rounds_are_played_in_order_and_each_is_new(tmp_path, capsys):
    circuits = ["voltage_divider", "rc_low_pass"]
    asyncio.run(play_many(FakeModel(), 7, circuits, tmp_path, max_turns=20))

    lines = (tmp_path / "results-fake.jsonl").read_text().splitlines()
    scores = [json.loads(line) for line in lines]
    assert [(each["circuit_option"], each["seed"]) for each in scores] == [
        ("voltage_divider", 7),
        ("rc_low_pass", 8),
    ]
    assert "Round 2 of 2: rc_low_pass" in capsys.readouterr().out
