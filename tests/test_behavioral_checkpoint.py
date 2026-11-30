"""Behavioral operator checkpoint semantics for notice-only cut extensions."""

import json
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import Object, receive

from model_intelligence.behavioral import BehavioralMeasure
from model_intelligence.cli import main
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, SourceNotice
from model_intelligence.evidence import ModelClaim
from model_intelligence.operator import canonical, snapshot
from model_intelligence.or_bench import seed
from model_intelligence.producer import publish


class BehavioralCheckpointTest(unittest.TestCase):
    def test_checkpoint_compares_notice_effects_without_counting_cut_reference_changes(self) -> None:
        at = datetime(2026, 11, 30, 11, tzinfo=UTC)
        active_at = at + timedelta(days=1)
        limit = 65536
        original = seed(at)
        claim = original.evidence.claims[0]
        target = f"statement:{claim.claim_id}"
        revoked = SourceNotice("revoked", claim.observation_id, frozenset({target}), active_at, "revocation", True)
        retracted = replace(
            revoked, notice_id="retracted", action="retraction", reported_critical=None, revises="revoked"
        )
        with TemporaryDirectory() as work:
            path = Path(work)
            previous = publish(
                path,
                original,
                expected=original.applicability,
                produced_at=at,
                max_bytes=limit,
                payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
            )
            baseline = snapshot(path, instance="checkpoint", at=at, max_bytes=limit, behavioral=True)
            accepted = receive(None, canonical(baseline), max_bytes=limit, behavioral=True)
            self.assertEqual(accepted.disposition, "accepted", accepted.diagnostics)
            for notices, checkpoint_at, changed, status, added in (
                ((revoked,), at, False, "reported", ["notice:revoked"]),
                ((revoked,), active_at, True, "withdrawn", ["notice:revoked"]),
                ((revoked, retracted), active_at, True, "reported", ["notice:retracted"]),
            ):
                with self.subTest(added=added, at=checkpoint_at):
                    cut = replace(original, notices=notices)
                    ref = publish(
                        path,
                        cut,
                        expected=cut.applicability,
                        produced_at=checkpoint_at,
                        max_bytes=limit,
                        payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
                    )
                    self.assertNotEqual(ref, previous)
                    view = snapshot(
                        path,
                        instance="checkpoint",
                        at=checkpoint_at,
                        max_bytes=limit,
                        checkpoint=previous.sha256,
                        behavioral=True,
                    )
                    facts = cast(Object, view["facts"])
                    self.assertEqual(facts["projection"], cast(Object, baseline["facts"])["projection"])
                    history = cast(Object, view["history"])
                    self.assertEqual(history["relation"], "extension")
                    self.assertEqual(history["evidence_added"], added)
                    self.assertIs(history["projection_changed"], changed)
                    profiles: list[Object] = facts["behavioral_profiles"]
                    entries = [
                        entry
                        for profile in profiles
                        for group in cast(list[Object], list(profile["dimensions"].values()))
                        for entry in cast(list[Object], group["evidence"] + group["controls"])
                        if entry["statement"] == target
                    ]
                    self.assertEqual([entry["state"] for entry in entries], [status])
                    follow = receive(accepted.state, canonical(view), max_bytes=limit, behavioral=True)
                    self.assertEqual(follow.disposition, "accepted", follow.diagnostics)
                    # For the active comparison, retain the pre-revocation checkpoint.
                    if changed:
                        previous, accepted = ref, follow
            same = snapshot(
                path,
                instance="checkpoint",
                at=active_at,
                max_bytes=limit,
                checkpoint=previous.sha256,
                behavioral=True,
            )
            self.assertIs(cast(Object, same["history"])["projection_changed"], False)

    def test_notice_source_and_boundary_bind_current_conflicts_without_losing_lineage(self) -> None:
        at = datetime(2026, 11, 30, 11, tzinfo=UTC)
        withdrawal_at, retraction_at = at + timedelta(days=1), at + timedelta(days=2)
        limit = 65536
        seed_cut = seed(at)
        origin = seed_cut.evidence.observations[0]
        claim = seed_cut.evidence.claims[0]
        assert isinstance(claim, ModelClaim) and isinstance(claim.payload, BehavioralMeasure)
        a = replace(claim, claim_id="a", effective_from=at, revises=claim.claim_id)
        b = replace(a, claim_id="b", payload=replace(claim.payload, value=Decimal("20")))
        own = replace(origin, observation_id="own-notice", reference="https://example.invalid/own-notice")
        other = replace(own, observation_id="other-notice", source_id="other")
        original = replace(
            seed_cut,
            applicability=replace(seed_cut.applicability, source_ids=frozenset({origin.source_id, other.source_id})),
            evidence=seed_cut.evidence.extend(observations=(own, other), claims=(a, b)),
            revisions=(*seed_cut.revisions, (own.observation_id, None), (other.observation_id, None)),
        )
        pair = ["statement:a", "statement:b"]
        for issuer in (own, other):
            revoked = SourceNotice(
                "revoked", issuer.observation_id, frozenset({pair[0]}), withdrawal_at, "revocation", True
            )
            retracted = replace(
                revoked,
                notice_id="retracted",
                effective_from=retraction_at,
                action="retraction",
                reported_critical=None,
                revises="revoked",
            )
            with TemporaryDirectory() as work:
                path = Path(work)
                baseline = publish(
                    path,
                    original,
                    expected=original.applicability,
                    produced_at=at,
                    max_bytes=limit,
                    payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
                )
                initial = snapshot(path, instance="checkpoint", at=at, max_bytes=limit, behavioral=True)
                accepted = receive(None, canonical(initial), max_bytes=limit, behavioral=True)
                self.assertEqual(accepted.disposition, "accepted", accepted.diagnostics)
                old = accepted.state
                for evaluation, notices, active, added in (
                    (at, (revoked,), False, "notice:revoked"),
                    (withdrawal_at, (revoked,), True, "notice:revoked"),
                    (retraction_at, (revoked, retracted), False, "notice:retracted"),
                ):
                    with self.subTest(issuer=issuer.source_id, evaluation=evaluation):
                        current = publish(
                            path,
                            replace(original, notices=notices),
                            expected=original.applicability,
                            produced_at=at if len(notices) == 1 else retraction_at,
                            max_bytes=limit,
                            payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
                        )
                        view = snapshot(
                            path,
                            instance="checkpoint",
                            at=evaluation,
                            max_bytes=limit,
                            checkpoint=baseline.sha256,
                            behavioral=True,
                        )
                        facts = cast(Object, view["facts"])
                        withdrawn = active and issuer == own
                        self.assertEqual(facts["notices"], ["notice:revoked"] if active else [])
                        projected: Object = facts["projection"]
                        self.assertTrue(set(pair) <= set(projected["models"]))
                        self.assertNotIn(f"statement:{claim.claim_id}", projected["models"])
                        for conflicts in (facts["conflicts"], projected["conflicts"]):
                            self.assertEqual(
                                [(row["field"], row["claim_ids"]) for row in cast(list[Object], conflicts)],
                                [] if withdrawn else [("lineage", pair), ("value", pair)],
                            )
                        profile_rows = {
                            entry["statement"]: (entry["state"], entry["observation"])
                            for profile in cast(list[Object], facts["behavioral_profiles"])
                            for group in cast(Object, profile["dimensions"]).values()
                            for entry in cast(list[Object], group["evidence"] + group["controls"])
                        }
                        states = ("withdrawn", "reported") if withdrawn else ("conflicting", "conflicting")
                        self.assertEqual(
                            [profile_rows[ref] for ref in pair],
                            [(state, f"observation:{claim.observation_id}") for state in states],
                        )
                        history = cast(Object, view["history"])
                        self.assertEqual((history["relation"], history["evidence_added"]), ("extension", [added]))
                        self.assertIs(history["projection_changed"], evaluation != at and issuer == own)
                        publication = cast(Object, view["publication"])
                        frame = cast(Object, json.loads(publication["artifact"]))
                        payload = cast(Object, json.loads(frame["payload"]))
                        lineage = {row["id"]: row["replaces"] for row in cast(list[Object], payload["statements"])}
                        self.assertEqual(
                            [lineage[key] for key in (claim.claim_id, "a", "b")], [None, claim.claim_id, claim.claim_id]
                        )
                        by_id = {row["id"]: row for row in cast(list[Object], payload["notices"])}
                        self.assertEqual(by_id["revoked"]["origin"], issuer.observation_id)
                        self.assertEqual(by_id["revoked"]["targets"], pair[:1])
                        if evaluation == retraction_at:
                            self.assertEqual(by_id["retracted"]["replaces"], "revoked")
                        for operation in ("export", "inspect"):
                            with redirect_stdout(StringIO()) as output:
                                self.assertEqual(
                                    main(
                                        [
                                            operation,
                                            str(path),
                                            "--instance",
                                            "checkpoint",
                                            "--at",
                                            evaluation.isoformat(),
                                            "--max-bytes",
                                            str(limit),
                                            "--checkpoint",
                                            baseline.sha256,
                                            "--behavioral",
                                            "--json",
                                        ]
                                    ),
                                    0,
                                )
                            self.assertEqual(output.getvalue().encode().strip(), canonical(view))
                        exported = output.getvalue().encode().strip()
                        follow = receive(old, exported, max_bytes=limit, behavioral=True)
                        self.assertEqual(follow.disposition, "accepted", follow.diagnostics)
                        if active:
                            baseline, old = current, follow.state
