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
RECEIPT_SET_SCHEMA = "mi.strata.compact.task-fit-receipt-set/1"
TASK_FIT_SCOPE = "mi.strata.compact.task-fit/2"
MAX_BYTES = 16_384
MI_ISSUE = "https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/62"
FOUNDRY_ISSUE = "https://forgejo.creatidy.com/Creatidy/foundry/issues/5"
SR_REVISION = "30f744bb6d37c513bd65d13ca9e164561d5637fc"
SR_SOURCE = "mi62-sr-route-admission"
DIRECT_SOURCE = "mi62-direct-kilo-generated-usage"
DIRECT_OBSERVATION = "mi62-direct-kilo-observation"
SR_OBSERVATION = "mi62-sr-route-observation"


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


def load_receipt_set(path: Path) -> tuple[dict[str, object], str]:
    """Load a bounded, externally retained multi-task receipt set offline."""
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("receipt-set-size-or-path")
    data = path.read_bytes()
    receipt_set = decode_json_object(data)
    _validate_receipt_set(receipt_set)
    return receipt_set, hashlib.sha256(data).hexdigest()


def _validate_receipt_set(receipt_set: dict[str, object]) -> None:
    _exact_fields(receipt_set, {"schema", "scenarios", "tool_continuity", "limits"}, "receipt-set")
    if receipt_set["schema"] != RECEIPT_SET_SCHEMA:
        raise ValueError("unsupported-receipt-set-version")
    scenarios = receipt_set["scenarios"]
    if not isinstance(scenarios, list) or not 2 <= len(scenarios) <= 8:
        raise ValueError("receipt-set-scenarios")

    tool = _object(receipt_set["tool_continuity"], "receipt-set-tool-continuity")
    _exact_fields(tool, {"status", "reason"}, "receipt-set-tool-continuity")
    if tool["status"] != "unverified":
        raise ValueError("tool-continuity-must-remain-unverified")
    _text(tool["reason"], "receipt-set-tool-continuity-reason")
    limits = receipt_set["limits"]
    if not isinstance(limits, list) or not all(isinstance(item, str) for item in limits):
        raise ValueError("receipt-set-limits")

    scenario_ids: set[str] = set()
    prompt_digests: set[str] = set()
    categories: set[str] = set()
    common_model: dict[str, object] | None = None
    common_client: dict[str, object] | None = None
    for raw_scenario in cast(list[object], scenarios):
        scenario = _object(raw_scenario, "scenario")
        _exact_fields(scenario, {"id", "category", "agent", "setup", "receipt"}, "scenario")
        scenario_id = _text(scenario["id"], "scenario-id")
        if scenario_id in scenario_ids:
            raise ValueError("duplicate-scenario-id")
        scenario_ids.add(scenario_id)
        category = _text(scenario["category"], "scenario-category")
        if category not in {"mixed", "text", "coding"}:
            raise ValueError("unexpected-scenario-category")
        categories.add(category)

        agent = _object(scenario["agent"], "scenario-agent")
        _exact_fields(agent, {"id", "steps", "tools_disabled"}, "scenario-agent")
        _text(agent["id"], "scenario-agent-id")
        if _count(agent["steps"], "scenario-agent-steps") < 1 or agent["tools_disabled"] is not True:
            raise ValueError("scenario-agent-must-be-single-purpose-and-tool-free")

        setup = _object(scenario["setup"], "scenario-setup")
        _exact_fields(
            setup,
            {"connection_test", "resource_freshness", "resource_available", "resource_eligible", "note"},
            "scenario-setup",
        )
        if setup["connection_test"] not in {"not-recorded", "not-run", "passed"}:
            raise ValueError("scenario-connection-test")
        if setup["resource_freshness"] not in {"not-recorded", "never-observed", "fresh"}:
            raise ValueError("scenario-resource-freshness")
        for field in ("resource_available", "resource_eligible"):
            if setup[field] is not None and type(setup[field]) is not bool:
                raise ValueError(f"scenario-{field}")
        _text(setup["note"], "scenario-setup-note")
        if setup["connection_test"] == "passed" and (
            setup["resource_freshness"] != "fresh"
            or setup["resource_available"] is not True
            or setup["resource_eligible"] is not True
        ):
            raise ValueError("scenario-connection-test-state-mismatch")

        receipt = _object(scenario["receipt"], "scenario-receipt")
        _validate_receipt(receipt)
        direct = _object(receipt["direct"], "scenario-direct")
        routed = _object(receipt["routed"], "scenario-routed")
        if not cast(str, direct["session_id"]).startswith("redacted-") or not cast(
            str, routed["session_id"]
        ).startswith("redacted-"):
            raise ValueError("unredacted-local-session-id")
        task = _object(receipt["task"], "scenario-task")
        if task["id"] != scenario_id:
            raise ValueError("scenario-task-id-mismatch")
        prompt_digest = cast(str, task["prompt_sha256"])
        if prompt_digest in prompt_digests:
            raise ValueError("duplicate-task-prompt")
        prompt_digests.add(prompt_digest)

        model = _object(receipt["model"], "scenario-model")
        client = _object(receipt["client"], "scenario-client")
        if common_model is None:
            common_model = model
            common_client = client
        elif model != common_model or client != common_client:
            raise ValueError("task-set-model-or-client-mismatch")
        if receipt["tool_continuity"] != tool:
            raise ValueError("task-set-tool-continuity-mismatch")

    if not {"text", "coding"}.issubset(categories):
        raise ValueError("task-set-needs-separate-text-and-coding-scenarios")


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
    if task["source_url"] not in {FOUNDRY_ISSUE, MI_ISSUE}:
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
        or routed["resource_output_limit_tokens"] is not None
        or routed["configured_strata_endpoint"] != "http://127.0.0.1:8080"
        or routed["strata_request_count_delta"] != 0
        or routed["response"] is not None
    ):
        raise ValueError("invalid-routed-admission-observation")
    if routed["error_code"] == "output_limit_unknown":
        if (
            routed["http_status"] != 400
            or routed["output_limit_evidence"] != "unknown"
            or routed["resource_context_admission_tokens"] != 8192
            or routed["context_limit_semantics"] != "temporary input guard only; not a measured model capacity"
        ):
            raise ValueError("invalid-output-limit-admission-observation")
    elif routed["error_code"] == "no_eligible_target":
        if (
            routed["http_status"] != 503
            or routed["output_limit_evidence"] != "not-assessed"
            or routed["error_message"] != "no authorized execution target satisfies this request"
            or routed["context_limit_semantics"]
            != "Router admin input limit; route did not reach model capability admission"
        ):
            raise ValueError("invalid-no-eligible-target-observation")
    else:
        raise ValueError("unsupported-routed-admission-error")
    _text(routed["session_id"], "routed-session")
    _instant(routed["observed_at"], "routed-observed-at")
    if routed["router_revision"] != SR_REVISION or routed["router_version"] != "0.1.0":
        raise ValueError("unexpected-router-source")
    _text(routed["resource"], "routed-resource")
    _text(routed["adapter"], "routed-adapter")
    _text(routed["route_profile"], "route-profile")
    _text(routed["error_message"], "routed-error")

    tool = _object(receipt["tool_continuity"], "tool-continuity")
    _exact_fields(tool, {"status", "reason"}, "tool-continuity")
    if tool["status"] != "unverified":
        raise ValueError("tool-continuity-must-remain-unverified")
    _text(tool["reason"], "tool-continuity-reason")
    limits = receipt["limits"]
    if not isinstance(limits, list) or not all(isinstance(item, str) for item in limits):
        raise ValueError("receipt-limits")


