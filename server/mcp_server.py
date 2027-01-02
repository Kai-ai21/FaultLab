"""Gives a player the 6 tools through MCP, the standard way to connect tools to an AI.

Each run of this program is one round:

    python -m server.mcp_server --circuit voltage_divider --seed 7

This program knows the hidden fault, so it is in server/, not in agent/. The agent starts it as
a separate program and can only send it tool calls. It never imports this file.

The score goes to a results file for us to read. The AI is never told its score.
"""

import argparse
import json
import secrets
from pathlib import Path
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from faults.model import FaultType
from server.game import CIRCUITS, MEASUREMENT_LIMIT, PlayerError, Round, start_round

INSTRUCTIONS = (
    "A circuit has one hidden fault. Find it with as few measurements as you can. Start with "
    "get_schematic. When you are sure, call submit_diagnosis once. It ends the round."
)


def create_server(game: Round) -> MCPServer:
    """Wrap one round in MCP tools. The AI reads each tool's docstring to learn how to use it."""
    server = MCPServer("FaultLab", instructions=INSTRUCTIONS)

    def play(action, *args) -> dict:
        try:
            return action(*args)
        except PlayerError as error:
            # ToolError is the only error whose message MCP shows to the AI. For any other
            # error it says only that the tool failed, so a crash cannot leak the fault.
            raise ToolError(str(error)) from None

    @server.tool()
    def get_schematic() -> dict[str, Any]:
        """Show the healthy circuit, its test points, what is wrong at OUT, and the rules. Free."""
        return play(game.get_schematic)

    @server.tool()
    def measure_voltage(point: str) -> dict[str, Any]:
        """Measure the DC voltage at a test point against GND. Uses 1 measurement.

        If there is a wave at that point, this is its average.
        """
        return play(game.measure_voltage, point)

    @server.tool()
    def measure_waveform(point: str) -> dict[str, Any]:
        """Look at a test point with a scope, against GND. Uses 1 measurement.

        Returns the average, lowest and highest voltage, the full height (peak to peak) and the
        frequency. one_input_cycle_volts shows the shape: 20 readings in equal steps over one
        cycle of the input signal, starting when the input crosses its middle on the way up.
        For a flat line, frequency_hz is null and there is no shape.
        """
        return play(game.measure_waveform, point)

    @server.tool()
    def measure_resistance(a: str, b: str) -> dict[str, Any]:
        """Measure the resistance between two points with the power off. Uses 1 measurement.

        The red lead goes on a and the black lead on b. Both can be a test point or GND. Every
        power supply and input signal is unplugged, but all other parts stay in the circuit, so
        you measure every path between the two points together. "OL" means more than 20 Mohm.
        A good capacitor reads "OL". The meter uses only 0.1 V, so a good diode reads very high.
        """
        return play(game.measure_resistance, a, b)

    @server.tool()
    def simulate_guess(
        part: str,
        fault_type: FaultType,
        wrong_value: Literal["double", "half"] | None = None,
    ) -> dict[str, Any]:
        """Show every reading the circuit would give if your guess were the fault. Free.

        Compare it with your own measurements. It uses the printed part values, so expect small
        differences. It never says if the guess is right. Set wrong_value only when fault_type
        is "wrong value".
        """
        return play(game.simulate_guess, part, fault_type, wrong_value)

    @server.tool()
    def submit_diagnosis(part: str, fault_type: FaultType, reason: str) -> dict[str, Any]:
        """Give your final answer: the faulty part, its fault type and your evidence.

        You can do this once. It ends the round.
        """
        return play(game.submit_diagnosis, part, fault_type, reason)

    return server


def result(game: Round, seed: int, circuit_name: str | None, round_id: str | None) -> dict:
    """One line for the results file. A round that ended with no answer counts as not right."""
    hidden, score = game.hidden_fault, game.score
    return {
        "round_id": round_id,
        "seed": seed,
        "circuit_option": circuit_name,  # needed with the seed to repeat the round
        "circuit": game.get_schematic()["circuit"],
        "hidden_part": hidden.part,
        "hidden_fault_type": hidden.type.value,
        "hidden_factor": hidden.factor,
        "answered": score is not None,
        "right": score is not None and score.right,
        "answer_part": score.part if score else None,
        "answer_fault_type": score.fault_type.value if score else None,
        "reason": score.reason if score else None,
        "measurements_used": game.measurements_used,
        "measurement_limit": MEASUREMENT_LIMIT,
    }


def main():
    parser = argparse.ArgumentParser(description="Play one FaultLab round through MCP.")
    parser.add_argument("--circuit", choices=CIRCUITS, help="default: a random circuit")
    parser.add_argument("--seed", type=int, help="repeats a round. Default: a new round")
    parser.add_argument("--results", type=Path, default=Path("results.jsonl"))
    parser.add_argument("--round-id", help="a name for this round in the results file")
    options = parser.parse_args()

    seed = secrets.randbelow(2**32) if options.seed is None else options.seed
    game = start_round(seed, options.circuit)
    try:
        create_server(game).run()  # talks over stdin and stdout until the player disconnects
    finally:
        with options.results.open("a") as file:
            line = result(game, seed, options.circuit, options.round_id)
            file.write(json.dumps(line) + "\n")


if __name__ == "__main__":
    main()
