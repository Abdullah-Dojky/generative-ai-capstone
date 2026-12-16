"""Field study: do Pakistani websites tell visitors who receives their data?

One ordinary visit to each public home page and its privacy policy. Nothing is clicked or submitted.
Raw scans name the sites, so they stay on this machine (data/field_study, git-ignored). Only grouped,
anonymous numbers are written to eval/results/field_study/summary.json.

    python eval/field_study.py --scan       # visit the sites (about 20 minutes)
    python eval/field_study.py              # recompute the numbers from the saved scans
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nigran.website import scan_website, site_of  # noqa: E402

SITES = {
    "Health": ["shifa.com.pk", "hospitals.aku.edu", "shaukatkhanum.org.pk", "indushospital.org.pk", "marham.pk",
               "oladoc.com", "chughtailab.com", "idc.net.pk", "dawaai.pk", "doctorshospital.com.pk"],
    "Banking and fintech": ["easypaisa.com.pk", "jazzcash.com.pk", "sadapay.pk", "nayapay.com", "hbl.com",
                            "meezanbank.com", "ubldigital.com", "bankalfalah.com", "gopayfast.com", "mcb.com.pk"],
    "Software exporters": ["systemsltd.com", "netsoltech.com", "10pearls.com", "arbisoft.com", "devsinc.com",
                           "folio3.com", "tkxel.com", "contour-software.com", "confiz.com", "venturedive.com"],
    "Online shops": ["daraz.pk", "telemart.pk", "khaadi.com", "pk.sapphireonline.pk", "gulahmedshop.com",
                     "foodpanda.pk", "priceoye.pk", "alkaramstudio.com", "outfitters.com.pk", "ishopping.pk"],
}
RAW = ROOT / "data" / "field_study"


def scan_all():
    RAW.mkdir(parents=True, exist_ok=True)
    for sector, sites in SITES.items():
        for site in sites:
            out = RAW / f"{site}.json"
            if out.exists() and "error" not in json.loads(out.read_text(encoding="utf-8")):
                continue
            r = scan_website("https://" + site)
            if "error" in r:
                r = scan_website("https://www." + site)
            r["sector"] = sector
            out.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            print(site, r.get("error") or f"{len(r['trackers'])} trackers, policy {len(r['policy_text'])} chars", flush=True)


def pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def analyse() -> dict:
    from nigran.agents.reality import disclosure

    rows = []
    for f in sorted(RAW.glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        row = {"sector": r["sector"], "ok": "error" not in r}
        if row["ok"]:
            d = disclosure(r)
            row.update({
                "trackers": len(d), "named": sum(x["status"] == "named" for x in d),
                "general": sum(x["status"] == "general" for x in d),
                "undisclosed": sum(x["status"] == "undisclosed" for x in d),
                "companies": [x["company"] for x in d], "policy": bool(r["policy_text"]), "banner": r["consent_banner"],
                "tracking_cookie": any(c["tracking"] for c in r["cookies"]),
                "redirected": site_of(f.stem) != r["site"],
            })
        rows.append(row)

    def group(rs: list[dict]) -> dict:
        ok = [r for r in rs if r["ok"]]
        tr = [r for r in ok if r["trackers"]]
        tr_pol = [r for r in tr if r["policy"]]
        flows = sum(r["trackers"] for r in ok)
        return {
            "sites_tried": len(rs), "sites_scanned": len(ok), "sites_with_trackers": len(tr),
            "pct_with_trackers": pct(len(tr), len(ok)),
            "pct_tracking_cookie_before_consent": pct(sum(r["tracking_cookie"] for r in ok), len(ok)),
            "pct_tracking_without_visible_consent_banner": pct(sum(not r["banner"] for r in tr), len(tr)),
            "pct_no_policy_found": pct(sum(not r["policy"] for r in ok), len(ok)),
            "tracker_flows": flows, "flows_named": sum(r["named"] for r in ok),
            "pct_flows_named": pct(sum(r["named"] for r in ok), flows),
            "sites_with_trackers_and_policy": len(tr_pol),
            "pct_policies_naming_every_tracker": pct(sum(r["named"] == r["trackers"] for r in tr_pol), len(tr_pol)),
            "pct_policies_naming_none": pct(sum(r["named"] == 0 for r in tr_pol), len(tr_pol)),
        }

    counts: dict[str, int] = {}
    for r in rows:
        for c in r.get("companies", []):
            counts[c] = counts.get(c, 0) + 1
    return {"all": group(rows), "sectors": {s: group([r for r in rows if r["sector"] == s]) for s in SITES},
            "companies": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true")
    if ap.parse_args().scan:
        scan_all()
    res = analyse()
    (ROOT / "eval" / "results" / "field_study").mkdir(parents=True, exist_ok=True)
    (ROOT / "eval" / "results" / "field_study" / "summary.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
