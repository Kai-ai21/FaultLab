"""Tests the connection to real AIs with a pretend AI company, so they are free and offline."""

import asyncio
import json

import httpx2
import pytest
from openai import AsyncOpenAI

from agent.chat_model import CHAT_MODELS, ChatModel
from agent.model import ModelError
from agent.play import play
from agent.trace import read_trace
from server.report import load_rounds

GEMINI = "gemini-3.5-flash-lite"
SECRET_KEY = "my-secret-key"


class PretendCompany:
    """Answers each call with the next reply, and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(json.loads(request.content))
        status, body = self.replies.pop(0)
        return httpx2.Response(status, json=body)


@pytest.fixture
def connect(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET_KEY)

    def make(company, name=GEMINI) -> ChatModel:
        transport = httpx2.MockTransport(company.answer)
        client = AsyncOpenAI(
            api_key=SECRET_KEY,
            base_url="https://ai.test/",
            http_client=httpx2.AsyncClient(transport=transport),
            max_retries=0,
        )
        return ChatModel(name, client)

    return make


def says(text=None, *calls, usage=(1000, 20, 1100)):
    """One reply in the real format. Each call is (id, tool, arguments as JSON text)."""
    message = {"role": "assistant", "content": text}
    if calls:
        message["tool_calls"] = [
            {
                "id": id_,
                "type": "function",
                "function": {"name": tool, "arguments": arguments},
                "extra_content": {"google": {"thought_signature": f"signature-{id_}"}},
            }
            for id_, tool, arguments in calls
        ]
    prompt, completion, total = usage
    return 200, {
        "id": "1",
        "object": "chat.completion",
        "created": 1,
        "model": "pretend",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
        },
    }


ANSWER = ("z", "submit_diagnosis", '{"part": "R1", "fault_type": "open", "reason": "test"}')


def play_one(model, folder):
    return asyncio.run(play(model, 7, "voltage_divider", folder))


def test_a_full_round_with_the_real_server(connect, tmp_path):
    company = PretendCompany(
        says("First I look.", ("a", "get_schematic", "{}")),
        says(None, ("b", "measure_voltage", '{"point": "OUT"}'), ("c", "get_schematic", "")),
        says("It is R1.", ANSWER),
    )
    summary, path = play_one(connect(company), tmp_path)

    assert summary.answered and summary.turns == 3
    last = company.sent[-1]["messages"]
    assert [message["role"] for message in last] == [
        "system", "user", "assistant", "tool", "assistant", "tool", "tool",
    ]  # fmt: skip
    assert [message["tool_call_id"] for message in last if message["role"] == "tool"] == [
        "a", "b", "c",
    ]  # fmt: skip
    assert json.loads(last[5]["content"])["point"] == "OUT"
    # Google refuses the next turn if its signature does not come back.
    assert last[2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "signature-a"
    assert SECRET_KEY not in path.read_text()


def test_thinking_tokens_are_part_of_the_cost(connect, tmp_path):
    """Here 20 tokens are the visible answer and 80 more are thinking, which also costs money."""
    company = PretendCompany(says("It is R1.", ANSWER, usage=(1000, 20, 1100)))
    summary, _ = play_one(connect(company), tmp_path)
    assert (summary.input_tokens, summary.output_tokens) == (1000, 100)
    assert summary.usd == pytest.approx((1000 * 0.30 + 100 * 2.50) / 1e6)

    (saved,) = load_rounds(tmp_path, GEMINI)
    assert saved["usd"] == pytest.approx(summary.usd)
    assert saved["tokens"] == 1100


def test_tools_are_described_with_only_basic_json_schema(connect, tmp_path):
    company = PretendCompany(says(None, ANSWER))
    play_one(connect(company), tmp_path)

    tools = {tool["function"]["name"]: tool["function"] for tool in company.sent[0]["tools"]}
    assert len(tools) == 6
    assert all(tool["description"] for tool in tools.values())
    text = json.dumps(tools)
    for hard_word in ("$ref", "$defs", "anyOf", '"null"'):
        assert hard_word not in text
    guess = tools["simulate_guess"]["parameters"]
    assert guess["properties"]["fault_type"]["enum"] == ["open", "short", "wrong value", "missing"]
    assert guess["properties"]["wrong_value"]["enum"] == ["double", "half"]
    assert guess["required"] == ["part", "fault_type"]
    assert "parameters" not in tools["get_schematic"]  # it has none


def test_broken_arguments_come_back_as_an_error_the_ai_can_fix(connect, tmp_path):
    company = PretendCompany(
        says(None, ("a", "measure_voltage", '{"point": ')),
        says(None, ("b", "measure_voltage", '["OUT"]')),
        says(None, ANSWER),
    )
    summary, path = play_one(connect(company), tmp_path)
    assert summary.answered
    tools = [step for step in read_trace(path) if step["step"] == "tool"]
    assert [step["result"]["is_error"] for step in tools] == [True, True, False]


def test_an_empty_reply_is_not_sent_back(connect, tmp_path):
    company = PretendCompany(says(None), (200, {**says()[1], "choices": []}), says(None, ANSWER))
    summary, _ = play_one(connect(company), tmp_path)
    assert summary.turns == 3 and summary.input_tokens == 3000
    roles = [message["role"] for message in company.sent[-1]["messages"]]
    assert roles == ["system", "user", "user", "user"]


def test_thinking_that_groq_sends_on_its_own_is_saved(connect, tmp_path):
    status, body = says(None, ANSWER)
    body["choices"][0]["message"]["reasoning"] = "OUT is at 0 V, so R1 may be open."
    _, path = play_one(connect(PretendCompany((status, body)), "gpt-oss-120b"), tmp_path)
    (turn,) = [step for step in read_trace(path) if step["step"] == "ai"]
    assert turn["text"] == "OUT is at 0 V, so R1 may be open."


def test_a_broken_tool_call_refused_by_groq_costs_the_ai_a_turn(connect, tmp_path):
    refused = (400, {"error": {"message": "Bad tool call", "failed_generation": "{oops"}})
    company = PretendCompany(refused, says(None, ANSWER))
    summary, _ = play_one(connect(company, "gpt-oss-120b"), tmp_path)
    assert summary.answered and summary.turns == 2
    assert company.sent[0]["model"] == "openai/gpt-oss-120b"
    assert company.sent[1]["messages"][-1]["role"] == "user"  # told to use a tool


@pytest.mark.parametrize(
    "status, text",
    [
        (400, "refused the call (400)"),
        (401, "Check GEMINI_API_KEY"),
        (403, "Check GEMINI_API_KEY"),
        (429, "reached a limit"),
        (500, "refused the call (500)"),
    ],
)
def test_a_failed_call_stops_the_round_and_never_shows_the_key(connect, tmp_path, status, text):
    company = PretendCompany((status, {"error": {"message": f"bad key {SECRET_KEY}"}}))
    with pytest.RaisesGroup(ModelError, flatten_subgroups=True) as caught:
        play_one(connect(company), tmp_path)

    error = caught.value
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    assert text in str(error)
    assert SECRET_KEY not in str(error)
    assert error.__cause__ is None and error.__suppress_context__
    (path,) = tmp_path.glob(f"{GEMINI}-*.jsonl")
    assert read_trace(path)[-1]["ending"] == "stopped by ModelError"
    assert SECRET_KEY not in path.read_text()


@pytest.mark.parametrize("name", CHAT_MODELS)
def test_without_a_key_it_says_which_one_is_missing(monkeypatch, name):
    key_name = CHAT_MODELS[name].company.key_name
    monkeypatch.delenv(key_name, raising=False)
    with pytest.raises(ModelError, match=key_name):
        ChatModel(name)
