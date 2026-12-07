"""Offline conformance for MI #62 task-fit limits; never invokes a model."""

import hashlib
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from model_intelligence.contract import NATIVE_PAYLOAD_SCHEMA
from model_intelligence.evidence import Benchmark, ModelClaim
from model_intelligence.producer import retained
from model_intelligence.publication import CutReference, decode_json_object
from tools.strata_qwen4_compact import MAX_BYTES, REVISION, STRATA_VERSION
from tools.strata_qwen4_compact_issue62 import (
    FOUNDRY_ISSUE,
    MODEL,
    RECEIPT_SCHEMA,
    SR_REVISION,
    comparison_cut,
    load_receipt,
    task_fit_result,
)

TASK_PROMPT = (
    "Summarize this public acceptance report in Polish and write a Python port validator. "
    "Local Linux/WSL2/Docker startup passed; real provider and Windows network remain unverified."
)


def receipt_fixture() -> dict[str, object]:
    prompt_digest = hashlib.sha256(TASK_PROMPT.encode("utf-8")).hexdigest()
    return {
        "schema": RECEIPT_SCHEMA,
        "task": {
            "id": "foundry5-public-summary-and-port-validator",
            "source_url": FOUNDRY_ISSUE,
            "prompt_sha256": prompt_digest,
            "prompt": TASK_PROMPT,
            "original_foundry_prompt_available": False,
        },
        "model": {
            "provider_id": "strata",
            "model_id": MODEL,
            "revision": REVISION,
            "strata_version": STRATA_VERSION,
            "engine": "q4_lite/0.1.75.1-linux-x86_64-cuda-cuda13",
            "accelerator": "NVIDIA GeForce RTX 3090",
            "shared_settings": {},
        },
        "client": {
            "name": "Kilo CLI",
            "version": "7.8.40",
            "provider_package": "@ai-sdk/openai-compatible",
            "protocol": "OpenAI Chat Completions",
            "temperature": 0.0,
            "thinking": "Strata default",
        },
        "direct": {
            "status": "completed",
            "session_id": "synthetic-direct-session",
            "observed_at": "2026-12-07T20:00:00+00:00",
            "prompt_sha256": prompt_digest,
            "input_tokens": 800,
            "output_tokens": 152,
            "reasoning_tokens": 621,
            "strata_request_count_delta": 1,
            "language_assessment": "mixed; one sample only",
            "code_assessment": "correct by inspection; not executed",
            "response": (
                "PL: lokalny start przeszedł; część statusów niezweryfikowana.\n"
                "PY: def is_valid_port(v): return type(v) is int and 1 <= v <= 65535"
            ),
        },
        "routed": {
            "status": "rejected-before-inference",
            "session_id": "synthetic-routed-session",
            "observed_at": "2026-12-07T20:01:00+00:00",
            "prompt_sha256": prompt_digest,
            "router_revision": SR_REVISION,
            "router_version": "0.1.0",
            "resource": "mi62-strata-compact",
            "adapter": "strata-local",
            "target_model_id": MODEL,
            "target_strata_version": STRATA_VERSION,
            "target_endpoint": "http://127.0.0.1:8080",
            "loaded_revision_attested": False,
            "route_profile": "isolated-temporary-SR",
            "resource_output_limit_tokens": None,
            "output_limit_evidence": "unknown",
            "resource_context_admission_tokens": 8192,
            "context_limit_semantics": "temporary input guard only; not a measured model capacity",
            "configured_strata_endpoint": "http://127.0.0.1:8080",
            "http_status": 400,
            "error_code": "output_limit_unknown",
            "error_message": "no execution route can satisfy this request's output requirements",
            "strata_request_count_delta": 0,
            "response": None,
        },
        "tool_continuity": {
            "status": "unverified",
            "reason": "SR rejected before model inference; no tool round trip was attempted.",
        },
        "limits": [
            "A single direct task response does not establish model quality.",
            "The SR path produced no model output or tool result.",
            "No context or output capacity was measured.",
        ],
    }


class StrataCompactIssue62Tests(unittest.TestCase):
    def test_receipt_builds_explicit_not_established_cut(self) -> None:
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            receipt_path = root / "receipt.json"
            _ = receipt_path.write_text(json.dumps(receipt_fixture()), encoding="utf-8")
            receipt, digest = load_receipt(receipt_path)
            cut = comparison_cut(receipt, digest)

            self.assertEqual(cut.applicability.scope_id, "mi.strata.compact.task-fit/2")
            self.assertEqual(len(cut.evidence.observations), 2)
            self.assertEqual(len(cut.evidence.claims), 1)
            claim = cut.evidence.claims[0]
            assert isinstance(claim, ModelClaim) and isinstance(claim.payload, Benchmark)
            self.assertEqual(claim.subject.revision, REVISION)
            self.assertEqual(
                (claim.payload.value, claim.payload.unit),
                (Decimal(773), "generated_tokens_including_reasoning"),
            )

            reference = CutReference(1, NATIVE_PAYLOAD_SCHEMA, "a" * 64)
            result = task_fit_result(receipt, digest, reference)
            task_fit = cast(dict[str, object], result["task_fit"])
            self.assertEqual(task_fit["advice"], "not-established")
            routing_authority = task_fit["routing_authority"]
            assert isinstance(routing_authority, bool)
            self.assertIs(routing_authority, False)
            receipt_task = cast(dict[str, object], receipt["task"])
            self.assertEqual(task_fit["task_prompt"], receipt_task["prompt"])
            direct = cast(dict[str, object], task_fit["direct"])
            routed = cast(dict[str, object], task_fit["sr"])
            tool = cast(dict[str, object], task_fit["tool_continuity"])
            receipt_direct = cast(dict[str, object], receipt["direct"])
            self.assertEqual(direct["response"], receipt_direct["response"])
            self.assertEqual(routed["error_code"], "output_limit_unknown")
            self.assertEqual(tool["status"], "unverified")

    def test_route_prompt_must_match_the_direct_public_task(self) -> None:
        with TemporaryDirectory() as scratch:
            receipt_path = Path(scratch) / "receipt.json"
            value = receipt_fixture()
            routed = value["routed"]
            assert isinstance(routed, dict)
            routed["prompt_sha256"] = "0" * 64
            _ = receipt_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid-routed-admission-observation"):
                load_receipt(receipt_path)

    def test_cli_publishes_offline_cut_and_advice(self) -> None:
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            receipt_path = root / "receipt.json"
            output = root / "publication"
            _ = output.mkdir()
            _ = receipt_path.write_text(json.dumps(receipt_fixture()), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "tools.strata_qwen4_compact_issue62", str(receipt_path), str(output)],
                check=True,
                capture_output=True,
                timeout=10,
            )
            report = decode_json_object(run.stdout)
            task_fit = cast(dict[str, object], report["task_fit"])
            self.assertEqual(task_fit["status"], "not-established")
            routing_authority = task_fit["routing_authority"]
            assert isinstance(routing_authority, bool)
            self.assertIs(routing_authority, False)
            report_path = output / f"task-fit-{report['receipt_sha256']}.json"
            self.assertTrue(report_path.is_file())
            self.assertEqual(decode_json_object(report_path.read_bytes()), report)
            retained_value = retained(output, max_bytes=MAX_BYTES)
            self.assertIsNotNone(retained_value)
