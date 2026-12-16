# Builder Wrapped

See a year of AI coding usage, make an offline card and decide whether to share a score.

[Annual leaderboard](https://rook.build/wrapped/) · [Interactive demo](https://rook.build/wrapped/?demo)

## Start with a private scan

On the leaderboard, select **Copy AI prompt to get your rank** and paste it into your coding agent. Or run the CLI locally with Git and Python 3.10+. No provider keys or login are required.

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

- Open **my-2026.html** locally. Switch between monthly bars, daily usage and a calendar heatmap, inspect tools and model families, and see active days, longest streak and peak day. Missing or unrecognized models appear as **Unknown**. Their tokens still count. The calendar shades group active dates by relative usage, with the peak day outlined. Expand Milestones to find the first UTC day reaching each power of ten from 1,000 tokens. Set the card name when scanning and choose **Save PNG**. The QR links to the leaderboard and carries no personal data. Review the visible details before sharing an image.
- Keep **my-2026.json** for rank comparison or optional publication. It contains a format version, year, UTC cutoff, token total, yearly profile ID and checksum. The card name, avatar, social handles, daily activity, tools and models stay out of this report.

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

Copy the prompt into Codex, Claude Code, Antigravity or another coding agent. The agent asks once for a display name, a local photo and X or TikTok handles. Skip any of these. The agent follows an honor pledge to use personal records, avoid duplicates and disclose missing data. The website has no manual score field, file upload or score submission. It displays public results and lets visitors save individual cards.

**Private rank** — Run `python3 -m leaderboard --rank my-2026.json`. The CLI validates the report against its local profile and reads the public token totals for that year. The comparison runs locally. The projected rank is one plus the number of public scores strictly above the scan.

**Optional profile** — Add `--avatar FILE`, `--x HANDLE` or `--tiktok HANDLE` to a scan with `--card` for local display. Use bare handles or a leading @. Use a single still JPEG, PNG or WebP photo up to 8 MiB and 16 megapixels. Only `--avatar` needs [Pillow](https://pypi.org/project/pillow/), which you can install in a virtual environment with `python3 -m pip install --upgrade Pillow`. It creates a centered 160×160 JPEG thumbnail without metadata. The original photo stays local.

**Public entry** — Preview the public fields from the same CLI profile. For example, to share a chosen display name and an optional photo and X handle, run

```sh
python3 -m leaderboard --publish my-2026.json --name "Example" --avatar portrait.jpg --x example
```

A named entry publishes only the profile options included on the publish command. An anonymous entry uses `--anonymous` in place of `--name` and cannot include a photo, handles or activity. The alias, UTC cutoff and token total are always public after sharing. A distinctive total can identify you.

Named participants can optionally preview an activity card with `python3 -m leaderboard --publish my-2026.json --name "Example" --share-details my-2026.html`. Use the matching local HTML and JSON from the same scan. This publishes exact UTC daily counts and up to four groups each for tools and models, including Other when needed. Anyone can download these totals and infer work patterns. The HTML and raw records stay local. Omit the flag to keep activity private.

Open a row to see the shared card. Use the dots below the image, drag or swipe horizontally, or press the arrow keys to move between Activity, Monthly, Daily and Rank. Rank shows only the summary. The public ranking list and its short-lived cache exclude the breakdown. It is requested separately when a card opens. Select a platform to copy the current PNG, see a paste hint and open its composer in the same tab. Paste the image where supported. TikTok opens its upload page. If clipboard access is blocked, the card stays open with a manual link and the download button. More uses native file sharing where available. No post is sent automatically.

Only repeat the preview with `--confirm` after explicitly approving all public fields. Repeating a publish replaces the previous profile, clearing omitted fields including public activity. Use `python3 -m leaderboard --withdraw 2026` to preview removal and add `--confirm` to remove it. Legacy browser entries can still be removed in the original browser. Agents should never publish, replace or remove an entry without explicit approval.

Keep `profile.key` and `identity-YYYY.json` private in `~/.local/share/builder-wrapped/`. Losing the CLI identity can prevent updates or removal. Public submissions leave your logs, prompts and card on your computer. No background uploads run.

## Local board and tests

Run `python3 -m leaderboard` and open the [local board](http://127.0.0.1:8767/) or [fictional demo](http://127.0.0.1:8767/?demo). The demo resets on reload. The local board uses an HTTP-only owner cookie and SQLite at `~/.local/share/builder-wrapped/leaderboard.sqlite3` or `--db PATH`. It listens on loopback and stays separate from the public board. Use `python3 -m leaderboard --top 2026` to list local leaders.

```sh
python3 -m unittest discover -s tests -v
node --test tests/*.test.cjs
```

Tests use synthetic data. The CLI runs without Node or Firebase. Keep personal exports, cards and logs out of commits and issues.

## Hosting the public board

The public board starts a read of the current UTC year from Firestore while the page is loading. It can display a cached public ranking for up to one minute while refreshing. Only browsers with a previous web publisher’s local identity need the separate owner SDK for withdrawals. Publishing uses anonymous Firebase Authentication. Private records link the owner to a score ID, a yearly profile hash and a name claim. Withdrawal deletes the score and its claims. The authentication identity remains available for reuse. The demo never contacts Firebase.

Use Node 20+ and an isolated Firebase project with Anonymous Authentication and a default Firestore database. Review [the rules](firebase/firestore.rules) before deploying. Merge them with existing rules if you share a database.

```sh
npm ci --prefix firebase --ignore-scripts
node firebase/build.mjs /path/to/public-firebase-web-config.json
```

Supply only the browser Web SDK fields `projectId`, `apiKey`, `appId` and `authDomain`. Keep admin credentials and local files outside the build. Publish only `firebase/dist/` over HTTPS at a directory URL ending in a slash. CLI publishing uses rook.build and the project's Firebase APIs. Review hosts and project constants in `leaderboard/publish.py` and `leaderboard/remote.py` for another deployment.

For optional integration tests, use Java 21+, set `FIRESTORE_EMULATOR_JAR` to your local emulator JAR and run `node tests/firestore-rules.mjs --sdk`. The suite starts a loopback-only test project.
