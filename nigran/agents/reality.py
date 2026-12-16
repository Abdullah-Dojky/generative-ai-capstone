"""Reality Check agent: is the privacy policy true?

The audit pipeline checks whether a policy SAYS what the law requires. This agent checks whether what it
says matches what the website DOES. The facts come from the MCP tool `scan_website` (a real browser visit).

There is no LLM in this agent, and that is a measured decision. We tested qwen3:1.7b as a judge of "is this
promise broken?" on 22 labelled sentences (eval/denials.json). It caught all 10 broken promises but also
accused all 12 honest sentences. The rule below caught the same 10, so accusing a company is left to
rules that can be read, tested and repeated.

Every result is a lead for human review, not a legal finding.
"""
from __future__ import annotations

import re
import time

# Counted in the website's favour: any mention of the company is accepted as naming it.
ALIASES = {
    "Google": r"google|doubleclick|adsense", "Meta": r"facebook|\bmeta\b|instagram", "Microsoft": r"microsoft|clarity|\bbing\b",
    "X (Twitter)": r"twitter|\bx corp", "Adobe": r"adobe|marketo", "Snapchat": r"snapchat|\bsnap\b", "Crazy Egg": r"crazy ?egg",
    "New Relic": r"new ?relic", "Xandr": r"xandr|appnexus",
}
# GDPR Art. 13(1)(e) allows "categories of recipients", so a general description is not a breach.
GENERAL = {
    "analytics": r"analytic|usage statistic|web statistic|(measure|analy[sz]e) (our |site |web )?(traffic|usage)",
    "advertising": r"advertis(er|ing) (partner|network|compan|service|platform)|third[- ]party advertis|remarketing|retargeting|"
                   r"targeted ad|personali[sz]ed ad|interest[- ]based ad|ad network|marketing partner",
    "session recording": r"session (replay|record)|heat ?map|screen record|record.{0,30}(session|mouse|click)",
}
GENERAL_OTHER = r"analytic|marketing (partner|service|platform|provider)|advertis(er|ing) (partner|network|compan|service)"

DATA_WORDS = {
    "national_id": r"cnic|national id|identity (card|number)|identification (number|document)|passport|شناختی",
    "phone": r"phone|mobile|telephone|contact (number|detail|information)|فون|موبائل|رابطہ نمبر",
    "email": r"e-?mail|contact (detail|information)|ای میل",
    "name": r"\bnames?\b|identity data|identification data|نام",
    "date_of_birth": r"birth|\bage\b|پیدائش|عمر",
    "address": r"address|پتہ|پتے",
    "health": r"health|medical|symptom|diagnos|treatment|clinical|صحت|طبی|بیماری",
    "payment": r"card|bank|payment|financial|بینک|ادائیگی",
}
DATA_NAMES = {
    "national_id": "CNIC / national ID", "phone": "phone number", "email": "email address", "name": "name",
    "date_of_birth": "date of birth", "address": "address", "health": "health details", "payment": "payment details",
}
SENSITIVE = {"national_id", "health", "payment"}

# An unqualified denial about cookies, tracking or sharing. "We do not sell" is not used: an analytics tag
# does not prove a sale.
_WE = r"\b(we|(our|this|the) (web ?site|site|app|platform|company|clinic|store)|[\w ]{2,30} (web ?site|app))\b"
_NOT = r"(do(es)? not|don'?t|doesn'?t|never|will not|won'?t)"
_DENIAL_COOKIE = re.compile(
    rf"{_WE} (currently )?{_NOT} (currently |ever )?((use|set|place|store|employ|contain) (any |tracking |third[- ]party )*(cookies?|track(ing|ers?))"
    r"|track (you|users?|visitors?|your))|\b(uses?|has|have|contains?|with) (no|zero) (tracking )?(cookies?|track(ing|ers?))", re.I)
_DENIAL_SHARE = re.compile(rf"(\bwe {_NOT}|\bnor do we|\bnever) (ever |knowingly )?(sell,? |rent,? |trade,? |or )*"
                           r"(share|disclose|pass|transfer|provide|give)\b.{0,80}"
                           r"(third[- ]part|anyone|anybody|other (compan|part|organi)|outside)", re.I)
