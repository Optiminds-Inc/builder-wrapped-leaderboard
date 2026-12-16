# Local usage records

Local readers work offline. The optional `--codex-cloud` comparison makes an account request using an existing Codex login. JSON session files can contain private conversations. The scanner parses the files locally and keeps only event keys, dates, token counts and model labels for accounting. Choose only your own records. Different tools can record the same underlying requests, so avoid overlapping imports.

Timestamps are converted to UTC. Date-only Claude Code summaries keep their recorded calendar date. A model appears in the local breakdown only when the record supplies it. Missing periods stay missing. Equal event keys with inconsistent dates, totals or models stop the scan to avoid guessing.

## Codex

Discovery checks `sessions/` and `archived_sessions/` under `$CODEX_HOME` or `~/.codex`. Both `.jsonl` and `.jsonl.zst` rollouts use the same accounting. The reader prefers completed response IDs, uses session counters as a fallback and skips inherited events in recognized forks. Replayed events in an archive and a plain file count once. A corrupt or truncated archive stops the scan.

## Claude Code

The scanner reads project JSONL under `~/.claude/projects` and keeps the largest consistent snapshot of each assistant message. Cache reads and writes follow the reported counters. When a record reports zero cache writes alongside positive subtotals, the scanner warns and uses zero for those writes. This can understate usage.

## Additional activity evidence

Use `--include-activity` with `--scan --auto --card` only if the local histories belong to you. This option checks the following locations independently of the paths used for token counting.

| Source | Evidence used for a calendar date |
| --- | --- |
| Claude Code | A timestamp in `history.jsonl`, a positive daily session or message count in `stats-cache.json`, or a recorded prompt submission in a project’s `skill-injections.jsonl` |
| Cursor | Both user and assistant messages on the same UTC day in the local `User/globalStorage/state.vscdb` |
| Codex | An entry in `history.jsonl` or a CLI or VS Code thread start with an initial user message in `state_*.sqlite`, or a dated follow-up with a matching user item in `thread_history_*.sqlite` at or after thread creation |

Only distinct dates without measured tokens are added. File modification times do not qualify. Missing records can leave a date unlit. Local history can cover multiple accounts. On a shared profile, skip these automatic checks and select your personal files explicitly.

## Private usage comparisons

The scanner prefers native sessions and explicitly supplied events. A positive fallback count fills a gap for that tool and calendar date once. It contributes to the measured total, calendar, monthly bars, tool and model shares and rank. Unspecified models appear as Unknown. The underlying source comparison stays in the private HTML. Publishing Activity shares the resulting daily counts and any activity-only dates. Use standard tool names for imports. The CLI rejects a same-name export combined with a native source. It cannot detect every alias or overlap across time zones.

- **Claude Code** checks version 2 of `~/.claude/stats-cache.json`. Each model’s summed daily input and output must match its recorded total. Dates use the original calendar labels. The table skips dates with measured Claude usage. Cache reads and writes cover the entire snapshot and can overlap with measured usage. They appear only if the interval fits inside the scan window. The scanner never splits cache totals across dates. If the interval covers no measured Claude dates, the private report includes the cache in a separate overall total. Only dated tokens qualify for rank.
- **Cursor** checks assistant messages with a usage identifier and positive integer input and output on days with both sides of a conversation. Duplicate IDs count once. Conflicting IDs are excluded. Dates with measured Cursor usage are skipped. Cache coverage is unknown. A personal usage CSV takes precedence on matching dates.
- **Codex** requires explicit `--codex-cloud` with `--scan --auto --card`. A compatible `codex app-server` reads `account/usage/read` over standard input and output using the existing login. Only date labels and counts from `dailyUsageBuckets` enter the local comparison. No account IDs, lifetime fallback or provider response bodies are saved. Missing CLI support or sign-in, timeouts and malformed responses leave the local scan intact. The CLI never begins a sign-in flow. Enable this only if the account represents your personal coding usage. A positive account bucket counts when Codex has no measured usage for that date. Shared dates keep the local count. No request IDs link these sources. Usage can overlap across date boundaries.

## Kimi Code

Use `--kimi` with a wire JSONL file or a directory containing `wire.jsonl` files.

- The [current session layout](https://github.com/MoonshotAI/kimi-code/blob/main/docs/en/guides/sessions.md) uses `$KIMI_CODE_HOME/sessions`, normally `~/.kimi-code/sessions`. Only [turn-scoped usage records](https://github.com/MoonshotAI/kimi-code/blob/main/packages/agent-core-v2/src/features/usage/session/usageAgentModel.ts) count. The scanner excludes predictions, session operations, unknown scopes and [local estimates](https://github.com/MoonshotAI/kimi-code/blob/main/packages/core/src/llm/usage.ts). It adds uncached input, cache reads, cache writes and output once. Copies match by millisecond timestamp and model. Simultaneous requests with the same key and count can collapse.
- [Older wire files](https://github.com/MoonshotAI/kimi-cli/blob/main/src/kimi_cli/wire/file.py) live under `$KIMI_SHARE_DIR/sessions`, normally `~/.kimi/sessions`. The scanner reads step usage in [StatusUpdate](https://github.com/MoonshotAI/kimi-cli/blob/main/src/kimi_cli/wire/types.py), deduplicating by message ID when available or the recorded Unix timestamp in seconds. The context size and model configuration are ignored.

## Gemini CLI

Use `--gemini` with a session JSON or JSONL file, a project’s `chats` directory or a parent directory. Discovery checks `~/.gemini/tmp/*/chats` and the macOS sandbox location `~/.cache/.gemini/tmp/*/chats`, honoring `GEMINI_CLI_HOME` as the home directory. The [chat recorder](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/chatRecordingService.ts) stores the provider total as `tokens.total`. The scanner counts it once per Gemini message ID, including recorded subagent replies and retained replies from rewound histories. Cached tokens and thoughts are already included.

## OpenCode

Use `--opencode` with a SQLite file or the directory containing `opencode.db`. Discovery checks `$XDG_DATA_HOME/opencode/opencode.db` or [the default location](https://opencode.ai/docs/cli/providers/) at `~/.local/share/opencode/opencode.db`. For a custom database, specify its path directly.

The scanner opens SQLite in read-only mode and selects assistant usage metadata by message creation time. It counts each message ID once across [v1 message](https://github.com/anomalyco/opencode/blob/v1.2.25/packages/opencode/src/session/session.sql.ts) and [v2 session_message](https://github.com/anomalyco/opencode/blob/dev/packages/core/src/database/schema.gen.ts) tables. It uses the recorded total when available, otherwise [sums input, output, reasoning, cache reads and cache writes](https://github.com/anomalyco/opencode/blob/dev/packages/schema/src/token-usage.ts). SQLite JSON functions are required. If an active database has an incomplete set of WAL files, close OpenCode and retry.
