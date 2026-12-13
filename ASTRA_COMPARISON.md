# Astra migration: offline evidence, not a routing decision

Observed 2026-12-13 14:26 UTC (minute precision, except where noted).
The two Astra records have the same base text prices. That does not imply
equal task costs. Sol is a lower-priced control, not a demonstrated substitute.
No local runs, account access, active publication or product GO.

## Configuration and price

The pinned models.dev records below list 2026-11-17 for both 6.2 releases
and 2026-12-11 for 6.3. All three list context/input/output limits of
1,050,000/922,000/128,000 tokens, Responses and Chat Completions, and
fixed efforts low, medium, high, xhigh and max. Compare the same explicit
effort, interface and tier, never inferred defaults. Responses lists tool
search and effort updates; do not project those onto Chat. The new Astra
adds audio input; its provider record prices audio separately.

[OpenAI migration](https://developers.openai.com/api/docs/guides/latest-model):
6.3 drops Pro reasoning and Ultrafast service. Fast is not Ultrafast.
On Responses, [persistent](https://developers.openai.com/api/docs/guides/persistent-reasoning)
replaces fixed effort, not max or an unspecified effort. It is not encoded
as a fixed level in the pin. No corresponding Chat or Sol inference.

Standard text USD per million tokens from provider `cost.text`, ordered
input / cache read / output / explicit write 30m / write 12h. The pinned
override uses strict `context.gt`, not an inclusive boundary or a marginal
token estimate. Cross-checked 6.3 Astra and 6.2 Sol against OpenAI's
[short](https://developers.openai.com/api/docs/pricing) and
[long](https://developers.openai.com/api/docs/pricing?context-length=long)
Standard tables. For 6.2 Astra use the catalog, not a specialized Law or
Healthcare row. The launch comparison corroborates base input/read/output.

| Record | Through 272,000 | Above 272,000 |
| --- | --- | --- |
| `gpt-6.2-astra` | 8 / 0.40 / 40 / 10 / 20 | 16 / 0.80 / 60 / 20 / 40 |
| `gpt-6.3-astra` | 8 / 0.40 / 40 / 10 / 20 | 16 / 0.80 / 60 / 20 / 40 |
| `gpt-6.2-sol` | 2 / 0.10 / 10 / 2.50 / 5 | 4 / 0.20 / 15 / 5 / 10 |

Separate [Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)
and [Business](https://help.openai.com/en/articles/12003714-chatgpt-business-models-and-limits)
observation (#68, 2026-12-12 23:48 UTC): roughly 3x included 6.3 versus
6.2 Astra usage on the same eligible Plus, Pro or Business plan at Standard
speed. End unknown. Not purchased credits or API discounts. Business Standard
estimates 18-150 vs 6-50 local messages per five hours, not guaranteed quotas
or evidence of speed. Separate Business Standard/Premium Fast offer through
December 31, 2026 where supported; no stacking implied. Replay these notes
with `uv run --no-sync python -m model_intelligence.allowances`.

## What the numbers establish

[OpenAI launch](https://openai.com/index/introducing-gpt-6-3-astra/) reports
67.3% and $4.40/task for Astra 6.3 on Terminal-Bench **4.1**. The $6.13/task
figure belongs to Intelligence Index v5.0.2, not coding. OpenAI also reports
some regressions versus 6.2 in continuing past warnings or exceeding requests.
Its internal KernelGen 1P result (76.5% persistent vs 60.8% max with up to
24 hours for persistent) changes time budget and mode, not model generation.

The [later AA article](https://artificialanalysis.ai/articles/gpt-6-3-astra-new-number-two-intelligence)
is a lead, not verified evidence here. Automated retrieval set aside under
[site restrictions](https://artificialanalysis.ai/terms-of-use). The 66.2
reported in MI #73 is unconfirmed; neither a correction nor a regression
can be established without dated runs, exact configuration, dataset, harness,
evaluator, sampling and uncertainty. No matched 4.1 triple for these models
in this cut. Do not mix in the [historical 4.0 report](CODING_BENCHMARK_COMPARISON.md).

## Replay and provenance

Use [anomalyco/models.dev](https://github.com/anomalyco/models.dev/tree/b73d94632480f2819a9c61cf9e62751a1480e369)
at `b73d94632480f2819a9c61cf9e62751a1480e369`. For each exact record ID in
table order, obtain `models/openai/<id>.toml` and `providers/openai/models/<id>.toml`
at that commit outside the checkout. Verify SHA-256 on original bytes with
`sha256sum` (model then provider per pair); inspect `limit`, `capabilities`,
`api` and `cost` offline. Reject drift. No generated cuts in this repository.

```text
37ccd677a8e720c02fd449fbffec6409101f6eced87fa9f15db6609cddd7fe11
8ff9b2d0e80ad9001890df45d9a41a20120f8e4f04ca171d725b2450630f1588
2e4e1c0b3a4ec8d2b8ce3bd25ae4345e80038e29d95943bf4271e6b6396f0677
2faa681a347b523e788027a5c5dbb86ddfa37c4533771332b085a0b01fb5fd11
e5c507ae150081595b1b712aeca819dbfbc1b9cca68c4b281efc8c7b92fbe108
7dbc491f5dbcd1b521111b03906a66d3312ef7bb47afecffda89235549d8eaa0
```

Catalog assertions are secondary. OpenAI pages are mutable, without a
retained stable revision or replayable hash here. Recheck linked pages for
changes; observations and release dates do not date price effectiveness or
individual access. Exact activation times unknown. Factual citations only;
no assumed dataset, commercial integration or redistribution rights.

## Compatibility receipt

Read-only inspection, 2026-12-13 UTC, [Creatidy Forgejo](https://forgejo.creatidy.com/Creatidy).
No downstream runtime test or adoption claim. MI `/1` and `/2` unchanged.

- `scarcity-router` at `69848cef382658f1d622acc62f627b2143ee795d`,
  `scarcity_router/mi_consumer.py:60-110,139-166`: exact provider, model,
  effort, channel and configuration binding. No missing-effort shortcut for
  OpenAI. [SR #292](https://forgejo.creatidy.com/Creatidy/scarcity-router/issues/292#issuecomment-26147)
  is a proposal, not authority to substitute a selectable variant.
- `creatidy-kernel` at `326568196345c321207c4ea9f118354f492eebc2`,
  `src/creatidy_kernel/core/knowledge.py:1-96,128-140`: Attempt-bound
  `mi.utilization-working/1` hash reference records use, not execution authority.
- `creatidy-console` at `5f2400f5e9772efa3888debf23013e84127d230c`,
  `docs/contracts.md:150-153,321-326`: offline read-only operator inspection,
  not activation. [CC #34](https://forgejo.creatidy.com/Creatidy/creatidy-console/issues/34#issuecomment-23495)
  distinguishes `/1` fixtures from `/2` exports, not mixed-schema support.
- `foundry` at `f6c0eb570f113d1b06e3f4b8f104793a5de72328`, `Dockerfile.mi:1-8`
  and `README.md:214-218`: opt-in, not automatic updates. SR pin
  `87bc785f4c55094b6e081e60b6c336d1f554753f` references MI
  `d65891668b7e79f7b666c021f02a1b4bf8c4ca9c` in `pyproject.toml:26-29`.
