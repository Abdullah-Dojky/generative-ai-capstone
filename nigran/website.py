"""Website scanner: records what a site actually does when a new visitor opens it.

No AI here on purpose. It opens the home page in a real headless browser with a clean profile, clicks
nothing (so no consent is ever given), and records the facts: third parties contacted, cookies set, the
personal data its forms ask for, and the text of its privacy policy. `agents/reality.py` compares these
facts with what the policy says.

    python -m nigran.website https://example.com      # prints the facts as JSON
"""
from __future__ import annotations

import http.server
import ipaddress
import json
import re
import socket
import subprocess
import sys
import threading
import time
from functools import lru_cache, partial
from urllib.parse import urljoin, urlparse

from . import config

DEMO_PORT = 8599
DEMO_URL = f"http://127.0.0.1:{DEMO_PORT}/index.html"
SETTLE_MS = 6000  # time given to tags that load late

# domain suffix -> (company, product, purpose). Only services whose job is tracking, advertising,
# recording or profiling visitors. CDNs, fonts, maps and tag loaders are third parties but not trackers.
TRACKERS = {
    "google-analytics.com": ("Google", "Google Analytics", "analytics"),
    "analytics.google.com": ("Google", "Google Analytics", "analytics"),
    "doubleclick.net": ("Google", "Google Ads / DoubleClick", "advertising"),
    "googleadservices.com": ("Google", "Google Ads", "advertising"),
    "googlesyndication.com": ("Google", "Google AdSense", "advertising"),
    "connect.facebook.net": ("Meta", "Meta Pixel", "advertising"),
    "facebook.com": ("Meta", "Meta Pixel", "advertising"),
    "tiktok.com": ("TikTok", "TikTok Pixel", "advertising"),
    "clarity.ms": ("Microsoft", "Microsoft Clarity", "session recording"),
    "bat.bing.com": ("Microsoft", "Microsoft Ads", "advertising"),
    "hotjar.com": ("Hotjar", "Hotjar", "session recording"),
    "hotjar.io": ("Hotjar", "Hotjar", "session recording"),
    "ads.linkedin.com": ("LinkedIn", "LinkedIn Insight Tag", "advertising"),
    "snap.licdn.com": ("LinkedIn", "LinkedIn Insight Tag", "advertising"),
    "ads-twitter.com": ("X (Twitter)", "X Pixel", "advertising"),
    "analytics.twitter.com": ("X (Twitter)", "X Pixel", "advertising"),
    "sc-static.net": ("Snapchat", "Snap Pixel", "advertising"),
    "tr.snapchat.com": ("Snapchat", "Snap Pixel", "advertising"),
    "criteo.com": ("Criteo", "Criteo", "advertising"),
    "criteo.net": ("Criteo", "Criteo", "advertising"),
    "taboola.com": ("Taboola", "Taboola", "advertising"),
    "adnxs.com": ("Xandr", "Xandr", "advertising"),
    "mixpanel.com": ("Mixpanel", "Mixpanel", "analytics"),
    "amplitude.com": ("Amplitude", "Amplitude", "analytics"),
    "segment.com": ("Segment", "Segment", "analytics"),
    "segment.io": ("Segment", "Segment", "analytics"),
    "hs-analytics.net": ("HubSpot", "HubSpot Analytics", "analytics"),
    "hubspot.com": ("HubSpot", "HubSpot", "analytics"),
    "onesignal.com": ("OneSignal", "OneSignal", "push marketing"),
    "clevertap-prod.com": ("CleverTap", "CleverTap", "analytics"),
    "wzrkt.com": ("CleverTap", "CleverTap", "analytics"),
    "moengage.com": ("MoEngage", "MoEngage", "analytics"),
    "webengage.com": ("WebEngage", "WebEngage", "analytics"),
    "appsflyer.com": ("AppsFlyer", "AppsFlyer", "analytics"),
    "branch.io": ("Branch", "Branch", "analytics"),
    "yandex.ru": ("Yandex", "Yandex Metrica", "analytics"),
    "quantserve.com": ("Quantcast", "Quantcast", "advertising"),
    "scorecardresearch.com": ("Comscore", "Comscore", "analytics"),
    "fullstory.com": ("FullStory", "FullStory", "session recording"),
    "mouseflow.com": ("Mouseflow", "Mouseflow", "session recording"),
    "crazyegg.com": ("Crazy Egg", "Crazy Egg", "session recording"),
    "klaviyo.com": ("Klaviyo", "Klaviyo", "marketing"),
    "zoominfo.com": ("ZoomInfo", "ZoomInfo", "visitor identification"),
    "insightera.com": ("Adobe", "Marketo", "marketing"),
    "demdex.net": ("Adobe", "Adobe Audience Manager", "advertising"),
    "omtrdc.net": ("Adobe", "Adobe Analytics", "analytics"),
    "newrelic.com": ("New Relic", "New Relic", "performance analytics"),
    "nr-data.net": ("New Relic", "New Relic", "performance analytics"),
}

