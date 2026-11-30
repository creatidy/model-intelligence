"""Produce one offline retained cut, then validate CLI bytes independently."""

import hashlib
import io
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import Object, behavioral_fixtures, decode, receive

from evidence.publish_behavioral_pilot import publish_combined
from model_intelligence.behavioral import BehavioralMeasure
from model_intelligence.cli import main
from model_intelligence.contract import Applicability, PublicEvidence
from model_intelligence.evidence import Evidence, Model, ModelClaim, Observation
from model_intelligence.operator import canonical, snapshot
from model_intelligence.producer import publish


class BehavioralOperatorIntegrationTest(unittest.TestCase):
    def test_exact_combined_cut_is_portable(self) -> None:
        at = datetime.fromisoformat("2026-11-30T11:40:30Z")
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            ref = publish_combined(directory, at=at)
            self.assertEqual(ref.sha256, "ad9d5a11483b3c12dd3f14fc9d5e1f56ca6c5ed94f93849769db579e414becf8")
            filename = f"{ref.sha256}.json"
            self.assertEqual(
                (directory / filename).read_bytes(), (Path(__file__).parents[1] / "evidence" / filename).read_bytes()
            )
            view = snapshot(directory, at=at, max_bytes=128_000, instance="combined", behavioral=True)
            result = receive(None, canonical(view), max_bytes=128_000, behavioral=True)
            self.assertEqual(result.disposition, "accepted", result.diagnostics)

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
        )
        claim = ModelClaim(model, measure, claim_id="proxy", observation_id="reported", effective_from=at)
        app = Applicability("fixture-behavioral", None, None, frozenset({"synthetic"}))
        pin = "content-sha256:" + measure.source_digest
        cut = PublicEvidence(app, Evidence((observation,), (claim,)), (("reported", pin),))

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
            self.assertEqual(views["router"]["applicability"], "declared-context-match")
            console = views["console"]["profiles"][0]["dimensions"]["over-refusal"]["evidence"][0]
            self.assertEqual(console["state"], "reported")
            self.assertEqual(console["freshness"], "unknown")
            self.assertEqual(console["measure"]["value"], "1.5")
            self.assertEqual(console["provenance"]["revision"], pin)

            revised_observation = replace(observation, observation_id="corrected", retrieved_at=later)
            corrected = replace(
                claim,
                claim_id="correction",
                observation_id="corrected",
                effective_from=later,
                revises="proxy",
                payload=replace(measure, value=Decimal("1.25")),
            )
            update = PublicEvidence(
                app,
                Evidence((observation, revised_observation), (claim, corrected)),
                (("reported", pin), ("corrected", "v2;sha256:" + measure.source_digest)),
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
            follow = receive(
                first.state,
                output("export", "--behavioral", "--checkpoint", ref.sha256),
                max_bytes=maximum,
                behavioral=True,
            )
            self.assertEqual((follow.disposition, follow.history), ("accepted", "extension"), follow.diagnostics)
            self.assertIsNotNone(follow.state)
            assert follow.state is not None
            self.assertEqual(follow.state.cut_sha256, newer.sha256)
            old = receive(follow.state, data, max_bytes=maximum, behavioral=True)
            self.assertEqual(old.disposition, "resync-required")
            self.assertIs(old.state, follow.state)
