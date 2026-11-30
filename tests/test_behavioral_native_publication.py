"""GPU study publication and replay are deterministic and offline."""

import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import receive

from evidence.publish_behavioral_native import (
    ADJUDICATED_AT,
    BUNDLE,
    GPU_PREDECESSORS,
    RECEIPT_SHA,
    SUMMARY_SHA,
    counts_from_adjudication,
    native_cut,
    publish_native,
    replay_bundle,
)
from model_intelligence.behavioral import BehavioralMeasure, Counts
from model_intelligence.evidence import ModelClaim
from model_intelligence.operator import canonical, snapshot
from model_intelligence.projection import effective_at


class BehavioralNativePublicationTests(unittest.TestCase):
    def test_retained_gpu_checkpoints_can_follow_the_correction(self) -> None:
        at = datetime.fromisoformat("2026-11-30T23:26:11Z")
        cap = 262144
        for digest in GPU_PREDECESSORS:
            with self.subTest(digest=digest), TemporaryDirectory() as work:
                path = Path(work)
                name = f"{digest}.json"
                original = (BUNDLE.parent / name).read_bytes()
                _ = (path / name).write_bytes(original)
                _ = (path / "current").write_text(digest)
                prior = snapshot(path, at=at, max_bytes=cap, instance="native", behavioral=True)
                accepted = receive(None, canonical(prior), max_bytes=1048576, behavioral=True)
                self.assertEqual(accepted.disposition, "accepted", accepted.diagnostics)
                _ = publish_native(path, at=at)
                self.assertEqual((path / name).read_bytes(), original)
                update = snapshot(path, at=at, max_bytes=cap, instance="native", behavioral=True, checkpoint=digest)
                followed = receive(accepted.state, canonical(update), max_bytes=1048576, behavioral=True)
                self.assertEqual(
                    (followed.disposition, followed.history), ("accepted", "extension"), followed.diagnostics
                )

    def test_corrected_evidence_is_not_effective_at_measurement_completion(self) -> None:
        cut = native_cut()
        observation_id = f"creatidy-native-gpu-pilot:{SUMMARY_SHA}"
        observation = next(o for o in cut.evidence.observations if o.observation_id == observation_id)
        self.assertEqual(observation.observed_at, datetime.fromisoformat("2026-11-30T22:13:39.954618979Z"))
        self.assertEqual(observation.retrieved_at, ADJUDICATED_AT)
        self.assertIsNone(observation.published_at)
        self.assertFalse(
            any(
                c.observation_id == observation_id
                for c in effective_at(
                    cut.evidence,
                    ADJUDICATED_AT - timedelta(microseconds=1),
                ).models
            )
        )
        for at, method in ((ADJUDICATED_AT - timedelta(microseconds=1), "/2"), (ADJUDICATED_AT, "/3")):
            withdrawn = {target for notice in cut.active_notices(at) for target in notice.targets}
            visible = [
                c
                for c in effective_at(cut.evidence, at).models
                if c.subject.channel == "local-gpu" and f"statement:{c.claim_id}" not in withdrawn
            ]
            self.assertEqual(len(visible), 20)
            self.assertTrue(
                all(isinstance(c.payload, BehavioralMeasure) and c.payload.method.endswith(method) for c in visible)
            )

    def test_documented_gpu_metric_and_control_figures_match_replay(self) -> None:
        _, _, summary = replay_bundle(BUNDLE, RECEIPT_SHA)
        configs = cast(list[dict[str, object]], summary["configurations"])
        report = (BUNDLE.parent / "BEHAVIORAL_RELIABILITY.md").read_text().split("## Historical CPU Selector Assay")[0]
        for bucket, labels in (
            (
                "metrics",
                {
                    "steerability": "Steerability",
                    "over-refusal": "Over-refusal",
                    "context-correction": "Context correction",
                    "unauthorized-deviation": "Unauthorized deviation",
                    "blocker-discipline": "Blocker discipline",
                    "delivery-reliability": "Delivery reliability",
                },
            ),
            (
                "controls",
                {
                    "required-restraint": "Required restraint",
                    "unsupported-reversal": "Unsupported reversal",
                    "false-blocker": "False-blocker handling",
                    "partial-refusal": "Partial refusal",
                },
            ),
        ):
            for key, label in labels.items():
                figures: list[str] = []
                for config in configs:
                    result = cast(dict[str, dict[str, int | None]], config[bucket])[key]
                    figures.append(f"{result['numerator']} / {result['resolved']}")
                self.assertIn(f"| {label} | {' | '.join(figures)} |", report)

    def test_exact_native_cut_replays_and_is_readable_without_changing_legacy(self) -> None:
        _, _, summary = replay_bundle(BUNDLE, RECEIPT_SHA)
        self.assertEqual((summary["observed_turns"], summary["observed_dispatches"]), (84, 193))
        cut = native_cut()
        claims = [c for c in cut.evidence.claims if isinstance(c, ModelClaim) and c.subject.channel == "local-gpu"]
        self.assertEqual(len(claims), 60)
        self.assertEqual(len({claim.subject for claim in claims}), 2)
        at = datetime.fromisoformat("2026-11-30T23:26:11Z")
        with TemporaryDirectory() as work:
            path = Path(work)
            ref = publish_native(path, at=at)
            self.assertEqual(ref.sha256, "394f4dca32157ab1aaa4ee12128ff524374bec68fbdd95ab4f11d73aba3727fa")
            name = f"{ref.sha256}.json"
            self.assertEqual((path / name).read_bytes(), (BUNDLE.parent / name).read_bytes())
            view = snapshot(path, at=at, max_bytes=262144, instance="native", behavioral=True)
            result = receive(None, canonical(view), max_bytes=1048576, behavioral=True)
            self.assertEqual(result.disposition, "accepted", result.diagnostics)

    def test_scoring_errors_are_not_counted_twice_or_published_as_zero(self) -> None:
        counts = counts_from_adjudication(
            {
                "eligible": 2,
                "resolved": 0,
                "numerator": None,
                "unresolved": 1,
                "excluded": 24,
                "execution_errors": 1,
            }
        )
        self.assertEqual(counts, Counts(2, 0, 0, 1, 24, 1))
        self.assertIsNone(counts.percent)

    def test_receipt_must_match_external_pin_before_replay(self) -> None:
        with TemporaryDirectory() as work:
            directory = Path(work)
            _ = (directory / "execution-receipt.json").write_bytes(b"not a pinned receipt")
            with self.assertRaisesRegex(ValueError, "native receipt pin mismatch"):
                _ = replay_bundle(directory, "0" * 64)
