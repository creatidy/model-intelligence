"""Offline conformance for MI #62 task-fit limits; never invokes a model."""

import hashlib
import json
import subprocess
import sys
import unittest
from copy import deepcopy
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
    MI_ISSUE,
    MODEL,
    RECEIPT_SCHEMA,
    RECEIPT_SET_SCHEMA,
    SR_REVISION,
    comparison_cut,
    comparison_cut_set,
    load_receipt,
    load_receipt_set,
    task_fit_result,
    task_fit_set_result,
)

TASK_PROMPT = (
    "Summarize this public acceptance report in Polish and write a Python port validator. "
    "Local Linux/WSL2/Docker startup passed; real provider and Windows network remain unverified."
)
TEXT_PROMPT = (
    "Write a concise natural Polish summary of this public acceptance evidence. "
    "Verified: Foundry #5 reported successful local Linux, WSL2, and Docker startup, "
    "synthetic execution, and restart; no real provider was used. Unverified: "
    "Windows-native forwarding, access outside the LAN, advanced TLS, and backup/restore. "
    "Return only the Polish summary."
)
CODE_PROMPT = (
    "Write Python code defining is_valid_port(value) that returns True only for actual int "
    "instances excluding bool, in inclusive range 1..65535. Include exactly two assertions: "
    "65535 is valid and True is invalid. Return only code."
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


def receipt_set_fixture() -> dict[str, object]:
    mixed = receipt_fixture()
    cast(dict[str, object], mixed["direct"])["session_id"] = "redacted-mixed-direct-session"
    cast(dict[str, object], mixed["routed"])["session_id"] = "redacted-mixed-sr-session"
    text = deepcopy(mixed)
    text_hash = hashlib.sha256(TEXT_PROMPT.encode("utf-8")).hexdigest()
    text_task = cast(dict[str, object], text["task"])
    text_task.update(
        {
            "id": "foundry5-polish-summary",
            "source_url": FOUNDRY_ISSUE,
            "prompt": TEXT_PROMPT,
            "prompt_sha256": text_hash,
        }
    )
    text_direct = cast(dict[str, object], text["direct"])
    text_direct.update(
        {
            "session_id": "redacted-text-session",
            "observed_at": "2026-12-08T00:05:22.037+00:00",
            "prompt_sha256": text_hash,
            "input_tokens": 908,
            "output_tokens": 340,
            "reasoning_tokens": 364,
            "language_assessment": "Polish summary present, with unrelated English status and recommendations appended",
            "code_assessment": "not applicable; text-only scenario",
            "response": "PL: public deployment facts summarized.\n\nExtra English recommendations followed.",
        }
    )
    text_routed = cast(dict[str, object], text["routed"])
    text_routed.update(
        {
            "session_id": "redacted-text-sr-session",
            "observed_at": "2026-12-08T00:06:43.216+00:00",
            "prompt_sha256": text_hash,
            "route_profile": "isolated-temporary-SR-text-unready",
            "output_limit_evidence": "not-assessed",
            "http_status": 503,
            "error_code": "no_eligible_target",
            "error_message": "no authorized execution target satisfies this request",
            "resource_context_admission_tokens": 2_097_152,
            "context_limit_semantics": "Router admin input limit; route did not reach model capability admission",
        }
    )

    code = deepcopy(mixed)
    code_hash = hashlib.sha256(CODE_PROMPT.encode("utf-8")).hexdigest()
    code_task = cast(dict[str, object], code["task"])
    code_task.update(
        {
            "id": "mi62-port-validator",
            "source_url": MI_ISSUE,
            "prompt": CODE_PROMPT,
            "prompt_sha256": code_hash,
        }
    )
    code_direct = cast(dict[str, object], code["direct"])
    code_direct.update(
        {
            "session_id": "redacted-code-session",
            "observed_at": "2026-12-08T00:16:50.522+00:00",
            "prompt_sha256": code_hash,
            "input_tokens": 894,
            "output_tokens": 363,
            "reasoning_tokens": 303,
            "language_assessment": "not applicable; coding-only scenario",
            "code_assessment": (
                "validator and assertions match the specification by inspection; code not executed; "
                "extra commentary appended"
            ),
            "response": (
                "def is_valid_port(value):\n"
                "    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 65535\n\n"
                "assert is_valid_port(65535) is True\n"
                "assert is_valid_port(True) is False\n\n"
                "Additional recommendations followed."
            ),
        }
    )
    code_routed = cast(dict[str, object], code["routed"])
    code_routed.update(
        {
            "session_id": "redacted-code-sr-session",
            "observed_at": "2026-12-08T00:18:13.901+00:00",
            "prompt_sha256": code_hash,
            "route_profile": "isolated-temporary-SR-code-health-checked",
            "output_limit_evidence": "not-assessed",
            "http_status": 503,
            "error_code": "no_eligible_target",
            "error_message": "no authorized execution target satisfies this request",
            "resource_context_admission_tokens": 2_097_152,
            "context_limit_semantics": "Router admin input limit; route did not reach model capability admission",
        }
    )

    return {
        "schema": RECEIPT_SET_SCHEMA,
        "scenarios": [
            {
                "id": "foundry5-public-summary-and-port-validator",
                "category": "mixed",
                "agent": {"id": "mi62-text-default", "steps": 3, "tools_disabled": True},
                "setup": {
                    "connection_test": "not-recorded",
                    "resource_freshness": "not-recorded",
                    "resource_available": None,
                    "resource_eligible": None,
                    "note": (
                        "The earlier output-limit rejection reached route admission; "
                        "no health-test record was retained."
                    ),
                },
                "receipt": mixed,
            },
            {
                "id": "foundry5-polish-summary",
                "category": "text",
                "agent": {"id": "mi62-no-tools", "steps": 1, "tools_disabled": True},
                "setup": {
                    "connection_test": "not-run",
                    "resource_freshness": "never-observed",
                    "resource_available": None,
                    "resource_eligible": None,
                    "note": (
                        "This attempt preceded the quota-free resource connection test; "
                        "treat its route failure as setup-limited."
                    ),
                },
                "receipt": text,
            },
            {
                "id": "mi62-port-validator",
                "category": "coding",
                "agent": {"id": "mi62-no-tools", "steps": 1, "tools_disabled": True},
                "setup": {
                    "connection_test": "passed",
                    "resource_freshness": "fresh",
                    "resource_available": True,
                    "resource_eligible": True,
                    "note": (
                        "Admin resource ladder was fresh/available/eligible, but route selection still returned "
                        "no_eligible_target; exact reason unverified."
                    ),
                },
                "receipt": code,
            },
        ],
        "tool_continuity": deepcopy(cast(dict[str, object], mixed["tool_continuity"])),
        "limits": [
            "Direct outputs are single observations and do not establish general model quality.",
            (
                "No reallocated SR attempt produced a model response; the first no_eligible_target attempt "
                "preceded resource readiness verification."
            ),
            (
                "The text and coding requests used separate temporary Router stores; "
                "they do not prove one stable route profile."
            ),
            "No context or output capacity was measured.",
            "The exact earlier Foundry #5 prompt/output is unavailable.",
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

    def test_receipt_set_preserves_distinct_text_and_coding_outcomes(self) -> None:
        with TemporaryDirectory() as scratch:
            receipt_path = Path(scratch) / "receipt-set.json"
            _ = receipt_path.write_text(json.dumps(receipt_set_fixture()), encoding="utf-8")
            receipt_set, digest = load_receipt_set(receipt_path)
            cut = comparison_cut_set(receipt_set, digest)

            self.assertEqual(len(cut.evidence.observations), 6)
            self.assertEqual(len(cut.evidence.claims), 3)
            self.assertEqual(len({item.observation_id for item in cut.evidence.observations}), 6)
            benchmark_contexts = [
                cast(Benchmark, cast(ModelClaim, claim).payload).configuration for claim in cut.evidence.claims
            ]
            self.assertIn("Polish summary only", benchmark_contexts[1])
            self.assertNotIn("is_valid_port", benchmark_contexts[1])
            self.assertIn("is_valid_port boundary-validation task", benchmark_contexts[2])
            self.assertNotIn("Foundry #5 summary plus", benchmark_contexts[2])
            reference = CutReference(1, NATIVE_PAYLOAD_SCHEMA, "b" * 64)
            result = task_fit_set_result(receipt_set, digest, reference)
            task_fit = cast(dict[str, object], result["task_fit"])
            self.assertEqual(task_fit["status"], "not-established")
            scenarios = cast(list[dict[str, object]], task_fit["scenarios"])
            self.assertEqual([item["category"] for item in scenarios], ["mixed", "text", "coding"])
            text_sr = cast(dict[str, object], scenarios[1]["sr"])
            code_setup = cast(dict[str, object], scenarios[2]["route_setup"])
            code_sr = cast(dict[str, object], scenarios[2]["sr"])
            self.assertEqual(text_sr["error_code"], "no_eligible_target")
            self.assertEqual(code_setup["connection_test"], "passed")
            self.assertEqual(code_sr["error_code"], "no_eligible_target")
            tool = cast(dict[str, object], task_fit["tool_continuity"])
            self.assertEqual(tool["status"], "unverified")

    def test_receipt_set_requires_distinct_text_and_coding_scenarios(self) -> None:
        with TemporaryDirectory() as scratch:
            receipt_path = Path(scratch) / "receipt-set.json"
            value = receipt_set_fixture()
            value["scenarios"] = cast(list[object], value["scenarios"])[:2]
            _ = receipt_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "task-set-needs-separate-text-and-coding-scenarios"):
                load_receipt_set(receipt_path)

    def test_receipt_set_rejects_unredacted_session_ids(self) -> None:
        with TemporaryDirectory() as scratch:
            receipt_path = Path(scratch) / "receipt-set.json"
            value = receipt_set_fixture()
            scenarios = cast(list[dict[str, object]], value["scenarios"])
            code_receipt = cast(dict[str, object], scenarios[2]["receipt"])
            cast(dict[str, object], code_receipt["direct"])["session_id"] = "ses_private-local-session"
            _ = receipt_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unredacted-local-session-id"):
                load_receipt_set(receipt_path)

    def test_receipt_set_requires_consistent_client_and_model_settings(self) -> None:
        with TemporaryDirectory() as scratch:
            receipt_path = Path(scratch) / "receipt-set.json"
            value = receipt_set_fixture()
            scenarios = cast(list[dict[str, object]], value["scenarios"])
            code_receipt = cast(dict[str, object], scenarios[2]["receipt"])
            cast(dict[str, object], code_receipt["model"])["accelerator"] = "different GPU"
            _ = receipt_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "task-set-model-or-client-mismatch"):
                load_receipt_set(receipt_path)

    def test_cli_publishes_offline_task_set_cut_and_advice(self) -> None:
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            receipt_path = root / "receipt-set.json"
            output = root / "publication"
            _ = output.mkdir()
            _ = receipt_path.write_text(json.dumps(receipt_set_fixture()), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "tools.strata_qwen4_compact_issue62", str(receipt_path), str(output)],
                check=True,
                capture_output=True,
                timeout=10,
            )
            report = decode_json_object(run.stdout)
            task_fit = cast(dict[str, object], report["task_fit"])
            self.assertEqual(task_fit["status"], "not-established")
            self.assertEqual(report["scenario_count"], 3)
            routing_authority = task_fit["routing_authority"]
            assert isinstance(routing_authority, bool)
            self.assertIs(routing_authority, False)
            report_path = output / f"task-fit-{report['receipt_set_sha256']}.json"
            self.assertTrue(report_path.is_file())
            self.assertEqual(decode_json_object(report_path.read_bytes()), report)
            retained_value = retained(output, max_bytes=MAX_BYTES)
            self.assertIsNotNone(retained_value)
