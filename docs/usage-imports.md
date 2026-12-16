# Import personal coding usage

Use `--usage LABEL=FILE` for each local file. Repeat the label for overlapping exports from one tool. The examples below use fictional records.

```sh
python3 -m leaderboard --scan --year 2026 \
  --usage Antigravity=./turns.jsonl \
  --usage Kimi=./kimi.csv \
  --usage DeepSeek=./requests.json
```

Choose only your own coding events. Keep files outside the checkout and include only the fields you need. The importer reads files locally. It cannot verify ownership, recover missing history or distinguish coding from chat. Exclude shared accounts, team exports, running totals, dashboard summaries, cost and credit reports. A label only names a group of records. It does not connect to an account or discover a tool's history.

## Minimal format

Save UTF-8 CSV with one row per completed event. Only `timestamp` and `total_tokens` are required. Include a stable, unique `request_id` whenever available. An optional `model` helps group private results. Omit unused columns.

```csv
timestamp,total_tokens,request_id,model
2026-06-04T09:15:03Z,240,k-100,kimi-k2
2026-06-04T17:18:04+08:00,73,k-101,kimi-k2
```

JSONL takes one object per line. JSON takes one object or an array of objects. The same fields work in all three formats.

```jsonl
{"timestamp":"2026-06-04T09:15:03Z","total_tokens":240,"request_id":"k-100","model":"kimi-k2"}
{"timestamp":"2026-06-04T09:18:04Z","input_tokens":64,"output_tokens":9,"request_id":"k-101","model":"kimi-k2"}
```

- Use an ISO timestamp with seconds, up to six fractional digits and `Z` or a numeric offset. The scan includes the selected year through the cutoff day in UTC. `created` or `created_at` also accepts ten-digit Unix seconds.
- Use nonnegative whole token counts. The total includes cached input and output once. A complete `input_tokens` and `output_tokens` pair or `prompt_tokens` and `completion_tokens` pair can supply the total. If provided together, the sum must agree with the total. Zero-token events are skipped.
- Unrecognized columns, duplicate keys, mixed counter formats and conflicting records stop the scan. If an export has unrelated metadata, create a minimal copy of the per-event fields. Never convert a monthly total into a single event.

## Provider fields in JSON or JSONL

The importer also reads these individual response formats. Keep the original timestamp and ID, using one time field and one ID field per event.

```jsonl
{"timestamp":"2026-06-04T10:00:00Z","request_id":"turn-10","usage_metadata":{"total_token_count":90}}
{"createTime":"2026-06-04T10:01:00Z","responseId":"g-11","modelVersion":"gemini-flash","usageMetadata":{"promptTokenCount":20,"cachedContentTokenCount":10,"candidatesTokenCount":5,"thoughtsTokenCount":7,"toolUsePromptTokenCount":3,"totalTokenCount":35}}
{"created":1767225600,"id":"d-12","model":"deepseek-chat","usage":{"prompt_tokens":100,"completion_tokens":25,"total_tokens":125,"prompt_cache_hit_tokens":80,"prompt_cache_miss_tokens":20,"completion_tokens_details":{"reasoning_tokens":17}}}
```

- For the [Antigravity SDK](https://antigravity.google/docs/sdk/observability/), record the completed turn's `response.usage_metadata` with its timestamp. Exclude step snapshots, session totals, trajectory totals and individual model calls already covered by the turn.
- For [Gemini](https://ai.google.dev/api/generate-content), `usageMetadata.totalTokenCount` includes prompt, candidates, thoughts and tool-use prompts. Without a total, the importer adds prompt and candidate counts plus recorded thoughts and tool-use prompts. Cached content is already in the prompt.
- With [OpenAI-compatible chat usage](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), select the final usage record for each request. [Kimi](https://platform.moonshot.ai/docs/api/chat) cache counts and reasoning are included in the input and output counters. For [DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion/), cache hits plus misses can supply a missing prompt count.

## Avoid duplicate events

The importer reads the same physical file once. Matching request IDs across `--usage` imports count once under the first label. Conflicting timestamps, models or counts for the same ID stop the scan. Without IDs, the importer matches UTC timestamp and optional model within one label. This can collapse simultaneous events. Use consistent IDs or model fields where exports overlap.

The importer cannot match ID-less events across labels, events with different IDs, or records included by a native scanner. Choose a single source for each event. For example, if an editor already counted a DeepSeek request, omit that request from the separate API import.
