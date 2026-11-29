"""Offline checks for the frozen MI #55 cut; no Ollama required."""

import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence.ollama_smollm2_135m import FRESH_UNTIL, MAX_BYTES, OBSERVED, SCOPE, frozen_cut
from model_intelligence.contract import NATIVE_PAYLOAD_SCHEMA, decode_public_evidence
from model_intelligence.evidence import ModelClaim, NativeLimit
from model_intelligence.producer import publish, retained
from model_intelligence.projection import effective_at
from model_intelligence.publication import CutReference

REFERENCE = CutReference(1, NATIVE_PAYLOAD_SCHEMA, "47f1ead9c9ea13c57e36f55a5169aa211f1c966d164d86b7072dde3ac97ba974")


class OllamaAllowanceTests(unittest.TestCase):
    def test_exact_frozen_cut_and_admission_facts(self) -> None:
        path = Path(__file__).resolve().parents[1] / "evidence" / f"{REFERENCE.sha256}.json"
        data = path.read_bytes()
        cut = decode_public_evidence(data, REFERENCE, max_bytes=MAX_BYTES)
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            self.assertEqual(
                publish(directory, frozen_cut(), expected=SCOPE, produced_at=OBSERVED, max_bytes=MAX_BYTES), REFERENCE
            )
            self.assertEqual(retained(directory, max_bytes=MAX_BYTES), (data, REFERENCE, cut))

        (claim,) = cut.evidence.claims
        assert isinstance(claim, ModelClaim) and isinstance(claim.payload, NativeLimit)
        limit = claim.payload
        self.assertEqual(
            (limit.meaning, limit.amount, limit.unit, limit.assertion),
            ("input-allowance", Decimal(992), "tokens", "source-observed"),
        )
        self.assertEqual((claim.subject.provider_model_id, claim.subject.channel), ("smollm2:135m", "local-ollama"))
        self.assertEqual((claim.subject.interface_id, claim.subject.interface_version), ("/api/generate", "0.33.1"))
        config = dict(claim.subject.configuration or ())
        self.assertEqual((config["num_ctx"], config["num_predict"], config["raw"]), ("1024", "32", "true"))
        self.assertNotIn("reasoning_effort", config)
        (observation,) = cut.evidence.observations
        self.assertEqual(observation.fresh_until, FRESH_UNTIL)
        self.assertFalse(observation.stale(FRESH_UNTIL - timedelta(microseconds=1)))
        self.assertTrue(observation.stale(FRESH_UNTIL))
        self.assertEqual(effective_at(cut.evidence, OBSERVED - timedelta(microseconds=1)).models, ())
        self.assertEqual(effective_at(cut.evidence, OBSERVED).models, (claim,))
