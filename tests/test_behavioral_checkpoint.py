"""Behavioral operator checkpoint semantics for notice-only cut extensions."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import Object, receive

from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, SourceNotice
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
