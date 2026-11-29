# SmolLM2 raw input allowance on Ollama

[MI #55](https://forgejo.creatidy.com/Creatidy/model-intelligence/issues/55),
measurement revision `mi55-cold-probe/1`. This is an original local observation,
not the earlier Foundry run, a benchmark result, or a model-provider guarantee.

## Measured configuration

- Public [Ollama `smollm2:135m` artifact](https://ollama.com/library/smollm2:135m):
  manifest `sha256:9077fe9d2ae1a4a41a868836b56b8163731a8fe16621397028c2c76f838c6907`,
  F16 GGUF layer `sha256:f535f83ec568d040f88ddc04a199fa6da90923bbb41d4dcaed02caa924d6ef57`.
  The registry pull verified layer digests; the local manifest hash matched `/api/tags`
  and the loaded model's `/api/ps` digest.
- Ollama `0.33.1` (`/api/version`), CPU-only (`num_gpu=0`, `/api/ps` reported
  zero VRAM), one parallel slot, native local HTTP `POST /api/generate`, raw text.
  No messages, system/template rendering, history, images, tools, or declared
  `reasoning_effort`. Absent effort is not the literal `none`.
- `/api/show` reported `llama.context_length=8192` for the artifact and
  `tokenizer.ggml.add_bos_token=false`. The former is model metadata, not an input
  allowance. The request set `num_ctx=1024` and `/api/ps` reported an effective
  context of **1024 tokens**. The request set `num_predict=32`; **32 tokens** were
  reserved for output in the budget, not guaranteed on prompts that stop early.

Cold runs completed at `2026-11-29T23:00:57Z`. The raw prompt was `" hello" * n`.
Each accepted row's prompt evaluation count matched `n`; both over-context
errors also reported the corresponding input count. Each row started with the
model unloaded to rule out a cached prefix. These are selected API observations,
not reconstructed counts from context arithmetic alone.

| Repetitions | HTTP | Prompt tokens | Generated tokens | Result |
| ---: | ---: | ---: | ---: | --- |
| 991 | 200 | 991 | 32 | `length` |
| 992 | 200 | 992 | 32 | `length` |
| 993 | 200 | 993 | 31 | `length` |
| 1024 | 400 | 1024 | not generated | `exceed_context_size_error`, `n_ctx=1024` |
| 1025 | 400 | 1025 | not generated | `exceed_context_size_error`, `n_ctx=1024` |

**992 input tokens** is the observed allowance for a full 32-token output budget.
It is not an HTTP rejection threshold: the 993-token prompt was accepted at the
expense of one output token. Do not apply this cut to chat, another tokenizer,
artifact, runtime, endpoint, or effective configuration. For a boundary test SR
can use 991 and 993 **total tokenized input** tokens under the exact decoded
subject, holding the output budget fixed. SR owns compatibility and admission;
this evidence does not assert Router adoption or admission.

## Repeat the measurement

Use a disposable loopback-only Ollama `0.33.1` instance with its own model store
and `OLLAMA_NUM_PARALLEL=1`; do not use a shared serving process. Pull the named
public model using `ollama pull smollm2:135m` with the CLI pointed at that same
instance. Before probing, verify `/api/version`, the `/api/tags` manifest digest
and the selected `/api/show` metadata above; do not proceed on a tag mismatch.

For each `n` in the table, first send `{"model":"smollm2:135m","keep_alive":0}`
to `POST /api/generate` and confirm `/api/ps` is empty. Then POST the following
request, replacing the prompt by exactly `n` copies of the six ASCII characters
` hello`, including the leading space:

```json
{
  "model": "smollm2:135m",
  "prompt": " hello",
  "raw": true,
  "stream": false,
  "truncate": false,
  "shift": false,
  "options": {
    "num_ctx": 1024,
    "num_predict": 32,
    "num_gpu": 0,
    "num_thread": 2,
    "temperature": 0,
    "seed": 42,
    "repeat_penalty": 1.0
  }
}
```

Keep the HTTP status, `prompt_eval_count`, `eval_count` and `done_reason` on
success, or the context error type and counts on failure. Check the loaded digest,
context length and zero VRAM via `/api/ps` after success. The release's pinned
[request fields](https://github.com/ollama/ollama/blob/13f2fb8c99278469b954429d5541019f4d83a4d0/api/types.go#L62-L117),
[generate dispatch](https://github.com/ollama/ollama/blob/13f2fb8c99278469b954429d5541019f4d83a4d0/server/routes.go#L646-L688)
and [runner metrics](https://github.com/ollama/ollama/blob/13f2fb8c99278469b954429d5541019f4d83a4d0/llm/llama_server.go#L1503-L1513)
explain the wire semantics. No upstream code, manifest bytes, model layers,
generated text, host identifiers, credentials, or full runtime logs are distributed.
The original measurement is public under this repository's Apache-2.0 license.

## Reproduce and decode the publication

Exact `CutReference`: format `1`, payload `mi.public-evidence-working/2`,
SHA-256 [`47f1ead9c9ea13c57e36f55a5169aa211f1c966d164d86b7072dde3ac97ba974`](47f1ead9c9ea13c57e36f55a5169aa211f1c966d164d86b7072dde3ac97ba974.json).
The claim is effective from `2026-11-29T23:00:57Z` and the observation is stale
at or after `2026-12-29T23:00:57Z`. This is a 30-day evidence window for this
one cut, not an uptime promise or global TTL. Republish does not renew it;
earlier times, expiry, or any subject mismatch are not admission evidence.

From a prepared checkout, regenerate and inspect the same cut offline:

```sh
out=$(mktemp -d)
uv run --no-sync python evidence/ollama_smollm2_135m.py "$out"
uv run --no-sync mi-evidence inspect "$out" --instance mi55 --at 2026-11-30T00:00:00Z --max-bytes 8192 --json
```

The publisher uses the existing atomic retention path. The offline test
reconstructs the publication, checks its bytes against this exact reference and
decodes the subject, allowance and validity. Running the local measurement again
is separate from reproducing these bytes.
