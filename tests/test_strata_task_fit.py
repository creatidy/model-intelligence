"""Offline conformance for MI #60's two distinct observation paths."""

import subprocess
import sys
import unittest
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from model_intelligence.contract import NATIVE_PAYLOAD_SCHEMA
from model_intelligence.evidence import Benchmark, Capability, ModelClaim
from model_intelligence.producer import retained
from model_intelligence.publication import CutReference, decode_json_object
from tools.strata_qwen4_compact import MAX_BYTES, probe_request

REFERENCE = CutReference(1, NATIVE_PAYLOAD_SCHEMA, "15c790ab5dc570d4b8ee6c59e795e7eaaef4c69bba947f951c55e58a443488a4")


class StrataTaskFitTests(unittest.TestCase):
    def test_published_cut_and_advice_keep_paths_separate(self) -> None:
        with TemporaryDirectory() as scratch:
            run = subprocess.run(
                [sys.executable, "-m", "tools.strata_qwen4_compact", scratch],
                check=True,
                capture_output=True,
                timeout=10,
            )
            advice = decode_json_object(run.stdout)
            self.assertEqual(advice["evidence"], asdict(REFERENCE))
            self.assertIs(advice["routing_authority"], False)
            self.assertEqual(advice["advice"], "worth-a-supervised-trial")
            self.assertTrue(advice["next_test"])
            result = retained(Path(scratch), max_bytes=MAX_BYTES)
            assert result is not None
            _, reference, cut = result
            self.assertEqual(reference, REFERENCE)

        sample, stream, tools = cut.evidence.claims
        assert isinstance(sample, ModelClaim) and isinstance(sample.payload, Benchmark)
        self.assertEqual(sample.subject.channel, "direct-local-strata")
        self.assertEqual(sample.subject.revision, "351f55eaa07218d7d43b9d68cfcc56e3bd1b7af8")
        self.assertEqual((sample.payload.value, sample.payload.unit), (Decimal(4425), "prompt_tokens"))
        for claim, capability in ((stream, "streaming-observed-once"), (tools, "tool-result-round-trip-observed-once")):
            assert isinstance(claim, ModelClaim)
            self.assertEqual(claim.payload, Capability(capability, True))
            self.assertEqual(claim.subject.channel, "server_direct_http")
            self.assertIsNone(claim.subject.revision)
            self.assertNotEqual(claim.observation_id, sample.observation_id)
            self.assertNotIn("reasoning_effort", dict(claim.subject.configuration or ()))
        self.assertTrue(all(source.fresh_until is None for source in cut.evidence.observations))

    def test_probe_request_command_only_emits_the_bounded_fixture(self) -> None:
        run = subprocess.run(
            [sys.executable, "-m", "tools.strata_qwen4_compact", "--probe-request"],
            check=True,
            capture_output=True,
            timeout=10,
        )
        request = decode_json_object(run.stdout)
        self.assertEqual(request, probe_request())
        self.assertEqual(request["max_completion_tokens"], 64)
        self.assertIs(request["stream"], False)
        self.assertNotIn("tools", request)
