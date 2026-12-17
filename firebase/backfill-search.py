"""Add missing public lookup fields to existing scores. Preview unless --apply is given."""
import argparse
import json
import re
import subprocess
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def lookup_fields(fields):
    sources = ["name"] if fields["anonymous"]["booleanValue"] else ["name", "x", "tiktok"]
    keys = {}
    for item in sources:
        if item not in fields:
            continue
        key = item + "Key"
        value = {"stringValue": fields[item]["stringValue"].lower()}
        if key in fields and value != fields[key]:
            raise ValueError("Unexpected existing search key. Check this year before proceeding.")
        if key not in fields:
            keys[key] = value
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("year", type=int)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[a-z][a-z0-9-]{4,28}[a-z0-9]", args.project) or not 2020 <= args.year <= 2099:
        parser.error("Specify a valid Firebase project ID and 4-digit board year.")
    token = subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()
    database = f"projects/{args.project}/databases/(default)/documents"
    root = f"{database}/wrappedYears/{args.year}/scores"

    def call(path, body=None):
        request = Request("https://firestore.googleapis.com/v1/" + path,
                          data=None if body is None else json.dumps(body).encode(),
                          headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with urlopen(request, timeout=40) as response:
            return json.load(response)

    count = changes = 0
    query = {"pageSize": 200, "mask.fieldPaths": [
        "name", "anonymous", "x", "tiktok", "nameKey", "xKey", "tiktokKey"
    ]}
    while True:
        page = call(root + "?" + urlencode(query, doseq=True))
        writes = []
        for doc in page.get("documents", []):
            if not re.fullmatch(re.escape(root) + "/[0-9a-f]{32}", doc["name"]):
                raise ValueError("Unexpected public record path.")
            count += 1
            keys = lookup_fields(doc["fields"])
            if keys:
                writes.append({
                    "update": {"name": doc["name"], "fields": keys},
                    "updateMask": {"fieldPaths": sorted(keys)},
                    "currentDocument": {"updateTime": doc["updateTime"]},
                })
        if args.apply and writes:
            result = call(database + ":commit", {"writes": writes})
            if len(result["writeResults"]) != len(writes):
                raise ValueError("Incomplete result. Re-run in preview mode.")
        changes += len(writes)
        if not page.get("nextPageToken"):
            break
        query["pageToken"] = page["nextPageToken"]
    verb = "updated" if args.apply else "need an update"
    print(f"{args.project} {args.year} · {count} public scores · {changes} {verb}")


if __name__ == "__main__":
    main()