TRACKING_COOKIES = re.compile(r"^(_ga|_gid|_gcl_|_fbp|_fbc|_ttp|_clck|_clsk|_hj|_uet|__hstc|hubspotutk|_scid|li_fat_id|"
                              r"ajs_|mp_|amplitude|IDE$|MUID$)", re.I)

# Personal data a form asks for, from its labels / names / placeholders.
FORM_DATA = {
    "national_id": r"\bcnic\b|national.?id|passport|شناختی",
    "phone": r"phone|mobile|\bcell\b|whatsapp|contact.?(no|number)|فون|موبائل",
    "email": r"e-?mail|ای میل",
    "name": r"full.?name|first.?name|last.?name|your.?name|patient.?name|^name$|نام",
    "date_of_birth": r"birth|\bdob\b|پیدائش",
    "address": r"(street|home|postal|mailing|shipping|your).?address|^address$|پتہ",
    "health": r"disease|symptom|diagnos|medical|illness|patient|blood.?group|medicine|بیماری|مریض",
    "payment": r"card.?number|\biban\b|account.?(no|number)|\bcvv\b",
    "password": r"password",
}

CONSENT = re.compile(r"(accept|allow|agree).{0,25}cookies?|cookies?.{0,60}(accept|allow|agree|reject|decline|got it)|"
                     r"cookie (settings|preferences|consent)", re.I | re.S)
PRIVACY_LINK = re.compile(r"privacy|data.?protection|رازداری", re.I)


class ScanError(RuntimeError):
    pass


# ------------------------------------------------------------------ helpers
def site_of(host: str) -> str:
    """Registrable domain, e.g. www.shop.com.pk -> shop.com.pk."""
    parts = (host or "").lower().strip(".").split(".")
    if len(parts) <= 2 or host.replace(".", "").isdigit():
        return ".".join(parts)
    two_level = parts[-2] in {"com", "net", "org", "gov", "edu", "co", "ac", "gob", "gop", "web", "fam"} and len(parts[-1]) == 2
    return ".".join(parts[-3:] if two_level else parts[-2:])


def match_tracker(host: str) -> tuple[str, str, str] | None:
    host = (host or "").lower()
    for suffix, info in TRACKERS.items():
        if host == suffix or host.endswith("." + suffix):
            return info
    return None


def form_categories(fields: list[str]) -> list[str]:
    return [cat for cat, pat in FORM_DATA.items() if any(re.search(pat, f.strip(), re.I) for f in fields)]


@lru_cache(maxsize=2048)
def is_public_host(host: str) -> bool:
    """False for private, loopback and unresolvable hosts, so a URL cannot reach the local network (SSRF)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (OSError, UnicodeError):
        return False
    return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


def normalise_url(url: str) -> str:
    url = (url or "").strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ScanError("Enter a normal web address such as https://example.com")
    if url.startswith(f"http://127.0.0.1:{DEMO_PORT}/"):
        return url
    if not is_public_host(p.hostname):
        raise ScanError(f"{p.hostname} was not found, or is a private address that Nigran will not open.")
    return url


# ------------------------------------------------------------------ the browser visit
_FIELDS_JS = """() => [...document.querySelectorAll('input,select,textarea')]
  .filter(e => !['hidden','submit','button','search','checkbox','radio'].includes(e.type))
  .flatMap(e => [e.name, e.id, e.placeholder, e.getAttribute('aria-label'),
                 ...[...(e.labels || [])].map(l => l.innerText), e.type === 'password' ? 'password' : '',
                 e.type === 'email' ? 'email' : ''])
  .filter(Boolean).map(s => s.slice(0, 80))"""
_LINKS_JS = """() => [...document.querySelectorAll('a[href]')].map(a => [a.href, (a.innerText || a.title || '').trim().slice(0, 80)])"""


def open_error(detail: str) -> str:
    """Say in plain words why a page did not open."""
    if "ERR_CERT" in detail or "ERR_SSL" in detail:
        return "This website has a problem with its security certificate, so it was not opened."
    if "ERR_INTERNET_DISCONNECTED" in detail or "ERR_NAME_NOT_RESOLVED" in detail:
        return "The website could not be found. Check the address and your internet connection."
    if "Timeout" in detail or "TIMED_OUT" in detail:
        return "This website took too long to answer. It may be slow or may block automated visits. Try again or try another site."
    return ("This website closed the connection, so it could not be checked. It may block automated visits. "
            "This does not mean it breaks any privacy rule. Try another site.")


def _launch(pw):
    errors = []
    for kw in ({"channel": "msedge"}, {"channel": "chrome"}, {}):  # installed browsers first, no download needed
        try:
            return pw.chromium.launch(headless=True, **kw)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e).splitlines()[0])
    raise ScanError("No browser available (Edge, Chrome or Playwright Chromium): " + errors[-1])


def _policy_text(context, links: list, base: str) -> tuple[str, str]:
    """Follow the site's own privacy link; fall back to the usual addresses. Returns (url, text)."""
    named = [u for u, txt in links if PRIVACY_LINK.search(txt) and u.startswith("http")]
    by_url = [u for u, _ in links if PRIVACY_LINK.search(urlparse(u).path) and u.startswith("http")]
    exact = re.compile(r"privacy[-_ ]*(policy|notice|statement)|^privacy$|privacypolicy|رازداری", re.I)
    links_first = [u for u, txt in links if u.startswith("http") and (exact.search(txt) or exact.search(urlparse(u).path))]
    named = links_first + named
    guesses = [urljoin(base, p) for p in ("/privacy-policy", "/privacy", "/pages/privacy-policy", "/policies/privacy-policy")]
    for url in list(dict.fromkeys(named + by_url))[:3] + guesses:
        page = context.new_page()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(1500)
            text = page.evaluate("() => document.body ? document.body.innerText : ''").strip()
            mentions = len(re.findall(r"privacy|personal (data|information)|رازداری|معلومات", text, re.I))
            if resp and resp.status < 400 and len(text) > 400 and mentions >= 3:
                return page.url, text[:60000]
        except Exception:  # noqa: BLE001 - a broken link simply means "not this one"
            pass
        finally:
            page.close()
    return "", ""


