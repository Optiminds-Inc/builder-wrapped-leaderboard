# Builder Wrapped

A personal year in code. See your recorded AI coding token usage and decide whether to share a score.

**Local preview** · The personal scanner and leaderboard run from this checkout with Python 3.10+ and SQLite. The illustrated annual cards are still in design. The default theme is Nocturne, with Receipt, After Hours and Frequency as alternatives.

## Try a board without sharing anything

```sh
python3 -m leaderboard
```

Open [the demo](http://127.0.0.1:8767/?demo), click **Check my rank**, then **Try sample**. Compare privately or join the simulated board under a random alias or a chosen display name. The demo uses fictional entries, never calls the leaderboard API, and resets on reload.

[The local board](http://127.0.0.1:8767/) starts empty and persists entries in SQLite. The server listens on loopback only. A second browser profile can represent a second participant using their own report. Separate installations do not sync. Keep this development server off the public internet.

## Measure your own usage

From the checkout, run a private scan. Nothing is submitted.

```sh
python3 -m leaderboard --scan --year 2026
```

By default this reads Codex session and archive JSONL under `$CODEX_HOME` or `~/.codex` and Claude Code JSONL under `~/.claude/projects`. Use only personal records. If you work under multiple accounts on this machine, select only your own files. Shared log directories do not establish account ownership.

To include your individual Cursor usage CSV, choose all the desired sources explicitly. Each option accepts a file or a directory and can be repeated. **Providing any source disables automatic discovery**. Omit paths you do not have.

```sh
python3 -m leaderboard --scan --year 2026 \
  --codex ~/.codex/sessions \
  --claude ~/.claude/projects \
  --cursor ~/Downloads/cursor-usage.csv \
  --out my-2026.json
```

Use `--through YYYY-MM-DD` to specify an inclusive UTC cutoff. Without it the scanner uses today or December 31 of a completed year. The date describes the scan window, not proof of complete records. The CLI won't overwrite an existing export.

## Join, change visibility or leave

1. Run the scan with `--out my-2026.json`. Review the totals locally. Only a yearly random profile identifier, format, year, cutoff, total and checksum go into this file. Keep the file private.
2. On the local board select the same year, then **Check my rank → Import personal report**. The initial estimate stays in the tab. Typed counts and ordinary summary JSON such as [the example](examples/usage-2026.json) support private estimates only.
3. Choose **Anonymous** or **Show name** and confirm that the scan is yours. Only then does the browser submit the report. Other participants see the rank, alias or name, token total and cutoff. A distinctive total or nickname may identify you.
4. Use **My entry** in the same browser profile to change visibility, replace a score with a newer scan or withdraw. The board keeps one row per yearly scan profile and one per browser per year. Withdrawing removes the row and recalculates standings. Clearing the browser cookie loses management access.

To print the current leader or all joint leaders on the host, run

```sh
python3 -m leaderboard --top 2026
```

## Counting rules

- Rank by recorded input plus output tokens, including cached input once. Equal totals share a rank, so the sequence can be 1, 1, 3. Token volume is a measure of usage. It says little about code quality, time spent or price.
- **Codex** prefers completed response IDs and otherwise uses per-request counts with session counters to drop repeats. Cache reads and reasoning are already included in their parent totals. Mixed log formats on one day or inherited histories without clear IDs can affect results.
- **Claude Code** counts each assistant message once, keeping the largest consistent usage snapshot. It adds uncached input, cache reads, cache writes and output without counting nested breakdowns twice.
- **Cursor** uses an individual export's Total Tokens and checks component sums when available. Team columns are rejected. Rows sharing the same UTC timestamp and model lack a stable event ID. Exact copies collapse and conflicting totals stop the scan.
- Files are deduplicated within each source. Select nonoverlapping sources if the same event is recorded by multiple tools. Missing periods are never extrapolated. Compare scan dates before interpreting a lead.

The board is for friendly comparisons. The checksum catches unintended edits. It cannot prove that logs are genuine, that every activity was recorded, or that two devices belong to different people. This is not a provider-verified competition.

## Local storage and tests

The browser uses an HTTP-only owner cookie. The host stores yearly hashes of the profile and owner identifiers, the display choice, date and total. The database defaults to `~/.local/share/builder-wrapped/leaderboard.sqlite3` and can be changed with `--db PATH`. Keep the separate `profile.key` in that directory on the scanning machine. It is created only when exporting. No provider key or organization account is required.

```sh
python3 -m unittest discover -s tests -v
node --test tests/usage.test.cjs
```

Tests use synthetic data. Node is only needed for the browser input tests. Please keep personal logs and reports out of commits and issues.
