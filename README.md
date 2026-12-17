# Builder Wrapped

**Your year in AI coding, across tools.** See which models you used most, find your busiest day and compare your token count with other builders. Your agent runs the scan locally. You choose what goes public.

[Open Builder Wrapped](https://rook.build/wrapped/) · [Run the CLI](#run-the-cli) · [Privacy and publishing](#privacy-and-publishing) · [Development](#development)

[![Builder Wrapped on rook.build with the copy prompt button and a public activity heatmap](docs/screenshots/leaderboard.png)](https://rook.build/wrapped/)

| Activity | Monthly |
| :---: | :---: |
| ![Activity card with a calendar, streak, tools and models](docs/screenshots/activity.png) | ![Monthly card showing how recorded token usage changes over the year](docs/screenshots/monthly.png) |

**Why does January have activity but no bar in this example?** The original scan found 24 active days. New scans also recover dated token counts from local summaries. Monthly cards show active days below each bar and mark active months that still lack counts as **N/A**. [Compare recovered counts privately](#recover-missing-usage) to see what survived.

## Get started with a coding agent

1. Open [the leaderboard](https://rook.build/wrapped/) and select **Copy AI prompt to get your rank**.
2. Paste it into Codex, Claude Code, Antigravity or another coding agent with local file and terminal access.
3. Check which records belong to you. Review the total, gaps in coverage and projected rank. A display name, local avatar and X or TikTok handles are optional.
4. Keep the report private or approve the exact fields you want to share. The prompt recommends **Activity** and asks for explicit consent before publishing dates or breakdowns.

The prompt asks the agent to use personal records, exclude duplicates and disclose gaps. The site has no manual score entry. You can run the same workflow yourself without a sign-in or provider API keys.

## Find your rank

Once you've approved a public submission, the CLI prints a link to your entry for that year. On [the public board](https://rook.build/wrapped/), type the start of a public name or alias, or enter `@` followed by an X or TikTok handle. Search ignores case. Use the arrow keys and Enter or tap a result. Your position is always across the full board for that year. Equal token totals share a rank.

Select **Remember my rank** to keep a shortcut in this browser. On your next visit, **My rank** shows the change since your previous visit. Choose **Forget on this browser** to clear it. Opening someone else's link never switches your shortcut. Each year is separate. A shared device can show your saved rank to other users.

Only the public entry ID and last rank are saved for that year's shortcut. It grants no account access. The public list can also be cached for a minute while it refreshes. Private scans are excluded from search.

## Run the CLI

Start with Git and Python 3.10+. For compressed Codex archives, use Python 3.14+ with `compression.zstd` or install `zstandard`. List recognized token sources without opening your usage records.

```sh
git clone https://github.com/Optiminds-Inc/builder-wrapped-leaderboard.git
cd builder-wrapped-leaderboard
python3 -m leaderboard --list-sources
```

If all detected records and local histories are yours, generate a private report and card. On shared machines, [select your own files](#choose-your-sources) instead.

```sh
python3 -m leaderboard --scan --year 2026 --auto --include-activity \
  --card my-2026.html --card-name "Ada" --out my-2026.json
```

- **Open `my-2026.html` offline** to explore Activity, Monthly and Daily views, check milestones and save a PNG.
- **Keep `my-2026.json` private.** It contains the format version, year, UTC cutoff, total, yearly profile ID and checksum. Your profile details and activity history stay out of this file.
- **Check your rank** with `python3 -m leaderboard --rank my-2026.json`. The CLI fetches public scores and compares them locally. Your score stays on your device.

For just the current year's total, run `python3 -m leaderboard --scan`. Add `--through YYYY-MM-DD` for an inclusive UTC cutoff. The default is today or December 31 for past years. Choose fresh output filenames each time.

### Choose your sources

Explicit paths limit the scan to your selections. Repeat a flag for multiple paths. Add `--auto` to keep discovery enabled for other tools. A path supplied for one tool replaces that tool's defaults.

| Tool | Flag | Token records |
| --- | --- | --- |
| Codex | `--codex` | Current and archived sessions in JSONL or compressed JSONL under `$CODEX_HOME` or `~/.codex` |
| Claude Code | `--claude` | Project JSONL under `~/.claude/projects` |
| Antigravity IDE and CLI | `--antigravity` | Planner and checkpoint counters in `transcript_full.jsonl` or `transcript.jsonl` |
| Kimi Code | `--kimi` | Current and legacy `wire.jsonl` sessions |
| Gemini CLI | `--gemini` | Chat sessions in JSON or JSONL |
| OpenCode | `--opencode` | Assistant usage from `opencode.db`, opened read-only |
| Cursor | `--cursor` | Individual usage CSV supplied by you |
| DeepSeek and other tools | `--usage LABEL=FILE` | Personal, timestamped coding requests in CSV, JSON or JSONL supplied by you |

For example, scan only a Codex directory and a personal Cursor export.

```sh
python3 -m leaderboard --scan --year 2026 \
  --codex ~/.codex/sessions --cursor ~/Downloads/cursor-usage.csv
```

To add a separate set of DeepSeek coding requests to the detected tools, run

```sh
python3 -m leaderboard --scan --year 2026 --auto --include-activity \
  --usage "DeepSeek=$HOME/Downloads/deepseek.jsonl" --card my-combined.html
```

See [local record formats](docs/native.md) and [usage import examples](docs/usage-imports.md). Include each request once. Exclude team exports, bills, credits and monthly summaries.

## How to read your report

**Token totals** use recorded input and output, counting reported cached input once. Partial sources may lack cache details. The cutoff is the last day checked. It does not guarantee full coverage. Missing model labels appear as **Unknown**. The scanner deduplicates records within each source and uses stable request IDs across `--usage` files. Without IDs, simultaneous events can merge. Overlapping tools can still double-count requests.

**Activity** counts distinct dates. Timestamps use UTC. Claude Code’s date-only stats retain their recorded date. Consecutive active dates form a streak.

| Calendar color | Meaning | Counts toward rank |
| --- | --- | --- |
| Lime | Recorded token usage. Brighter cells indicate higher usage relative to your other days. | Yes |
| Mint | Evidence of activity with no reliable token count for that day. | No |
| Dark | No qualifying record found. Actual usage may be unknown. | No |

`--include-activity` works with `--scan --auto --card`. It checks Claude Code history, stats and prompt submissions, Codex history, thread starts and follow-up turns, and dates with both user and assistant messages in Cursor. A mint day can extend a streak. Monthly totals, peak day, model shares and the halfway milestone use only measured tokens.

**Rank** equals one plus the number of higher public totals for that year. Ties share a place, such as 1, 1, 3. Scores are self-reported. A checksum catches accidental edits. It cannot establish ownership or independently verify provider usage.

## Recover missing usage

Open the private HTML report and scroll below the card. **Coverage by month** compares active days with days that have at least one measured tool. A month can still be incomplete when a bar is visible.

- **Local evidence.** With `--include-activity`, the scanner also checks for partial Cursor and Claude Code input/output counts. For each tool, the scanner adds those counts on dates with no primary record from that tool. A measured day in another tool does not block recovery.
- **Optional online check.** If the installed Codex CLI is already signed into your own account and all automatic sources are yours, add `--codex-cloud` to fill missing Codex dates using account totals. Confirm that the account covers your own coding work. Without this flag the scan stays offline.

```sh
python3 -m leaderboard --scan --year 2026 --auto --include-activity \
  --codex-cloud --card my-coverage-2026.html
```

The [Codex app server](https://learn.chatgpt.com/docs/app-server) may return only part of the year or no daily breakdown. Compare the local and account columns side by side. They may count the same requests under different dates or scopes. Local counts win on shared dates, even when the account number is higher. The scanner adds account counts only on missing dates. Different calendar boundaries can still cause overlap across dates. **The recovered column is included in your score.**

Recovered daily counts flow through to monthly bars, the annual score and any aggregates you choose to share. The private HTML retains the source comparison. Claude cache reads and writes with only a date range appear in a separate overall total if the interval has no measured Claude overlap. They never get spread across days or ranked. When only activity dates survive, the scanner writes a private coverage report without a score, PNG or ranking JSON. See [how recovery works](docs/native.md#private-usage-comparisons).

## Privacy and publishing

Choose a preview below. Every public entry shows the year, cutoff, token total, rank and a name or alias. Even a random alias can be recognizable from a distinctive total.

| Public view | Preview command |
| --- | --- |
| Activity with a name | `python3 -m leaderboard --publish my-2026.json --name "Ada" --share-details my-2026.html` |
| Rank with a name | `python3 -m leaderboard --publish my-2026.json --name "Ada"` |
| Rank with a random alias | `python3 -m leaderboard --publish my-2026.json --anonymous` |

**Activity** requires the HTML and JSON from the same scan. Anyone can see exact daily token totals, dates with activity only, and up to four groups each for tools and models. These can reveal work patterns. Raw sessions, prompts and the HTML file stay local.

**Optional profile** fields are `--avatar FILE`, `--x HANDLE` and `--tiktok HANDLE`. Add them to `--scan --card` for a private card. Include them separately with `--publish --name` to share them. Avatars require [Pillow](https://pypi.org/project/pillow/). Choose a still JPEG, PNG or WebP up to 8 MiB and 16 megapixels. Only a cropped 160 × 160 JPEG thumbnail with metadata removed is shared.

**Publish or update** by repeating the reviewed command with `--confirm` after explicit approval. An update replaces the entry and clears any omitted fields, including activity. Preview withdrawal with `python3 -m leaderboard --withdraw 2026` and add `--confirm` to remove the entry. Legacy browser entries can be removed in the original browser.

Update existing CLI checkouts before publishing. Public scores now include lowercase search fields for the name and any public handles. Switching to an alias keeps the same public record ID, so someone who saved the link can still associate it with an earlier name.

The public board uses anonymous Firebase authentication. Private ownership records link the account to a score ID, a yearly profile hash and a name claim. Withdrawal removes the score and claims. The authentication identity remains available for reuse.

Protect `profile.key` and `identity-YYYY.json` in `~/.local/share/builder-wrapped/`. Losing the original CLI identity can prevent updates or withdrawal.

### Share a card

Open a leaderboard row. For entries with details, swipe, use the dots or press the arrow keys to switch between Activity, Monthly, Daily and Rank. Select a social platform to copy the current PNG and open its composer or upload page directly. Paste the image where supported. If clipboard access is blocked, download the PNG and attach it yourself. You control the final post. For named entries, the composer link can include the public year and record ID. The QR code links to the leaderboard without personal identifiers.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Months look empty | Check the UTC year, cutoff and available archives. Include activity evidence if appropriate. The scanner never estimates missing counts. |
| Compressed Codex sessions fail | For `.jsonl.zst` use Python 3.14+ with `compression.zstd` or install `zstandard` in your environment with `python3 -m pip install zstandard`. |
| No eligible total | Check the selected paths and export format. At least one positive recorded token count is required. |
| Report or card mismatch | Use the original CLI profile and matching outputs from one scan. Generate fresh files if either was edited. |

## Development

Run `python3 -m leaderboard` and open [the local board](http://127.0.0.1:8767/). It listens on loopback, uses an HTTP-only owner cookie and stores data in `~/.local/share/builder-wrapped/leaderboard.sqlite3`. Override the location with `--db PATH` or the port with `--port PORT`. Use `python3 -m leaderboard --top 2026` to list local leaders. The public CLI commands target rook.build independently of this server.

Run the tests with synthetic data. Keep personal files out of commits and issues.

```sh
python3 -m unittest discover -s tests -v
node --test tests/*.test.cjs
```

### Host a public board

The hosted page requests up to 50 scores per page, ordered by tokens and document ID. Scroll to load more or use the button. Search uses the public `nameKey`, `xKey` and `tiktokKey` indexes and displays up to eight suggestions. For a selected score outside the first page, the browser counts scores strictly above its total to preserve ties. The private `--rank` command still compares public scores locally so a private token total stays on the device.

The hosted page loads a small activity summary with each opted-in score. A cached board can appear for up to one minute during refresh. The page fetches exact daily counts and breakdowns when you open a card.

Use Node 20+ and an isolated Firebase project with Anonymous Authentication and a default Firestore database. Review and deploy the [Firestore rules](firebase/firestore.rules). Merge them with any existing rules if the database is shared.

```sh
npm ci --prefix firebase --ignore-scripts
node firebase/build.mjs /path/to/public-firebase-web-config.json
```

Supply only browser SDK fields `projectId`, `apiKey`, `appId` and `authDomain`. Keep admin credentials outside the build. Serve only `firebase/dist/` over HTTPS at a directory URL ending in `/`. For another deployment, update the project and URL settings in `leaderboard/publish.py`, `leaderboard/remote.py` and `leaderboard/web/card.js`.

For an existing board, coordinate the CLI and rule update. The new rules require matching search fields on every score write. For each existing year, preview `python3 firebase/backfill-search.py PROJECT_ID YEAR` with an authorized Google Cloud CLI account. Add `--apply` to populate only missing public keys with update-time preconditions. Re-run the preview to verify zero pending rows. Use an isolated project for testing.

With Python Playwright and WebKit installed, run `python3 tests/browser_search.py` for an offline browser test with synthetic scores.

For Firestore integration tests, use Java 21+, set `FIRESTORE_EMULATOR_JAR` to the local emulator JAR and run `node tests/firestore-rules.mjs --sdk`.
