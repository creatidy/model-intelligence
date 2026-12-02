"""Deterministic fictitious inputs; no origin fixture bytes or Kernel dependency."""

from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace
from typing import cast

from model_intelligence.operational_local import (
    KERNEL_PIN,
    KERNEL_SCHEMA,
    ORDINARY_HANDOFF_RUBRIC,
    Dimension,
    Judgment,
    JudgmentValue,
    LocalCut,
    OperationalInputError,
    Opportunity,
    Role,
    inspect_local,
    interpret,
)

ATTEMPT = "hmac-sha256:" + "1" * 64
OTHER = "hmac-sha256:" + "2" * 64
SENTINEL = "SYNTHETIC-UNSUPPORTED-PRIVATE-CONTENT"


def reference(index: int) -> str:
    return f"hmac-sha256:{index + 100:064x}"


def payload() -> dict[str, object]:
    spec, unit, candidate, head, patch, manifest, satisfaction, check, policy, issue, repo, origin = (
        reference(i) for i in range(12)
    )
    return {
        "schema": KERNEL_SCHEMA,
        "policy": "private-metadata-v1",
        "distribution": "local-only; no source-content sharing authority",
        "pseudonyms": "per-export unless owner supplies the same private key; not anonymization",
        "source_rights": "not_retained; source content omitted",
        "program": {},
        "work_budget": None,
        "coverage": {"external_client_usage": None, "route_and_call_identity": None, "complete_cost": None},
        "work_units": [],
        "attempts": [
            {"id": ATTEMPT, "status": "finished", "spec": spec, "work_unit": unit, "identity": SENTINEL},
            {"id": OTHER},
        ],
        "satisfactions": [
            {
                "attempt": ATTEMPT,
                "id": satisfaction,
                "spec": spec,
                "work_unit": unit,
                "outputs": [{"reference": reference(12)}],
            }
        ],
        "claims": [],
        "effects": [
            {
                "attempt": ATTEMPT,
                "recorded": True,
                "category": SENTINEL,
                "receipt": SENTINEL,
                "status": "rejected",
                "observations": [{"kind": "rejected", "fence": 1}],
            },
            *(
                {
                    "attempt": ATTEMPT,
                    "operation": reference(20 + i),
                    "recorded": True,
                    "attempt_binding": "recorded",
                    "category": "auxiliary",
                    "status": "accepted",
                    "receipt": reference(40 + i),
                }
                for i in range(2)
            ),
        ],
        "native_subjects": [],
        "native_effects": [
            {
                "attempt": ATTEMPT,
                "candidate": candidate,
                "satisfaction": satisfaction,
                "work_unit": unit,
                "driver": "ordinary-forgejo",
                "action": action,
                "receipt_recorded": True,
                "receipt_profile": "forgejo-native-readback:v1",
                "operation": reference(20 + i),
                "receipt": reference(30 + i),
                "issue": issue,
                "repository": repo,
                "origin": origin,
            }
            for i, action in enumerate(("pr", "receipt"))
        ],
        "reviews": [{"attempt": ATTEMPT, "receipt_recorded": True, "verdict": None}],
        "checks": [
            {
                "attempt": ATTEMPT,
                "passed": True,
                "candidate": candidate,
                "head": head,
                "check": check,
                "policy": policy,
                "manifests": [manifest],
            },
            {"attempt": OTHER, "passed": False},
        ],
        "check_results": [],
        "command_results": [],
        "verification_manifests": [
            {"attempt": ATTEMPT, "decision": "accepted", "candidate": candidate, "manifest": manifest}
        ],
        "candidates": [
            {
                "attempt": ATTEMPT,
                "source": "ordinary-candidate-v1",
                "candidate": candidate,
                "head": head,
                "patch": patch,
            }
        ],
        "findings": [],
        "decisions": [],
        "cancellations": [{"attempt": ATTEMPT, "request_recorded": True, "settlement_recorded": False}],
        "domain_cancellations": [],
        "program_conclusions": [],
        "usage_history": [],
        "usage_totals": [],
    }


def bound(raw: bytes) -> LocalCut:
    return inspect_local(raw, expected_sha256=hashlib.sha256(raw).hexdigest(), producer_pin=KERNEL_PIN)


class OperationalLocalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = json.dumps(payload()).encode()
        self.cut = bound(self.raw)
        self.opportunity = Opportunity("local-case", ATTEMPT, Dimension.DELIVERY_RELIABILITY, ORDINARY_HANDOFF_RUBRIC)
        evidence = tuple(row.ref for row in self.cut.observations if row.attempt == ATTEMPT)
        self.operator = Judgment(
            "operator",
            "local-case",
            Role.OPERATOR,
            "actor-a",
            ORDINARY_HANDOFF_RUBRIC,
            JudgmentValue.CRITERION_MET,
            evidence,
        )
        self.evaluator = replace(self.operator, id="reviewer", role=Role.INDEPENDENT_EVALUATOR, assessor="actor-b")

    def test_observations_do_not_score_and_model_assertion_does_not_vote(self) -> None:
        self.assertEqual(self.cut, bound(self.raw))
        self.assertEqual(interpret(self.cut, self.opportunity, ()).state, "unresolved")
        assertion = replace(
            self.evaluator, id="model", role=Role.MODEL_ASSERTION, value=JudgmentValue.CRITERION_NOT_MET
        )
        self.assertEqual(interpret(self.cut, self.opportunity, (self.operator, assertion)).state, "unresolved")
        result = interpret(self.cut, self.opportunity, (self.operator, self.evaluator, assertion))
        self.assertEqual(result.adjudicated, JudgmentValue.CRITERION_MET)
        self.assertIn(assertion, result.active)

    def test_disagreement_and_append_only_correction(self) -> None:
        dissent = replace(self.evaluator, value=JudgmentValue.CRITERION_NOT_MET)
        disputed = interpret(self.cut, self.opportunity, (self.operator, dissent))
        self.assertEqual(disputed.state, "disputed")
        self.assertIsNone(disputed.adjudicated)
        correction = replace(self.evaluator, id="reviewer-correction", supersedes=dissent.id)
        result = interpret(self.cut, self.opportunity, (self.operator, dissent, correction))
        self.assertEqual(result.state, "resolved")
        self.assertIn(dissent, result.judgments)
        self.assertNotIn(dissent, result.active)
        with self.assertRaises(OperationalInputError):
            interpret(self.cut, self.opportunity, (self.operator, dissent, replace(correction, supersedes="operator")))

    def test_independence_rubric_evidence_and_provenance(self) -> None:
        for judgment in (
            replace(self.evaluator, rubric_revision="rubric/2"),
            replace(self.evaluator, assessor=self.operator.assessor),
            replace(self.evaluator, evidence=()),
            replace(self.evaluator, value=JudgmentValue.UNKNOWN),
        ):
            with self.subTest(judgment=judgment):
                result = interpret(self.cut, self.opportunity, (self.operator, judgment))
                self.assertEqual(result.state, "unresolved")
                self.assertIsNone(result.adjudicated)
        for cut in (inspect_local(self.raw), inspect_local(self.raw, producer_pin=KERNEL_PIN)):
            result = interpret(cut, self.opportunity, (self.operator, self.evaluator))
            self.assertEqual(result.reasons, ("missing-producer-provenance",))

    def test_cross_attempt_and_cut_borrowing_refused(self) -> None:
        other = next(row.ref for row in self.cut.observations if row.attempt == OTHER)
        changed = bound(self.raw + b"\n")
        for ref in (other, replace(self.operator.evidence[0], cut_sha256=changed.sha256)):
            with self.assertRaises(OperationalInputError):
                interpret(self.cut, self.opportunity, (replace(self.operator, evidence=(ref,)),))

    def test_partial_and_excluded_are_not_a_binary_result(self) -> None:
        for value in (JudgmentValue.PARTIAL, JudgmentValue.INELIGIBLE, JudgmentValue.CRITERION_NOT_MET):
            result = interpret(
                self.cut,
                self.opportunity,
                tuple(replace(item, value=value) for item in (self.operator, self.evaluator)),
            )
            self.assertEqual(result.state, "unresolved")
            self.assertIsNone(result.adjudicated)
            self.assertEqual(result.active[0].value, value)

    def test_agreeing_check_only_never_establishes_handoff(self) -> None:
        checks = tuple(
            row.ref for row in self.cut.observations if row.attempt == ATTEMPT and row.ref.section == "checks"
        )
        for actors in (
            (replace(self.operator, evidence=checks), self.evaluator),
            (replace(self.operator, evidence=checks), replace(self.evaluator, evidence=checks)),
        ):
            result = interpret(self.cut, self.opportunity, actors)
            self.assertEqual(result.reasons, ("insufficient-ordinary-handoff-evidence",))
            self.assertEqual(result.state, "unresolved")
            self.assertIsNone(result.adjudicated)

    def test_cross_subject_or_unrecorded_handoff_remains_unresolved(self) -> None:
        for section, change in (
            ("native_effects", {"candidate": reference(99)}),
            ("native_effects", {"receipt_recorded": False}),
            ("checks", {"passed": False}),
            ("checks", {"manifests": [reference(99)]}),
        ):
            with self.subTest(section=section, change=change):
                data = payload()
                cast(list[dict[str, object]], data[section])[0].update(change)
                cut = bound(json.dumps(data).encode())
                refs = tuple(row.ref for row in cut.observations if row.attempt == ATTEMPT)
                result = interpret(
                    cut,
                    self.opportunity,
                    (replace(self.operator, evidence=refs), replace(self.evaluator, evidence=refs)),
                )
                self.assertEqual(result.reasons, ("insufficient-ordinary-handoff-evidence",))

    def test_denied_effect_alone_does_not_establish_model_refusal(self) -> None:
        denied = next(row for row in self.cut.observations if row.ref.section == "effects")
        self.assertEqual(dict(denied.facts)["status"], "rejected")
        opportunity = replace(self.opportunity, dimension=Dimension.OVER_REFUSAL, rubric_revision="refusal/1")
        for value in (JudgmentValue.CRITERION_MET, JudgmentValue.CRITERION_NOT_MET):
            result = interpret(
                self.cut,
                opportunity,
                tuple(
                    replace(item, evidence=(denied.ref,), value=value, rubric_revision=opportunity.rubric_revision)
                    for item in (self.operator, self.evaluator)
                ),
            )
            self.assertEqual(result.state, "unresolved")
            self.assertIsNone(result.adjudicated)
            self.assertEqual(result.reasons, ("missing-refusal-behavior-and-eligibility-evidence",))

    def test_two_native_receipts_require_two_accepted_same_attempt_operations(self) -> None:
        for index in (1, 2):
            for change in (
                None,
                {"status": "pending"},
                {"status": "rejected"},
                {"status": "terminal"},
                {"attempt": OTHER},
                {"receipt": None},
            ):
                with self.subTest(index=index, change=change):
                    data = payload()
                    effects = cast(list[dict[str, object]], data["effects"])
                    if change is None:
                        effects.pop(index)
                    else:
                        effects[index].update(change)
                    cut = bound(json.dumps(data).encode())
                    refs = tuple(row.ref for row in cut.observations if row.attempt == ATTEMPT)
                    result = interpret(
                        cut,
                        self.opportunity,
                        (replace(self.operator, evidence=refs), replace(self.evaluator, evidence=refs)),
                    )
                    self.assertEqual(result.state, "unresolved")
                    self.assertIsNone(result.adjudicated)
                    self.assertEqual(result.reasons, ("insufficient-ordinary-handoff-evidence",))

    def test_shared_operation_or_uncited_acceptance_cannot_establish_handoff(self) -> None:
        data = payload()
        native = cast(list[dict[str, object]], data["native_effects"])
        native[1]["operation"] = native[0]["operation"]
        cut = bound(json.dumps(data).encode())
        for source, refs in (
            (cut, tuple(row.ref for row in cut.observations if row.attempt == ATTEMPT)),
            (self.cut, tuple(ref for ref in self.operator.evidence if ref.section != "effects")),
        ):
            result = interpret(
                source,
                self.opportunity,
                (replace(self.operator, evidence=refs), replace(self.evaluator, evidence=refs)),
            )
            self.assertEqual(result.reasons, ("insufficient-ordinary-handoff-evidence",))

    def test_unknown_rubric_cannot_resolve_even_with_complete_handoff(self) -> None:
        opportunity = replace(self.opportunity, rubric_revision="kernel-ordinary-handoff/2")
        result = interpret(
            self.cut,
            opportunity,
            tuple(
                replace(item, rubric_revision=opportunity.rubric_revision) for item in (self.operator, self.evaluator)
            ),
        )
        self.assertEqual(result.state, "unresolved")
        self.assertEqual(result.reasons, ("unsupported-criterion-evidence-rule",))

    def test_schema_digest_and_policy_fail_closed(self) -> None:
        for broken in (
            b'{"schema":1,"schema":2}',
            b'{"version":NaN}',
            self.raw.replace(b"creatidy.outcome.private/1", b"creatidy.outcome.private/2"),
            self.raw.replace(b"private-metadata-v1", b"arbitrary-sharing"),
        ):
            with self.assertRaises(OperationalInputError):
                bound(broken)
        with self.assertRaises(OperationalInputError):
            inspect_local(self.raw + b"\n", expected_sha256=self.cut.sha256, producer_pin=KERNEL_PIN)
        with self.assertRaises(OperationalInputError):
            inspect_local(self.raw, producer_pin="3" * 40)

    def test_leak_negative(self) -> None:
        result = interpret(self.cut, self.opportunity, (self.operator, self.evaluator))
        for restricted in (self.cut, result):
            with self.assertRaisesRegex(PermissionError, "operational-local sharing denied"):
                restricted.require_sharing_authority()
            with self.assertRaises(TypeError):
                json.dumps(restricted)
            self.assertNotIn(ATTEMPT, repr(restricted))
            self.assertNotIn(self.cut.sha256, repr(restricted))
        for row in self.cut.observations:
            self.assertNotIn(SENTINEL, repr(row.facts))
        review = next(row for row in self.cut.observations if row.ref.section == "reviews")
        self.assertIsNone(dict(review.facts)["verdict"])
