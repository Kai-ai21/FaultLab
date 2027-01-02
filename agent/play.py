"""Lets an AI play full rounds and saves them:

    python -m agent.play --circuit voltage_divider --seed 7
    python -m agent.play --model gemini-3.5-flash-lite --circuit all

Each round starts the MCP server as a separate program, because the server knows the hidden fault
and the agent must not. The two can only talk through MCP.

The scores are not shown here, because agent code never reads them. To see them, use
`python -m server.report`.
"""

import argparse
import asyncio
import secrets
import sys
from pathlib import Path

from mcp import Client, ConnectionClosedError, StdioServerParameters

from agent.chat_model import CHAT_MODELS, ChatModel
from agent.fake_model import FakeModel
from agent.loop import MAX_TURNS, RoundSummary, play_round
from agent.model import Model, ModelError
from agent.trace import Trace, as_text, read_trace

ROOT = Path(__file__).parent.parent

CIRCUITS = (
    "voltage_divider",
    "rc_low_pass",
    "bridge_rectifier",
    "common_emitter",
    "inverting_op_amp",
)

TOOL_SECONDS = 60  # a tool that takes longer than this is stuck


async def play(
    model: Model, seed: int, circuit: str | None, folder: Path, max_turns: int = MAX_TURNS
) -> tuple[RoundSummary, Path]:
    """Play one round. Returns how it went and the file with every step.

    The seed and the circuit option go only to the server and the trace. The AI never sees them.
    """
    # The same id is in the results file, so the steps and the score can be put together later.
    round_id = f"{model.name}-{seed}-{secrets.token_hex(3)}"
    trace = Trace(folder / f"{round_id}.jsonl")
    trace.save("round", round_id=round_id, seed=seed, circuit_option=circuit)

    # Each model has its own results file, so fake rounds never mix with real ones.
    results = folder / f"results-{model.name}.jsonl"
    command = ["-m", "server.mcp_server", "--seed", str(seed), "--results", str(results.resolve())]
    command += ["--round-id", round_id]
    if circuit:
        command += ["--circuit", circuit]
    server = StdioServerParameters(command=sys.executable, args=command, cwd=ROOT)

    async with Client(server, read_timeout_seconds=TOOL_SECONDS) as client:
        summary = await play_round(client, model, trace, max_turns)
    return summary, trace.path


async def play_many(
    model: Model, seed: int, circuits: list[str | None], folder: Path, max_turns: int
):
    """Play the rounds one after another. Each finished round is saved before the next starts."""
    for number, circuit in enumerate(circuits):
        print(f"\n=== Round {number + 1} of {len(circuits)}: {circuit or 'random circuit'} ===")
        _, path = await play(model, seed + number, circuit, folder, max_turns)
        print(as_text(read_trace(path)))
        print(f"Every step is saved in {path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Let an AI play FaultLab rounds.")
    parser.add_argument("--model", choices=["fake", *CHAT_MODELS], default="fake")
    parser.add_argument("--circuit", choices=["all", *CIRCUITS], help="default: a random circuit")
    parser.add_argument("--rounds", type=int, default=1, help="rounds to play on each circuit")
    parser.add_argument("--seed", type=int, help="repeats the same rounds. Default: new rounds")
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS)
    parser.add_argument("--folder", type=Path, default=ROOT / "rounds", help="where to save")
    options = parser.parse_args()
    if options.max_turns < 1:
        parser.error("--max-turns must be at least 1")
    if options.rounds < 1:
        parser.error("--rounds must be at least 1")

    seed = secrets.randbelow(2**32) if options.seed is None else options.seed
    circuits = list(CIRCUITS) if options.circuit == "all" else [options.circuit]
    circuits *= options.rounds
    try:
        model = FakeModel() if options.model == "fake" else ChatModel(options.model)
        asyncio.run(play_many(model, seed, circuits, options.folder, options.max_turns))
    except* ConnectionClosedError:
        sys.exit("The game server stopped. Its own message is above.")
    except* ModelError as errors:
        sys.exit(f"\nStopped. {_first(errors)}")
    print(f"\nSee the scores: python -m server.report --model {options.model}")


def _first(error: BaseException) -> BaseException:
    """MCP wraps errors in groups. Find the real one inside."""
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error


if __name__ == "__main__":
    main()
