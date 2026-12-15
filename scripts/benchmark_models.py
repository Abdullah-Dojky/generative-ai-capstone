"""Model selection study: speed and quality of small Ollama models on the three
kinds of call Nigran makes (auditor JSON judgement, Urdu writing, Roman-Urdu
translation) and of embedding models on cross-lingual retrieval.

    python scripts/benchmark_models.py --llm qwen3:0.6b qwen3:1.7b gemma3:1b
    python scripts/benchmark_models.py --embed embeddinggemma paraphrase-multilingual

Writes results to docs/benchmark_results.json.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nigran import llm  # noqa: E402

AUDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["met", "partial", "missing"]},
        "reason": {"type": "string"},
    },
    "required": ["status", "reason"],
}

AUDIT_CASES = [
    ("The document must state how long personal data will be stored (retention period).",
     "We keep your account information for as long as your account is active and for 24 months after closure, after which it is deleted.",
     "met"),
    ("The document must give the contact details of the Data Protection Officer.",
     "We use cookies to improve the website experience. You can disable cookies in your browser settings.",
     "missing"),
    ("The document must tell people about their right to lodge a complaint with a supervisory authority.",
     "If you have concerns, you may email our support team and we will try to help.",
     "partial"),
    ("The notice must describe the individual's right to request restrictions on uses and disclosures of PHI.",
     "You have the right to ask us to limit how we use or share your health information for treatment, payment or operations. We are not required to agree except in certain cases.",
     "met"),
]

URDU_PROMPT = ("Explain in simple Urdu (اردو script only, 2-3 sentences) what the 'right to erasure' "
               "under GDPR means for a customer.")
ROMAN_PROMPT = ("Translate this Roman Urdu question into English. Reply with the English sentence only.\n"
                "Roman Urdu: kya meri clinic ka intake form HIPAA ke mutabiq hai ya nahi?")
ROMAN_WRITING_PROMPT = (
    "Rewrite the supplied facts in simple Roman Urdu using Latin script only. "
    "Keep citation [1] and retain the exception. Use two sentences. "
    "Facts: A customer can ask for their personal data to be deleted. "
    "The organization may retain the data when it has a legal obligation to keep it [1]."
)


def urdu_ratio(t: str) -> float:
    letters = [c for c in t if c.isalpha()]
    return sum("؀" <= c <= "ۿ" for c in letters) / max(1, len(letters))


def bench_llm(model: str) -> dict:
    res = {"model": model}
    llm.chat("hi", model=model, max_tokens=1)  # load into RAM (not timed)
    correct, false_compliance, times = 0, 0, []
    for req, passage, gold in AUDIT_CASES:
        prompt = (f"You are a strict compliance auditor.\nREQUIREMENT: {req}\nDOCUMENT PASSAGE: {passage}\n"
                  "Does the passage satisfy the requirement? status = met, partial or missing. "
                  "Give a one-sentence reason.")
        t0 = time.perf_counter()
        out = llm.chat_json(prompt, AUDIT_SCHEMA, model=model, max_tokens=120)
        times.append(time.perf_counter() - t0)
        correct += out.get("status") == gold
        false_compliance += out.get("status") == "met" and gold != "met"
    res["audit_accuracy"] = f"{correct}/{len(AUDIT_CASES)}"
    res["audit_avg_s"] = round(sum(times) / len(times), 2)
    res["audit_false_compliance"] = false_compliance

    t0 = time.perf_counter()
    ur = llm.chat(URDU_PROMPT, model=model, max_tokens=200, temperature=0.2)
    res["urdu_s"] = round(time.perf_counter() - t0, 2)
    res["urdu_script_ratio"] = round(urdu_ratio(ur), 2)
    res["urdu_sample"] = ur[:300]

    t0 = time.perf_counter()
    en = llm.chat(ROMAN_PROMPT, model=model, max_tokens=60)
    res["roman_s"] = round(time.perf_counter() - t0, 2)
    res["roman_translation"] = en[:200]

    t0 = time.perf_counter()
    roman = llm.chat(ROMAN_WRITING_PROMPT, model=model, max_tokens=160, temperature=0.2)
    res["roman_writing_s"] = round(time.perf_counter() - t0, 2)
    res["roman_writing_sample"] = roman
    res["roman_writing_has_citation"] = "[1]" in roman
    return res


# Cross-lingual retrieval: queries in 3 languages against English passages.
PASSAGES = {
    "erasure": "The data subject shall have the right to obtain from the controller the erasure of personal data concerning him or her without undue delay.",
    "breach": "In the case of a personal data breach, the controller shall without undue delay and, where feasible, not later than 72 hours after having become aware of it, notify the supervisory authority.",
    "dpo": "The controller and the processor shall designate a data protection officer in any case where the core activities consist of processing on a large scale of special categories of data.",
    "npp": "An individual has a right to adequate notice of the uses and disclosures of protected health information that may be made by the covered entity.",
    "consent_child": "Where the child is below the age of 16 years, such processing shall be lawful only if and to the extent that consent is given or authorised by the holder of parental responsibility.",
    "transfer": "A transfer of personal data to a third country may take place where the Commission has decided that the third country ensures an adequate level of protection.",
    "security": "The controller and the processor shall implement appropriate technical and organisational measures to ensure a level of security appropriate to the risk, including encryption.",
    "retention": "Personal data shall be kept in a form which permits identification of data subjects for no longer than is necessary for the purposes for which the personal data are processed.",
}
QUERIES = [
    ("en", "Can I ask a company to delete my data?", "erasure"),
    ("ur", "کیا میں کمپنی سے اپنا ڈیٹا حذف کروا سکتا ہوں؟", "erasure"),
    ("roman", "kya mein company se apna data delete karwa sakta hun?", "erasure"),
    ("en", "How quickly must a data breach be reported?", "breach"),
    ("ur", "ڈیٹا لیک ہونے کی اطلاع کتنے گھنٹوں میں دینی ہوتی ہے؟", "breach"),
    ("roman", "data breach ki report kitne ghanton mein deni hoti hai?", "breach"),
    ("ur", "بچوں کے ڈیٹا کے لیے والدین کی اجازت کب ضروری ہے؟", "consent_child"),
    ("roman", "bachon ke data ke liye walidain ki ijazat kab zaroori hai?", "consent_child"),
    ("ur", "مریض کو صحت کی معلومات کے استعمال کا نوٹس ملنا چاہیے", "npp"),
    ("roman", "kya data ko doosre mulk bhej sakte hain?", "transfer"),
    ("ur", "ڈیٹا کتنے عرصے تک محفوظ رکھا جا سکتا ہے؟", "retention"),
    ("ur", "ڈیٹا کی حفاظت کے لیے انکرپشن ضروری ہے؟", "security"),
]


def cos(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-9)


def bench_embed(model: str) -> dict:
    keys = list(PASSAGES)
    llm.embed(["warmup"], model=model)
    t0 = time.perf_counter()
    pv = llm.embed([PASSAGES[k] for k in keys], model=model)
    doc_s = time.perf_counter() - t0
    hits = {"en": [0, 0], "ur": [0, 0], "roman": [0, 0]}
    mrr = 0.0
    t0 = time.perf_counter()
    for lang, q, gold in QUERIES:
        qv = llm.embed([q], kind="query", model=model)[0]
        ranked = sorted(keys, key=lambda k: -cos(qv, pv[keys.index(k)]))
        hits[lang][1] += 1
        hits[lang][0] += ranked[0] == gold
        mrr += 1 / (ranked.index(gold) + 1)
    q_s = (time.perf_counter() - t0) / len(QUERIES)
    return {
        "model": model,
        "top1": {k: f"{v[0]}/{v[1]}" for k, v in hits.items()},
        "mrr": round(mrr / len(QUERIES), 3),
        "ms_per_query": round(q_s * 1000),
        "ms_per_passage": round(doc_s * 1000 / len(keys)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", nargs="*", default=[])
    ap.add_argument("--embed", nargs="*", default=[])
    a = ap.parse_args()
    out_path = Path(__file__).resolve().parent.parent / "docs" / "benchmark_results.json"
    results = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"llm": {}, "embed": {}}
    for m in a.llm:
        r = bench_llm(m)
        results["llm"][m] = r
        print(json.dumps(r, ensure_ascii=False, indent=1))
    for m in a.embed:
        r = bench_embed(m)
        results["embed"][m] = r
        print(json.dumps(r, ensure_ascii=False))
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
