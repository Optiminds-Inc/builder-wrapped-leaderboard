# Builder Wrapped

See a year of AI coding usage, make an offline card and decide whether to share a score.

[Annual leaderboard](https://rook.build/wrapped/) · [Interactive demo](https://rook.build/wrapped/?demo)

## Start with a private scan

On the leaderboard, select **Copy AI prompt** and paste it into your coding agent. Or run the CLI locally with Git and Python 3.10+. No provider keys or login are required.

```sh
git clone https://github.com/Optiminds-Inc/builder-wrapped-leaderboard.git
cd builder-wrapped-leaderboard
python3 -m leaderboard --list-sources
```

`--list-sources` checks for recognized files without opening usage records. **Use only your own records.** If you share this computer or use multiple accounts, [select your files explicitly](#choose-your-sources).

To scan all detected sources and save both private files, run

```sh
python3 -m leaderboard --scan --year 2026 \
  --card my-2026.html --card-name "Rook" --out my-2026.json
```

- Open **my-2026.html** locally. Switch between monthly bars, daily usage and a calendar heatmap, inspect tools and model families, and see active days, longest streak and peak day. Missing or unrecognized models appear as **Unknown**. Their tokens still count. The calendar shades group active dates by relative usage, with the peak day outlined. Expand Milestones to find the first UTC day reaching each power of ten from 1,000 tokens. Edit the card name and choose **Save PNG**. Review the visible details before sharing an image.
- Keep **my-2026.json** for rank comparison or optional publication. It contains a format version, year, UTC cutoff, token total, yearly profile ID and checksum. The card name, daily activity, tools and models stay out of this report.

Both outputs are optional. Use `--scan` alone to print totals for the current UTC year. Add `--through YYYY-MM-DD` for an inclusive cutoff. The default is today or December 31 for a past year. Scans stay local and never overwrite existing exports.

## Choose your sources

Providing any source limits the scan to your selections. Repeat a flag to include more files. Add `--auto` to keep other automatically detected tools. An explicit tool path replaces that tool's default locations.

| Source | Flag | What the scanner reads |
| --- | --- | --- |
| Codex | `--codex` | Session and archive JSONL under `$CODEX_HOME` or `~/.codex` |
| Claude Code | `--claude` | Project JSONL under `~/.claude/projects` |
| Antigravity IDE and CLI | `--antigravity` | Planner and checkpoint counters in `transcript_full.jsonl` or `transcript.jsonl` under `~/.gemini/antigravity/brain` or `~/.gemini/antigravity-cli/brain` |
| Kimi Code | `--kimi` | Current or legacy `wire.jsonl` sessions |
| Gemini CLI | `--gemini` | Recorded chat sessions in JSON or JSONL |
| OpenCode | `--opencode` | Read-only assistant usage from `opencode.db` |
| Cursor | `--cursor` | Individual usage CSV, supplied explicitly |
| DeepSeek and other tools | `--usage LABEL=FILE` | Personal, timestamped coding events in CSV, JSON or JSONL, supplied explicitly |

For example, scan only selected Codex sessions and a Cursor export.

```sh
python3 -m leaderboard --scan --year 2026 \
  --codex ~/.codex/sessions --cursor ~/Downloads/cursor-usage.csv
```

To include a separate set of DeepSeek requests alongside detected tools, run

```sh
python3 -m leaderboard --scan --year 2026 --auto \
  --usage DeepSeek=~/Downloads/deepseek.jsonl --card my-combined.html
```

See [local record locations and formats](docs/native.md) and [usage import examples](docs/usage-imports.md). Only import requests that your other tools have not already counted. Team exports, bills, credits and monthly summaries are unsuitable for personal scans.

## How totals work

The board ranks recorded input plus output tokens, including cached input once. Equal totals share a rank, such as 1, 1, 3. Codex prefers completed response IDs and falls back to session counters. Claude Code keeps the largest consistent snapshot per assistant message. Antigravity prefers the full transcript when both copies exist. Cursor checks the reported total against available components and rejects team columns.

Readers deduplicate within each source. Stable request IDs also match across `--usage` files. Records without IDs can merge simultaneous events. Separate tools can count the same request twice. Missing periods stay missing. The cutoff describes the scan window. Scores are self-reported, and checksums only catch accidental edits.

## Compare or publish

Choose the same year on the [leaderboard](https://rook.build/wrapped/). Enter a total for a private estimate or choose **Import report → Import personal report** and select **my-2026.json**. A typed total or [ordinary summary](examples/usage-2026.json) supports private comparison only. Estimates stay in the tab. Select **Make card** to save a simple score image without a daily breakdown.

To join, choose one method per year. Your name or random alias, total and cutoff become public. A distinctive score can identify you.

- **Browser** — Choose **Anonymous** or **Show name**, confirm the scan is yours and submit. Use **My entry** in the original browser to update or delete it. Clearing site data can leave an entry online without management access.
- **CLI** — Preview a nickname or replace `--name "Rook"` with `--anonymous` for a random alias.

```sh
python3 -m leaderboard --publish my-2026.json --name "Rook"
```

Only after approving the name, total, date and publication, repeat the command with `--confirm`. An agent should wait for your explicit choice. To rename or update the entry, republish from the same profile. Preview removal with `python3 -m leaderboard --withdraw 2026` and add `--confirm` to remove it.

Keep `profile.key` and `identity-YYYY.json` private in `~/.local/share/builder-wrapped/`. Losing the CLI identity can prevent updates or removal. Public submissions leave your logs, prompts and card on your computer. No background uploads run.

## Local board and tests

Run `python3 -m leaderboard` and open the [local board](http://127.0.0.1:8767/) or [fictional demo](http://127.0.0.1:8767/?demo). The demo resets on reload. The local board uses an HTTP-only owner cookie and SQLite at `~/.local/share/builder-wrapped/leaderboard.sqlite3` or `--db PATH`. It listens on loopback and stays separate from the public board. Use `python3 -m leaderboard --top 2026` to list local leaders.

```sh
python3 -m unittest discover -s tests -v
node --test tests/*.test.cjs
```

Tests use synthetic data. The CLI runs without Node or Firebase. Keep personal exports, cards and logs out of commits and issues.

## Hosting the public board

The public board reads one year's entries from Firestore per refresh. Publishing uses anonymous Firebase Authentication. Private records link the owner to a score ID, a yearly profile hash and a name claim. Withdrawal deletes the score and its claims. The authentication identity remains available for reuse. The demo never contacts Firebase.

Use Node 20+ and an isolated Firebase project with Anonymous Authentication and a default Firestore database. Review [the rules](firebase/firestore.rules) before deploying. Merge them with existing rules if you share a database.

```sh
npm ci --prefix firebase --ignore-scripts
node firebase/build.mjs /path/to/public-firebase-web-config.json
```

Supply only the browser Web SDK fields `projectId`, `apiKey`, `appId` and `authDomain`. Keep admin credentials and local files outside the build. Publish only `firebase/dist/` over HTTPS at a directory URL ending in a slash. CLI publishing uses rook.build and the project's Firebase APIs. Review hosts and project constants in `leaderboard/publish.py` and `leaderboard/remote.py` for another deployment.

For optional integration tests, use Java 21+, set `FIRESTORE_EMULATOR_JAR` to your local emulator JAR and run `node tests/firestore-rules.mjs --sdk`. The suite starts a loopback-only test project.
