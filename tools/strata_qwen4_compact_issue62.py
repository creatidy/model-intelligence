"""Rebuild MI #62's explicit task-fit limit offline; never run model inference."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import cast

from model_intelligence.contract import NATIVE_PAYLOAD_SCHEMA, Applicability, PublicEvidence
from model_intelligence.evidence import Benchmark, Evidence, Model, ModelClaim, Observation
from model_intelligence.producer import publish
from model_intelligence.publication import CutReference, decode_json_object
from tools.strata_qwen4_compact import INTERFACE, MODEL, REVISION, STRATA_VERSION

RECEIPT_SCHEMA = "mi.strata.compact.task-fit-receipt/1"
TASK_FIT_SCOPE = "mi.strata.compact.task-fit/2"
MAX_BYTES = 16_384
MI_ISSUE = "https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/62"
FOUNDRY_ISSUE = "https://forgejo.creatidy.com/Creatidy/foundry/issues/5"
SR_REVISION = "30f744bb6d37c513bd65d13ca9e164561d5637fc"
SR_SOURCE = "mi62-sr-output-limit-admission"
DIRECT_SOURCE = "mi62-direct-kilo-composite"
DIRECT_OBSERVATION = "mi62-direct-kilo-observation"
SR_OBSERVATION = "mi62-sr-admission-observation"


def _object(value: object, name: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{name}-shape")
    return cast(dict[str, object], value)


def _exact_fields(value: dict[str, object], fields: set[str], name: str) -> None:
    if set(value) != fields:
        raise ValueError(f"{name}-shape")


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}-text")
    return value


def _count(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name}-count")
    return value


def _instant(value: object, name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(_text(value, name))
    except ValueError as error:
        raise ValueError(f"{name}-time") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name}-timezone")
    return parsed.astimezone(UTC)


def load_receipt(path: Path) -> tuple[dict[str, object], str]:
    """Load a bounded, externally retained Kilo run receipt; perform no network access."""
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("receipt-size-or-path")
    data = path.read_bytes()
    receipt = decode_json_object(data)
    _validate_receipt(receipt)
    return receipt, hashlib.sha256(data).hexdigest()


def _validate_receipt(receipt: dict[str, object]) -> None:
    _exact_fields(
        receipt,
        {"schema", "task", "model", "client", "direct", "routed", "tool_continuity", "limits"},
        "receipt",
    )
    if receipt["schema"] != RECEIPT_SCHEMA:
        raise ValueError("unsupported-receipt-version")

    task = _object(receipt["task"], "task")
    _exact_fields(
        task,
        {"id", "source_url", "prompt_sha256", "prompt", "original_foundry_prompt_available"},
        "task",
    )
    _text(task["id"], "task-id")
    if task["source_url"] != FOUNDRY_ISSUE:
        raise ValueError("unexpected-task-source")
    prompt = _text(task["prompt"], "task-prompt")
    prompt_digest = _text(task["prompt_sha256"], "prompt-digest")
    if hashlib.sha256(prompt.encode("utf-8")).hexdigest() != prompt_digest:
        raise ValueError("task-prompt-digest-mismatch")
    if task["original_foundry_prompt_available"] is not False:
        raise ValueError("historical-foundry-prompt-must-remain-unverified")

    model = _object(receipt["model"], "model")
    _exact_fields(
        model,
        {
            "provider_id",
            "model_id",
            "revision",
            "strata_version",
            "engine",
            "accelerator",
            "shared_settings",
        },
        "model",
    )
    if (
        model["provider_id"] != "strata"
        or model["model_id"] != MODEL
        or model["revision"] != REVISION
        or model["strata_version"] != STRATA_VERSION
    ):
        raise ValueError("unexpected-direct-model-identity")
    for key in ("engine", "accelerator"):
        _text(model[key], key)
    if model["shared_settings"] != {}:
        raise ValueError("unexpected-strata-shared-settings")

    client = _object(receipt["client"], "client")
    _exact_fields(
        client,
        {"name", "version", "provider_package", "protocol", "temperature", "thinking"},
        "client",
    )
    if (
        client["name"] != "Kilo CLI"
        or client["version"] != "7.8.40"
        or client["provider_package"] != "@ai-sdk/openai-compatible"
        or client["protocol"] != "OpenAI Chat Completions"
        or client["temperature"] != Decimal("0.0")
        or client["thinking"] != "Strata default"
    ):
        raise ValueError("unexpected-client-settings")

    direct = _object(receipt["direct"], "direct")
    _exact_fields(
        direct,
        {
            "status",
            "session_id",
            "observed_at",
            "prompt_sha256",
            "input_tokens",
            "output_tokens",
            "reasoning_tokens",
            "strata_request_count_delta",
            "language_assessment",
            "code_assessment",
            "response",
        },
        "direct",
    )
    if direct["status"] != "completed" or direct["prompt_sha256"] != prompt_digest:
        raise ValueError("invalid-direct-observation")
    _text(direct["session_id"], "direct-session")
    _instant(direct["observed_at"], "direct-observed-at")
    for name in ("input_tokens", "output_tokens", "reasoning_tokens", "strata_request_count_delta"):
        _count(direct[name], f"direct-{name}")
    if direct["strata_request_count_delta"] != 1:
        raise ValueError("direct-request-count")
    _text(direct["language_assessment"], "language-assessment")
    _text(direct["code_assessment"], "code-assessment")
    _text(direct["response"], "direct-response")

    routed = _object(receipt["routed"], "routed")
    _exact_fields(
        routed,
        {
            "status",
            "session_id",
            "observed_at",
            "prompt_sha256",
            "router_revision",
            "router_version",
            "resource",
            "adapter",
            "target_model_id",
            "target_strata_version",
            "target_endpoint",
            "loaded_revision_attested",
            "route_profile",
            "resource_output_limit_tokens",
            "output_limit_evidence",
            "resource_context_admission_tokens",
            "context_limit_semantics",
            "configured_strata_endpoint",
            "http_status",
            "error_code",
            "error_message",
            "strata_request_count_delta",
            "response",
        },
        "routed",
    )
    if (
        routed["status"] != "rejected-before-inference"
        or routed["prompt_sha256"] != prompt_digest
        or routed["target_model_id"] != model["model_id"]
        or routed["target_strata_version"] != model["strata_version"]
        or routed["target_endpoint"] != "http://127.0.0.1:8080"
        or routed["loaded_revision_attested"] is not False
        or routed["route_profile"] != "isolated-temporary-SR"
        or routed["resource_output_limit_tokens"] is not None
        or routed["output_limit_evidence"] != "unknown"
        or routed["resource_context_admission_tokens"] != 8192
        or routed["context_limit_semantics"] != "temporary input guard only; not a measured model capacity"
        or routed["configured_strata_endpoint"] != "http://127.0.0.1:8080"
        or routed["http_status"] != 400
        or routed["error_code"] != "output_limit_unknown"
        or routed["strata_request_count_delta"] != 0
        or routed["response"] is not None
    ):
        raise ValueError("invalid-routed-admission-observation")
    _text(routed["session_id"], "routed-session")
    _instant(routed["observed_at"], "routed-observed-at")
    if routed["router_revision"] != SR_REVISION or routed["router_version"] != "0.1.0":
        raise ValueError("unexpected-router-source")
    _text(routed["resource"], "routed-resource")
    _text(routed["adapter"], "routed-adapter")
    _text(routed["error_message"], "routed-error")

    tool = _object(receipt["tool_continuity"], "tool-continuity")
    _exact_fields(tool, {"status", "reason"}, "tool-continuity")
    if tool["status"] != "unverified":
        raise ValueError("tool-continuity-must-remain-unverified")
    _text(tool["reason"], "tool-continuity-reason")
    limits = receipt["limits"]
    if not isinstance(limits, list) or not all(isinstance(item, str) for item in limits):
        raise ValueError("receipt-limits")


def comparison_cut(receipt: dict[str, object], receipt_sha256: str) -> PublicEvidence:
    task = _object(receipt["task"], "task")
    model_data = _object(receipt["model"], "model")
    client = _object(receipt["client"], "client")
    direct = _object(receipt["direct"], "direct")
    routed = _object(receipt["routed"], "routed")

    direct_at = _instant(direct["observed_at"], "direct-observed-at")
    routed_at = _instant(routed["observed_at"], "routed-observed-at")
    direct_observation = Observation(
        DIRECT_OBSERVATION,
        DIRECT_SOURCE,
        "community",
        "measurement",
        MI_ISSUE,
        direct_at,
        "public",
        "Generated local response to a public task summary; no dataset copied",
        observed_at=direct_at,
    )
    route_reference = f"https://forgejo.creatidy.com/Creatidy/scarcity-router/src/commit/{routed['router_revision']}"
    route_observation = Observation(
        SR_OBSERVATION,
        SR_SOURCE,
        "community",
        "measurement",
        route_reference,
        routed_at,
        "public",
        "Local route admission metadata; no upstream model output",
        observed_at=routed_at,
    )
    direct_model = Model(
        f"strata/{model_data['model_id']}",
        "strata",
        cast(str, model_data["model_id"]),
        revision=cast(str, model_data["revision"]),
        channel="direct-local-strata",
        interface_id=INTERFACE,
        interface_provider_id="strata",
        interface_version=cast(str, model_data["strata_version"]),
        configuration=(
            ("client", f"{client['name']} {client['version']}"),
            ("provider_package", cast(str, client["provider_package"])),
            ("protocol", cast(str, client["protocol"])),
            ("engine", cast(str, model_data["engine"])),
            ("accelerator", cast(str, model_data["accelerator"])),
            ("task_id", cast(str, task["id"])),
            ("task_prompt_sha256", cast(str, task["prompt_sha256"])),
            ("temperature", "0"),
            ("thinking", cast(str, client["thinking"])),
            ("output_cap", "not-configured"),
        ),
    )
    generated_tokens = cast(int, direct["output_tokens"]) + cast(int, direct["reasoning_tokens"])
    usage = Benchmark(
        "mi62-direct-kilo-generated-tokens",
        "1",
        (
            "One Kilo CLI Chat Completions response; visible output plus reasoning usage from the isolated client "
            "session; not a quality or capacity score."
        ),
        (
            "Foundry #5 safe summary plus is_valid_port code; Strata default thinking; temperature 0; no explicit "
            "output cap."
        ),
        Decimal(generated_tokens),
        "generated_tokens_including_reasoning",
    )
    claim = ModelClaim(
        direct_model,
        usage,
        claim_id="mi62-direct-kilo-generated-usage",
        observation_id=DIRECT_OBSERVATION,
        effective_from=direct_at,
    )
    return PublicEvidence(
        Applicability(TASK_FIT_SCOPE, None, None, frozenset({DIRECT_SOURCE, SR_SOURCE})),
        Evidence((direct_observation, route_observation), (claim,)),
        (
            (DIRECT_OBSERVATION, f"sha256:{receipt_sha256}"),
            (SR_OBSERVATION, cast(str, routed["router_revision"])),
        ),
    )


def task_fit_result(receipt: dict[str, object], receipt_sha256: str, reference: CutReference) -> dict[str, object]:
    task = _object(receipt["task"], "task")
    model = _object(receipt["model"], "model")
    direct = _object(receipt["direct"], "direct")
    routed = _object(receipt["routed"], "routed")
    tool = _object(receipt["tool_continuity"], "tool-continuity")
    return {
        "evidence": asdict(reference),
        "receipt_sha256": receipt_sha256,
        "task_fit": {
            "status": "not-established",
            "advice": "not-established",
            "routing_authority": False,
            "model": cast(str, model["model_id"]),
            "task_id": cast(str, task["id"]),
            "task_source": cast(str, task["source_url"]),
            "task_prompt": cast(str, task["prompt"]),
            "prompt_sha256": cast(str, task["prompt_sha256"]),
            "original_foundry_run_reproduced": False,
            "direct": {
                "status": "observed-once",
                "response": cast(str, direct["response"]),
                "language_assessment": cast(str, direct["language_assessment"]),
                "code_assessment": cast(str, direct["code_assessment"]),
                "usage": {
                    "input_tokens": cast(int, direct["input_tokens"]),
                    "output_tokens": cast(int, direct["output_tokens"]),
                    "reasoning_tokens": cast(int, direct["reasoning_tokens"]),
                },
            },
            "sr": {
                "status": "rejected-before-inference",
                "route_profile": cast(str, routed["route_profile"]),
                "target_model_id": cast(str, routed["target_model_id"]),
                "target_strata_version": cast(str, routed["target_strata_version"]),
                "loaded_revision_attested": False,
                "http_status": cast(int, routed["http_status"]),
                "error_code": cast(str, routed["error_code"]),
                "error_message": cast(str, routed["error_message"]),
                "upstream_model_requests": cast(int, routed["strata_request_count_delta"]),
                "output_limit_evidence": cast(str, routed["output_limit_evidence"]),
                "context_admission_guard_tokens": cast(int, routed["resource_context_admission_tokens"]),
                "context_guard_is_capacity_claim": False,
            },
            "tool_continuity": {
                "status": cast(str, tool["status"]),
                "reason": cast(str, tool["reason"]),
            },
            "reasons": [
                (
                    "The same Kilo prompt was observed directly and through SR; SR rejected it before any Strata "
                    "model request."
                ),
                (
                    "The isolated test resource had no supported output-limit evidence; this is not evidence that "
                    "the existing WSL Router rejects all Strata tasks."
                ),
                (
                    "SR's configured target matches the direct model ID and Strata build, but no routed weights "
                    "were loaded or attested."
                ),
                (
                    "The one direct response includes a code example and a mixed-language Polish summary; neither "
                    "establishes general model quality."
                ),
                "The exact earlier Foundry #5 prompt/output is unavailable; this was a new safe public-summary task.",
            ],
            "confidence_limits": [
                (
                    "No matched direct/SR model outputs exist, so language quality is not comparable and no model "
                    "defect is attributed."
                ),
                (
                    "The temporary Router resource is not the existing Foundry WSL profile; its output-limit gap "
                    "cannot be generalized to that profile."
                ),
                (
                    "Tool continuity through this isolated SR route was not tested; historical SR #281 is a "
                    "different task/configuration."
                ),
                "No context or output capacity was measured or asserted.",
            ],
            "next_test": (
                "Resolve SR's explicit output-limit admission requirement, then repeat the exact public task and a "
                "read-only tool round trip on the same model/client settings."
            ),
        },
    }


def _write_report(directory: Path, receipt_sha256: str, report: bytes) -> str:
    name = f"task-fit-{receipt_sha256}.json"
    target = directory / name
    if target.exists():
        if target.read_bytes() != report:
            raise ValueError("task-fit-report-collision")
        return name

    temporary: str | None = None
    try:
        with NamedTemporaryFile(dir=directory, prefix=".task-fit-", delete=False) as handle:
            temporary = handle.name
            _ = handle.write(report)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
        parent = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
    return name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("receipt", type=Path, help="external Kilo direct/SR task-fit receipt")
    _ = parser.add_argument("directory", type=Path, help="existing dedicated publication directory")
    args = parser.parse_args()
    receipt, digest = load_receipt(args.receipt)
    cut = comparison_cut(receipt, digest)
    produced_at = max(
        _instant(_object(receipt[key], key)["observed_at"], f"{key}-observed-at") for key in ("direct", "routed")
    )
    reference = publish(
        args.directory,
        cut,
        expected=cut.applicability,
        produced_at=produced_at,
        max_bytes=MAX_BYTES,
        payload_schema=NATIVE_PAYLOAD_SCHEMA,
    )
    report = task_fit_result(receipt, digest, reference)
    report_name = f"task-fit-{digest}.json"
    report["report_file"] = report_name
    report_json = json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")
    if _write_report(args.directory, digest, report_json) != report_name:
        raise ValueError("task-fit-report-name-mismatch")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
