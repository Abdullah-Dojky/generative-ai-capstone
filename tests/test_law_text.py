"""The stored law text must be complete: no section and no sentence may be lost while parsing."""
import json
import re
from collections import Counter

import pytest
from bs4 import BeautifulSoup

from nigran import config
from nigran.regulations import checklists, fetchers


def words(text):
    return Counter(re.findall(r"[a-z]{2,}", text.lower()))


def stored(fw):
    return {p["ref"]: p["text"] for p in fetchers.load_processed(fw)}


def test_every_section_is_stored():
    assert list(stored("GDPR")) == [f"Art. {n}" for n in range(1, 100)]
    assert list(stored("PDPB")) == [f"Sec. {n}" for n in range(1, 60)]
    hipaa = stored("HIPAA")
    assert len(hipaa) == 101
    assert {f"§ 160.{n}" for n in range(201, 206)} <= set(hipaa)


@pytest.mark.parametrize("ref,last_point,phrase", [
    ("Art. 6", "(f)", "legitimate interests pursued by the controller"),
    ("Art. 14", "(g)", "from which source the personal data originate"),
    ("Art. 28", "(h)", "only on documented instructions from the controller"),
])
def test_articles_that_once_lost_text(ref, last_point, phrase):
    text = stored("GDPR")[ref]
    assert last_point in text and phrase in text


def test_article_28_has_all_ten_paragraphs():
    numbers = re.findall(r"(?m)^(\d+)\.", stored("GDPR")["Art. 28"])
    assert numbers == [str(n) for n in range(1, 11)]


def test_no_stored_section_stops_in_the_middle():
    for fw in ("GDPR", "HIPAA"):
        for ref, text in stored(fw).items():
            assert not text.rstrip().endswith((":", ",", ";")), f"{fw} {ref}"


def test_parser_reads_wrapped_lists_and_loose_paragraphs():
    html = """<h1><span class="dsgvo-title">T</span></h1><div class="entry-content"><ol>
    <li><sup>1</sup>The contract says:<ol><ol><li>point one;</li><li>point two.</li></ol>
    <p>Closing words.</p></ol></li></ol><li>Second paragraph.</li><div>Page menu</div></div>"""
    _, text = fetchers._gdpr_html_to_text(html)
    assert [l.strip() for l in text.splitlines()] == [
        "1. The contract says:", "(a) point one;", "(b) point two.", "Closing words.", "2. Second paragraph."]


def test_gdpr_matches_the_downloaded_pages_word_for_word():
    raw = config.REG_RAW / "gdpr"
    if not (raw / "art-99.html").exists():
        pytest.skip("raw pages are not downloaded on this computer")
    texts = stored("GDPR")
    for n in range(1, 100):
        body = BeautifulSoup((raw / f"art-{n}.html").read_text(encoding="utf-8"), "lxml").select_one(".entry-content")
        for extra in body.find_all("div", recursive=False) + body.select("sup"):
            extra.decompose()
        lost = words(body.get_text(" ")) - words(texts[f"Art. {n}"])
        assert not lost, f"Art. {n} lost {dict(lost)}"


def test_every_checklist_rule_points_to_stored_law():
    for rule in checklists.get_checklist(None, None):
        assert rule["ref"] in stored(rule["framework"]), rule["id"]


def test_an_old_index_is_rebuilt_even_if_the_manifest_looks_current(tmp_path, monkeypatch):
    """After a `git pull` the manifest is new but the local index is still old."""
    from nigran import kb as kb_module

    law = {"framework": "GDPR", "ref": "Art. 1", "title": "T", "text": "old text"}
    calls = []
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path / "chroma")
    monkeypatch.setattr(kb_module, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(kb_module.fetchers, "fetch_all", lambda refresh=False, frameworks=None: {"GDPR": [dict(law)]})
    monkeypatch.setattr(kb_module.llm, "embed", lambda texts, kind="doc": calls.append(texts) or [[1.0, 0.0]] * len(texts))
    base = kb_module.RegulationKB()
    build = lambda: base.build(frameworks=["GDPR"], progress=lambda *_: None)["GDPR"]["status"]
    assert build() == "indexed"
    assert build() == "unchanged"
    law["text"] = "new text"
    manifest = base.manifest()
    manifest["GDPR"]["hash"] = kb_module._hash([law])
    kb_module.MANIFEST.write_text(json.dumps(manifest), encoding="utf-8")
    assert build() == "indexed"
    assert len(calls) == 2
