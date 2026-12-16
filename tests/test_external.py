"""Synthetic per-event exports only. No provider accounts or personal logs."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from leaderboard.external import collect


END = date(2026, 6, 30)
STAMP = "2026-01-01T00:00:00Z"


class ExternalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, data):
        path = self.root / name
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8-sig")
        return path

    def test_csv_utc_window_repeated_files_and_missing_ids(self):
        path = self.write("personal.csv", "timestamp,total_tokens\n"
                          "2026-01-01T00:59:59+01:00,99\n"
                          "2025-12-31T16:00:00-08:00,2\n"
                          "2026-01-01T00:00:00Z,2\n"
                          "2026-01-02T00:00:00Z,0\n"
                          "2026-07-01T00:59:59.999+01:00,4\n"
                          "2026-07-01T00:00:00Z,99\n")
        calls = []
        result = collect({"Editor": [path, path], "Again": [path]}, 2026, END,
                         on_event=lambda *args: calls.append(args))
        self.assertEqual(result, {"Editor": (6, 2), "Again": (0, 0)})
        self.assertEqual(calls, [("Editor", date(2026, 1, 1), 2, None),
                                 ("Editor", END, 4, None)])

    def test_deepseek_and_kimi_chat_usage_with_overlapping_csv(self):
        chat = {"id": "req-1", "created": 1767225600, "model": "deepseek-chat",
                "object": "chat.completion", "choices": [{"message": {"content": "PRIVATE"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125,
                          "prompt_cache_hit_tokens": 80, "prompt_cache_miss_tokens": 20,
                          "prompt_tokens_details": {"cached_tokens": 80},
                          "completion_tokens_details": {"reasoning_tokens": 17}}}
        other = dict(chat, id="req-2", usage={"prompt_cache_hit_tokens": 8,
                                              "prompt_cache_miss_tokens": 2,
                                              "completion_tokens": 5})
        path = self.write("api.jsonl", "\n".join(json.dumps(o) for o in (chat, chat, other)))
        copy = self.write("other.csv", f"timestamp,request_id,total_tokens\n{STAMP},req-1,125\n")
        kimi = self.write("kimi.json", {"timestamp": STAMP, "model": "kimi-k2",
                          "usage": {"prompt_tokens": 500, "completion_tokens": 5,
                                    "cached_tokens": 10, "prompt_tokens_details": {
                                        "cached_tokens": 10, "cache_write_tokens": 200}}})
        calls = []
        totals = collect({"DeepSeek": [path], "Other": [copy], "Kimi": [kimi]}, 2026, END,
                         on_event=lambda *args: calls.append(args))
        self.assertEqual(totals, {"DeepSeek": (140, 2), "Other": (0, 0), "Kimi": (505, 1)})
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], ("DeepSeek", date(2026, 1, 1), 125, "deepseek-chat"))
        self.assertNotIn("PRIVATE", repr(calls))

    def test_antigravity_turn_and_gemini_responses(self):
        turns = self.write("turns.json", [
            {"timestamp": STAMP, "request_id": "turn", "model": "gemini-pro",
             "usage_metadata": {"total_token_count": 90, "cached_content_token_count": None}},
            {"createTime": STAMP, "responseId": "g1", "modelVersion": "gemini-flash",
             "usageMetadata": {"promptTokenCount": 20, "cachedContentTokenCount": 10,
                               "candidatesTokenCount": 5, "thoughtsTokenCount": 7,
                               "toolUsePromptTokenCount": 3, "totalTokenCount": 35}},
            {"timestamp": STAMP, "responseId": "g2",
             "usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 3,
                               "thoughtsTokenCount": 10, "cachedContentTokenCount": 40}},
        ])
        self.assertEqual(collect({"Antigravity": [turns]}, 2026, END), {"Antigravity": (180, 3)})

    def test_generic_pairs_and_unsafe_model_redaction(self):
        path = self.write("editor.json", {"timestamp": STAMP, "model": "PRIVATE@example.invalid",
                          "usage": {"input_tokens": 10, "output_tokens": 5,
                                    "input_tokens_details": {"cached_tokens": 8},
                                    "output_tokens_details": {"reasoning_tokens": 4}}})
        calls = []
        self.assertEqual(collect({"Local": [path]}, 2026, END, on_event=lambda *a: calls.append(a)),
                         {"Local": (15, 1)})
        self.assertEqual(calls, [("Local", date(2026, 1, 1), 15, None)])

    def test_conflicting_duplicates_and_count_overflow(self):
        first = {"timestamp": STAMP, "request_id": "same", "total_tokens": 12, "model": "v1"}
        for changed in ({"total_tokens": 13}, {"timestamp": "2026-05-07T00:00:00Z"},
                        {"model": "v2"}, {"request_id": "other", "total_tokens": 2**53 - 1}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                collect({"Tool": [self.write("a.json", first)],
                         "Other": [self.write("b.json", first | changed)]}, 2026, END)
        for second in ({"total_tokens": 3}, {"request_id": "unsure", "total_tokens": 12}):
            with self.subTest(second=second), self.assertRaises(ValueError):
                collect({"Tool": [self.write("both.json", [{"timestamp": STAMP, "total_tokens": 12},
                                                            {"timestamp": STAMP, **second}])]}, 2026, END)

    def test_reject_team_totals_malformed_and_inconsistent_usage_privately(self):
        row = {"timestamp": STAMP, "total_tokens": 5}
        for data in (
            {"total_tokens": 5}, {"year": 2026, "tokens": 5}, {"timestamp": STAMP, "credits": 50},
            row | {"userId": "PRIVATE"}, row | {"member": "PRIVATE"}, row | {"team": "PRIVATE"},
            row | {"timestamp": "2026-01-01T00:00:00"}, row | {"timestamp": "2026-01-01"},
            row | {"request_id": ""}, row | {"usage": {"total_tokens": 5}},
            {"timestamp": STAMP, "total_usage": {"total_token_count": 400}},
            {"timestamp": STAMP, "usage": {"total_tokens": 5, "account_id": "PRIVATE"}},
            row | {"input_tokens": 2, "output_tokens": 2},
            row | {"prompt_tokens": 3, "completion_tokens": 2, "prompt_cache_hit_tokens": 4},
            row | {"prompt_tokens": 3, "completion_tokens": 2, "prompt_cache_hit_tokens": 1,
                   "prompt_cache_miss_tokens": 1},
            {"timestamp": STAMP, "usageMetadata": {"promptTokenCount": 5, "totalTokenCount": 3}},
            {"timestamp": STAMP, "usage": {"input_tokens": 1}},
            *[row | {"total_tokens": n} for n in (True, None, 1.2, -1, "1e6", 2**53)],
            [row, "PRIVATE"], "invalid", '{"timestamp":"%s","total_tokens":3,"total_tokens":5}' % STAMP,
        ):
            path = self.write("PRIVATE.json", data)
            with self.subTest(data=data), self.assertRaises(ValueError) as err:
                collect({"Tool": [path]}, 2026, END)
            self.assertNotIn("PRIVATE", str(err.exception))

    def test_reject_bad_headers_rows_and_file_types(self):
        for data in (
            f"timestamp,total_tokens,User\n{STAMP},5,PRIVATE",
            f"timestamp,total_tokens,Team ID\n{STAMP},5,PRIVATE",
            f"timestamp,total_tokens,total_tokens\n{STAMP},5,5",
            f"timestamp,total_tokens\n{STAMP},5,PRIVATE",
            f"timestamp,total_tokens\n{STAMP},-5", f"timestamp,cost\n{STAMP},2",
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                collect({"Tool": [self.write("bad.csv", data)]}, 2026, END)
        for path in (self.root / "PRIVATE.csv", self.root, self.write("PRIVATE.txt", {})):
            with self.assertRaises(ValueError) as err:
                collect({"Tool": [path]}, 2026, END)
            self.assertNotIn("PRIVATE", str(err.exception))
