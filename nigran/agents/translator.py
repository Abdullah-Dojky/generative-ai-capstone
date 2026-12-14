"""Translator agent: English -> Urdu (Arabic script) or Roman Urdu.

Small models reason and stay grounded best in English, so the other agents write in English
and this agent only translates. Few-shot examples pin down what "Roman Urdu" means (Urdu in
Latin letters as Pakistanis text), which small models otherwise confuse with Hindi, Persian or
plain English.
"""
from __future__ import annotations

import re

from .. import config, llm

# Small models sometimes drift into Hindi (Devanagari) or other scripts mid-word; never show those.
_FOREIGN = re.compile(r"[\u0400-\u04ff\u0900-\u0dff\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+")
_URDU_SCRIPT = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]+")


def clean(text: str, lang: str) -> str:
    text = _FOREIGN.sub("", text)
    if lang == "roman":
        text = _URDU_SCRIPT.sub("", text)
    return text

_SYSTEM = {
    "ur": (
        "You translate English compliance text into natural, formal Urdu written in Urdu (Nastaliq/Arabic) script. "
        "Keep citation markers like [1], [2] exactly. Keep law names and references (GDPR, HIPAA, PDPB, Art. 17, "
        "Sec. 26, § 164.508) unchanged. Keep numbers. Do not add or remove facts. No Persian or Hindi words. "
        "Glossary: CNIC / identity card number = شناختی کارڈ نمبر; consent = رضامندی; personal data = ذاتی ڈیٹا; "
        "sensitive data = حساس ڈیٹا; erase/delete = حذف کرنا; breach = خلاف ورزی (بریچ); patient = مریض; "
        "transfer abroad = بیرونِ ملک منتقلی; conditions = شرائط. Output only the translation."
    ),
    "roman": (
        "You translate English compliance text into Roman Urdu: the Urdu language written in English letters, the "
        "way Pakistanis write WhatsApp messages. Keep citation markers like [1], [2] exactly. Keep law names and "
        "references (GDPR, HIPAA, PDPB, Art. 17, Sec. 26) and numbers unchanged. Common legal words may stay in "
        "English (data, consent, policy, breach, CNIC). Never use Urdu/Arabic or Hindi script. Output only the "
        "translation."
    ),
}

_FEWSHOT = {
    "ur": [
        ("The company must delete the data within 14 days [2].",
         "کمپنی کو 14 دن کے اندر ڈیٹا حذف کرنا ہوگا [2]۔"),
        ("Your form does not state how long patient data is kept.",
         "آپ کے فارم میں یہ نہیں لکھا کہ مریض کا ڈیٹا کتنے عرصے تک رکھا جاتا ہے۔"),
    ],
    "roman": [
        ("The company must delete the data within 14 days [2].",
         "Company ko 14 din ke andar data delete karna hoga [2]."),
        ("Your form does not state how long patient data is kept, which GDPR Art. 13 requires.",
         "Aap ke form mein ye nahi likha ke mareez ka data kitne arsay tak rakha jata hai, jo GDPR Art. 13 ke "
         "mutabiq zaroori hai."),
    ],
}


def _messages(text: str, lang: str) -> list[dict]:
    msgs = []
    for en, tr in _FEWSHOT[lang]:
        msgs += [{"role": "user", "content": en}, {"role": "assistant", "content": tr}]
    msgs.append({"role": "user", "content": text})
    return msgs


def translate(text: str, lang: str) -> str:
    if lang == "en" or not text.strip():
        return text
    return clean(llm.chat(_messages(text, lang), system=_SYSTEM[lang], model=config.writer_model(lang),
                          max_tokens=700 if lang == "ur" else 500, temperature=0.0).strip(), lang)


def translate_stream(text: str, lang: str):
    if lang == "en":
        yield text
        return
    for piece in llm.chat_stream(_messages(text, lang), system=_SYSTEM[lang], model=config.writer_model(lang),
                                 max_tokens=700 if lang == "ur" else 500, temperature=0.0):
        yield clean(piece, lang)