_DENIAL_UR = re.compile(r"(کوکیز|ٹریک|تیسرے فریق|کسی (اور|کے ساتھ)).{0,80}(نہیں|کبھی)")
_DENIAL_ROMAN = re.compile(r"(cookies|track|third party|kisi (aur|ke sath)).{0,60}\b(nahi|nahin|kabhi nahi)\b", re.I)
_QUALIFIED = re.compile(r"without (your|prior|the user)|except|unless|other than|apart from|until|outside of|only (with|to|as|when)|"
                        r"for (their|its) (own )?(direct )?(marketing|promotion)|personally identif|necessar|سوائے|بغیر|ke baghair|siwaye|"
                        r"cookies? to (store|collect)|password|\bpin\b|\botp\b|this cookie|do not track", re.I)

_CONDITIONAL = re.compile(r"^\W*(if|when|where|should) (you|your|a user|the user)|\byou (do not|don'?t|can|may|choose)\b", re.I)
_NO_CONSENT = re.compile(r"without (your|prior|the user)", re.I)

TEXT = {  # title / fix per finding kind and language
    "contradicted": {
        "en": ("The policy makes a promise the website breaks", "Either remove the trackers, or correct this sentence so it tells the truth."),
        "ur": ("پالیسی ایسا وعدہ کرتی ہے جو ویب سائٹ پورا نہیں کرتی", "یا تو ٹریکرز ہٹا دیں، یا یہ جملہ درست کریں تاکہ وہ سچ بتائے۔"),
        "roman": ("Policy aisa wada karti hai jo website tor rahi hai", "Ya to trackers hata dein, ya ye jumla theek karein taake ye sach bataye."),
    },
    "check": {
        "en": ("This promise may not match the website", "Read this sentence next to the recorded facts and decide whether it is still true."),
        "ur": ("یہ وعدہ شاید ویب سائٹ سے میل نہیں کھاتا", "اس جملے کو ریکارڈ شدہ حقائق کے ساتھ پڑھ کر فیصلہ کریں کہ یہ اب بھی درست ہے یا نہیں۔"),
        "roman": ("Ye wada shayad website se match nahi karta", "Is jumle ko recorded facts ke sath parh kar faisla karein ke ye ab bhi sahi hai ya nahi."),
    },
    "undisclosed": {
        "en": ("{x} receives visitor data but the policy does not say so", "Add {x} to the policy, with the purpose ({p}), or remove it from the website."),
        "ur": ("{x} کو صارفین کا ڈیٹا ملتا ہے مگر پالیسی میں ذکر نہیں", "پالیسی میں {x} اور اس کا مقصد ({p}) شامل کریں، یا اسے ویب سائٹ سے ہٹا دیں۔"),
        "roman": ("{x} ko visitors ka data milta hai lekin policy mein zikr nahi", "Policy mein {x} aur us ka maqsad ({p}) shamil karein, ya isay website se hata dein."),
    },
    "general": {
        "en": ("{x} is covered only in general words", "The law accepts categories, but naming {x} is clearer and safer."),
        "ur": ("{x} کا ذکر صرف عام الفاظ میں ہے", "قانون اقسام لکھنے کی اجازت دیتا ہے، مگر {x} کا نام لکھنا زیادہ واضح اور محفوظ ہے۔"),
        "roman": ("{x} ka zikr sirf aam alfaz mein hai", "Qanoon categories likhne ki ijazat deta hai, lekin {x} ka naam likhna zyada wazeh aur mehfooz hai."),
    },
    "named": {
        "en": ("{x} is named in the policy", "No change needed."),
        "ur": ("پالیسی میں {x} کا نام موجود ہے", "تبدیلی کی ضرورت نہیں۔"),
        "roman": ("{x} ka naam policy mein mojood hai", "Tabdeeli ki zaroorat nahi."),
    },
    "consent": {
        "en": ("Tracking starts before the visitor agrees to anything", "Load analytics and advertising tags only after the visitor accepts them."),
        "ur": ("صارف کی اجازت سے پہلے ہی ٹریکنگ شروع ہو جاتی ہے", "اینالیٹکس اور اشتہاری ٹیگ صرف صارف کی اجازت کے بعد چلائیں۔"),
        "roman": ("Visitor ki ijazat se pehle hi tracking shuru ho jati hai", "Analytics aur advertising tags sirf visitor ki ijazat ke baad chalayein."),
    },
    "form": {
        "en": ("The form asks for {x}, which the policy never mentions", "Add {x} to the list of data you collect and say why you need it."),
        "ur": ("فارم میں {x} مانگا جاتا ہے مگر پالیسی میں اس کا ذکر نہیں", "جمع کیے جانے والے ڈیٹا کی فہرست میں {x} اور اس کی وجہ شامل کریں۔"),
        "roman": ("Form {x} mangta hai lekin policy mein is ka zikr nahi", "Jama kiye jane wale data ki list mein {x} aur us ki wajah shamil karein."),
    },
    "no_policy": {
        "en": ("No privacy policy was found", "Publish a privacy policy and link it from the footer of every page."),
        "ur": ("کوئی پرائیویسی پالیسی نہیں ملی", "پرائیویسی پالیسی شائع کریں اور ہر صفحے کے نیچے اس کا لنک دیں۔"),
        "roman": ("Koi privacy policy nahi mili", "Privacy policy publish karein aur har page ke footer mein us ka link dein."),
    },
    "http": {
        "en": ("Personal data is sent without encryption (HTTP)", "Serve the whole website over HTTPS."),
        "ur": ("ذاتی ڈیٹا بغیر انکرپشن کے بھیجا جاتا ہے (HTTP)", "پوری ویب سائٹ HTTPS پر چلائیں۔"),
        "roman": ("Zaati data baghair encryption ke bheja jata hai (HTTP)", "Poori website HTTPS par chalayein."),
    },
}
LAW = {  # provisions in the knowledge base that each kind relates to
    "contradicted": [("GDPR", "Art. 5"), ("GDPR", "Art. 13")], "check": [("GDPR", "Art. 5")],
    "undisclosed": [("GDPR", "Art. 13"), ("PDPB", "Sec. 7")], "general": [("GDPR", "Art. 13")], "named": [],
    "consent": [("GDPR", "Art. 6"), ("GDPR", "Art. 7")], "form": [("GDPR", "Art. 13"), ("PDPB", "Sec. 7")],
    "no_policy": [("GDPR", "Art. 13"), ("PDPB", "Sec. 7")], "http": [("GDPR", "Art. 32")],
}
SEVERITY = {"contradicted": "critical", "no_policy": "critical", "undisclosed": "high", "consent": "high", "http": "high",
            "form": "medium", "check": "medium", "general": "low", "named": "ok"}