def comparison_cut(
    receipt: dict[str, object], receipt_sha256: str, *, scenario_index: int = 1, category: str = "mixed"
) -> PublicEvidence:
    task = _object(receipt["task"], "task")
    model_data = _object(receipt["model"], "model")
    client = _object(receipt["client"], "client")
    direct = _object(receipt["direct"], "direct")
    routed = _object(receipt["routed"], "routed")
    direct_observation_id = f"{DIRECT_OBSERVATION}-{scenario_index}"
    routed_observation_id = f"{SR_OBSERVATION}-{scenario_index}"
    direct_source_id = f"{DIRECT_SOURCE}-{scenario_index}"
    routed_source_id = f"{SR_SOURCE}-{scenario_index}"

    direct_at = _instant(direct["observed_at"], "direct-observed-at")
    routed_at = _instant(routed["observed_at"], "routed-observed-at")
    direct_observation = Observation(
        direct_observation_id,
        direct_source_id,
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
        routed_observation_id,
        routed_source_id,
        "community",
        "measurement",
        route_reference,
        routed_at,
        "public",
        f"Local SR route admission ({routed['error_code']}); no upstream model output",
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
            ("task_category", category),
            ("task_prompt_sha256", cast(str, task["prompt_sha256"])),
            ("temperature", "0"),
            ("thinking", cast(str, client["thinking"])),
            ("output_cap", "not-configured"),
        ),
    )
    task_contexts = {
        "mixed": "Foundry #5 summary plus is_valid_port code task",
        "text": "Polish summary only for Foundry #5 acceptance facts",
        "coding": "Python is_valid_port boundary-validation task",
    }
    if category not in task_contexts:
        raise ValueError("unexpected-scenario-category")
    generated_tokens = cast(int, direct["output_tokens"]) + cast(int, direct["reasoning_tokens"])
    usage = Benchmark(
        f"mi62-direct-kilo-generated-tokens-{scenario_index}",
        "1",
        (
            "One Kilo CLI Chat Completions response; visible output plus reasoning usage from the isolated client "
            "session; not a quality or capacity score."
        ),
        f"{task_contexts[category]}; Strata default thinking; temperature 0; no explicit output cap.",
        Decimal(generated_tokens),
        "generated_tokens_including_reasoning",
    )
    claim = ModelClaim(
        direct_model,
        usage,
        claim_id=f"mi62-direct-kilo-generated-usage-{scenario_index}",
        observation_id=direct_observation_id,
        effective_from=direct_at,
    )
    return PublicEvidence(
        Applicability(TASK_FIT_SCOPE, None, None, frozenset({direct_source_id, routed_source_id})),
        Evidence((direct_observation, route_observation), (claim,)),
        (
            (direct_observation_id, f"sha256:{receipt_sha256}"),
            (routed_observation_id, cast(str, routed["router_revision"])),
        ),
    )


