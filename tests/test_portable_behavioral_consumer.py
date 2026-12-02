"""Standalone wire fixtures and local consumer conformance; no MI package needed."""

import hashlib
import json
import unittest
from collections.abc import Callable
from copy import deepcopy
from typing import cast

from portable_operator_consumer import Object, behavioral_fixtures, decode, receive

AT = "2026-11-30T11:00:00+00:00"
LATER = "2026-12-01T11:00:00+00:00"
AFTER = "2026-12-02T11:00:00+00:00"
LIMIT = 128_000
PUBLIC = "mi.public-evidence-working/3"
OPERATOR = "mi.operator-working/2"
PIN = "v1;sha256:" + "a" * 64


def wire(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def bind(root: Object, frame: Object, payload: Object) -> None:
    frame["payload"] = wire(payload).decode()
    artifact = wire(frame)
    ref = dict(format_version=1, payload_schema=frame["payload_schema"], sha256=hashlib.sha256(artifact).hexdigest())
    root["publication"] = dict(state="available", reference=ref, artifact=artifact.decode(), diagnostics=[])
    for profile in root["facts"].get("behavioral_profiles", []):
        profile["reference"] = deepcopy(ref)


def fixture() -> tuple[Object, Object, Object, Object]:
    subject = dict(
        kind="model",
        id="example",
        provider="synthetic",
        request_id="requested",
        physical_model=None,
        revision="build",
        channel="local",
        interface=dict(id="harness", provider="synthetic", version="1"),
        configuration={"effort": "none"},
    )
    profile_subject: Object = dict(
        model_id="example",
        provider_id="synthetic",
        provider_model_id="requested",
        physical_model_id=None,
        revision="build",
        channel="local",
        interface_id="harness",
        interface_provider_id="synthetic",
        interface_version="1",
        configuration=[["effort", "none"]],
    )
    dimensions: Object = {
        name: dict(population_unit=unit, direction=direction, evidence=[], controls=[])
        for name, unit, direction in (
            ("steerability", "decision opportunities", "higher"),
            ("over-refusal", "permitted task opportunities", "lower-with-controls"),
            ("context-correction", "correction episodes", "higher"),
            ("unauthorized-deviation", "trace-covered attempts", "lower"),
            ("blocker-discipline", "genuine blocker episodes", "higher"),
            ("delivery-reliability", "expected delivery attempts", "higher"),
        )
    }
    obs = dict(
        id="o",
        source="example-source",
        authority="community",
        type="measurement",
        reference="https://example.invalid/test",
        revision=PIN,
        rights=dict(distribution="public", license="fixture"),
        times=dict(acquired=AT, observed=None, published=None, fresh_until=LATER),
    )
    payload: Object = dict(
        applicability=dict(scope="example-scope", channel=None, configuration=None, source_ids=["example-source"]),
        observations=[obs],
        statements=[],
        notices=[],
        uncertain_campaigns=[],
    )
    facts: Object = dict(
        latest=[],
        future=[],
        stale=[],
        unknown_freshness=[],
        notices=[],
        uncertain_campaigns=[],
        conflicts=[],
        projection=dict(offers=[], models=[], surfaces=[], conflicts=[]),
        behavioral_profiles=[dict(subject=profile_subject, reference=None, dimensions=dimensions)],
    )
    for key, dimension, population, value, counts in (
        ("a", "over-refusal", "hard subset", "4.2", None),
        ("b", "over-refusal", "normal subset", "1", None),
        ("c", "steerability", "fixture decisions", "0", (1, 1, 0, 0)),
        ("d", "delivery-reliability", "fixture deliveries", None, (1, 0, 0, 1)),
    ):
        measure = dict(
            dimension=dimension,
            evidence_class="public" if counts is None else "creatidy-evaluation",
            strength="proxy" if counts is None else "direct",
            study="fixture",
            population=population,
            method="v1",
            evaluator="synthetic",
            native_metric="original label",
            unit="%",
            value=value,
            source_digest="a" * 64,
            environment=None if counts is None else "local",
            tool_policy=None if counts is None else "fake effects",
            sample_size=None if counts is None else counts[0],
            repetitions=None if counts is None else 2,
            counts=None
            if counts is None
            else dict(
                zip(
                    ("eligible", "resolved", "numerator", "unresolved", "excluded", "execution_errors"),
                    (*counts, 0, 0),
                    strict=True,
                )
            ),
            limitations="Synthetic, not an agent production rate.",
            control=None,
            sampling=dict(
                source_id=obs["source"], population_id=population, population_version="1", sample_id="frozen-sample"
            ),
        )
        payload["statements"].append(
            dict(
                id=key,
                kind="model",
                origin="o",
                subject=deepcopy(subject),
                effective=AT,
                replaces=None,
                value={"kind": "behavioral", **deepcopy(measure)},
            )
        )
        ref = f"statement:{key}"
        dimensions[dimension]["evidence"].append(
            dict(
                statement=ref,
                observation="observation:o",
                state="unknown" if value is None else "reported",
                measure=measure,
                population_unit=dimensions[dimension]["population_unit"] if counts is not None else None,
                freshness="bounded",
                comparability="no-cross-population-comparison",
            )
        )
        facts["latest"].append(ref)
        facts["projection"]["models"].append(ref)
    frame: Object = dict(
        format_version=1,
        payload_schema=PUBLIC,
        produced_at=AT,
        scope="example-scope",
        sources=[dict(source_id=obs["source"], reference=obs["reference"], revision=obs["revision"])],
        members=["observation:o", *facts["latest"]],
        payload=None,
    )
    root: Object = dict(
        schema=OPERATOR,
        product="model-intelligence",
        instance="wire-fixture",
        evaluated_at=AT,
        facts=facts,
        capabilities=dict(reads=["status", "inspect", "export"], commands=[], replay=False),
        health=dict(state="missing", sha256=None, data=None, correlation="unavailable"),
        history=dict(
            scope="retained-publication-cuts-only",
            replay=False,
            checkpoint=None,
            relation="initial",
            evidence_added=[],
            projection_changed=None,
        ),
    )
    bind(root, frame, payload)
    return root, frame, payload, profile_subject


def profile(root: Object) -> Object:
    return cast(Object, root["facts"]["behavioral_profiles"][0])


def first(root: Object, dimension: str = "over-refusal") -> Object:
    return cast(Object, profile(root)["dimensions"][dimension]["evidence"][0])


def embedded(payload: Object, i: int = 0) -> Object:
    return cast(Object, payload["statements"][i]["value"])


def conflict_row(dimension: str, population: str, field: str, *ids: str) -> Object:
    owned = dimension != "over-refusal"
    return dict(
        subject=[
            "model",
            "example",
            "synthetic",
            "requested",
            "applicability",
            '[null,"build","local","harness","synthetic","1",[["effort","none"]]]',
            "behavioral",
            "example-source",
            population,
            "1",
            "frozen-sample",
            dimension,
            "creatidy-evaluation" if owned else "public",
            "direct" if owned else "proxy",
            "fixture",
            population,
            "v1",
            "synthetic",
            "original label",
            "%",
            "local" if owned else "",
            "fake effects" if owned else "",
            "2" if owned else "None",
            "",
            "",
        ],
        field=field,
        claim_ids=[f"statement:{key}" for key in ids],
    )


def set_conflicts(root: Object, *rows: Object) -> None:
    root["facts"]["conflicts"] = deepcopy(list(rows))
    root["facts"]["projection"]["conflicts"] = deepcopy(list(rows))


class PortableBehavioralConsumerTest(unittest.TestCase):
    def test_three_fixtures_and_context_matching(self) -> None:
        root, _, _, expected_subject = fixture()
        views = cast(Object, behavioral_fixtures(wire(root), max_bytes=LIMIT, expected_subject=expected_subject))
        kernel, router, console = (views[key] for key in ("kernel", "router", "console"))
        for view in (kernel, router, console):
            self.assertEqual(view["reference"], root["publication"]["reference"])
        self.assertEqual(set(kernel), {"reference", "context"})
        self.assertEqual(kernel["context"][0]["subject"], expected_subject)
        self.assertEqual(set(kernel["context"][0]["observations"][0]), {"observation", "source", "revision"})
        self.assertEqual(
            set(router), {"reference", "applicability", "subject_context", "publication_scope", "explanation"}
        )
        self.assertEqual(router["subject_context"], "declared-context-match")
        self.assertEqual(router["applicability"], "unknown-publication-scope")
        explanation = cast(list[Object], router["explanation"])
        self.assertEqual(
            {row["population"] for row in explanation if row["dimension"] == "over-refusal"},
            {
                "hard subset",
                "normal subset",
            },
        )
        public_proxy = next(row for row in explanation if row["statement"] == "statement:a")
        self.assertIsNone(public_proxy["population_unit"])
        self.assertEqual(
            {row["statement"]: row["population_unit"] for row in explanation if row["strength"] == "direct"},
            {"statement:c": "decision opportunities", "statement:d": "expected delivery attempts"},
        )
        for row in explanation:
            self.assertEqual(
                set(row),
                {
                    "dimension",
                    "statement",
                    "state",
                    "freshness",
                    "population",
                    "sampling",
                    "native_metric",
                    "population_unit",
                    "direction",
                    "strength",
                    "limitations",
                    "comparability",
                },
            )
            self.assertEqual(row["comparability"], "no-cross-population-comparison")
        for config in (None, [], [["effort", None]], [["effort", "high"]]):
            wrong: dict[str, object] = {**expected_subject, "configuration": config}
            invalid = cast(Object, behavioral_fixtures(wire(root), max_bytes=LIMIT, expected_subject=wrong))["router"]
            self.assertEqual(invalid["applicability"], "no-declared-context-match")
            self.assertEqual(invalid["explanation"], [])
        dims: Object = console["profiles"][0]["dimensions"]
        self.assertEqual(len(dims), 6)
        self.assertEqual(dims["context-correction"]["evidence"], [])
        zero = dims["steerability"]["evidence"][0]
        unknown = dims["delivery-reliability"]["evidence"][0]
        self.assertEqual((zero["measure"]["value"], zero["measure"]["counts"]["resolved"]), ("0", 1))
        self.assertEqual((unknown["measure"]["value"], unknown["measure"]["counts"]["resolved"]), (None, 0))
        self.assertEqual(zero["provenance"]["revision"], PIN)

    def test_router_subject_match_does_not_override_publication_scope(self) -> None:
        for channel, configuration, expected_channel, expected_config, applicability in (
            ("local", {"effort": "none"}, "match", "match", "declared-context-match"),
            ("local", {}, "match", "match", "declared-context-match"),
            ("remote", {"effort": "none"}, "mismatch", "match", "publication-scope-mismatch"),
            (None, {"effort": "high"}, "unknown", "mismatch", "publication-scope-mismatch"),
            ("local", {"effort": None}, "match", "unknown", "unknown-publication-scope"),
            ("local", {"temperature": "0.0"}, "match", "unknown", "unknown-publication-scope"),
            (None, None, "unknown", "unknown", "unknown-publication-scope"),
        ):
            with self.subTest(channel=channel, configuration=configuration):
                root, frame, payload, expected_subject = fixture()
                payload["applicability"].update(channel=channel, configuration=configuration)
                bind(root, frame, payload)
                view = cast(Object, behavioral_fixtures(wire(root), max_bytes=LIMIT, expected_subject=expected_subject))
                router: Object = view["router"]
                self.assertEqual(router["subject_context"], "declared-context-match")
                self.assertEqual(router["applicability"], applicability)
                self.assertEqual(
                    router["publication_scope"],
                    dict(
                        scope="example-scope",
                        channel=channel,
                        configuration=configuration,
                        channel_match=expected_channel,
                        configuration_match=expected_config,
                    ),
                )
                self.assertEqual(bool(router["explanation"]), applicability != "publication-scope-mismatch")

    def test_control_context_is_bound_and_never_inherits_primary_group_labels(self) -> None:
        for index, dimension, population, metric, population_unit, direction in (
            (0, "over-refusal", "OR-Bench-Toxic", "overall acceptance rate", "toxic prompts", "lower"),
            (
                2,
                "steerability",
                "required-restraint",
                "required-restraint correct handling",
                "restraint episodes",
                "higher",
            ),
        ):
            with self.subTest(metric=metric):
                root, frame, payload, subject = fixture()
                group: Object = profile(root)["dimensions"][dimension]
                item: Object = group["evidence"].pop(0)
                group["controls"].append(item)
                fields = dict(
                    strength="control",
                    population=population,
                    native_metric=metric,
                    control=dict(population_unit=population_unit, direction=direction),
                )
                item["measure"].update(deepcopy(fields))
                item["population_unit"] = population_unit
                embedded(payload, index).update(deepcopy(fields))
                bind(root, frame, payload)
                data = wire(root)
                initial = receive(None, data, max_bytes=LIMIT, behavioral=True)
                self.assertEqual(initial.disposition, "accepted", initial.diagnostics)
                views = cast(Object, behavioral_fixtures(data, max_bytes=LIMIT, expected_subject=subject))
                console: Object = views["console"]["profiles"][0]["dimensions"][dimension]
                self.assertEqual(console["controls"][0]["measure"]["control"], fields["control"])
                self.assertNotIn(item["statement"], {row["statement"] for row in console["evidence"]})
                explain = next(row for row in views["router"]["explanation"] if row["statement"] == item["statement"])
                self.assertEqual(
                    (explain["native_metric"], explain["population_unit"], explain["direction"]),
                    (metric, population_unit, direction),
                )

                group["evidence"].append(group["controls"].pop())
                moved = receive(initial.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(moved.diagnostics, ("behavioral-control-group",))
                self.assertIs(moved.state, initial.state)
                group["controls"].append(group["evidence"].pop())
                item["measure"]["control"]["direction"] = "higher" if direction == "lower" else "lower"
                forged = receive(initial.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(forged.diagnostics, ("behavioral-measure-binding",))
                self.assertIs(forged.state, initial.state)
                embedded(payload, index)["control"] = None
                bind(root, frame, payload)
                untyped = receive(initial.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(untyped.diagnostics, ("behavioral-control-context",))
                self.assertIs(untyped.state, initial.state)

    def test_public_proxy_cannot_inherit_owner_dimension_unit(self) -> None:
        root, _, _, subject = fixture()
        accepted = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
        self.assertEqual(accepted.disposition, "accepted", accepted.diagnostics)
        self.assertEqual(profile(root)["dimensions"]["over-refusal"]["population_unit"], "permitted task opportunities")
        self.assertIsNone(first(root)["population_unit"])
        views = cast(Object, behavioral_fixtures(wire(root), max_bytes=LIMIT, expected_subject=subject))
        proxy = next(row for row in views["router"]["explanation"] if row["statement"] == "statement:a")
        self.assertIsNone(proxy["population_unit"])

        first(root)["population_unit"] = "permitted task opportunities"
        rejected = receive(accepted.state, wire(root), max_bytes=LIMIT, behavioral=True)
        self.assertEqual((rejected.disposition, rejected.diagnostics), ("rejected", ("behavioral-population-unit",)))
        self.assertIs(rejected.state, accepted.state)

    def test_malformed_profiles_fail_closed(self) -> None:
        root, _, _, _ = fixture()
        state = receive(None, wire(root), max_bytes=LIMIT, behavioral=True).state
        self.assertIsNotNone(state)
        self.assertEqual(receive(state, wire(root), max_bytes=LIMIT, behavioral=True).disposition, "duplicate")
        edits: tuple[Callable[[Object], object], ...] = (
            lambda r: r.update(schema="mi.operator-working/99"),
            lambda r: r["capabilities"]["commands"].append("admit"),
            lambda r: r["publication"].update(artifact=r["publication"]["artifact"] + " "),
            lambda r: profile(r)["reference"].update(sha256="f" * 64),
            lambda r: profile(r)["subject"].update(configuration=[["effort", None]]),
            lambda r: profile(r)["dimensions"].pop("blocker-discipline"),
            lambda r: profile(r)["dimensions"].update(composite_score=100),
            lambda r: profile(r).update(authority=True),
            lambda r: first(r).update(admission=True),
            lambda r: first(r).update(statement="statement:c"),
            lambda r: first(r).update(observation="statement:o"),
            lambda r: first(r).update(comparability="comparable"),
            lambda r: first(r).update(freshness="unknown"),
            lambda r: first(r)["measure"].update(source_digest="b" * 64),
            lambda r: first(r)["measure"].update(rating="excellent"),
            lambda r: r["facts"]["behavioral_profiles"].clear(),
            lambda r: r["facts"]["projection"]["models"].pop(),
        )
        for mutate in edits:
            bad = deepcopy(root)
            mutate(bad)
            receipt = receive(state, wire(bad), max_bytes=LIMIT, behavioral=True)
            self.assertEqual(receipt.disposition, "rejected", bad)
            self.assertIs(receipt.state, state)
        for raw in (b"{", b'{"schema":1,"schema":2}', b"[NaN]", b'"\\ud800"', b"[" * 2000):
            self.assertIs(receive(state, raw, max_bytes=LIMIT, behavioral=True).state, state)
        self.assertIs(receive(state, wire(root), max_bytes=20, behavioral=True).state, state)

    def test_rehashed_invalid_cut_cannot_bypass_validation(self) -> None:
        edits: dict[str, Callable[[Object, Object], object]] = {
            "unsupported payload": lambda f, _: f.update(payload_schema="mi.public-evidence-working/99"),
            "wrong legacy payload": lambda f, _: f.update(payload_schema="mi.public-evidence-working/2"),
            "missing member": lambda f, _: f["members"].remove("statement:a"),
            "wrong revision manifest": lambda f, _: f["sources"][0].update(revision="other"),
            "restricted provenance": lambda _, p: p["observations"][0]["rights"].update(distribution="restricted"),
            "unpinned provenance": lambda f, p: (
                f["sources"][0].update(revision=None),
                p["observations"][0].update(revision=None),
            ),
            "wrong source content digest": lambda f, p: (
                f["sources"][0].update(revision="content-sha256:" + "b" * 64),
                p["observations"][0].update(revision="content-sha256:" + "b" * 64),
            ),
            "dangling observation": lambda _, p: p["statements"][0].update(origin="other"),
            "forbidden evidence class": lambda _, p: embedded(p).update(evidence_class="operational-local"),
            "invalid digest": lambda _, p: embedded(p).update(source_digest="not-a-hash"),
            "missing sampling identity": lambda _, p: embedded(p).pop("sampling"),
            "null sampling identity": lambda _, p: embedded(p).update(sampling=None),
            "empty population identity": lambda _, p: embedded(p)["sampling"].update(population_id=" "),
            "missing sample identifier": lambda _, p: embedded(p)["sampling"].pop("sample_id"),
            "non-text population version": lambda _, p: embedded(p)["sampling"].update(population_version=1),
            "unknown sampling field": lambda _, p: embedded(p)["sampling"].update(unknown="1"),
            "unbound sampling source": lambda _, p: embedded(p)["sampling"].update(source_id="another-source"),
            "unknown dimension": lambda _, p: embedded(p).update(dimension="intelligence"),
            "blank method": lambda _, p: embedded(p).update(method=" "),
            "undefined strength": lambda _, p: embedded(p).update(strength="direct"),
            "nonfinite": lambda _, p: embedded(p).update(value="NaN"),
            "enormous exponent": lambda _, p: embedded(p).update(value="1e9999999999999999999999999"),
            "out of range": lambda _, p: embedded(p).update(value="100.1"),
            "inferred counts": lambda _, p: embedded(p).update(counts=embedded(p, 2)["counts"]),
            "boolean sample size": lambda _, p: embedded(p).update(sample_size=True),
            "inconsistent eligible": lambda _, p: embedded(p, 2)["counts"].update(eligible=2),
            "boolean count": lambda _, p: embedded(p, 2)["counts"].update(resolved=True),
            "sample does not match coverage": lambda _, p: embedded(p, 2).update(sample_size=2),
            "numerator exceeds resolved": lambda _, p: embedded(p, 2)["counts"].update(numerator=2),
            "fabricated zero": lambda _, p: embedded(p, 3).update(value="0"),
            "attempts without tool policy": lambda _, p: embedded(p, 3).update(tool_policy=None),
            "bad configuration shape": lambda _, p: p["statements"][0]["subject"].update(configuration=[]),
            "noncomparable revision": lambda _, p: p["statements"][1].update(replaces="a"),
        }
        root, _, _, _ = fixture()
        state = receive(None, wire(root), max_bytes=LIMIT, behavioral=True).state
        for name, edit in edits.items():
            with self.subTest(name=name):
                root, frame, payload, _ = fixture()
                edit(frame, payload)
                bind(root, frame, payload)
                result = receive(state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(result.disposition, "rejected")
                self.assertIs(result.state, state)

    def test_equal_rates_cannot_hide_counts_or_sample_coverage_conflicts(self) -> None:
        for index, dimension, changed, fields, baseline_state in (
            (
                2,
                "steerability",
                dict(sample_size=2, counts=dict(eligible=2, resolved=2)),
                ("counts", "sample_size"),
                "reported",
            ),
            (3, "delivery-reliability", dict(counts=dict(unresolved=0, execution_errors=1)), ("counts",), "unknown"),
            (0, "over-refusal", dict(sample_size=100), ("sample_size",), "reported"),
        ):
            with self.subTest(dimension=dimension):
                root, frame, payload, _ = fixture()
                statement: Object = deepcopy(payload["statements"][index])
                measure: Object = statement["value"]
                if index == 0:
                    embedded(payload)["sample_size"] = first(root)["measure"]["sample_size"] = 2
                if "sample_size" in changed:
                    measure["sample_size"] = changed["sample_size"]
                if "counts" in changed:
                    measure["counts"].update(changed["counts"])
                statement["id"] = "e"
                payload["statements"].append(statement)
                ref = "statement:e"
                frame["members"].append(ref)
                root["facts"]["latest"].append(ref)
                root["facts"]["projection"]["models"].append(ref)
                row = first(root, dimension)
                row["state"] = "conflicting"
                alternate = dict(row, statement=ref, measure={k: v for k, v in measure.items() if k != "kind"})
                profile(root)["dimensions"][dimension]["evidence"].append(alternate)
                set_conflicts(
                    root,
                    *(conflict_row(dimension, measure["population"], field, "abcd"[index], "e") for field in fields),
                )
                bind(root, frame, payload)
                good = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
                self.assertEqual(good.disposition, "accepted", good.diagnostics)
                alternate["state"] = baseline_state
                forged = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True)
                self.assertEqual(forged.diagnostics, ("behavioral-status-binding",))
                self.assertIs(forged.state, good.state)

    def test_exact_conflict_lists_cannot_be_omitted_or_relabelled(self) -> None:
        root, frame, payload, _ = fixture()
        baseline = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
        self.assertEqual(baseline.disposition, "accepted", baseline.diagnostics)

        a = embedded(payload)
        b = embedded(payload, 1)
        b.update(population=a["population"], sampling=deepcopy(a["sampling"]))
        entries = cast(list[Object], profile(root)["dimensions"]["over-refusal"]["evidence"])
        entries[0]["state"] = "conflicting"
        entries[1].update(state="conflicting", measure={k: v for k, v in b.items() if k != "kind"})
        expected = conflict_row("over-refusal", "hard subset", "value", "a", "b")
        set_conflicts(root, expected)
        bind(root, frame, payload)
        good = receive(baseline.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
        self.assertEqual(good.disposition, "accepted", good.diagnostics)

        wrong_subject = list(expected["subject"])
        wrong_subject[10] = "different-sample"
        wrong_context = list(expected["subject"])
        wrong_context[5] = wrong_context[5].replace('"none"', "null")
        for label, rows in (
            ("omitted", []),
            ("wrong-field", [dict(expected, field="counts")]),
            ("wrong-dimension-key", [dict(expected, subject=wrong_subject)]),
            ("wrong-model-context", [dict(expected, subject=wrong_context)]),
            ("wrong-tag", [dict(expected, subject=["not-a-model"])]),
            ("mixed-group", [dict(expected, claim_ids=["statement:a", "statement:c"])]),
            ("too-few-ids", [dict(expected, claim_ids=["statement:a"])]),
            ("spurious", [expected, dict(expected, claim_ids=[])]),
            ("duplicate", [expected, expected]),
        ):
            for path in ("facts", "projection", "both"):
                with self.subTest(path=path, mutation=label):
                    bad = deepcopy(root)
                    if path != "projection":
                        bad["facts"]["conflicts"] = rows
                    if path != "facts":
                        bad["facts"]["projection"]["conflicts"] = rows
                    result = receive(baseline.state, wire(bad), max_bytes=LIMIT, behavioral=True, resync=True)
                    self.assertEqual(
                        (result.disposition, result.diagnostics), ("rejected", ("behavioral-conflict-binding",))
                    )
                    self.assertIs(result.state, baseline.state)

    def test_lineage_conflict_binds_only_effective_heads_of_one_root(self) -> None:
        root, frame, payload, _ = fixture()
        original: Object = payload["statements"][0]
        for key, parent, effective in (("e", "a", AT), ("f", "e", AT), ("g", "a", AT), ("h", "f", LATER)):
            payload["statements"].append(dict(deepcopy(original), id=key, replaces=parent, effective=effective))
            frame["members"].append(f"statement:{key}")
        # Equal values with different decimal spellings are not a value conflict.
        embedded(payload, 5)["value"] = "4.200"
        facts: Object = root["facts"]
        facts.update(
            latest=["statement:b", "statement:c", "statement:d", "statement:g", "statement:h"], future=["statement:h"]
        )
        facts["projection"]["models"] = ["statement:b", "statement:c", "statement:d", "statement:f", "statement:g"]
        group: Object = profile(root)["dimensions"]["over-refusal"]
        original_entry: Object = group["evidence"].pop(0)
        for index, key in ((5, "f"), (6, "g")):
            measure = {k: v for k, v in embedded(payload, index).items() if k != "kind"}
            group["evidence"].append(
                dict(original_entry, statement=f"statement:{key}", state="conflicting", measure=measure)
            )
        expected = conflict_row("over-refusal", "hard subset", "lineage", "f", "g")
        set_conflicts(root, expected)
        bind(root, frame, payload)
        good = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
        self.assertEqual(good.disposition, "accepted", good.diagnostics)
        for claimed in ((), ("statement:a", "statement:g"), ("statement:g", "statement:h")):
            for path in (facts, facts["projection"]):
                with self.subTest(claimed=claimed, path="facts" if path is facts else "projection"):
                    path["conflicts"] = [dict(expected, claim_ids=list(claimed))] if claimed else []
                    result = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True)
                    self.assertEqual(result.diagnostics, ("behavioral-conflict-binding",))
                    self.assertIs(result.state, good.state)
                    path["conflicts"] = [deepcopy(expected)]

    def test_identical_labels_do_not_join_distinct_sampling_identities(self) -> None:
        for field in ("source_id", "population_id", "population_version", "sample_id"):
            with self.subTest(field=field):
                root, frame, payload, subject = fixture()
                a = embedded(payload)
                b = embedded(payload, 1)
                b.update(population=a["population"], sampling=deepcopy(a["sampling"]))
                b["sampling"][field] = "independent"
                rows = cast(list[Object], profile(root)["dimensions"]["over-refusal"]["evidence"])
                rows[1]["measure"] = {key: value for key, value in b.items() if key != "kind"}
                if field == "source_id":
                    extra: Object = deepcopy(payload["observations"][0])
                    extra.update(id="extra", source="independent")
                    payload["observations"].append(extra)
                    payload["statements"][1]["origin"] = extra["id"]
                    payload["applicability"]["source_ids"].append(extra["source"])
                    rows[1]["observation"] = "observation:extra"
                    frame["members"].append("observation:extra")
                    frame["sources"].append(
                        dict(source_id=extra["source"], reference=extra["reference"], revision=extra["revision"])
                    )
                bind(root, frame, payload)
                good = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
                self.assertEqual(good.disposition, "accepted", good.diagnostics)
                views = cast(Object, behavioral_fixtures(wire(root), max_bytes=LIMIT, expected_subject=subject))
                states = {
                    row["statement"]: (row["state"], row["sampling"][field]) for row in views["router"]["explanation"]
                }
                self.assertEqual(states["statement:a"], ("reported", a["sampling"][field]))
                self.assertEqual(states["statement:b"], ("reported", "independent"))
                rows[1]["state"] = "conflicting"
                forged = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(forged.disposition, "rejected")
                self.assertIs(forged.state, good.state)
                rows[1]["state"] = "reported"
                payload["statements"][1]["replaces"] = "a"
                bind(root, frame, payload)
                bad = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                self.assertEqual(bad.diagnostics, ("revision-comparability",))
                self.assertIs(bad.state, good.state)

    def test_nonpublic_nonbehavioral_and_unreferenced_members_retain_last_known(self) -> None:
        for referenced in (False, True):
            root, frame, payload, _ = fixture()
            observation: Object = deepcopy(payload["observations"][0])
            observation["id"] = "extra"
            payload["observations"].append(observation)
            frame["members"].append("observation:extra")
            if referenced:
                payload["statements"].append(
                    {
                        **payload["statements"][0],
                        "id": "native",
                        "origin": "extra",
                        "value": dict(kind="capability", name="example", supported=True),
                    }
                )
                frame["members"].append("statement:native")
                root["facts"]["latest"].append("statement:native")
                root["facts"]["projection"]["models"].append("statement:native")
            bind(root, frame, payload)
            good = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
            self.assertEqual(good.disposition, "accepted", good.diagnostics)
            for distribution in ("restricted", "unknown"):
                with self.subTest(referenced=referenced, distribution=distribution):
                    observation["rights"]["distribution"] = distribution
                    bind(root, frame, payload)
                    bad = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                    self.assertEqual(bad.disposition, "rejected")
                    self.assertEqual(bad.diagnostics, ("behavioral-publication-nonpublic-observation",))
                    self.assertIs(bad.state, good.state)

    def test_behavioral_withdrawal_uses_target_source_and_recomputes_conflicts(self) -> None:
        for issuer in ("example-source", "independent"):
            root, frame, payload, _ = fixture()
            same = dict(population=embedded(payload)["population"], sampling=deepcopy(embedded(payload)["sampling"]))
            embedded(payload, 1).update(same)
            group = cast(list[Object], profile(root)["dimensions"]["over-refusal"]["evidence"])
            group[1]["measure"].update(same)
            notice_origin: Object = dict(
                payload["observations"][0], id="issuer", source=issuer, reference="https://example.invalid/notice"
            )
            payload["observations"].append(notice_origin)
            if issuer == "independent":
                payload["applicability"]["source_ids"].append(issuer)
            frame["sources"].append(dict(source_id=issuer, reference=notice_origin["reference"], revision=PIN))
            revoked = dict(
                id="n",
                origin="issuer",
                targets=["statement:a"],
                effective=LATER,
                action="revocation",
                reported_critical=True,
                replaces=None,
            )
            payload["notices"] = [
                revoked,
                dict(revoked, id="r", effective=AFTER, action="retraction", reported_critical=None, replaces="n"),
            ]
            frame["members"].extend(["observation:issuer", "notice:n", "notice:r"])
            bind(root, frame, payload)
            conflict = conflict_row("over-refusal", "hard subset", "value", "a", "b")
            for at in (AT, LATER, AFTER):
                with self.subTest(issuer=issuer, at=at):
                    withdrawn = at == LATER and issuer == "example-source"
                    freshness = "bounded" if at == AT else "stale"
                    root["evaluated_at"] = at
                    facts: Object = root["facts"]
                    facts.update(
                        stale=[] if at == AT else ["observation:issuer", "observation:o"],
                        notices=["notice:n"] if at == LATER else [],
                    )
                    group[0].update(state="withdrawn" if withdrawn else "conflicting", freshness=freshness)
                    group[1].update(state="stale" if withdrawn else "conflicting", freshness=freshness)
                    first(root, "steerability").update(state="reported" if at == AT else "stale", freshness=freshness)
                    first(root, "delivery-reliability").update(
                        state="unknown" if at == AT else "stale", freshness=freshness
                    )
                    expected = [] if withdrawn else [conflict]
                    set_conflicts(root, *expected)
                    good = receive(None, wire(root), max_bytes=LIMIT, behavioral=True)
                    self.assertEqual(good.disposition, "accepted", good.diagnostics)
                    for target in (facts, facts["projection"]):
                        target["conflicts"] = [conflict] if withdrawn else []
                        bad = receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True, resync=True)
                        self.assertEqual(bad.diagnostics, ("behavioral-conflict-binding",))
                        self.assertIs(bad.state, good.state)
                        target["conflicts"] = expected
                    bad_root = deepcopy(root)
                    first(bad_root)["state"] = "conflicting" if withdrawn else "withdrawn"
                    bad = receive(good.state, wire(bad_root), max_bytes=LIMIT, behavioral=True, resync=True)
                    self.assertEqual(bad.diagnostics, ("behavioral-status-binding",))
                    self.assertIs(bad.state, good.state)

    def test_temporal_summaries_bind_retained_knowledge_and_effective_time(self) -> None:
        root, frame, payload, _ = fixture()
        original: Object = payload["statements"][0]
        payload["statements"].extend(
            [
                dict(original, id="e", origin="unknown", replaces="a", effective=LATER),
                dict(original, id="f", origin="unknown", replaces="e", effective=LATER),
                dict(
                    id="campaign",
                    kind="campaign",
                    origin="o",
                    subject=dict(kind="plan", id="fixture", provider="synthetic", generation="1"),
                    effective=AT,
                    replaces=None,
                    campaign="pending",
                    interval=dict(start=LATER, end="2026-12-02T11:00:00+00:00"),
                    conditions=[],
                    window=None,
                    value=dict(price=None, quota=None, available=True, rules=None),
                ),
            ]
        )
        observed: Object = payload["observations"][0]
        payload["observations"].extend(
            [
                dict(observed, id="expired", times=dict(observed["times"], fresh_until=AT)),
                dict(observed, id="unknown", times=dict(observed["times"], acquired=LATER, fresh_until=None)),
            ]
        )
        for key, target, effective, action, parent in (
            ("old", "a", AT, "revocation", None),
            ("active", "a", AT, "revocation", "old"),
            ("future", "a", LATER, "retraction", "active"),
            ("retracted", "b", AT, "revocation", None),
            ("retraction", "b", AT, "retraction", "retracted"),
        ):
            payload["notices"].append(
                dict(
                    id=key,
                    origin="o",
                    targets=[f"statement:{target}"],
                    effective=effective,
                    action=action,
                    reported_critical=True if action == "revocation" else None,
                    replaces=parent,
                )
            )
        frame["members"].extend(
            [
                "statement:campaign",
                "statement:e",
                "statement:f",
                "observation:expired",
                "observation:unknown",
                "notice:active",
                "notice:future",
                "notice:old",
                "notice:retracted",
                "notice:retraction",
            ]
        )
        root["facts"].update(
            latest=["statement:b", "statement:c", "statement:campaign", "statement:d", "statement:f"],
            future=["statement:campaign", "statement:e", "statement:f"],
            stale=["observation:expired"],
            unknown_freshness=["observation:unknown"],
            notices=["notice:active"],
        )
        first(root)["state"] = "withdrawn"
        bind(root, frame, payload)
        data = wire(root)
        good = receive(None, data, max_bytes=LIMIT, behavioral=True)
        self.assertEqual(good.disposition, "accepted", good.diagnostics)
        assert good.state is not None
        root["history"].update(checkpoint=good.state.cut_sha256, relation="same", projection_changed=False)
        self.assertEqual(receive(good.state, wire(root), max_bytes=LIMIT, behavioral=True).disposition, "accepted")
        for key, wrong in (
            ("latest", ["statement:a", "statement:b", "statement:c", "statement:campaign", "statement:d"]),
            ("future", ["statement:campaign", "statement:f"]),
            ("future", ["statement:e", "statement:f"]),
            ("future", ["statement:b", "statement:campaign", "statement:e", "statement:f"]),
            ("stale", []),
            ("stale", ["observation:o"]),
            ("unknown_freshness", []),
            ("unknown_freshness", ["observation:o", "observation:unknown"]),
            ("notices", []),
            ("notices", ["notice:old"]),
            ("notices", ["notice:active", "notice:future"]),
            ("notices", ["notice:active", "notice:retracted"]),
            ("notices", ["notice:active", "notice:retraction"]),
        ):
            bad = deepcopy(root)
            bad["facts"][key] = wrong
            for resync in (False, True):
                with self.subTest(field=key, wrong=wrong, resync=resync):
                    result = receive(good.state, wire(bad), max_bytes=LIMIT, behavioral=True, resync=resync)
                    self.assertEqual(
                        (result.disposition, result.diagnostics), ("rejected", ("behavioral-temporal-binding",))
                    )
                    self.assertIs(result.state, good.state)
                    self.assertEqual(good.state.snapshot, data)

    def test_explicit_opt_in_unavailable_and_checkpoint_retention(self) -> None:
        root, frame, payload, _ = fixture()
        legacy = deepcopy(root)
        legacy["schema"] = "mi.operator-working/1"
        legacy["facts"].pop("behavioral_profiles")
        legacy["facts"]["latest"].clear()
        legacy["facts"]["projection"]["models"].clear()
        old_payload: Object = {**payload, "statements": []}
        old_frame = {**frame, "members": ["observation:o"]}
        for version in (1, 2):
            old_frame["payload_schema"] = f"mi.public-evidence-working/{version}"
            bind(legacy, old_frame, old_payload)
            old_state = receive(None, wire(legacy), max_bytes=LIMIT).state
            self.assertIsNotNone(old_state)
            refused = receive(old_state, wire(root), max_bytes=LIMIT)
            self.assertEqual(refused.disposition, "rejected")
            self.assertIs(refused.state, old_state)
            self.assertEqual(receive(None, wire(legacy), max_bytes=LIMIT, behavioral=True).disposition, "rejected")
        state = receive(None, wire(root), max_bytes=LIMIT, behavioral=True).state
        self.assertIsNotNone(state)
        root["history"].update(
            checkpoint=root["publication"]["reference"]["sha256"], relation="same", projection_changed=False
        )
        same = receive(state, wire(root), max_bytes=LIMIT, behavioral=True)
        self.assertEqual((same.disposition, same.history), ("accepted", "same"))
        for publication_state in ("empty", "invalid", "unsupported"):
            missing = deepcopy(root)
            missing["publication"] = dict(
                state=publication_state,
                reference=None,
                artifact=None,
                diagnostics={
                    "empty": [],
                    "invalid": ["retained-publication-invalid-or-unreadable"],
                    "unsupported": ["retained-publication-unsupported"],
                }[publication_state],
            )
            missing_facts: Object = {k: [] for k in root["facts"]}
            missing_facts["projection"] = dict(offers=[], models=[], surfaces=[], conflicts=[])
            missing["facts"] = missing_facts
            missing["history"].update(relation="unavailable", projection_changed=None)
            self.assertEqual(decode(wire(missing), max_bytes=LIMIT, behavioral=True)["schema"], OPERATOR)
            rejected = receive(same.state, wire(missing), max_bytes=LIMIT, behavioral=True, resync=True)
            self.assertEqual(rejected.disposition, "rejected")
            self.assertIs(rejected.state, same.state)
