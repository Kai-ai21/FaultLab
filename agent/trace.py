"""Saves every step of a round, so we can read later how the AI was thinking."""

import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path


class Trace:
    """Writes one line of JSON per step. Each line is saved at once, so a crash loses nothing."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=False)  # never mix two rounds in one file

    def save(self, step: str, **details):
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        line = json.dumps({"step": step, "time": now, **details}, default=_as_json)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")


def _as_json(value):
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"Cannot save a {type(value).__name__}")


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def as_text(steps: list[dict]) -> str:
    """The round as a short story for people to read."""
    lines = []
    for step in steps:
        if step["step"] == "ai":
            lines.append(f"\nTurn {step['turn']}")
            if step["text"]:
                lines.append(f"  AI: {step['text']}")
        elif step["step"] == "tool":
            call, result = step["call"], step["result"]
            arguments = ", ".join(f"{key}={value!r}" for key, value in call["arguments"].items())
            lines.append(f"  Tool: {call['name']}({arguments})")
            lines.append(f"    {'Error' if result['is_error'] else 'Result'}: {result['text']}")
        elif step["step"] == "note":
            lines.append(f"  Note to the AI: {step['text']}")
        elif step["step"] == "end":
            lines.append(f"\nEnd: {step['ending']} after {step['turns']} turns")
    return "\n".join(lines).strip()
