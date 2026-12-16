"""How often is a broken promise detected, and how often is an honest sentence wrongly accused?"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from nigran import llm  # noqa: E402
from nigran.agents.reality import broken_promises  # noqa: E402

SCHEMA = {"type": "object", "required": ["reason", "contradicted"],
          "properties": {"reason": {"type": "string"}, "contradicted": {"type": "boolean"}}}
SYSTEM = ("You compare one sentence from a privacy policy with facts recorded from the same company's website. "
          "contradicted = true only if the sentence makes a flat promise (for example no cookies, no tracking, no sharing "
          "with third parties) and the facts show the website does that thing. If the sentence has an exception, or is "
          "about something else such as selling data or payments, contradicted = false. Give a short reason first.")

d = json.loads((ROOT / "eval" / "denials.json").read_text(encoding="utf-8"))
score = {k: {"caught": 0, "false_accusations": 0} for k in ("rule", "model", "rule_and_model")}
for s, gold in d["items"]:
    rule = bool(broken_promises(s, True))
    model = llm.chat_json(f"POLICY SENTENCE: {s}\n\nRECORDED FACTS: {d['facts']}", SCHEMA, system=SYSTEM,
                          max_tokens=120).get("contradicted") is True
    for k, v in (("rule", rule), ("model", model), ("rule_and_model", rule and model)):
        score[k]["caught" if gold else "false_accusations"] += v
    if not (rule == model == gold):
        print(f"gold={gold} rule={rule} model={model}: {s}")
pos = sum(g for _, g in d["items"])
res = {"broken_promises": pos, "honest_sentences": len(d["items"]) - pos, **score}
(ROOT / "eval" / "results" / "field_study").mkdir(parents=True, exist_ok=True)
(ROOT / "eval" / "results" / "field_study" / "denials.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
