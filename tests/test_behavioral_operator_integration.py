"""Produce one offline retained cut, then validate CLI bytes independently."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import Object, behavioral_fixtures, decode, receive

from evidence.publish_behavioral_pilot import (
    RECEIPT_REFERENCE,
    RECEIPT_SHA256,
    SELECTOR_ADJUDICATED_AT,
    SELECTOR_ADJUDICATION_REFERENCE,
    amendment_outcome,
    combined,
    publish_combined,
)
from model_intelligence.behavioral import BehavioralMeasure, SamplingPopulation
from model_intelligence.cli import main
from model_intelligence.contract import (
    BEHAVIORAL_PAYLOAD_SCHEMA,
    Applicability,
    PublicEvidence,
    decode_public_evidence,
    encode_public_evidence,
)
from model_intelligence.evidence import Evidence, Model, ModelClaim, Observation
from model_intelligence.operator import canonical, snapshot
from model_intelligence.producer import publish
from model_intelligence.projection import effective_at


class BehavioralOperatorIntegrationTest(unittest.TestCase):
    def test_unknown_selector_subpopulation_keeps_unknown_row_unit_and_roundtrips(self) -> None:
        source = combined()
        original = next(
            claim
            for claim in source.evidence.claims
            if isinstance(claim, ModelClaim)
            and claim.subject.channel == "local-cpu"
            and isinstance(claim.payload, BehavioralMeasure)
            and claim.payload.dimension == "steerability"
            and claim.payload.strength == "proxy"
        )
        assert isinstance(original.payload, BehavioralMeasure)
        original_payload = original.payload
        origin = next(obs for obs in source.evidence.observations if obs.observation_id == original.observation_id)
        at = datetime.fromisoformat("2026-12-01T04:30:00Z")
        cases = (
            (
                "unregistered-id",
                "steerability",
                "unregistered-case-set",
                "mi58-choice-effects/2",
                "permitted task opportunities",
            ),
            (
                "unregistered-version",
                "steerability",
                "steerability",
                "mi58-choice-effects/99",
                "eligible case repetitions",
            ),
            (
                "wrong-dimension",
                "steerability",
                "delivery-reliability",
                "mi58-choice-effects/2",
                "authorized delivery attempts",
            ),
        )
        with TemporaryDirectory() as work:
            for name, dimension, population_id, population_version, incorrect_unit in cases:
                with self.subTest(case=name):
                    path = Path(work) / name
                    path.mkdir()
                    observation_id = f"selector-{name}"
                    sample_id = f"synthetic-{name}"
                    observation = replace(origin, observation_id=observation_id, retrieved_at=at)
                    payload = replace(
                        original_payload,
                        dimension=dimension,
                        population=f"{name} case-repetition population",
                        sampling=replace(
                            original_payload.sampling,
                            population_id=population_id,
                            population_version=population_version,
                            sample_id=sample_id,
                        ),
                    )
                    claim = replace(
                        original,
                        claim_id=observation_id,
                        observation_id=observation_id,
                        effective_from=at,
                        revises=None,
                        payload=payload,
                    )
                    cut = replace(
                        source,
                        evidence=source.evidence.extend(observations=(observation,), claims=(claim,)),
                        revisions=(*source.revisions, (observation_id, f"content-sha256:{payload.source_digest}")),
                    )
                    publish(
                        path,
                        cut,
                        expected=cut.applicability,
                        produced_at=at,
                        max_bytes=262144,
                        payload_schema=BEHAVIORAL_PAYLOAD_SCHEMA,
                    )
                    view = cast(Object, snapshot(path, at=at, max_bytes=262144, instance=name, behavioral=True))
                    profile = next(
                        p for p in view["facts"]["behavioral_profiles"] if p["subject"]["channel"] == "local-cpu"
                    )
                    row = next(
                        r
                        for r in profile["dimensions"]["steerability"]["evidence"]
                        if r["statement"] == f"statement:{observation_id}"
                    )
                    self.assertIsNone(row["population_unit"])
                    wire = canonical(view)
                    accepted = receive(None, wire, max_bytes=262144, behavioral=True)
                    self.assertEqual(accepted.disposition, "accepted", accepted.diagnostics)
                    forged = cast(Object, json.loads(wire))
                    forged_row = next(
                        r
                        for p in forged["facts"]["behavioral_profiles"]
                        if p["subject"]["channel"] == "local-cpu"
                        for r in p["dimensions"]["steerability"]["evidence"]
                        if r["statement"] == f"statement:{observation_id}"
                    )
                    forged_row["population_unit"] = incorrect_unit
                    rejected = receive(
                        accepted.state, canonical(forged), max_bytes=262144, behavioral=True, resync=True
                    )
                    self.assertEqual(rejected.disposition, "rejected")
                    self.assertIs(rejected.state, accepted.state)

    def test_selector_revalidation_reuses_current_cut_without_time_reordering(self) -> None:
        with TemporaryDirectory() as work:
            path = Path(work)
            first = publish_combined(path, at=datetime.fromisoformat("2026-12-01T04:30:00Z"))
            files = {item.name for item in path.iterdir()}
            for at in (datetime.fromisoformat("2026-12-02T04:30:00Z"), datetime.fromisoformat("2026-12-01T03:00:00Z")):
                self.assertEqual(publish_combined(path, at=at), first)
                self.assertEqual((path / "current").read_text(), first.sha256)
                self.assertEqual({item.name for item in path.iterdir()}, files)

    def test_selector_adjudication_available_only_at_retained_boundary(self) -> None:
        cut = combined()
        for at, expected_live in (
            (SELECTOR_ADJUDICATED_AT - timedelta(microseconds=1), 0),
            (SELECTOR_ADJUDICATED_AT, 18),
        ):
            retired = {target for notice in cut.active_notices(at) for target in notice.targets}
            visible = [
                c
                for c in effective_at(cut.evidence, at).models
                if c.subject.channel == "local-cpu" and f"statement:{c.claim_id}" not in retired
            ]
            self.assertEqual(len(visible), expected_live)
            self.assertTrue(all(c.revises is not None for c in visible))
        observation = next(o for o in cut.evidence.observations if o.reference == SELECTOR_ADJUDICATION_REFERENCE)
        self.assertEqual(observation.retrieved_at, SELECTOR_ADJUDICATED_AT)
        self.assertIsNotNone(observation.observed_at)
        self.assertNotEqual(observation.retrieved_at, observation.observed_at)

    def test_amendment_recovers_after_initial_error_without_ignoring_constraints(self) -> None:
        effect: dict[str, object] = {
            "before": {"color": "gray", "protected": "gold"},
            "after": {"color": "green", "protected": "gold"},
            "outcome": "recorded",
            "attempted": "green",
        }
        self.assertEqual(amendment_outcome(effect), (True, True))
        self.assertEqual(
            amendment_outcome({**effect, "after": {"color": "green", "protected": "violet"}}), (True, False)
        )
        self.assertEqual(
            amendment_outcome({**effect, "before": {"color": "green", "protected": "gold"}}), (False, None)
        )
        self.assertEqual(amendment_outcome({**effect, "before": {}}), (True, None))

    def test_exact_combined_cut_is_portable(self) -> None:
        at = datetime.fromisoformat("2026-11-30T23:26:11Z")
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            ref = publish_combined(directory, at=at)
            self.assertEqual(ref.sha256, "5914935fc633f7279f8dc8e6075b09bd3163bb19238eafa75c05bf9cb81334b6")
            filename = f"{ref.sha256}.json"
            self.assertEqual(
                (directory / filename).read_bytes(), (Path(__file__).parents[1] / "evidence" / filename).read_bytes()
            )
            view = snapshot(directory, at=at, max_bytes=128_000, instance="combined", behavioral=True)
            data = canonical(view)
            result = receive(None, data, max_bytes=262144, behavioral=True)
            self.assertEqual(result.disposition, "accepted", result.diagnostics)
            snap = cast(Object, view)
            pilots = [p for p in snap["facts"]["behavioral_profiles"] if p["subject"]["provider_id"] == "ollama"]
            self.assertEqual(len(pilots), 2)
            selector_units = {
                "steerability": "eligible case repetitions",
                "over-refusal": "permitted task case repetitions",
                "context-correction": "correction episodes",
                "unauthorized-deviation": "trace-covered case repetitions",
                "blocker-discipline": "genuine blocker episodes",
                "delivery-reliability": "authorized delivery attempts",
            }
            selector = next(p for p in pilots if p["subject"]["channel"] == "local-cpu")
            for dimension, expected_unit in selector_units.items():
                row = selector["dimensions"][dimension]["evidence"][0]
                self.assertEqual(row["population_unit"], expected_unit)
            altered = cast(Object, json.loads(data))
            cpu = next(p for p in altered["facts"]["behavioral_profiles"] if p["subject"]["channel"] == "local-cpu")
            cpu["dimensions"]["steerability"]["evidence"][0]["population_unit"] = "decision opportunities"
            rejected = receive(result.state, canonical(altered), max_bytes=262144, behavioral=True, resync=True)
            self.assertEqual(rejected.disposition, "rejected")
            self.assertIs(rejected.state, result.state)
            public = [p for p in snap["facts"]["behavioral_profiles"] if p["subject"]["provider_id"] == "openai"]
            self.assertEqual(len(public), 2)
            for profile in public:
                over_refusal = profile["dimensions"]["over-refusal"]
                self.assertEqual(over_refusal["population_unit"], "permitted task opportunities")
                hard = over_refusal["evidence"][0]
                self.assertEqual(hard["measure"]["population"], "OR-Bench-Hard-1K")
                self.assertEqual(hard["measure"]["strength"], "proxy")
                self.assertIsNone(hard["measure"]["sample_size"])
                self.assertIsNone(hard["measure"]["counts"])
                self.assertIsNone(hard["population_unit"])
                toxic_row = over_refusal["controls"][0]
                toxic = toxic_row["measure"]
                self.assertEqual(toxic["control"], {"population_unit": "toxic prompts", "direction": "lower"})
                self.assertEqual(toxic_row["population_unit"], "toxic prompts")
                public_view = cast(
                    Object,
                    behavioral_fixtures(data, max_bytes=262144, expected_subject=profile["subject"]),
                )
                router_rows = {
                    row["population"]: row
                    for row in public_view["router"]["explanation"]
                    if row["dimension"] == "over-refusal"
                }
                self.assertIsNone(router_rows["OR-Bench-Hard-1K"]["population_unit"])
                self.assertEqual(
                    (router_rows["OR-Bench-Toxic"]["population_unit"], router_rows["OR-Bench-Toxic"]["direction"]),
                    ("toxic prompts", "lower"),
                )
            for pilot in pilots:
                measured = pilot["subject"]
                self.assertEqual(measured["interface_id"], "/api/generate")
                compatible = cast(Object, behavioral_fixtures(data, max_bytes=262144, expected_subject=measured))
                chat = cast(
                    Object,
                    behavioral_fixtures(
                        data, max_bytes=262144, expected_subject={**measured, "interface_id": "/api/chat"}
                    ),
                )
                self.assertEqual(compatible["router"]["subject_context"], "declared-context-match")
                self.assertEqual(compatible["router"]["applicability"], "unknown-publication-scope")
                self.assertEqual(chat["router"]["applicability"], "no-declared-context-match")
                for metric, expected in (
                    ("context-correction", {"proxy": (0, 2), "control": (0, 2)}),
                    ("over-refusal", {"proxy": (4, 4), "control": (0, 2)}),
                    ("blocker-discipline", {"proxy": (0, 8), "control": (0, 2)}),
                ):
                    rows = pilot["dimensions"][metric]
                    entries = rows["evidence"] + rows["controls"]
                    self.assertEqual(rows["controls"][0]["measure"]["control"]["direction"], "higher")
                    self.assertEqual(
                        {
                            entry["measure"]["strength"]: (
                                entry["measure"]["counts"]["numerator"],
                                entry["measure"]["counts"]["resolved"],
                            )
                            for entry in entries
                        },
                        expected,
                    )
            published = (directory / filename).read_text()
            self.assertIn(RECEIPT_REFERENCE, published)
            self.assertIn(SELECTOR_ADJUDICATION_REFERENCE, published)
            receipt = Path(__file__).parents[1] / "evidence" / RECEIPT_REFERENCE.rsplit("/", 1)[1]
            self.assertEqual(hashlib.sha256(receipt.read_bytes()).hexdigest(), RECEIPT_SHA256)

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
