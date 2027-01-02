"""Tests the score report with saved rounds that were written by hand."""

import json

from server.report import as_report, load_rounds, outcome


def save_round(folder, number, ending, **score):
    line = {
        "round_id": f"ai-{number}",
        "circuit": "RC low-pass filter",
        "hidden_part": "C1",
        "hidden_fault_type": "open",
        "answered": True,
        "right": False,
        "measurements_used": 2,
        "measurement_limit": 5,
        **score,
    }
    with (folder / "results-ai.jsonl").open("a") as file:
        file.write(json.dumps(line) + "\n")
    end = {"step": "end", "ending": ending, "turns": 6, "input_tokens": 900, "output_tokens": 100}
    steps = [{"step": "round"}, {**end, "usd": 0.002}]
    (folder / f"ai-{number}.jsonl").write_text("\n".join(map(json.dumps, steps)) + "\n")


def test_each_round_has_its_score_measurements_and_cost(tmp_path):
    save_round(tmp_path, 1, "answered", right=True, measurements_used=1)
    save_round(tmp_path, 2, "answered", measurements_used=4)
    save_round(tmp_path, 3, "out of turns", answered=False, measurements_used=4)
    save_round(tmp_path, 4, "stopped by ModelError", answered=False, measurements_used=5)

    rounds = load_rounds(tmp_path, "ai")
    assert [outcome(each) for each in rounds] == ["right", "wrong", "no answer", "stopped"]
    assert [each["tokens"] for each in rounds] == [1000] * 4

    report = as_report("ai", rounds)
    assert "1 right out of 3 rounds." in report
    assert "3.0 measurements, $0.0020" in report
    assert "1 stopped early and not counted." in report


def test_an_ai_that_has_not_played(tmp_path):
    assert "has not played" in as_report("ai", load_rounds(tmp_path, "ai"))


def test_fake_rounds_are_never_called_results(tmp_path):
    save_round(tmp_path, 1, "answered")
    assert "these are not results" in as_report("fake", load_rounds(tmp_path, "ai"))
