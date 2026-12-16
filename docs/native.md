# Local usage records

These readers use your computer's existing records. No provider login or network request is needed. JSON session files can contain private conversations. The scanner parses the files locally and keeps only event keys, dates, token counts and model labels for accounting. Choose only your own records. Different tools can record the same underlying requests, so avoid overlapping imports.

All dates are UTC. A model appears in the local breakdown only when the record supplies it. Missing periods stay missing. Equal event keys with inconsistent dates, totals or models stop the scan to avoid guessing.

## Kimi Code

Use `--kimi` with a wire JSONL file or a directory containing `wire.jsonl` files.

- The [current session layout](https://github.com/MoonshotAI/kimi-code/blob/main/docs/en/guides/sessions.md) uses `$KIMI_CODE_HOME/sessions`, normally `~/.kimi-code/sessions`. Only [turn-scoped usage records](https://github.com/MoonshotAI/kimi-code/blob/main/packages/agent-core-v2/src/features/usage/session/usageAgentModel.ts) count. The scanner excludes predictions, session operations, unknown scopes and [local estimates](https://github.com/MoonshotAI/kimi-code/blob/main/packages/core/src/llm/usage.ts). It adds uncached input, cache reads, cache writes and output once. Copies match by millisecond timestamp and model. Simultaneous requests with the same key and count can collapse.
- [Older wire files](https://github.com/MoonshotAI/kimi-cli/blob/main/src/kimi_cli/wire/file.py) live under `$KIMI_SHARE_DIR/sessions`, normally `~/.kimi/sessions`. The scanner reads step usage in [StatusUpdate](https://github.com/MoonshotAI/kimi-cli/blob/main/src/kimi_cli/wire/types.py), deduplicating by message ID when available or the recorded Unix timestamp in seconds. The context size and model configuration are ignored.

## Gemini CLI

Use `--gemini` with a session JSON or JSONL file, a project’s `chats` directory or a parent directory. Discovery checks `~/.gemini/tmp/*/chats` and the macOS sandbox location `~/.cache/.gemini/tmp/*/chats`, honoring `GEMINI_CLI_HOME` as the home directory. The [chat recorder](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/chatRecordingService.ts) stores the provider total as `tokens.total`. The scanner counts it once per Gemini message ID, including recorded subagent replies and retained replies from rewound histories. Cached tokens and thoughts are already included.

## OpenCode

Use `--opencode` with a SQLite file or the directory containing `opencode.db`. Discovery checks `$XDG_DATA_HOME/opencode/opencode.db` or [the default location](https://opencode.ai/docs/cli/providers/) at `~/.local/share/opencode/opencode.db`. For a custom database, specify its path directly.

The scanner opens SQLite in read-only mode and selects assistant usage metadata by message creation time. It counts each message ID once across [v1 message](https://github.com/anomalyco/opencode/blob/v1.2.25/packages/opencode/src/session/session.sql.ts) and [v2 session_message](https://github.com/anomalyco/opencode/blob/dev/packages/core/src/database/schema.gen.ts) tables. It uses the recorded total when available, otherwise [sums input, output, reasoning, cache reads and cache writes](https://github.com/anomalyco/opencode/blob/dev/packages/schema/src/token-usage.ts). SQLite JSON functions are required. If an active database has an incomplete set of WAL files, close OpenCode and retry.