def _scan(url: str) -> dict:
    from playwright.sync_api import sync_playwright

    url = normalise_url(url)
    demo = url.startswith(f"http://127.0.0.1:{DEMO_PORT}/")
    hosts: dict[str, int] = {}
    t0 = time.perf_counter()

    def guard(route):
        p = urlparse(route.request.url)
        if p.scheme in ("data", "blob", "about"):
            return route.continue_()
        local = p.hostname == "127.0.0.1" and p.port == DEMO_PORT
        if demo:  # the demo works offline: outside calls are recorded, then dropped
            return route.continue_() if local else route.abort()
        return route.continue_() if is_public_host(p.hostname or "") else route.abort()

    def seen(request):
        host = urlparse(request.url).hostname
        if host:
            hosts[host] = hosts.get(host, 0) + 1

    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            ctx = browser.new_context(locale="en-US", viewport={"width": 1366, "height": 850})
            ctx.route("**/*", guard)
            page = ctx.new_page()
            page.on("request", seen)
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as e:  # noqa: BLE001
                raise ScanError(open_error(str(e))) from e
            if resp and resp.status >= 400:
                raise ScanError(f"The site answered with error {resp.status} (it may block automated visits).")
            page.wait_for_timeout(1500 if demo else SETTLE_MS)
            final = page.url
            first = site_of(urlparse(final).hostname or "")
            body = page.evaluate("() => document.body ? document.body.innerText : ''")
            fields = page.evaluate(_FIELDS_JS)
            links = page.evaluate(_LINKS_JS)
            cookies = ctx.cookies()
            contacted = dict(hosts)  # snapshot before the policy page adds its own traffic
            title = page.title()
            page.close()
            if re.search(r"just a moment|attention required|access denied|verify you are human", title, re.I):
                raise ScanError("The site blocks automated visits, so it could not be checked.")
            policy_url, policy = _policy_text(ctx, links, final)
        finally:
            browser.close()

    third = {h: n for h, n in contacted.items() if site_of(h) != first}
    trackers: dict[str, dict] = {}
    for host, n in third.items():
        info = match_tracker(host)
        if info:
            t = trackers.setdefault(info[0], {"company": info[0], "products": [], "purposes": [], "hosts": [], "requests": 0})
            for key, val in (("products", info[1]), ("purposes", info[2]), ("hosts", host)):
                if val not in t[key]:
                    t[key].append(val)
            t["requests"] += n
    return {
        "url": url, "final_url": final, "title": title, "site": first, "https": final.startswith("https://"),
        "scanned": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.perf_counter() - t0, 1),
        "third_party_hosts": sorted(third), "trackers": list(trackers.values()),
        "cookies": [{"name": c["name"], "domain": c["domain"], "tracking": bool(TRACKING_COOKIES.search(c["name"])),
                     "days": round((c["expires"] - time.time()) / 86400) if c["expires"] > 0 else 0} for c in cookies],
        "consent_banner": bool(CONSENT.search(body)), "form_data": form_categories(fields),
        "policy_url": policy_url, "policy_text": policy,
    }


def scan_website(url: str, timeout: int = 180) -> dict:
    """Scan in a separate process, so the browser never shares an event loop with Streamlit or MCP."""
    if url.startswith(f"http://127.0.0.1:{DEMO_PORT}/"):
        start_demo_site()
    try:
        done = subprocess.run([sys.executable, "-m", "nigran.website", url], cwd=config.ROOT, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"error": "The site took too long to load."}
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"error": "The scan failed: " + (done.stderr.strip().splitlines() or ["unknown error"])[-1][:300]}


# ------------------------------------------------------------------ built-in demo site
class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def start_demo_site() -> str:
    """Serve data/demo_site (a fictional clinic) on the loopback address. Safe to call repeatedly."""
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", DEMO_PORT)) == 0:
            return DEMO_URL
    handler = partial(_Quiet, directory=str(config.DATA / "demo_site"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", DEMO_PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True, name="demo-site").start()
    return DEMO_URL


if __name__ == "__main__":
    try:
        result = _scan(sys.argv[1])
    except ScanError as e:
        result = {"error": str(e)}
    except Exception as e:  # noqa: BLE001
        result = {"error": f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"}
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