ORDER = ["critical", "high", "medium", "low", "ok"]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?۔])\s+|\n+", text or "")
    return [p.strip() for p in parts if 12 <= len(p.strip()) <= 500]


def _find(pattern: str, text: str) -> str:
    """The policy sentence that matches, as evidence."""
    return next((s for s in sentences(text) if re.search(pattern, s, re.I)), "")


def disclosure(scan: dict) -> list[dict]:
    """For each company that received data: named, general or undisclosed in the policy."""
    text, out = scan.get("policy_text") or "", []
    for t in scan.get("trackers", []):
        alias = ALIASES.get(t["company"], re.escape(t["company"]))
        # Denials do not count as disclosure ("we do not use analytics").
        usable = "\n".join(s for s in sentences(text) if not is_denial(s))
        general = "|".join(GENERAL.get(p, GENERAL_OTHER) for p in t["purposes"])
        if re.search(alias, usable, re.I):
            status, quote = "named", _find(alias, usable)
        elif re.search(general, usable, re.I):
            status, quote = "general", _find(general, usable)
        else:
            status, quote = "undisclosed", ""
        out.append({"company": t["company"], "products": t["products"], "purposes": t["purposes"],
                    "hosts": t["hosts"], "status": status, "quote": quote})
    return out


def is_denial(sentence: str) -> bool:
    if _CONDITIONAL.search(sentence):  # "If you do not accept cookies, ..." talks about the visitor
        return False
    return bool(_DENIAL_COOKIE.search(sentence) or _DENIAL_SHARE.search(sentence) or _DENIAL_UR.search(sentence)
                or _DENIAL_ROMAN.search(sentence))


