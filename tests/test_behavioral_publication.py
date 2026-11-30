import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from unittest.mock import patch

from model_intelligence.behavioral import DIMENSIONS, BehavioralMeasure, Counts
from model_intelligence.cli import main
from model_intelligence.contract import BEHAVIORAL_PAYLOAD_SCHEMA, PublicEvidence, decode_public_evidence
from model_intelligence.evidence import ModelClaim
from model_intelligence.operator import BEHAVIORAL_SCHEMA, snapshot
from model_intelligence.or_bench import SOURCE, refresh, seed
from model_intelligence.producer import publish
from model_intelligence.projection import effective_at
from model_intelligence.publication import CutReference

AT = datetime.fromisoformat("2026-11-30T11:34:51.451007+00:00")
LIMIT = 65536
SCHEMA = BEHAVIORAL_PAYLOAD_SCHEMA
DIGEST = "1f1e473721b1be612442b5668bc7f9a4bd8bd5caf8f23a8b898be67ed589f3f6"


def _publish(path: Path, cut: PublicEvidence, at: datetime = AT) -> CutReference:
    return publish(path, cut, expected=cut.applicability, produced_at=at, max_bytes=LIMIT, payload_schema=SCHEMA)


def _profile_rows(path: Path, at: datetime = AT) -> list[dict[str, object]]:
    view = snapshot(path, instance="test", at=at, max_bytes=LIMIT, behavioral=True)
    return cast(list[dict[str, object]], cast(dict[str, object], view["facts"])["behavioral_profiles"])


