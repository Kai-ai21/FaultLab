"""Shows the score, measurements and cost of every round an AI has played:

    python -m server.report --model gemini-3.5-flash-lite

It is in server/, not in agent/, because the results hold the answers. Only people read it.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
ROW = "{:<41} {:<10} {:<18} {:>8} {:>6} {:>8} {:>9}"


def load_rounds(folder: Path, model: str) -> list[dict]:
    """Every round of this AI: its score, together with how the round ended and its cost."""
    results = folder / f"results-{model}.jsonl"
    if not results.exists():
        return []
    rounds = []
    for score in _lines(results):
        steps = folder / f"{score.get('round_id')}.jsonl"
        end = _lines(steps)[-1] if steps.exists() else {}
        rounds.append({**score, "ending": end.get("ending", "unknown"), **_cost(end)})
    return rounds


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _cost(end: dict) -> dict:
    tokens = end.get("input_tokens", 0) + end.get("output_tokens", 0)
    return {"turns": end.get("turns", 0), "tokens": tokens, "usd": end.get("usd", 0.0)}


def outcome(round_: dict) -> str:
    """If our program or the AI company failed, the AI did not get a fair try. So that round is
    "stopped", not "wrong"."""
    if round_["right"]:
        return "right"
    if round_["answered"]:
        return "wrong"
    return "no answer" if round_["ending"] == "out of turns" else "stopped"


def as_report(model: str, rounds: list[dict]) -> str:
    if not rounds:
        return f"{model} has not played any rounds yet."
    lines = [
        ROW.format("Circuit", "Score", "Hidden fault", "Measured", "Turns", "Tokens", "USD"),
        *(
            ROW.format(
                each["circuit"],
                outcome(each),
                f"{each['hidden_part']} {each['hidden_fault_type']}",
                f"{each['measurements_used']} of {each['measurement_limit']}",
                each["turns"],
                each["tokens"],
                f"{each['usd']:.4f}",
            )
            for each in rounds
        ),
        "",
    ]
    fair = [each for each in rounds if outcome(each) != "stopped"]
    if fair:
        right = sum(each["right"] for each in fair)
        measured = sum(each["measurements_used"] for each in fair) / len(fair)
        usd = sum(each["usd"] for each in fair) / len(fair)
        lines.append(f"{model}: {right} right out of {len(fair)} rounds.")
        lines.append(f"Average per round: {measured:.1f} measurements, ${usd:.4f}.")
    if len(fair) < len(rounds):
        lines.append(f"{len(rounds) - len(fair)} stopped early and not counted.")
    if model == "fake":
        lines.append("The fake AI only guesses, so these are not results.")
    else:
        lines.append("The cost is the normal price. On a free plan you pay nothing.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Show the scores of an AI's rounds.")
    parser.add_argument("--model", default="fake")
    parser.add_argument("--folder", type=Path, default=ROOT / "rounds", help="where they are saved")
    options = parser.parse_args()
    print(as_report(options.model, load_rounds(options.folder, options.model)))


if __name__ == "__main__":
    main()
