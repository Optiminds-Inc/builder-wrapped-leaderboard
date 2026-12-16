# Builder Wrapped

A personal year in code. See your recorded AI coding token usage and decide whether to share a score.

[Annual leaderboard](https://rook.build/wrapped/) · [Interactive demo](https://rook.build/wrapped/?demo)

## Start here

On the [leaderboard](https://rook.build/wrapped/), select **Copy AI prompt**. Paste it into Codex, Claude Code or Cursor. Your agent can run the local scanner, show your score and wait for you to choose a nickname or a random alias. No signup or interactive login is required. Only approve sharing your own records.

To do it yourself, run locally with Python 3.10+ and Git.

```sh
git clone https://github.com/Optiminds-Inc/builder-wrapped-leaderboard.git
cd builder-wrapped-leaderboard
python3 -m leaderboard --scan --year 2026 --out my-2026.json
```

The scanner never uploads your files. To compare privately, use **Check my rank → Import personal report** on the public board. To publish directly from your terminal, preview the public fields first.

```sh
python3 -m leaderboard --publish my-2026.json --name "Rook"
```

After you approve the name, total, cutoff date and publication, use the same command with `--confirm`. Replace `--name "Rook"` with `--anonymous` to display a random alias. Keep names as single literal arguments. An agent should wait for your choice before using `--confirm`.

```sh
python3 -m leaderboard --publish my-2026.json --name "Rook" --confirm
```

To update a CLI entry, publish a fresh scan from the same profile using a new file name. To change the display name, republish the same report with the new name. To withdraw, preview the action with `python3 -m leaderboard --withdraw 2026` and append `--confirm` to remove the entry.

**Keep your local identity.** A CLI entry is managed from the original CLI profile. A browser entry is managed from the original browser. Choose one method per year. The CLI keeps a private yearly session under `~/.local/share/builder-wrapped/identity-YYYY.json` with owner-only permissions on POSIX. Keep that file and `profile.key` private. Losing them can leave an entry online without a recovery option. No repeat uploads run in the background.

The personal scanner and a separate local leaderboard run from this checkout with Python and SQLite. The illustrated annual cards are still in design. The default theme is Nocturne, with Receipt, After Hours and Frequency as alternatives.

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

## Join, change visibility or leave in a browser

1. Run the scan with `--out my-2026.json`. Review the totals locally. Only a yearly random profile identifier, format, year, cutoff, total and checksum go into this file. Keep the file private.
2. On either board select the same year, then **Check my rank → Import personal report**. The initial estimate stays in the tab. Typed counts and ordinary summary JSON such as [the example](examples/usage-2026.json) support private estimates only.
3. Choose **Anonymous** or **Show name** and confirm that the scan is yours. Only then does the browser submit a score. Other participants see the rank, alias or name, token total and cutoff. A distinctive total or nickname may identify you.
4. Use **My entry** in the same browser profile to change visibility, replace a score with a newer scan or withdraw. The board keeps one row per yearly scan profile and one per browser per year. Withdrawing removes the row and recalculates standings. Clearing the site data loses management access and leaves any shared entry online.

To print leaders in the local SQLite board, run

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

The local board uses an HTTP-only owner cookie. The host stores yearly hashes of the profile and owner identifiers, the display choice, date and total. The database defaults to `~/.local/share/builder-wrapped/leaderboard.sqlite3` and can be changed with `--db PATH`. Keep the separate `profile.key` in that directory on the scanning machine. It is created only when exporting. No provider key or organization account is required.

```sh
python3 -m unittest discover -s tests -v
node --test tests/usage.test.cjs
```

Tests use synthetic data. The local CLI does not need Node or Firebase. Please keep personal logs and reports out of commits and issues.

## Public board implementation

The public board is separate from the local database. It reads the selected year's public entries from Firestore. The demo uses in-memory samples and does not contact Firebase. Private estimates stay in the current tab.

An explicit submission creates an anonymous Firebase Auth identity in the browser or CLI. The CLI uses HTTPS to fetch the public configuration from rook.build and contacts the project's Firebase Authentication and Firestore APIs directly. It does not follow redirects or send raw reports, logs, prompts, file paths or local profile keys. Anyone can read display names or aliases, anonymous flags, token totals and cutoff dates. Private records associate the browser identity with a random score ID, a hash of the yearly profile ID and the chosen name. Database rules enforce owner-only changes and unique profile and name claims in a single atomic write. Withdrawal deletes these four records for the year. The anonymous identity remains available for reuse.

These are self-reported scores. Client checks cannot prevent deliberate fabrication. The service reads all entries for one year per refresh, so read volume grows with participation.

### Host your own copy

Use Node 20+ and an isolated Firebase project with Anonymous Authentication and a default Firestore database. Review [the rules](firebase/firestore.rules) before deploying them. They grant no access to unrelated collections. Merge the rules if you share a database.

```sh
npm ci --prefix firebase --ignore-scripts
node firebase/build.mjs /path/to/public-firebase-web-config.json
```

The CLI publishing destination is pinned to rook.build. For another deployment, review the hosts and project constants in `leaderboard/publish.py` and `leaderboard/remote.py` before using the CLI.

Supply the browser Web SDK fields `projectId`, `apiKey`, `appId` and `authDomain` only. Keep admin credentials out of this build. Publish only `firebase/dist/` over HTTPS at a directory URL ending in a slash. Keep your host's private files and your local reports outside that directory.

For the optional integration suite, use Java 21+ and set `FIRESTORE_EMULATOR_JAR` to your local Cloud Firestore emulator JAR. The suite starts its own loopback-only test project.

```sh
node tests/firestore-rules.mjs --sdk
```
