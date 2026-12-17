#!/usr/bin/env python3
"""Diagnosi rapida di alcune pagine chiave per la scansione profonda B015/B017: robots, stato, link trovati."""
import json, sys
from pathlib import Path
from urllib.parse import urljoin
from bs4 import BeautifulSoup
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape as S  # noqa: E402
import profonda_b as P  # noqa: E402

URLS = sys.argv[1:] or [
    "https://www.mim.gov.it/web/lodi/interpelli-ricerca-supplenti",
    "https://www.mim.gov.it/web/lodi/interpelli-ricerca-supplenti?p_p_id=1_WAR_miurmulticategoriesnavigator100SNAPSHOT",
    "https://www.mim.gov.it/web/sondrio/interpelli-ricerca-supplenti",
    "https://www.mim.gov.it/web/como/interpelli-ricerca-supplenti",
    "https://www.mim.gov.it/web/lodi/-/i-i-s-a-volta-lodi-12",
    "https://www.scuolainterpelli.it/interpelli-scuola-16-novembre-2026/",
    "https://www.scuolainterpelli.it/interpelli-scuola-17-dicembre-2026/",
    "https://venezia.istruzioneveneto.gov.it/interpelli-supplenze/",
    "https://fe.istruzioneer.gov.it/category/interpelli-docenti/",
    "https://fe.istruzioneer.gov.it/",
    "https://www.istruzionechietipescara.it/",
]
f = S.Fetcher()
out = []
for u in URLS:
    ok = f.allowed(u)
    h = f.get(u) if ok else None
    r = {"url": u, "robots_ok": ok, "errore": f.errs.get(u), "lunghezza": len(h or "")}
    if h:
        sp = BeautifulSoup(h, "html.parser")
        r["titolo"] = sp.title.get_text(strip=True) if sp.title else ""
        L = []
        for a in sp.find_all("a", href=True):
            t = " ".join(a.get_text(" ", strip=True).split())
            ctx = S.block_of(a)
            if P.b_in(t + " " + a["href"] + " " + ctx) or "interpell" in (t + a["href"]).lower() or "/-/" in a["href"]:
                L.append({"t": t[:90], "h": urljoin(u, a["href"])[:160], "ctx": ctx[:160]})
        from datetime import date, timedelta
        try:
            trovati = S.scan_html(f, {"nome": "diagnosi", "url": u}, date.today() - timedelta(days=60), h, undated=True)
            r["lettore_trovati"] = len(trovati)
            r["lettore_esempi"] = [{"classi": t["classi"], "pubblicato": t["pubblicato"], "scuola": t["scuola"][:80], "link": t["link"][:120]} for t in trovati[:8]]
        except Exception as e:  # noqa: BLE001
            r["lettore_errore"] = f"{type(e).__name__}: {e}"[:200]
        r["link"] = [l for l in L if "/-/" in l["h"] or "B01" in l["ctx"]][:60] or L[:60]
        import re as _re
        txt = sp.get_text(" ", strip=True)
        r["intorno"] = [txt[max(0, m.start()-200): m.end()+200] for m in _re.finditer(r"B0?1[57]\b|Classe di concorso", txt)][:12]
        r["tag_b"] = []
        for el in sp.find_all(string=_re.compile(r"B01[57]")):
            par = [p.name + ("." + ".".join(p.get("class", [])) if p.get("class") else "") for p in list(el.parents)[:5]]
            r["tag_b"].append({"testo": str(el)[:120], "genitori": par})
        r["tag_b"] = r["tag_b"][:10]
        r["testo"] = " ".join(sp.get_text(" ", strip=True).split())[:1500]
    out.append(r)
Path(S.ROOT / "data" / "profonda_diag.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
print("\n".join(f"{r['url']} robots={r['robots_ok']} err={r['errore']} len={r['lunghezza']} lettore={r.get('lettore_trovati')}" for r in out))