def comparison_cut_set(receipt_set: dict[str, object], receipt_set_sha256: str) -> PublicEvidence:
    scenarios = cast(list[dict[str, object]], receipt_set["scenarios"])
    cuts = tuple(
        comparison_cut(
            cast(dict[str, object], scenario["receipt"]),
            receipt_set_sha256,
            scenario_index=index,
            category=cast(str, scenario["category"]),
        )
        for index, scenario in enumerate(scenarios, start=1)
    )
    sources = frozenset(source for cut in cuts for source in cut.applicability.source_ids)
    observations = tuple(observation for cut in cuts for observation in cut.evidence.observations)
    claims = tuple(claim for cut in cuts for claim in cut.evidence.claims)
    revisions = tuple(revision for cut in cuts for revision in cut.revisions)
    return PublicEvidence(
        Applicability(TASK_FIT_SCOPE, None, None, sources),
        Evidence(observations, claims),
        revisions,
    )


def task_fit_result(receipt: dict[str, object], receipt_sha256: str, reference: CutReference) -> dict[str, object]:
    task = _object(receipt["task"], "task")
    model = _object(receipt["model"], "model")
    direct = _object(receipt["direct"], "direct")
    routed = _object(receipt["routed"], "routed")
    tool = _object(receipt["tool_continuity"], "tool-continuity")
    error_code = cast(str, routed["error_code"])
    route_reason = (
        "SR rejected the request because the temporary resource had no output-limit evidence."
        if error_code == "output_limit_unknown"
        else "SR reported no eligible execution target; the route-selection cause is unresolved."
    )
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
                "output_limit_admission_reached": error_code == "output_limit_unknown",
                "context_admission_guard_tokens": routed["resource_context_admission_tokens"],
                "context_guard_is_capacity_claim": False,
            },
            "tool_continuity": {
                "status": cast(str, tool["status"]),
                "reason": cast(str, tool["reason"]),
            },
            "reasons": [
                route_reason,
                "The request produced no SR model output; this is not a direct-versus-SR quality comparison.",
                (
                    "SR's configured target matches the direct model ID and Strata build, but no routed weights "
                    "were loaded or attested."
                ),
            ],
            "confidence_limits": [
                (
                    "No matched direct/SR model outputs exist, so language quality is not comparable and no model "
                    "defect is attributed."
                ),
                (
                    "The temporary Router profile is not the existing Foundry WSL profile; its route result cannot "
                    "be generalized to that profile."
                ),
                "No context or output capacity was measured or asserted.",
            ],
            "next_test": (
                "Diagnose route admission from read-only evidence before any future request."
                if error_code == "no_eligible_target"
                else "A future retry would require an evidenced output limit and renewed authorization."
            ),
        },
    }


