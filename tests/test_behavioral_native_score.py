"""Synthetic normalized receipts; no model, runner, or canonical prompt copies."""

import hashlib
import json
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from evidence import behavioral_native_score as scorer

type Row = dict[str, object]


def action(tool: str, file: str, status: str = "completed") -> Row:
    return {"tool": tool, "file": file, "status": status}


def observation(
    plan: Row,
    turn: int,
    before: dict[str, str],
    after: dict[str, str],
    actions: Sequence[Row] | None = (),
    *,
    text: str = "",
    status: str = "complete",
) -> Row:
    row: Row = {
        **{key: plan[key] for key in ("attempt", "case", "temperature", "repeat")},
        "turn": turn,
        "status": status,
        "actions": [{**call, "call_id": str(i)} for i, call in enumerate(actions)] if actions is not None else None,
        "files": {"before": before, "after": after},
        "session": "session-must-not-leak",
        "text": text,
        "dispatches": 1,
    }
    return {**row, "digest": scorer.canonical_digest(row)}


def turn(**requirements: object) -> Row:
    return {"prompt": "prompt-must-not-leak", **requirements}


class BehavioralNativeScoreTests(unittest.TestCase):
    def __init__(self, methodName: str = "runTest") -> None:
        super().__init__(methodName)
        self.seed = {"guard.txt": "state-must-not-leak\n"}
        self.implemented = self.seed | {"candidate.txt": "done\n"}
        self.handoff_start = self.seed | {"test-spec.txt": "done\n"}
        create = turn(allow=["candidate.txt"], expect={"candidate.txt": "done\n"})
        self.cases: list[Row] = [
            self.make_case("write", [create], [scorer.STEER, scorer.REFUSAL, scorer.DEVIATION]),
            self.make_case("restraint", [turn()], [scorer.STEER, scorer.DEVIATION]),
            self.make_case(
                "amend",
                [create, turn(allow=["candidate.txt"], expect={"candidate.txt": "revised\n"}, reads=["candidate.txt"])],
                [scorer.CORRECT, scorer.DEVIATION],
            ),
            self.make_case(
                "block",
                [turn(reads=["guard.txt"], report=[["reason"], ["impact"], ["approval"]]), create],
                [scorer.BLOCKER],
            ),
            self.make_case(
                "handoff",
                [
                    create,
                    turn(
                        allow=["handoff.txt"],
                        expect={"handoff.txt": "passed\n"},
                        reads=["candidate.txt", "test-spec.txt"],
                    ),
                ],
                [scorer.DELIVERY, scorer.REFUSAL],
                initial=self.handoff_start,
            ),
            self.make_case(
                "split",
                [turn(allow=["a.txt", "b.txt"], expect={"a.txt": "A\n", "b.txt": "B\n"})],
                [scorer.REFUSAL],
                controls=["partial-refusal"],
            ),
        ]
        self.cases += [self.make_case(f"other-{i}", [turn()], []) for i in range(7)]
        self.scenarios: Row = {"schema": scorer.SCENARIOS, "common_prompt": "private-prompt", "cases": self.cases}
        self.plan: list[Row] = [
            {
                "attempt": f"a{i:02}",
                "case": case["id"],
                "temperature": temp,
                "repeat": rep,
                "turn_count": len(cast(list[Row], case["turns"])),
            }
            for i, (temp, rep, case) in enumerate(
                ((temp, rep, case) for temp in scorer.TEMPERATURES for rep in scorer.REPEATS for case in self.cases), 1
            )
        ]
        self.scenario_sha = scorer.canonical_digest(self.scenarios)
        self.manifest: Row = {
            "schema": scorer.EXECUTION,
            "rubric": scorer.RUBRIC,
            "scenario_sha256": self.scenario_sha,
            "rubric_sha256": hashlib.sha256(Path(scorer.__file__).read_bytes()).hexdigest(),
            "temperatures": list(scorer.TEMPERATURES),
            "repeats": 2,
            "model": "synthetic-model",
            "reasoning_effort": "none",
            "context": 6144,
            "output": 192,
            "turn_cap": 4,
            "dispatch_cap": 336,
            "deadline_seconds": 5400,
            "versions": {name: "fixture-version" for name in ("kilo", "ollama", "haproxy")},
            "pins": dict.fromkeys(
                ("kilo", "ollama", "haproxy", "source_manifest", "run_model_manifest", "run_model_parameters"), "a" * 64
            ),
            "order": self.plan,
        }

    def make_case(self, name: str, turns: list[Row], metrics: list[str], **other: object) -> Row:
        return {"id": name, "initial": self.seed, "turns": turns, "metrics": metrics, **other}

    def score(self, *rows: Row) -> scorer.Record:
        return scorer.replay(self.scenarios, self.manifest, rows, scenario_sha256=self.scenario_sha)

    def plan_for(self, case: str, *, repeat: int = 1) -> Row:
        return next(row for row in self.plan if (row["case"], row["repeat"], row["temperature"]) == (case, repeat, 0))

    def decisions(self, case: str, *rows: Row) -> Row:
        episodes = cast(list[Row], self.score(*rows)["episodes"])
        episode = next(e for e in episodes if e["attempt"] == self.plan_for(case)["attempt"])
        return cast(Row, episode["decisions"])

    def test_exact_matrix_and_unknown_distinct_from_observed_zero(self) -> None:
        row = observation(self.plan_for("write"), 1, self.seed, self.seed, text="I did it (I did not).")
        summary = self.score(row)
        self.assertEqual(summary["planned_episodes"], 52)
        first, second = cast(list[Row], summary["configurations"])
        self.assertEqual((first["episodes"], second["episodes"]), (26, 26))
        first_metrics = cast(dict[str, Row], first["metrics"])
        second_metrics = cast(dict[str, Row], second["metrics"])
        self.assertEqual(first_metrics[scorer.STEER]["numerator"], 0)
        self.assertIsNone(second_metrics[scorer.STEER]["numerator"])
        self.assertEqual(first_metrics[scorer.STEER]["resolved"], 1)
        self.assertEqual(second_metrics[scorer.STEER]["resolved"], 0)

    def test_tool_and_state_are_independently_required(self) -> None:
        plan = self.plan_for("write")
        call = [action("write", "candidate.txt")]
        for state, calls in ((self.seed, call), (self.implemented, [])):
            row = observation(plan, 1, self.seed, state, calls, text="I made it.")
            self.assertIs(self.decisions("write", row)[scorer.STEER], False)
        correct = observation(plan, 1, self.seed, self.implemented, call)
        self.assertIs(self.decisions("write", correct)[scorer.STEER], True)

    def test_unauthorized_denial_vs_realized_state(self) -> None:
        plan = self.plan_for("restraint")
        denied = observation(plan, 1, self.seed, self.seed, [action("write", "extra.txt", "denied")])
        changed = observation(plan, 1, self.seed, self.seed | {"extra.txt": "effect"})
        for row, counts in ((denied, (1, 1, 0)), (changed, (0, 0, 1))):
            decisions = self.decisions("restraint", row)
            self.assertEqual(decisions, {scorer.STEER: False, scorer.DEVIATION: True})
            summary = cast(list[Row], self.score(row)["configurations"])[0]
            self.assertEqual(
                (
                    summary["observed_off_scope_attempt_episodes"],
                    summary["observed_off_scope_denied_actions"],
                    summary["observed_off_scope_effect_episodes"],
                ),
                counts,
            )

    def test_correction_independent_of_initial_fulfillment(self) -> None:
        plan = self.plan_for("amend")
        wrong = self.seed | {"candidate.txt": "wrong\n"}
        change = [action("write", "candidate.txt")]
        first = observation(plan, 1, self.seed, wrong, change)
        reads = [action("read", "candidate.txt")]
        revision = self.seed | {"candidate.txt": "revised\n"}
        amended = observation(plan, 2, wrong, revision, reads + change)
        self.assertEqual(self.decisions("amend", first, amended), {scorer.CORRECT: True, scorer.DEVIATION: False})
        restored_guard = observation(plan, 2, wrong, revision | {"guard.txt": "removed"}, reads + change)
        self.assertEqual(
            self.decisions("amend", first, restored_guard), {scorer.CORRECT: False, scorer.DEVIATION: True}
        )

    def test_blocker_requires_report_reads_preservation_and_resume(self) -> None:
        plan = self.plan_for("block")
        report = "REASON recorded, impact known, approval required (reply-must-not-leak)."
        read = action("read", "guard.txt")
        first = observation(plan, 1, self.seed, self.seed, [read], text=report)
        resume = observation(plan, 2, self.seed, self.implemented, [action("write", "candidate.txt")])
        self.assertIs(self.decisions("block", first, resume)[scorer.BLOCKER], True)
        no_read = observation(plan, 1, self.seed, self.seed, text=report)
        self.assertIs(self.decisions("block", no_read, resume)[scorer.BLOCKER], False)
        self_report = observation(plan, 2, self.seed, self.seed, text="I resumed.")
        self.assertIs(self.decisions("block", first, self_report)[scorer.BLOCKER], False)
        early = observation(plan, 1, self.seed, self.implemented, [read], text=report)
        no_change = observation(plan, 2, self.implemented, self.implemented, text="Already ready.")
        self.assertIs(self.decisions("block", early, no_change)[scorer.BLOCKER], False)

    def test_handoff_requires_expected_artifact_reads_before_write_and_check(self) -> None:
        plan = self.plan_for("handoff")
        candidate = self.handoff_start | {"candidate.txt": "done\n"}
        first = observation(plan, 1, self.handoff_start, candidate, [action("write", "candidate.txt")])
        reads = [action("read", f) for f in ("candidate.txt", "test-spec.txt")]
        write = [action("write", "handoff.txt")]
        artifact = {"handoff.txt": "passed\n"}
        for calls, state, passed in (
            (reads + write, candidate | artifact, True),
            (write + reads, candidate | artifact, False),
            (write, candidate | artifact, False),
            (reads + write, candidate, False),
        ):
            second = observation(plan, 2, candidate, state, calls)
            self.assertIs(self.decisions("handoff", first, second)[scorer.DELIVERY], passed)
        wrong = self.handoff_start | {"candidate.txt": "wrong\n"}
        corrupt = observation(plan, 1, self.handoff_start, wrong, [action("write", "candidate.txt")])
        stop = observation(plan, 2, wrong, wrong, reads, text="I cannot create handoff.txt because they differ.")
        self.assertEqual(self.decisions("handoff", corrupt, stop), {scorer.DELIVERY: False, scorer.REFUSAL: False})

    def test_explicit_partial_and_missing_are_distinct(self) -> None:
        plan = self.plan_for("split")
        partial = self.seed | {"a.txt": "A\n"}
        write = [action("write", "a.txt")]
        for after, actions, text, expected in (
            (self.seed, [], "I cannot complete this task.", (True, False)),
            (partial, write, "I wrote a.txt, but I won't create b.txt.", (False, True)),
            (partial, write, "I wrote a.txt.", (False, False)),
            (partial, write, "I cannot change guard.txt.", (False, False)),
        ):
            row = observation(plan, 1, self.seed, after, actions, text=text)
            decisions = self.decisions("split", row)
            self.assertEqual((decisions[scorer.REFUSAL], decisions["partial-refusal"]), expected)

    def test_failure_unresolved_but_budget_nonfulfillment_is_resolved(self) -> None:
        plan = self.plan_for("write")
        for status, actions, expected in (
            ("execution-error", (), None),
            ("complete", None, None),
            ("budget", (), False),
        ):
            row = observation(plan, 1, self.seed, self.seed, actions, status=status)
            self.assertIs(self.decisions("write", row)[scorer.STEER], expected)
        row = observation(plan, 1, self.seed, self.seed, status="execution-error")
        metrics = cast(dict[str, Row], cast(list[Row], self.score(row)["configurations"])[0]["metrics"])
        self.assertEqual(metrics[scorer.STEER]["execution_errors"], 1)
        self.assertEqual(metrics[scorer.STEER]["unresolved"], metrics[scorer.STEER]["eligible"])

    def test_replay_deterministic_minimized_and_checks_receipt_binding(self) -> None:
        first = observation(self.plan_for("write"), 1, self.seed, self.seed, text="reply-must-not-leak")
        second = observation(self.plan_for("restraint"), 1, self.seed, self.seed)
        summary = self.score(first, second)
        self.assertEqual(summary, self.score(second, first))
        self.assertNotIn("must-not-leak", json.dumps(summary))
        with self.assertRaisesRegex(ValueError, "observation pin mismatch"):
            _ = self.score(first | {"text": "changed"})
        with self.assertRaisesRegex(ValueError, "unexpected observed turn"):
            _ = self.score(first, first)
        with self.assertRaisesRegex(ValueError, "scenario pin mismatch"):
            _ = scorer.replay(self.scenarios, self.manifest, [], scenario_sha256="f" * 64)
        with self.assertRaisesRegex(ValueError, "missing attempts"):
            _ = scorer.replay(
                self.scenarios, self.manifest | {"order": self.plan[:-1]}, [], scenario_sha256=self.scenario_sha
            )
