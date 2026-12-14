"""Language handling for English, Urdu (Arabic script) and Roman Urdu (Urdu in Latin letters).

Detection is rule-based (instant, no model call):
* Urdu      - mostly Arabic-script letters.
* Roman Urdu - Latin text containing several high-frequency Urdu function words.
* English   - everything else.
"""
from __future__ import annotations

import re

LANGS = {"en": "English", "ur": "اردو (Urdu)", "roman": "Roman Urdu"}

# Frequent Roman-Urdu words that are rare in English text.
ROMAN_URDU_WORDS = set("""
kya kia hai hain hy hn ka ki ke ko mein mai main mujhe mujhy mera meri mere hum ham humara hamara tum tumhara aap apka
apna apni apne nahi nahin nai nhi kaise kese kaisay kyun kyon kyu kab kahan kidhar kaun kon kis kisi kuch koi aur ya
bhi sirf agar toh to jab tab phir hota hoti hotay hona hogi hoga ho gaya gayi gaye raha rahi rahe wala wali wale chahiye
chahye sakta sakti sakte skta batao batayein bataen bataiye btao samjhao karna karo karein krna kar kr karta karti karte
diya diye dena dein lena lein liye liya waqt din saal mahine ghante ghanton zaroori zaruri lazmi mutabiq baray bare
mutalliq ijazat raza mandi rabta shikayat huqooq haq maloomat tafseel wazeh sath saath bina pehle baad andar bahar
yeh ye woh wo us is unka inka iska uska jaise jese hamein humein apko aapko kitne kitna kitni kaunsa konsa
""".split())

_AR = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_LAT = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> str:
    text = text or ""
    ar = len(_AR.findall(text))
    lat = len(_LAT.findall(text))
    if ar and ar >= 0.3 * (ar + lat):
        return "ur"
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return "en"
    hits = sum(w in ROMAN_URDU_WORDS for w in words)
    if hits >= 2 and hits / len(words) >= 0.18:
        return "roman"
    if len(words) <= 4 and hits >= 1 and hits / len(words) >= 0.34:
        return "roman"
    return "en"


def is_rtl(lang: str) -> bool:
    return lang == "ur"


# Instructions appended to prompts so the model writes in the user's language.
WRITE_IN = {
    "en": "Write in clear, plain English.",
    "ur": ("Write ONLY in Urdu using Urdu (Arabic) script (اردو). Do not use Hindi/Devanagari or English sentences. "
           "Keep legal references like 'GDPR Art. 13' or '§ 164.520' as they are."),
    "roman": ("Write ONLY in Roman Urdu: the Urdu language written with English (Latin) letters, as Pakistanis text, "
              "e.g. 'Aap ka form GDPR ke mutabiq nahi hai kyun ke is mein retention period nahi likha.' "
              "Do not write in English sentences and do not use Urdu script."),
}

STATUS = {
    "met": {"en": "Compliant", "ur": "مطابق", "roman": "Mutabiq"},
    "partial": {"en": "Partially compliant", "ur": "جزوی مطابق", "roman": "Juzvi mutabiq"},
    "missing": {"en": "Non-compliant", "ur": "غیر مطابق", "roman": "Ghair mutabiq"},
}
SEVERITY = {
    "critical": {"en": "Critical", "ur": "انتہائی اہم", "roman": "Intehai aham"},
    "high": {"en": "High", "ur": "زیادہ", "roman": "Zyada"},
    "medium": {"en": "Medium", "ur": "درمیانہ", "roman": "Darmiyana"},
    "low": {"en": "Low", "ur": "کم", "roman": "Kam"},
}
RISK = {
    "low": {"en": "Low risk", "ur": "کم خطرہ", "roman": "Kam khatra"},
    "moderate": {"en": "Moderate risk", "ur": "درمیانہ خطرہ", "roman": "Darmiyana khatra"},
    "high": {"en": "High risk", "ur": "زیادہ خطرہ", "roman": "Zyada khatra"},
    "critical": {"en": "Critical risk", "ur": "انتہائی خطرہ", "roman": "Intehai khatra"},
}

UI = {
    "title": {"en": "Nigran AI - Regulatory Compliance & Audit Agent", "ur": "نگران AI - قانونی تعمیل اور آڈٹ ایجنٹ", "roman": "Nigran AI - Qanooni Compliance aur Audit Agent"},
    "tagline": {"en": "Upload a contract, intake form or privacy policy. A team of local AI agents checks it against GDPR, HIPAA and Pakistan's PDPB and writes a strict compliance report.",
                "ur": "معاہدہ، انٹیک فارم یا پرائیویسی پالیسی اپ لوڈ کریں۔ مقامی AI ایجنٹس کی ٹیم اسے GDPR، HIPAA اور پاکستان کے PDPB کے مطابق جانچ کر سخت تعمیلی رپورٹ تیار کرتی ہے۔",
                "roman": "Contract, intake form ya privacy policy upload karein. Local AI agents ki team isay GDPR, HIPAA aur Pakistan ke PDPB ke mutabiq check kar ke sakht compliance report banati hai."},
    "report": {"en": "Compliance report", "ur": "تعمیلی رپورٹ", "roman": "Compliance report"},
    "summary": {"en": "Executive summary", "ur": "خلاصہ", "roman": "Khulasa"},
    "score": {"en": "Compliance score", "ur": "تعمیلی اسکور", "roman": "Compliance score"},
    "findings": {"en": "Findings", "ur": "نتائج", "roman": "Nataij"},
    "evidence": {"en": "Evidence in your document", "ur": "آپ کی دستاویز میں ثبوت", "roman": "Aap ki document mein saboot"},
    "law": {"en": "What the law says", "ur": "قانون کیا کہتا ہے", "roman": "Qanoon kya kehta hai"},
    "fix": {"en": "Recommended fix", "ur": "تجویز کردہ اصلاح", "roman": "Tajweez karda islah"},
    "reason": {"en": "Auditor's reasoning", "ur": "آڈیٹر کی وجہ", "roman": "Auditor ki wajah"},
    "no_evidence": {"en": "No supporting text found in the document.", "ur": "دستاویز میں اس کا کوئی متن نہیں ملا۔", "roman": "Document mein is ka koi text nahi mila."},
    "doc_type": {"en": "Document type", "ur": "دستاویز کی قسم", "roman": "Document ki qisam"},
    "frameworks": {"en": "Regulations checked", "ur": "جانچے گئے قوانین", "roman": "Check kiye gaye qawaneen"},
    "priority": {"en": "Top priority actions", "ur": "اولین ترجیحی اقدامات", "roman": "Sab se pehle karne wale kaam"},
    "disclaimer": {"en": "Automated pre-audit by local AI models. It is not legal advice; have a qualified professional review important decisions.",
                   "ur": "یہ مقامی AI ماڈلز کا خودکار ابتدائی آڈٹ ہے، قانونی مشورہ نہیں۔ اہم فیصلوں کے لیے کسی ماہر سے رجوع کریں۔",
                   "roman": "Ye local AI models ka automated ibtidai audit hai, qanooni mashwara nahi. Aham faislon ke liye kisi mahir se rujoo karein."},
}


def t(key: str, lang: str) -> str:
    d = UI.get(key) or {}
    return d.get(lang) or d.get("en") or key


def label(table: dict, key: str, lang: str) -> str:
    return (table.get(key) or {}).get(lang) or (table.get(key) or {}).get("en") or key
