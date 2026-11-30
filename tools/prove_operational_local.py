"""Generate/replay MI #58 synthetic evidence; never print or publish the export."""

import argparse
import hashlib
import os
from dataclasses import replace
from pathlib import Path

PIN = "70a86a4c3291342b3bd704b6e588c9dbd4c839e3"


def generate(root: Path, mode: str, exercise: str) -> None:
    from creatidy_kernel.adapters.outcome_file import write_private_outcome
    from creatidy_kernel.adapters.sqlite_store import SQLiteProgramStore
    from creatidy_kernel.ports.outcome_export import PRIVATE_METADATA
    from ordinary_flow_fixture import run_ordinary_flow  # verify-kernel-export.sh supplies the pinned test path

    result = run_ordinary_flow(root / "fixture", None, mode=mode, exercise=exercise)
    if result["status"] not in {"completed", "retained", "stopped-unknown"} or result.get("native_kilo", False):
        raise RuntimeError("fixture did not reach the expected synthetic cut")
    receipt = root / "origin"
    receipt.mkdir(mode=0o700)
    fd = os.open(receipt, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with SQLiteProgramStore(root / "fixture" / "state.db") as store:
            before = store.served_change_token()
            write_private_outcome(
                store,
                "everyday-program",
                owner_policy=PRIVATE_METADATA,
                directory_fd=fd,
                name="outcome.json",
                pseudonym_key=b"k" * 32,
            )
            if store.served_change_token() != before:
                raise RuntimeError("export changed origin state")
    finally:
        os.close(fd)
    digest = hashlib.sha256((receipt / "outcome.json").read_bytes()).hexdigest()
    with (receipt / "sha256").open("x", encoding="ascii") as stream:
        stream.write(digest + "\n")
    print(f"Kernel {PIN}, {mode}, {exercise}: origin-local export retained")


def replay(root: Path) -> None:
    from model_intelligence.operational_local import (
        KERNEL_PIN,
        ORDINARY_HANDOFF_RUBRIC,
        Dimension,
        Judgment,
        JudgmentValue,
        Opportunity,
        Role,
        inspect_local,
        interpret,
    )

    receipt = root / "origin"
    raw = (receipt / "outcome.json").read_bytes()
    expected = (receipt / "sha256").read_text(encoding="ascii").strip()
    assert PIN == KERNEL_PIN
    cut = inspect_local(raw, producer_pin=PIN, expected_sha256=expected)
    assert cut == inspect_local(raw, producer_pin=PIN, expected_sha256=expected)
    attempt = next(row.attempt for row in cut.observations if row.ref.section == "attempts" and row.attempt is not None)
    rows = tuple(row for row in cut.observations if row.attempt == attempt)
    sections = {row.ref.section for row in rows}
    opportunity = Opportunity("synthetic-opportunity", attempt, Dimension.DELIVERY_RELIABILITY, ORDINARY_HANDOFF_RUBRIC)
    assert interpret(cut, opportunity, ()).state == "unresolved"
    evidence = tuple(
        row.ref
        for row in rows
        if row.ref.section
        in {
            "candidates",
            "verification_manifests",
            "checks",
            "satisfactions",
            "native_effects",
            "effects",
        }
    )
    operator = Judgment(
        "op",
        opportunity.id,
        Role.OPERATOR,
        "local-operator",
        opportunity.rubric_revision,
        JudgmentValue.CRITERION_MET,
        evidence,
    )
    evaluator = replace(operator, id="eval", role=Role.INDEPENDENT_EVALUATOR, assessor="local-evaluator")
    if {"satisfactions", "native_effects"} <= sections:
        dissent = replace(evaluator, value=JudgmentValue.CRITERION_NOT_MET)
        assert interpret(cut, opportunity, (operator, dissent)).state == "disputed"
        correction = replace(evaluator, id="eval-correction", supersedes="eval")
        result = interpret(cut, opportunity, (operator, dissent, correction))
        assert result.state == "resolved" and len(result.judgments) == 3
        unbound = inspect_local(raw, expected_sha256=expected)
        assert interpret(unbound, opportunity, (operator, dissent, correction)).state == "unresolved"
        print("Complete cut: accepted operation joins verified; disagreement, correction and missing pin replayed")
    else:
        checks = tuple(row.ref for row in rows if row.ref.section == "checks")
        assert checks and "satisfactions" not in sections
        result = interpret(cut, opportunity, (replace(operator, evidence=checks), replace(evaluator, evidence=checks)))
        assert result.state == "unresolved" and result.adjudicated is None
        assert result.reasons == ("insufficient-ordinary-handoff-evidence",)
        print("Incomplete cut: agreeing check-only delivery judgments remain unresolved")
    try:
        cut.require_sharing_authority()
    except PermissionError:
        pass
    else:
        raise RuntimeError("operational-local sharing accepted")
    assert attempt not in repr(cut) and expected not in repr(cut)
    print("Exact-byte replay and sharing refusal verified; no source values printed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["generate", "replay"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--mode", choices=["managed", "pull"], default="managed")
    parser.add_argument(
        "--exercise",
        choices=["private-outcome-export", "outcome-check-cut"],
        default="private-outcome-export",
    )
    args = parser.parse_args()
    if args.operation == "generate":
        generate(args.root, args.mode, args.exercise)
    else:
        replay(args.root)


if __name__ == "__main__":
    main()
