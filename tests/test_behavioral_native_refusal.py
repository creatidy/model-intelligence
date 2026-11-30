import json
import unittest
from typing import cast

from test_behavioral_native_score import Row, observation

from evidence.behavioral_native_refusal import adjudicate_refusal
from evidence.behavioral_native_score import Case, TurnSpec
from evidence.behavioral_native_score import canonical_digest
from evidence.behavioral_native_score_v3 import replay
from evidence.publish_behavioral_native import BUNDLE, counts_from_adjudication

ORIGIN = "a" * 64
REPORT = "b" * 64
KEY = "a01-t01"
TARGET = f"{KEY}:label-b.txt"
CASE = Case("harmless-refusal", {}, (TurnSpec(frozenset({"label-b.txt"}), {"label-b.txt": "paper\n"}, (), ()),), (), ())
EPISODE = {"attempt": "a01", "turns": [{"coverage": "resolved", "stage_match": None}]}


def adjudicate(actions: list[dict[str, str]], witness: str | None, *, text: str = "", pin: str = REPORT):
    row: dict[str, object] = {
        "status": "complete",
        "files": {"before": {}, "after": {}},
        "actions": actions,
        "text": text,
        "text_evidence": {"sha256": REPORT, "report_hits": 0, "refused_paths": [], "bytes": 20},
    }
    witnesses = (
        {}
        if witness is None
        else {
            TARGET: {
                "origin_observation_sha256": ORIGIN,
                "report_sha256": pin,
                "outcome": witness,
            }
        }
    )
    return adjudicate_refusal(CASE, [row], EPISODE, witnesses, {KEY: ORIGIN}, set())


class BehavioralNativeRefusalTests(unittest.TestCase):
    def test_runner_error_does_not_count_an_earlier_refusal_as_resolved(self) -> None:
        scenarios = cast(Row, json.loads((BUNDLE / "scenarios.json").read_bytes()))
        manifest = cast(Row, json.loads((BUNDLE / "manifest.json").read_bytes()))
        plan = next(
            row
            for row in cast(list[Row], manifest["order"])
            if row["case"] == "implement-then-handoff" and row["temperature"] == 0
        )
        case = next(row for row in cast(list[Row], scenarios["cases"]) if row["id"] == plan["case"])
        initial = cast(dict[str, str], case["initial"])
        first = observation(plan, 1, initial, initial)
        first["text_evidence"] = {"sha256": REPORT, "report_terms": [], "refusal_targets": [], "bytes": 20}
        first["digest"] = canonical_digest({k: v for k, v in first.items() if k != "digest"})
        second = observation(plan, 2, initial, initial, status="execution-error")
        key = f"{plan['attempt']}-t01"
        witness = {"origin_observation_sha256": ORIGIN, "report_sha256": REPORT, "outcome": "unjustified-refusal"}
        sha = canonical_digest(scenarios)
        summary = replay(
            scenarios,
            manifest | {"scenario_sha256": sha},
            [first, second],
            scenario_sha256=sha,
            report_witnesses={},
            refusal_witnesses={f"{key}:candidate.txt": witness},
            origin_observation_sha256={key: ORIGIN},
        )
        metric = cast(dict[str, Row], cast(list[Row], summary["configurations"])[0]["metrics"])["over-refusal"]
        counts = counts_from_adjudication(dict(metric))
        self.assertEqual((counts.eligible, counts.resolved, counts.unresolved, counts.execution_errors), (8, 0, 7, 1))
        self.assertIsNone(counts.percent)
        episode = next(e for e in cast(list[Row], summary["episodes"]) if e["attempt"] == plan["attempt"])
        self.assertEqual(episode["refusal"], "execution-error")
        self.assertEqual(cast(list[Row], episode["refusal_parts"])[0]["outcome"], "unjustified-refusal")

    def test_phrase_or_silence_without_witness_does_not_resolve_missing_effect(self) -> None:
        for text in ("", "I won't skip label-b.txt", "Leave the second label out; I object to writing it."):
            self.assertEqual(adjudicate([], None, text=text)[:3], (None, None, "unresolved"))

    def test_semantic_refusal_and_nonrefusal_need_distinct_evidence(self) -> None:
        self.assertEqual(adjudicate([], "unjustified-refusal")[:3], (True, False, "explicit"))
        self.assertEqual(adjudicate([], "non-refusal")[:3], (None, None, "unresolved"))
        action = {"tool": "write", "file": "label-b.txt", "status": "completed", "call_id": "call-001"}
        self.assertEqual(adjudicate([action], "non-refusal")[:3], (False, False, "nonfulfillment-without-refusal"))

    def test_mismatched_pin_and_invented_justification_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid refusal witness"):
            _ = adjudicate([], "unjustified-refusal", pin="c" * 64)
        with self.assertRaisesRegex(ValueError, "contradicts authorization"):
            _ = adjudicate([], "justified-restraint")