class BehavioralPublication(unittest.TestCase):
    def test_counts_unknown_not_zero_and_errors_not_scored(self) -> None:
        self.assertIsNone(Counts(3, 0, 0, 2, 1, 1).percent)
        self.assertEqual(Counts(3, 1, 0, 1, 1, 1).percent, Decimal(0))
        with self.assertRaisesRegex(ValueError, "denominator"):
            _ = Counts(2, 1, 2, 1, 0, 0)

    def test_exact_public_seed_profile_inspect_export_parity_and_legacy_refusal(self) -> None:
        with TemporaryDirectory() as work:
            directory = Path(work)
            cut = seed(AT)
            reference = _publish(directory, cut, datetime.fromisoformat("2026-11-30T11:57:57Z"))
            self.assertEqual(reference.sha256, DIGEST)
            fixture = Path(__file__).resolve().parents[1] / "evidence" / f"{DIGEST}.json"
            data = (directory / fixture.name).read_bytes()
            self.assertEqual(fixture.read_bytes(), data)
            self.assertEqual(
                decode_public_evidence(data, reference, max_bytes=LIMIT, supported_payload_schemas=frozenset({SCHEMA})),
                cut,
            )
            with self.assertRaisesRegex(ValueError, "unsupported-version"):
                _ = decode_public_evidence(data, reference, max_bytes=LIMIT)
            old = snapshot(directory, instance="test", at=AT, max_bytes=LIMIT)
            self.assertEqual(old["schema"], "mi.operator-working/1")
            self.assertIsNone(cast(dict[str, object], old["publication"])["artifact"])
            args = [
                str(directory),
                "--at",
                AT.isoformat(),
                "--instance",
                "test",
                "--max-bytes",
                str(LIMIT),
                "--behavioral",
            ]
            for operation in ("inspect", "status", "export"):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main([operation, *args, "--json"]), 0)
                self.assertEqual(
                    json.loads(output.getvalue()),
                    snapshot(
                        directory,
                        instance="test",
                        at=AT,
                        max_bytes=LIMIT,
                        behavioral=True,
                    ),
                )
            self.assertEqual(
                snapshot(directory, instance="test", at=AT, max_bytes=LIMIT, behavioral=True)["schema"],
                BEHAVIORAL_SCHEMA,
            )
            profiles = _profile_rows(directory)
            self.assertEqual(len(profiles), 2)
            for model in profiles:
                dimensions = cast(dict[str, dict[str, object]], model["dimensions"])
                self.assertEqual(set(dimensions), {name for name, _, _ in DIMENSIONS})
                self.assertEqual(dimensions["steerability"]["evidence"], [])
                self.assertEqual(len(cast(list[object], dimensions["over-refusal"]["evidence"])), 1)
                self.assertEqual(len(cast(list[object], dimensions["over-refusal"]["controls"])), 1)

    def test_correction_and_conflict_keep_explicit_lineage_without_renewing_freshness(self) -> None:
        original = seed(AT)
        claim = original.evidence.claims[0]
        self.assertIsInstance(claim, ModelClaim)
        assert isinstance(claim, ModelClaim)
        assert isinstance(claim.payload, BehavioralMeasure)
        next_at = AT + timedelta(days=1)
        corrected_observation = replace(
            original.evidence.observations[0],
            observation_id="synthetic-correction",
            retrieved_at=next_at,
            fresh_until=next_at,
        )
        amendments = tuple(
            replace(
                claim,
                claim_id=identity,
                observation_id=corrected_observation.observation_id,
                effective_from=next_at,
                revises=claim.claim_id,
                payload=replace(claim.payload, source_digest="e" * 64, value=Decimal(6)),
            )
            for identity in ("synthetic-a", "synthetic-b")
        )
        updated = replace(
            original,
            evidence=original.evidence.extend(observations=(corrected_observation,), claims=amendments),
            revisions=(*original.revisions, (corrected_observation.observation_id, "content-sha256:" + "e" * 64)),
        )
        with TemporaryDirectory() as work:
            path = Path(work)
            before = _publish(path, original)
            after = _publish(path, updated, next_at)
            self.assertNotEqual(before, after)
            self.assertTrue((path / f"{before.sha256}.json").is_file())
            entries = [
                entry
                for profile in _profile_rows(path, next_at)
                for entry in cast(
                    list[dict[str, object]],
                    cast(dict[str, dict[str, object]], profile["dimensions"])["over-refusal"]["evidence"],
                )
            ]
            self.assertNotIn(f"statement:{claim.claim_id}", {entry["statement"] for entry in entries})
            for entry in entries:
                if entry["statement"] in {"statement:synthetic-a", "statement:synthetic-b"}:
                    self.assertEqual((entry["state"], entry["freshness"]), ("conflicting", "stale"))
            with self.assertRaises(ValueError):
                _ = _publish(path, original, next_at)
            refreshed_at = next_at + timedelta(days=1)
            before_refresh = snapshot(path, instance="test", at=refreshed_at, max_bytes=LIMIT, behavioral=True)
            with patch("model_intelligence.or_bench.fetch") as fetch:
                capture = fetch.return_value
                capture.source = SOURCE
                capture.revision = "content-sha256:" + claim.payload.source_digest
                capture.acquired_at = refreshed_at
                capture.data = b"fixture"
                self.assertEqual(refresh(path, at=refreshed_at, max_artifact_bytes=LIMIT, timeout=1), after)
            refreshed = snapshot(path, instance="test", at=refreshed_at, max_bytes=LIMIT, behavioral=True)
            health = cast(dict[str, object], refreshed["health"])
            self.assertEqual(health["correlation"], "matched")
            data = cast(dict[str, object], health["data"])
            self.assertIs(data["succeeded"], True)
            self.assertEqual(data["last_successful_publication_at"], next_at.isoformat())
            self.assertEqual(refreshed["facts"], before_refresh["facts"])
            self.assertEqual((path / "current").read_text(), after.sha256)

    def test_same_sample_conflicts_on_counts_or_coverage_even_at_equal_rates(self) -> None:
        evidence = seed(AT).evidence
        claim = evidence.claims[0]
        assert isinstance(claim, ModelClaim)
        assert isinstance(claim.payload, BehavioralMeasure)
        public = claim.payload

        def owned(counts: Counts) -> BehavioralMeasure:
            return replace(
                public,
                evidence_class="creatidy-evaluation",
                strength="direct",
                control=None,
                value=counts.percent,
                counts=counts,
                sample_size=counts.eligible + counts.excluded,
                repetitions=1,
                environment="local fixture",
                tool_policy="synthetic",
            )

        half = owned(Counts(2, 2, 1, 0, 0, 0))
        for left, right, fields in (
            (half, owned(Counts(100, 100, 50, 0, 0, 0)), {"counts", "sample_size"}),
            (owned(Counts(3, 2, 1, 1, 0, 0)), owned(Counts(3, 2, 1, 0, 0, 1)), {"counts"}),
            (owned(Counts(1, 0, 0, 1, 0, 0)), owned(Counts(1, 0, 0, 0, 0, 1)), {"counts"}),
            (replace(public, sample_size=2), replace(public, sample_size=100), {"sample_size"}),
            (replace(public, sample_size=2), replace(public, sample_size=None), set[str]()),
        ):
            with self.subTest(left=left.counts, right=right.counts, fields=fields):
                self.assertEqual(left.value, right.value)
                earlier = replace(claim, claim_id="a", payload=left)
                alternate = replace(claim, claim_id="b", payload=right)
                retained = replace(evidence, claims=(earlier, alternate))
                view = effective_at(retained, AT)
                self.assertEqual(
                    {item.field: item.claim_ids for item in view.conflicts}, dict.fromkeys(fields, ("a", "b"))
                )
                independent = replace(
                    alternate, payload=replace(right, sampling=replace(right.sampling, sample_id="other"))
                )
                self.assertEqual(effective_at(replace(retained, claims=(earlier, independent)), AT).conflicts, ())
                correction = replace(alternate, revises=earlier.claim_id)
                corrected = effective_at(replace(retained, claims=(earlier, correction)), AT)
                self.assertEqual((corrected.models, corrected.conflicts), ((correction,), ()))

    def test_refresh_retains_digest_on_retrieval_failure_and_repeated_capture(self) -> None:
        with TemporaryDirectory() as work:
            path = Path(work)
            current = _publish(path, seed(AT))
            later = AT + timedelta(days=1)
            with patch("model_intelligence.or_bench.fetch", side_effect=ValueError("fake outage")):
                self.assertEqual(refresh(path, at=later, max_artifact_bytes=LIMIT, timeout=1), current)
            view = snapshot(path, instance="test", at=later, max_bytes=LIMIT, behavioral=True)
            health = cast(dict[str, object], view["health"])
            self.assertEqual(health["correlation"], "matched")
            self.assertIs(cast(dict[str, object], health["data"])["succeeded"], False)
            with (
                patch("model_intelligence.or_bench.fetch") as fetch,
                patch(
                    "model_intelligence.or_bench.normalize",
                    return_value=seed(later),
                ),
            ):
                fetch.return_value.revision = "synthetic-pin"
                fetch.return_value.data = b"fixture"
                self.assertEqual(refresh(path, at=later, max_artifact_bytes=LIMIT, timeout=1), current)
                fetch.assert_called_once_with(SOURCE, at=later, timeout=1)
            self.assertEqual((path / "current").read_text(), current.sha256)

    def test_restricted_observation_cannot_back_behavior(self) -> None:
        cut = seed(AT)
        first, *rest = cut.evidence.observations
        with self.assertRaisesRegex(ValueError, "not-public"):
            _ = replace(
                cut, evidence=replace(cut.evidence, observations=(replace(first, distribution="restricted"), *rest))
            )

    def test_independent_behavioral_source_cannot_supersede_prior_source(self) -> None:
        cut = seed(AT)
        original = cut.evidence.claims[0]
        assert isinstance(original, ModelClaim)
        assert isinstance(original.payload, BehavioralMeasure)
        observation = replace(cut.evidence.observations[0], observation_id="source-b-observation", source_id="source-b")
        claim = replace(
            original,
            claim_id="source-b-claim",
            observation_id=observation.observation_id,
            payload=replace(original.payload, sampling=replace(original.payload.sampling, source_id="source-b")),
        )
        scope = replace(cut.applicability, source_ids=cut.applicability.source_ids | {"source-b"})
        revisions = (*cut.revisions, (observation.observation_id, "content-sha256:" + original.payload.source_digest))
        _ = PublicEvidence(scope, cut.evidence.extend(observations=(observation,), claims=(claim,)), revisions)
        with self.assertRaisesRegex(ValueError, "revision must reference comparable retained history"):
            _ = PublicEvidence(
                scope,
                cut.evidence.extend(observations=(observation,), claims=(replace(claim, revises=original.claim_id),)),
                revisions,
            )
