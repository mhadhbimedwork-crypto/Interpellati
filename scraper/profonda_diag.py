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
    "https://www.mim.gov.it/web/lecco/interpelli-ricerca-supplenti",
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
        r["link"] = L[:60]
        r["testo"] = " ".join(sp.get_text(" ", strip=True).split())[:1500]
    out.append(r)
Path(S.ROOT / "data" / "profonda_diag.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
print("\n".join(f"{r['url']} robots={r['robots_ok']} err={r['errore']} len={r['lunghezza']}" for r in out))
