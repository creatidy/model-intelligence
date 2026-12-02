import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from unittest.mock import patch

from portable_operator_consumer import Object, behavioral_fixtures, decode, receive

from model_intelligence.behavioral import DIMENSIONS, BehavioralMeasure, Counts, SamplingPopulation
from model_intelligence.cli import main
from model_intelligence.contract import (
    BEHAVIORAL_PAYLOAD_SCHEMA,
    Applicability,
    PublicEvidence,
    SourceNotice,
    decode_public_evidence,
    encode_public_evidence,
)
from model_intelligence.evidence import Evidence, Model, ModelClaim, Observation
from model_intelligence.operator import BEHAVIORAL_SCHEMA, canonical, snapshot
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
            data = (directory / f"{DIGEST}.json").read_bytes()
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


class BehavioralOperatorIntegrationTest(unittest.TestCase):
    def test_real_retained_publication_cli_and_independent_reader(self) -> None:
        at = datetime(2026, 11, 30, 11, tzinfo=UTC)
        later = at + timedelta(hours=1)
        maximum = 128_000
        model = Model("example", "fixture", "requested", configuration=(("effort", "none"),))
        observation = Observation(
            "reported",
            "synthetic",
            "community",
            "measurement",
            "https://example.invalid/fixture",
            at,
            "public",
            "fixture-not-third-party-data",
            fresh_until=later,
        )
        measure = BehavioralMeasure(
            dimension="over-refusal",
            evidence_class="public",
            strength="proxy",
            study="fixture",
            population="subset",
            method="synthetic-v1",
            evaluator="fixture",
            native_metric="refusal rate",
            unit="%",
            value=Decimal("1.5"),
            source_digest=hashlib.sha256(b"synthetic source").hexdigest(),
            environment=None,
            tool_policy=None,
            sample_size=None,
            repetitions=None,
            counts=None,
            limitations="Synthetic example only.",
            sampling=SamplingPopulation("synthetic", "permitted-fixtures", "1", "sample-a"),
        )
        claim = ModelClaim(model, measure, claim_id="proxy", observation_id="reported", effective_from=at)
        app = Applicability("fixture-behavioral", None, None, frozenset({"synthetic"}))
        pin = "content-sha256:" + measure.source_digest
        cut = PublicEvidence(app, Evidence((observation,), (claim,)), (("reported", pin),))

        artifact, reference = encode_public_evidence(cut, produced_at=at, payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA)
        for sampling, error in (
            (None, "payload-shape"),
            ({**asdict(measure.sampling), "population_version": 1}, "payload-text"),
            ({**asdict(measure.sampling), "source_id": "unbound"}, "behavioral-sampling-source-mismatch"),
        ):
            with self.subTest(wire_sampling=sampling):
                frame = cast(Object, json.loads(artifact))
                payload = cast(Object, json.loads(frame["payload"]))
                measure_row = payload["statements"][0]["value"]
                if sampling is None:
                    measure_row.pop("sampling")
                else:
                    measure_row["sampling"] = sampling
                frame["payload"] = canonical(payload).decode()
                bad_artifact = canonical(frame)
                bad_reference = replace(reference, sha256=hashlib.sha256(bad_artifact).hexdigest())
                with self.assertRaisesRegex(ValueError, error):
                    _ = decode_public_evidence(
                        bad_artifact,
                        bad_reference,
                        max_bytes=maximum,
                        supported_payload_schemas=frozenset({BEHAVIORAL_PAYLOAD_SCHEMA}),
                    )

        for field in ("source_id", "population_id", "population_version", "sample_id"):
            with self.subTest(field=field):
                sampling = replace(measure.sampling, **{field: "independent"})
                other_observation = replace(observation, observation_id="other", source_id=sampling.source_id)
                other = replace(
                    claim,
                    claim_id="independent",
                    observation_id="other",
                    payload=replace(measure, sampling=sampling, value=Decimal("4.2")),
                )
                retained = cut.evidence.extend(observations=(other_observation,), claims=(other,))
                self.assertEqual(effective_at(retained, at).conflicts, ())
                with self.assertRaisesRegex(ValueError, "revision must reference comparable retained history"):
                    _ = cut.evidence.extend(
                        observations=(other_observation,), claims=(replace(other, revises=claim.claim_id),)
                    )
        with self.assertRaisesRegex(ValueError, "behavioral-sampling-source-mismatch"):
            _ = Evidence((replace(observation, source_id="unknown"),), (claim,))
        conflict = cut.evidence.extend(
            claims=(replace(claim, claim_id="alternate", payload=replace(measure, value=Decimal(2))),)
        )
        self.assertEqual([item.claim_ids for item in effective_at(conflict, at).conflicts], [("alternate", "proxy")])

        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            public_schema = "mi.public-evidence-working/3"
            ref = publish(directory, cut, expected=app, produced_at=at, max_bytes=maximum, payload_schema=public_schema)
            args = [scratch, "--instance", "fixture", "--at", at.isoformat(), "--max-bytes", str(maximum)]

            def output(operation: str, *extra: str) -> bytes:
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    self.assertEqual(main([operation, *args, *extra]), 0)
                return stdout.getvalue().encode()

            data = output("export", "--behavioral")
            self.assertEqual(data, output("status", "--behavioral", "--json"))
            self.assertEqual(data, output("inspect", "--behavioral", "--json"))
            first = receive(None, data, max_bytes=maximum, behavioral=True)
            self.assertEqual(first.disposition, "accepted", first.diagnostics)
            self.assertEqual(decode(output("export"), max_bytes=maximum)["schema"], "mi.operator-working/1")
            self.assertEqual(receive(None, data, max_bytes=maximum).disposition, "rejected")
            self.assertIsNotNone(first.state)

            subject: dict[str, object] = {**asdict(model), "configuration": [["effort", "none"]]}
            views = cast(Object, behavioral_fixtures(data, max_bytes=maximum, expected_subject=subject))
            self.assertEqual(views["kernel"]["reference"], asdict(ref))
            self.assertEqual(views["router"]["subject_context"], "declared-context-match")
            self.assertEqual(views["router"]["applicability"], "unknown-publication-scope")
            console = views["console"]["profiles"][0]["dimensions"]["over-refusal"]["evidence"][0]
            self.assertEqual(console["state"], "reported")
            self.assertEqual(console["freshness"], "bounded")
            self.assertEqual(console["measure"]["value"], "1.5")
            self.assertEqual(console["provenance"]["revision"], pin)

            revised_observation = replace(observation, observation_id="corrected", retrieved_at=later, fresh_until=None)
            corrected_digest = hashlib.sha256(b"corrected synthetic source").hexdigest()
            corrected = replace(
                claim,
                claim_id="correction",
                observation_id="corrected",
                effective_from=later,
                revises="proxy",
                payload=replace(measure, value=Decimal("1.25"), source_digest=corrected_digest),
            )
            update = PublicEvidence(
                app,
                Evidence((observation, revised_observation), (claim, corrected)),
                (("reported", pin), ("corrected", "v2;sha256:" + corrected_digest)),
            )
            newer = publish(
                directory,
                update,
                expected=app,
                produced_at=later,
                max_bytes=maximum,
                payload_schema=public_schema,
            )
            pending_bytes = output("export", "--behavioral", "--checkpoint", ref.sha256)
            pending = receive(first.state, pending_bytes, max_bytes=maximum, behavioral=True)
            self.assertEqual((pending.disposition, pending.history), ("accepted", "extension"), pending.diagnostics)
            pending_facts = cast(Object, cast(Object, json.loads(pending_bytes))["facts"])
            self.assertEqual(pending_facts["latest"], ["statement:correction"])
            self.assertEqual(pending_facts["future"], ["statement:correction"])
            self.assertEqual(pending_facts["projection"]["models"], ["statement:proxy"])
            self.assertEqual(pending_facts["unknown_freshness"], ["observation:corrected"])
            self.assertEqual(pending_facts["stale"], [])
            args[4] = later.isoformat()
            updated_bytes = output("export", "--behavioral", "--checkpoint", ref.sha256)
            follow = receive(
                first.state,
                updated_bytes,
                max_bytes=maximum,
                behavioral=True,
            )
            self.assertEqual((follow.disposition, follow.history), ("accepted", "extension"), follow.diagnostics)
            self.assertIsNotNone(follow.state)
            assert follow.state is not None
            self.assertEqual(follow.state.cut_sha256, newer.sha256)
            updated_facts = cast(Object, cast(Object, json.loads(updated_bytes))["facts"])
            self.assertEqual(updated_facts["latest"], ["statement:correction"])
            self.assertEqual(updated_facts["future"], [])
            self.assertEqual(updated_facts["projection"]["models"], ["statement:correction"])
            self.assertEqual(updated_facts["unknown_freshness"], ["observation:corrected"])
            self.assertEqual(updated_facts["stale"], ["observation:reported"])
            updated_view = cast(Object, behavioral_fixtures(updated_bytes, max_bytes=maximum, expected_subject=subject))
            entries = updated_view["console"]["profiles"][0]["dimensions"]["over-refusal"]["evidence"]
            self.assertEqual(len(entries), 1)
            self.assertEqual((entries[0]["statement"], entries[0]["state"]), ("statement:correction", "reported"))
            self.assertEqual(entries[0]["measure"]["sampling"], asdict(measure.sampling))
            old = receive(follow.state, data, max_bytes=maximum, behavioral=True)
            self.assertEqual(old.disposition, "resync-required")
            self.assertIs(old.state, follow.state)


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
