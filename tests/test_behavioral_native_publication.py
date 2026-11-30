"""GPU study publication and replay are deterministic and offline."""

import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from portable_operator_consumer import receive

from evidence.publish_behavioral_native import (
    BUNDLE,
    RECEIPT_SHA,
    counts_from_adjudication,
    native_cut,
    publish_native,
    replay_bundle,
)
from model_intelligence.behavioral import Counts
from model_intelligence.evidence import ModelClaim
from model_intelligence.operator import canonical, snapshot


class BehavioralNativePublicationTests(unittest.TestCase):
    def test_exact_native_cut_replays_and_is_readable_without_changing_legacy(self) -> None:
        _, _, summary = replay_bundle(BUNDLE, RECEIPT_SHA)
        self.assertEqual((summary["observed_turns"], summary["observed_dispatches"]), (84, 193))
        cut = native_cut()
        claims = [c for c in cut.evidence.claims if isinstance(c, ModelClaim) and c.subject.channel == "local-gpu"]
        self.assertEqual(len(claims), 20)
        self.assertEqual(len({claim.subject for claim in claims}), 2)
        at = datetime.fromisoformat("2026-11-30T22:52:00Z")
        with TemporaryDirectory() as work:
            path = Path(work)
            ref = publish_native(path, at=at)
            self.assertEqual(ref.sha256, "f398f12d66d8c703da6012b0587ec774a295c50d535d6e7d0c68febf63fcddf8")
            name = f"{ref.sha256}.json"
            self.assertEqual((path / name).read_bytes(), (BUNDLE.parent / name).read_bytes())
            view = snapshot(path, at=at, max_bytes=131072, instance="native", behavioral=True)
            result = receive(None, canonical(view), max_bytes=524288, behavioral=True)
            self.assertEqual(result.disposition, "accepted", result.diagnostics)

    def test_scoring_errors_are_not_counted_twice_or_published_as_zero(self) -> None:
        counts = counts_from_adjudication(
            {
                "eligible": 2,
                "resolved": 0,
                "numerator": None,
                "unresolved": 2,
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
