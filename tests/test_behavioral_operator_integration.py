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

from evidence.publish_behavioral_pilot import RECEIPT_REFERENCE, RECEIPT_SHA256, amendment_outcome, publish_combined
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
        at = datetime.fromisoformat("2026-11-30T12:07:58Z")
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            ref = publish_combined(directory, at=at)
            self.assertEqual(ref.sha256, "8f9099300b8de417649943d26548780cc60f086764513e12146434015ad5f895")
            filename = f"{ref.sha256}.json"
            self.assertEqual(
                (directory / filename).read_bytes(), (Path(__file__).parents[1] / "evidence" / filename).read_bytes()
            )
            view = snapshot(directory, at=at, max_bytes=128_000, instance="combined", behavioral=True)
            result = receive(None, canonical(view), max_bytes=128_000, behavioral=True)
            self.assertEqual(result.disposition, "accepted", result.diagnostics)
            snap = cast(Object, view)
            pilots = [p for p in snap["facts"]["behavioral_profiles"] if p["subject"]["provider_id"] == "ollama"]
            self.assertEqual(len(pilots), 2)
            public = [p for p in snap["facts"]["behavioral_profiles"] if p["subject"]["provider_id"] == "openai"]
            self.assertEqual(len(public), 2)
            for profile in public:
                toxic = profile["dimensions"]["over-refusal"]["controls"][0]["measure"]
                self.assertEqual(toxic["control"], {"population_unit": "toxic prompts", "direction": "lower"})
            for pilot in pilots:
                measured = pilot["subject"]
                self.assertEqual(measured["interface_id"], "/api/generate")
                compatible = cast(
                    Object, behavioral_fixtures(canonical(view), max_bytes=128_000, expected_subject=measured)
                )
                chat = cast(
                    Object,
                    behavioral_fixtures(
                        canonical(view), max_bytes=128_000, expected_subject={**measured, "interface_id": "/api/chat"}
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
            self.assertIn(RECEIPT_REFERENCE, (directory / filename).read_text())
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
            self.assertEqual(console["freshness"], "unknown")
            self.assertEqual(console["measure"]["value"], "1.5")
            self.assertEqual(console["provenance"]["revision"], pin)

            revised_observation = replace(observation, observation_id="corrected", retrieved_at=later)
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
            updated_view = cast(Object, behavioral_fixtures(updated_bytes, max_bytes=maximum, expected_subject=subject))
            entries = updated_view["console"]["profiles"][0]["dimensions"]["over-refusal"]["evidence"]
            self.assertEqual(len(entries), 1)
            self.assertEqual((entries[0]["statement"], entries[0]["state"]), ("statement:correction", "reported"))
            self.assertEqual(entries[0]["measure"]["sampling"], asdict(measure.sampling))
            old = receive(follow.state, data, max_bytes=maximum, behavioral=True)
            self.assertEqual(old.disposition, "resync-required")
            self.assertIs(old.state, follow.state)