def is_qualified(sentence: str) -> bool:
    return bool(_QUALIFIED.search(sentence))


def broken_promises(policy: str, has_trackers: bool) -> list[str]:
    """Flat promises (no exception attached) about cookies, tracking or sharing."""
    return [s for s in sentences(policy) if is_denial(s) and not is_qualified(s)
            and (has_trackers or _DENIAL_COOKIE.search(s))]


_ADMITS_SHARE = re.compile(r"\b(may|will|might|also|can|we|to) (also |sometimes |need to )?(share|disclose|provide|transfer)\b", re.I)
_ADMITS_COOKIE = re.compile(r"\b(we|site|website|app)\b.{0,30}\b(use|uses|using|place|set)\b.{0,25}cookies", re.I)


def policy_admits(promise: str, policy: str) -> bool:
    """The same policy says elsewhere that it does share data / use cookies. Then the promise is unclear wording
    for a person to judge, not a flat contradiction."""
    admits = _ADMITS_COOKIE if _DENIAL_COOKIE.search(promise) else _ADMITS_SHARE
    return any(admits.search(s) for s in sentences(policy) if s != promise and not is_denial(s))


def facts_line(scan: dict) -> str:
    parts = [f"{t['products'][0]} ({t['company']}, {', '.join(t['purposes'])})" for t in scan["trackers"]]
    n = sum(c["tracking"] for c in scan["cookies"])
    return (f"On the first visit, before any consent, the website sent visitor data to these third parties: "
            f"{'; '.join(parts) or 'none'}. It set {n} tracking cookie(s).")


def reality_check(url: str, *, tools, language: str = "en", emit=lambda agent, msg: None) -> dict:
    """Scan a website through MCP and compare it with its own privacy policy."""
    t0 = time.perf_counter()
    emit("Website Inspector", f"Opening {url} in a clean browser. Nothing will be clicked...")
    scan = tools.call("scan_website", url=url)
    if "error" in scan:
        return {"error": scan["error"]}
    emit("Website Inspector", f"{len(scan['third_party_hosts'])} outside hosts contacted, {len(scan['trackers'])} tracking "
                              f"companies, {len(scan['cookies'])} cookies, forms ask for: {', '.join(scan['form_data']) or 'nothing'}")
    policy, findings = scan["policy_text"], []

    def add(kind: str, observed: str, quote: str = "", note: str = "", **fmt):
        title, fix = TEXT[kind][language]
        findings.append({"kind": kind, "severity": SEVERITY[kind], "title": title.format(**fmt), "fix": fix.format(**fmt),
                         "observed": observed, "quote": quote, "note": note, "law": LAW[kind]})

    emit("Policy Reader", f"Read {len(policy):,} characters from {scan['policy_url']}" if policy else "No privacy policy found")
    disclosed = disclosure(scan)
    tracking = [c["name"] for c in scan["cookies"] if c["tracking"]]
    if not policy:
        if scan["trackers"] or scan["form_data"]:
            add("no_policy", "The scanner followed the site's links and tried the usual addresses. "
                             "Check by hand if the policy is a PDF or inside an app.")
    else:
        for d in disclosed:
            add(d["status"], f"{', '.join(d['products'])} contacted at {', '.join(d['hosts'])}", d["quote"],
                x=d["company"], p=", ".join(d["purposes"]))
        for cat in scan["form_data"]:
            if cat in DATA_WORDS and not re.search(DATA_WORDS[cat], policy, re.I):
                add("form", f"A form on the home page has a field for {DATA_NAMES[cat]}", x=DATA_NAMES[cat])
                if cat in SENSITIVE:
                    findings[-1]["severity"] = "high"
        if scan["trackers"] or tracking:
            facts = facts_line(scan)
            emit("Promise Checker", "Looking for promises that the recorded facts contradict...")
            for s in broken_promises(policy, bool(scan["trackers"]))[:6]:
                if policy_admits(s, policy):
                    add("check", facts, s, "Another part of the policy says the opposite, so the wording needs to be made clear.")
                else:
                    add("contradicted", facts, s)
            for s in [s for s in sentences(policy) if is_denial(s) and _NO_CONSENT.search(s)][:2]:
                add("check", facts, s, "The policy promises your consent comes first, but the data was sent before anyone was asked.")
    if scan["trackers"] or tracking:
        add("consent", f"Recorded with nothing clicked. Tracking cookies: {', '.join(tracking[:6]) or 'none'}. "
                       + ("A cookie banner is shown, but tags had already loaded." if scan["consent_banner"]
                          else "No cookie banner was seen."),
            note="In the EU the cookie rule itself is Article 5(3) of the ePrivacy Directive, which is outside Nigran's law database.")
    if not scan["https"] and scan["form_data"]:
        add("http", f"The page with the form was loaded from {scan['final_url']}")

    law: dict[str, dict] = {}
    for f in findings:
        for fw, ref in f["law"]:
            if f"{fw} {ref}" not in law:
                p = tools.call("get_provision", framework=fw, ref=ref)
                law[f"{fw} {ref}"] = {"title": p.get("title", ""), "text": p.get("text", "")[:1200], "url": p.get("url", "")}
    findings.sort(key=lambda f: ORDER.index(f["severity"]))
    named = sum(d["status"] == "named" for d in disclosed)
    emit("Reality Reporter", f"{sum(f['severity'] != 'ok' for f in findings)} points to review")
    return {
        "scan": {k: v for k, v in scan.items() if k != "policy_text"}, "policy_text": policy, "findings": findings, "law": law,
        "language": language, "companies": len(disclosed), "named": named,
        "undisclosed": sum(d["status"] == "undisclosed" for d in disclosed),
        "contradictions": sum(f["kind"] == "contradicted" for f in findings),
        "disclosure_text": disclosure_text(scan), "seconds": round(time.perf_counter() - t0, 1),
    }