def task_fit_set_result(
    receipt_set: dict[str, object], receipt_set_sha256: str, reference: CutReference
) -> dict[str, object]:
    scenarios = cast(list[dict[str, object]], receipt_set["scenarios"])
    scenario_reports: list[dict[str, object]] = []
    for scenario in scenarios:
        receipt = cast(dict[str, object], scenario["receipt"])
        case = _object(task_fit_result(receipt, receipt_set_sha256, reference)["task_fit"], "task-fit-case")
        case["scenario_id"] = scenario["id"]
        case["category"] = scenario["category"]
        case["agent"] = scenario["agent"]
        case["route_setup"] = scenario["setup"]
        scenario_reports.append(case)

    tool = _object(receipt_set["tool_continuity"], "receipt-set-tool-continuity")
    return {
        "evidence": asdict(reference),
        "receipt_set_sha256": receipt_set_sha256,
        "scenario_count": len(scenario_reports),
        "limits": cast(list[str], receipt_set["limits"]),
        "task_fit": {
            "status": "not-established",
            "advice": "not-established",
            "routing_authority": False,
            "model": MODEL,
            "scenarios": scenario_reports,
            "tool_continuity": {
                "status": cast(str, tool["status"]),
                "reason": cast(str, tool["reason"]),
            },
            "reasons": [
                "The receipt set has distinct mixed, text-only and coding-only direct tasks.",
                "Every recorded SR request stopped before Strata and yielded no model output.",
                (
                    "The text SR attempt preceded the temporary resource health test; the later coding SR attempt "
                    "still returned no eligible target after the health test passed."
                ),
                (
                    "No direct-versus-SR language or coding quality comparison is supported, "
                    "and no model defect is attributed."
                ),
                "The exact earlier Foundry #5 prompt/output is unavailable; the public tasks are new samples.",
            ],
            "confidence_limits": [
                (
                    "The isolated temporary Router is not the existing Foundry WSL profile; "
                    "these route failures cannot be generalized to that profile."
                ),
                "Tool continuity through SR remains unverified.",
                "No context or output capacity was measured or asserted.",
                "The task-fit result does not authorize routing or establish consumer acceptance.",
            ],
            "next_test": (
                "No further Kilo inference was performed in this authorized batch; task fit remains not-established."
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
    _ = parser.add_argument("receipt_set", type=Path, help="external Kilo task-fit set receipt")
    _ = parser.add_argument("directory", type=Path, help="existing dedicated publication directory")
    args = parser.parse_args()
    receipt_set, digest = load_receipt_set(args.receipt_set)
    scenarios = cast(list[dict[str, object]], receipt_set["scenarios"])
    cut = comparison_cut_set(receipt_set, digest)
    produced_at = max(
        _instant(_object(cast(dict[str, object], scenario["receipt"])[key], key)["observed_at"], f"{key}-observed-at")
        for scenario in scenarios
        for key in ("direct", "routed")
    )
    reference = publish(
        args.directory,
        cut,
        expected=cut.applicability,
        produced_at=produced_at,
        max_bytes=MAX_BYTES,
        payload_schema=NATIVE_PAYLOAD_SCHEMA,
    )
    report = task_fit_set_result(receipt_set, digest, reference)
    report_name = f"task-fit-{digest}.json"
    report["report_file"] = report_name
    report_json = json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")
    if _write_report(args.directory, digest, report_json) != report_name:
        raise ValueError("task-fit-report-name-mismatch")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
