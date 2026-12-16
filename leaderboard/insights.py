"""Opt-in local summaries. No account or profile identifiers in the card."""
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re


def model_label(raw):
    # Never put arbitrary endpoint, deployment or workspace names in a card.
    if not isinstance(raw, str):
        return "Unknown"
    text = raw.lower().split("/")[-1]
    if m := re.match(r"claude[-_ ](opus|haiku|sonnet|fable)(?:[-_ ](\d{1,2})(?!\d)(?:[.-](\d{1,2})(?!\d))?)?", text):
        return ("Claude " + m[1].title() + (" " + m[2] if m[2] else "") + ("." + m[3] if m[3] else ""))
    if m := re.match(r"(gpt[-_ ]?[0-9]{1,2}(?:\.[0-9]{1,2})?o?|o[1-9])(?:[-_. :]|$)", text):
        return m[1].upper().replace("_", "-").replace(" ", "-") + (" Codex" if "codex" in text else "")
    if m := re.match(r"(gemini|kimi|deepseek|qwen|glm|grok|mistral|codestral|llama|cursor|codex)(?:[-_ ]?([vkr]?[0-9]{1,2}(?:\.[0-9]{1,2})?)(?!\d))?", text):
        label = {"deepseek": "DeepSeek", "glm": "GLM"}.get(m[1], m[1].title())
        suffix = next((s for s in ("flash", "pro", "reasoner", "chat") if re.search(r"[-_ ]"+s+r"\b", text)), "")
        return " ".join(s for s in (label, (m[2] or "").upper(), suffix.title()) if s)
    return "Unknown"


class Summary:
    def __init__(self):
        self.days, self.models, self.tools = Counter(), Counter(), Counter()

    def add(self, label, day, tokens, model):
        self.days[day.isoformat()] += tokens
        self.tools[label] += tokens
        self.models[model_label(model)] += tokens

    def export(self, year, through, total, name=""):
        if (not self.days or any(sum(values.values()) != total for values in (self.tools, self.days, self.models))
                or any(not date(year, 1, 1) <= date.fromisoformat(day) <= through for day in self.days)):
            raise ValueError("The card and scan must cover the same events.")
        days = dict(sorted(self.days.items()))
        return dict(year=year, through=through.isoformat(), tokens=total, name=name,
                    days=days, tools=self.tools.most_common(), models=self.models.most_common())


def render(data):
    root = Path(__file__).with_name("web")
    source = (root / "card.js").read_text(encoding="utf-8")
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = (root / "card.html").read_text(encoding="utf-8")
    return template.replace("/*CARD_JS*/", source).replace("/*CARD_DATA*/", encoded)