def disclosure_text(scan: dict) -> str:
    """A ready-to-edit policy section built only from recorded facts, so nothing in it is invented."""
    if not scan["trackers"]:
        return ""
    lines = ["Third-party services on our website", "",
             "When you visit our website, these companies receive technical data about your visit (such as your IP address, "
             "browser and the pages you open):", ""]
    lines += [f"- {t['company']} ({', '.join(t['products'])}): {', '.join(t['purposes'])}" for t in scan["trackers"]]
    tracking = [c for c in scan["cookies"] if c["tracking"]]
    if tracking:
        lines += ["", "Cookies used for tracking: " + ", ".join(f"{c['name']} (kept {c['days']} days)" for c in tracking[:12]) + "."]
    lines += ["", "Some of these companies store data outside Pakistan and the EU: [confirm countries and safeguards].",
              "We load these services on the basis of [confirm: your consent]. You can refuse them at any time by [confirm how]."]
    return "\n".join(lines)


def to_markdown(r: dict) -> str:
    s = r["scan"]
    out = [f"# Reality Check: {s['site']}", "", f"Scanned {s['scanned']} · {s['final_url']} · policy: {s['policy_url'] or 'not found'}", "",
           f"{r['companies']} tracking companies contacted before any consent. {r['named']} named in the policy, "
           f"{r['undisclosed']} not disclosed at all. {r['contradictions']} broken promise(s).", ""]
    for f in r["findings"]:
        out += [f"## [{f['severity'].upper()}] {f['title']}", "", f"**What the website did:** {f['observed']}", ""]
        if f["quote"]:
            out += [f"**What the policy says:** “{f['quote']}”", ""]
        if f["note"]:
            out += [f"**Note:** {f['note']}", ""]
        out += [f"**Fix:** {f['fix']}", "", f"**Law:** {', '.join(' '.join(x) for x in f['law']) or '-'}", ""]
    if r["disclosure_text"]:
        out += ["## Suggested policy section", "", r["disclosure_text"], ""]
    out += ["---", "One automated visit to the home page. These are leads for human review, not legal findings."]
    return "\n".join(out)
