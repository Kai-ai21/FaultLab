"""Plays one full round and prints it:

    python -m agent.play --circuit voltage_divider --seed 7

This starts the MCP server as a separate program, because the server knows the hidden fault and
the agent must not. The two can only talk through MCP.
"""

import argparse
import asyncio
import secrets
import sys
from pathlib import Path

from mcp import Client, ConnectionClosedError, StdioServerParameters

from agent.fake_model import FakeModel
from agent.loop import MAX_TURNS, RoundSummary, play_round
from agent.model import Model
from agent.trace import Trace, as_text, read_trace

ROOT = Path(__file__).parent.parent

# Real AIs will be added here.
MODELS = {"fake": FakeModel}

TOOL_SECONDS = 60  # a tool that takes longer than this is stuck


async def play(
    model: Model, seed: int, circuit: str | None, folder: Path, max_turns: int = MAX_TURNS
) -> tuple[RoundSummary, Path]:
    """Play one round. Returns how it went and the file with every step.

    The seed and the circuit option go only to the server and the trace. The AI never sees them.
    """
    trace = Trace(folder / f"{model.name}-{seed}-{secrets.token_hex(3)}.jsonl")
    trace.save("round", seed=seed, circuit_option=circuit)  # finds its score in the results file

    # Each model has its own results file, so fake rounds never mix with real ones.
    results = folder / f"results-{model.name}.jsonl"
    command = ["-m", "server.mcp_server", "--seed", str(seed), "--results", str(results.resolve())]
    if circuit:
        command += ["--circuit", circuit]
    server = StdioServerParameters(command=sys.executable, args=command, cwd=ROOT)

    async with Client(server, read_timeout_seconds=TOOL_SECONDS) as client:
        summary = await play_round(client, model, trace, max_turns)
    return summary, trace.path


def main():
    parser = argparse.ArgumentParser(description="Let an AI play one FaultLab round.")
    parser.add_argument("--model", choices=MODELS, default="fake")
    parser.add_argument("--circuit", help="default: a random circuit")
    parser.add_argument("--seed", type=int, help="repeats a round. Default: a new round")
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS)
    parser.add_argument("--folder", type=Path, default=ROOT / "rounds", help="where to save")
    options = parser.parse_args()
    if options.max_turns < 1:
        parser.error("--max-turns must be at least 1")

    seed = secrets.randbelow(2**32) if options.seed is None else options.seed
    model = MODELS[options.model]()
    try:
        _, path = asyncio.run(
            play(model, seed, options.circuit, options.folder, options.max_turns)
        )
    except* ConnectionClosedError:
        sys.exit("The game server stopped. Its own message is above.")
    print(as_text(read_trace(path)))
    print(f"\nEvery step is saved in {path}")


if __name__ == "__main__":
    main()
