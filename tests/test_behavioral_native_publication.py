"""GPU study publication and replay are deterministic and offline."""

import hashlib
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from portable_operator_consumer import Object, receive

from evidence.publish_behavioral_native import (
    ADJUDICATED_AT,
    BUNDLE,
    GPU_PREDECESSORS,
    RECEIPT_SHA,
    SUMMARY_SHA,
    V2_ADJUDICATED_AT,
    V3_ADJUDICATED_AT,
    V4_ADJUDICATED_AT,
    V5_ADJUDICATED_AT,
    V6_ADJUDICATED_AT,
    assert_v6_measurement_parity,
    counts_from_adjudication,
    native_cut,
    publish_native,
    replay_bundle,
)
from model_intelligence.behavioral import Counts
from model_intelligence.evidence import ModelClaim
from model_intelligence.operator import canonical, snapshot
from model_intelligence.projection import effective_at


class BehavioralNativePublicationTests(unittest.TestCase):
    def test_documented_replay_digests_match_retained_v11_and_v12_files(self) -> None:
        root = Path(__file__).resolve().parents[1]
        guide = (root / "evidence" / "BEHAVIORAL_RELIABILITY.md").read_text(encoding="utf-8")
        v11 = json.loads((BUNDLE / "summary-v11.json").read_bytes())
        v12_bytes = (BUNDLE / "summary-v12.json").read_bytes()
        v12_sha256 = hashlib.sha256(v12_bytes).hexdigest()
        self.assertIn(v11["fact_ledger_sha256"], guide)
        self.assertIn(v12_sha256, guide)
        self.assertIn(v12_sha256, (BUNDLE / "summary-v12.sha256").read_text(encoding="utf-8"))

    def test_identical_replay_does_not_replace_active_cut_at_a_new_time(self) -> None:
        measured_at = datetime.fromisoformat("2026-11-30T22:13:39.954618+00:00")
        later = datetime.fromisoformat("2026-12-02T03:00:00Z")
        earlier = datetime.fromisoformat("2026-12-01T21:00:00Z")
        with TemporaryDirectory() as work:
            path = Path(work)
            active = publish_native(path, at=datetime.fromisoformat("2026-12-01T01:53:04Z"))
            self.assertEqual(active.sha256, "d20158c42ea468f9ce62e1c4814d8351b88f09a94cd4c41ff9c7dfb22f9ad3ad")
            cut_bytes = (path / f"{active.sha256}.json").read_bytes()
            files = {item.name for item in path.glob("*.json")}
            latest = publish_native(path, at=later)
            reordered = publish_native(path, at=earlier)
            self.assertEqual((latest, reordered), (active, active))
            self.assertEqual((path / "current").read_text(), active.sha256)
            self.assertEqual((path / f"{active.sha256}.json").read_bytes(), cut_bytes)
            self.assertEqual({item.name for item in path.glob("*.json")}, files)
            observation = next(
                o for o in native_cut().evidence.observations if o.source_id == "creatidy-native-gpu-pilot"
            )
            self.assertEqual(observation.observed_at, measured_at)

    def test_v11_trace_attribution_cannot_publish_different_v6_measurements(self) -> None:
        v6 = json.loads((BUNDLE / "summary-v6.json").read_bytes())
        v11 = json.loads((BUNDLE / "summary-v11.json").read_bytes())
        assert_v6_measurement_parity(v11, v6)
        v11["configurations"][0]["metrics"]["unauthorized-deviation"]["numerator"] += 1
        with self.assertRaisesRegex(ValueError, "changed retained v6"):
            assert_v6_measurement_parity(v11, v6)

    def test_retained_gpu_checkpoints_can_follow_the_correction(self) -> None:
        at = datetime.fromisoformat("2026-12-01T02:50:00Z")
        cap = 524288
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
        dated = [
            o
            for o in cut.evidence.observations
            if o.source_id == observation.source_id and o.retrieved_at == V2_ADJUDICATED_AT
        ]
        self.assertEqual(len(dated), 1)
        self.assertEqual(dated[0].observed_at, observation.observed_at)
        self.assertIsNone(dated[0].published_at)
        with TemporaryDirectory() as work:
            path = Path(work)
            _ = publish_native(path, at=datetime.fromisoformat("2026-12-01T02:50:00Z"))
            for at, method in (
                (datetime.fromisoformat("2026-11-30T22:13:39.954618979Z"), None),
                (V2_ADJUDICATED_AT - timedelta(microseconds=1), None),
                (V2_ADJUDICATED_AT, "/2"),
                (V3_ADJUDICATED_AT - timedelta(microseconds=1), "/2"),
                (V3_ADJUDICATED_AT, "/3"),
                (V4_ADJUDICATED_AT - timedelta(microseconds=1), "/3"),
                (V4_ADJUDICATED_AT, "/4"),
                (V5_ADJUDICATED_AT - timedelta(microseconds=1), "/4"),
                (V5_ADJUDICATED_AT, "/5"),
                (V6_ADJUDICATED_AT - timedelta(microseconds=1), "/5"),
                (V6_ADJUDICATED_AT, "/6"),
            ):
                view = cast(Object, snapshot(path, at=at, max_bytes=524288, instance="native", behavioral=True))
                result = receive(None, canonical(view), max_bytes=2097152, behavioral=True)
                self.assertEqual(result.disposition, "accepted", result.diagnostics)
                visible = [
                    r
                    for p in view["facts"]["behavioral_profiles"]
                    if p["subject"]["channel"] == "local-gpu"
                    for dimension in p["dimensions"].values()
                    for bucket in ("evidence", "controls")
                    for r in dimension[bucket]
                    if r["state"] != "withdrawn"
                ]
                self.assertEqual(len(visible), 0 if method is None else 20)
                if method is not None:
                    self.assertTrue(all(r["measure"]["method"].endswith(method) for r in visible))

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
        self.assertEqual(len(claims), 140)
        self.assertEqual(len({claim.subject for claim in claims}), 2)
        at = datetime.fromisoformat("2026-12-01T01:53:04Z")
        with TemporaryDirectory() as work:
            path = Path(work)
            ref = publish_native(path, at=at)
            self.assertEqual(ref.sha256, "d20158c42ea468f9ce62e1c4814d8351b88f09a94cd4c41ff9c7dfb22f9ad3ad")
            name = f"{ref.sha256}.json"
            self.assertEqual((path / name).read_bytes(), (BUNDLE.parent / name).read_bytes())
            view = snapshot(path, at=at, max_bytes=524288, instance="native", behavioral=True)
            result = receive(None, canonical(view), max_bytes=2097152, behavioral=True)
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
