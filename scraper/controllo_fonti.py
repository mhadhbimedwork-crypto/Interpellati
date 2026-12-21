#!/usr/bin/env python3
"""Controllo continuo delle fonti: capisce da solo se un sito ha cambiato formato, se blocca il bot o se una fonte
e' diventata muta, e prepara la diagnosi per la riparazione.

1. Canarini (scraper/canarini.json): pagine campione lette dal vivo con lo stesso codice della scansione. Se la pagina
   arriva ma il lettore estrae meno avvisi del minimo, il formato e' cambiato: si salva in data/diagnosi_fonti/ la
   struttura della pagina (tag, classi CSS, righe con codici di classe) per correggere il lettore senza rete.
2. Fonti mute: per ogni fonte, avvisi trovati per giorno (data/interpelli.json). Una fonte attiva che tace da giorni.
3. Uffici: stato per ufficio (data/scuole/uffici*_stato.json) con storico giornaliero: pagina letta ma 0 link utili
   per piu' giorni (formato?) e nuovi blocchi (robots, 403, 429/509, certificato, dominio).
4. Scuole: quota di siti letti per area, in calo.
Bot dichiarato e robots.txt rispettati: un divieto non si aggira, si segnala e si cerca la stessa informazione altrove.
Esce: data/controllo_fonti.json (allarmi + stato) e data/controllo_fonti_storia.json."""
from __future__ import annotations
import json, re, sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape as S  # noqa: E402
import uffici as U  # noqa: E402

ROOT = S.ROOT
D = ROOT / "data"
OUT = D / "controllo_fonti.json"
STORIA = D / "controllo_fonti_storia.json"
DIAG = D / "diagnosi_fonti"
OGGI = date.today()
BLOCCO_RX = re.compile(r"robots|HTTP 40[13]|HTTP 429|HTTP 509|SSLError|NameResolution|ConnectTimeout|ConnectionError", re.I)


def tipo_errore(e: str | None) -> str | None:
    if not e:
        return None
    for k, rx in (("robots", r"robots"), ("vietato 403", r"40[13]"), ("troppe richieste", r"429|509"),
                  ("certificato", r"SSL"), ("dominio", r"NameResolution|getaddrinfo"),
                  ("non risponde", r"Timeout|ConnectionError"), ("pagina sparita 404", r"404")):
        if re.search(rx, e, re.I):
            return k
    return "altro"


def struttura(html: str) -> dict:
    """Riassunto della pagina per correggere il lettore senza scaricarla di nuovo."""
    sp = BeautifulSoup(html, "html.parser")
    tag = Counter(t.name for t in sp.find_all(True))
    classi = Counter(c for t in sp.find_all(True) for c in (t.get("class") or []))
    righe = []
    for el in sp.find_all(string=S.CODE_RE):
        par = [p.name + ("." + ".".join(p.get("class", [])[:2]) if p.get("class") else "") for p in list(el.parents)[:5]]
        righe.append({"testo": " ".join(str(el).split())[:160], "genitori": par,
                      "link_vicino": (el.find_parent("a") or el.parent.find("a") or {}).get("href") if el.parent else None})
    testo = " ".join(sp.get_text(" ", strip=True).split())
    return {"titolo": sp.title.get_text(strip=True) if sp.title else "", "lunghezza": len(html),
            "tag": dict(tag.most_common(15)), "classi_css": dict(classi.most_common(25)), "righe_con_codici": righe[:25],
            "link": len(sp.find_all("a", href=True)), "testo_inizio": testo[:1200],
            "parole_interpello": len(re.findall(r"interpell", testo, re.I))}


def pagina_ferma(html: str) -> str | None:
    """Data di «aggiornamento» dichiarata nella pagina, se piu' vecchia di 30 giorni (l'ufficio ha smesso di usarla)."""
    testo = " ".join(BeautifulSoup(html, "html.parser").get_text(" ", strip=True).split())
    date_agg = []
    for m in re.finditer(r"aggiornament\w*.{0,60}?(\d{1,2})[./-](\d{1,2})[./-](20\d\d)", testo, re.I):
        try:
            date_agg.append(date(int(m[3]), int(m[2]), int(m[1])))
        except ValueError:
            pass
    if date_agg and max(date_agg) < OGGI - timedelta(days=30):
        return max(date_agg).isoformat()
    return None


def canarini(f: S.Fetcher) -> list[dict]:
    out = []
    for c in json.loads((Path(__file__).parent / "canarini.json").read_text("utf-8")):
        r = {"nome": c["nome"], "min": c["min"]}
        try:
            if c["tipo"] == "aggregatore":
                n, url, html = 0, None, None
                for d in (OGGI - timedelta(days=i) for i in range(10)):  # fine settimana e ponti: pagine del giorno assenti
                    u = f"https://www.scuolainterpelli.it/interpelli-scuola-{d.day}-{S.MESI[d.month - 1]}-{d.year}/"
                    h = f.get(u)
                    if h:
                        k = sum(1 for x in S.righe_aggregatore(h, u) if S.classes_in(x["testo"], True))
                        if k > n or html is None:
                            n, url, html = k, u, h
                    if n >= c["min"]:
                        break
            else:
                url = c["url"]
                if not f.allowed(url):
                    r.update(esito="bloccato", motivo="robots.txt vieta il bot", trovati=0, url=url)
                    out.append(r)
                    continue
                html = f.get(url)
                since = OGGI - timedelta(days=c.get("giorni", 30))
                src = {"nome": c["nome"], "url": url, "provincia": c.get("provincia"), "_prov": c.get("provincia")}
                if not html:
                    n = 0
                elif c["tipo"] == "rss":
                    n = len(U.da_rss(html, src, since))
                elif c["tipo"] == "interpelloweb":
                    n = len(U.da_interpelloweb(html, src, since))
                else:
                    n = len(S.scan_html(f, src, since, html, undated=True))
            r["url"], r["trovati"] = url, n
            if not html:
                err = f.errs.get(url or "", "nessuna risposta")
                r["esito"], r["motivo"] = ("bloccato" if BLOCCO_RX.search(err) else "irraggiungibile"), err
            elif n < c["min"] and pagina_ferma(html):
                r["esito"], r["motivo"] = "pagina non aggiornata dall'ufficio", f"ultimo aggiornamento dichiarato {pagina_ferma(html)}: l'ufficio pubblica altrove"
            elif n < c["min"]:
                r["esito"], r["motivo"] = "formato cambiato?", f"pagina letta ({len(html)} byte) ma solo {n} avvisi (minimo {c['min']})"
                DIAG.mkdir(parents=True, exist_ok=True)
                nome = re.sub(r"[^a-z0-9]+", "_", c["nome"].lower()).strip("_")[:50]
                (DIAG / f"{nome}.json").write_text(json.dumps({"canarino": c, "url": url, "quando": OGGI.isoformat(),
                                                               "struttura": struttura(html)}, ensure_ascii=False, indent=1) + "\n", "utf-8")
            else:
                r["esito"] = "ok"
        except Exception as e:  # noqa: BLE001  un canarino rotto e' esso stesso un allarme
            r["esito"], r["motivo"] = "errore del lettore", f"{type(e).__name__}: {str(e)[:160]}"
        out.append(r)
    return out


def chiave_fonte(fonte: str) -> str:
    if "scuolainterpelli" in fonte:
        return "scuolainterpelli.it"
    if fonte.startswith("Sito scuola"):
        return "Siti delle scuole"
    return re.sub(r"\s*\((?:home|RSS|segnalato.*)\)\s*$", "", fonte).strip()[:60]


def fonti_mute(storia: dict) -> list[dict]:
    """Memoria lunga (90 giorni, in storia) degli avvisi trovati per fonte e per giorno: una fonte che e' stata attiva
    e ora tace viene segnalata anche se i suoi avvisi vecchi sono gia' usciti dall'app."""
    try:
        L = json.loads((D / "interpelli.json").read_text("utf-8"))["interpelli"]
    except (OSError, ValueError, KeyError):
        return [{"fonte": "data/interpelli.json", "motivo": "non leggibile"}]
    mem = storia.setdefault("fonti", {})
    oggi_conta = defaultdict(Counter)
    for x in L:
        t = (x.get("trovato") or "")[:10]
        if t:
            oggi_conta[chiave_fonte(x.get("fonte") or "")][t] += 1
    for fonte, cnt in oggi_conta.items():
        h = mem.setdefault(fonte, {})
        for d, v in cnt.items():
            h[d] = max(h.get(d, 0), v)
    limite90 = (OGGI - timedelta(days=90)).isoformat()
    for fonte in list(mem):
        mem[fonte] = {d: v for d, v in mem[fonte].items() if d >= limite90}
        if not mem[fonte]:
            mem.pop(fonte)
    out = []
    r3 = (OGGI - timedelta(days=3)).isoformat()
    for fonte, h in mem.items():
        recenti = sum(v for d, v in h.items() if r3 <= d <= OGGI.isoformat())
        # miglior media su 14 giorni negli ultimi 90 (esclusi gli ultimi 3)
        meglio = 0.0
        for k in range(3, 90, 7):
            fine = (OGGI - timedelta(days=k)).isoformat()
            ini = (OGGI - timedelta(days=k + 14)).isoformat()
            meglio = max(meglio, sum(v for d, v in h.items() if ini <= d < fine) / 14)
        if meglio >= 1.5 and recenti == 0:
            ultimo = max(h)
            out.append({"fonte": fonte, "media_quando_attiva": round(meglio, 1), "ultimo_avviso": ultimo,
                        "motivo": f"quando funzionava dava {meglio:.1f} avvisi al giorno; nessuno dal {ultimo}"})
    tot = sum(v for h in mem.values() for d, v in h.items() if d >= (OGGI - timedelta(days=1)).isoformat())
    if OGGI.weekday() < 5 and tot == 0:
        out.append({"fonte": "TUTTE", "motivo": "nessun avviso nuovo nelle ultime 24-48 ore in un giorno feriale"})
    return out


def uffici_e_scuole(storia: dict) -> tuple[list[dict], dict]:
    oggi = OGGI.isoformat()
    giorno = storia.setdefault("uffici", {})
    allarmi, riepilogo = [], Counter()
    for p in sorted((D / "scuole").glob("uffici*_stato.json")):
        try:
            st = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        for url, v in st.items():
            h = giorno.setdefault(url, {})
            h[oggi] = {"g": v.get("grezzi", 0), "e": tipo_errore(v.get("errore"))}
            for d in sorted(h)[:-30]:
                h.pop(d)
            giorni = sorted(h)
            ult = [h[d] for d in giorni[-3:]]
            prima = [h[d] for d in giorni[:-3]]
            e = h[oggi]["e"]
            if e:
                riepilogo[e] += 1
            # nuovo blocco: errore negli ultimi 2 giorni, nessun errore nei giorni prima
            if len(giorni) >= 3 and e and all(x["e"] == e for x in ult[-2:]) and prima and not any(x["e"] for x in prima):
                allarmi.append({"tipo": "nuovo blocco", "url": url, "provincia": v.get("provincia"), "motivo": e,
                                "da": giorni[-2]})
            # formato: letta senza errori ma nessun link utile da 3 giorni, prima ne dava
            if len(ult) == 3 and all(x["g"] == 0 and not x["e"] for x in ult) and any(x["g"] > 0 for x in prima):
                allarmi.append({"tipo": "formato cambiato?", "url": url, "provincia": v.get("provincia"),
                                "motivo": "pagina letta ma nessun link di interpello da 3 giorni; prima ne aveva"})
    scuole = storia.setdefault("scuole", {})
    for p in sorted((D / "scuole").glob("*_report.json")):
        try:
            r = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        tot = r.get("siti_letti_ok", 0) + r.get("siti_con_errore", 0)
        if not tot:
            continue
        quota = round(100 * r.get("siti_letti_ok", 0) / tot, 1)
        h = scuole.setdefault(p.stem, {})
        h[oggi] = quota
        for d in sorted(h)[:-30]:
            h.pop(d)
        prec = [h[d] for d in sorted(h)[:-1]][-7:]
        if prec and quota < max(prec) - 5:
            allarmi.append({"tipo": "siti scuole in calo", "area": p.stem, "motivo": f"letti {quota}% (prima fino a {max(prec)}%)"})
    return allarmi, dict(riepilogo)


def main() -> int:
    try:
        storia = json.loads(STORIA.read_text("utf-8"))
    except (OSError, ValueError):
        storia = {}
    f = S.Fetcher()
    can = canarini(f)
    mute = fonti_mute(storia)
    uff, blocchi = uffici_e_scuole(storia)
    allarmi = []
    for c in can:
        if c.get("esito") != "ok":
            allarmi.append({"gravita": "allarme" if c["esito"] in ("formato cambiato?", "errore del lettore") else
                            ("info" if c["esito"].startswith("pagina non aggiornata") else "attenzione"),
                            "tipo": f"canarino: {c['esito']}", "fonte": c["nome"], "motivo": c.get("motivo"), "url": c.get("url")})
    # province i cui uffici vietano il bot nel robots.txt: tacere e' atteso, si rispetta (non e' un guasto da riparare)
    vietate = set()
    for p in (D / "scuole").glob("uffici*_stato.json"):
        try:
            for v in json.loads(p.read_text("utf-8")).values():
                if "robots" in (v.get("errore") or "") and v.get("provincia"):
                    vietate.add(v["provincia"].lower())
        except (OSError, ValueError):
            pass
    for m in mute:
        if any(pr in m["fonte"].lower() for pr in vietate):
            allarmi.append({"gravita": "info", "tipo": "fonte muta per robots.txt", **m,
                            "motivo": m["motivo"] + " · il sito vieta il bot: si rispetta, coperta da aggregatore e altri uffici"})
            continue
        allarmi.append({"gravita": "allarme" if m["fonte"] in ("TUTTE", "scuolainterpelli.it", "Siti delle scuole") else "attenzione",
                        "tipo": "fonte muta", **m})
    for a in uff:
        allarmi.append({"gravita": "attenzione", **a})
    rap = {"aggiornato": datetime.now(S.TZ).isoformat(timespec="seconds"),
           "stato": "allarme" if any(a["gravita"] == "allarme" for a in allarmi) else ("attenzione" if any(a["gravita"] == "attenzione" for a in allarmi) else "ok"),
           "canarini": can, "allarmi": allarmi, "blocchi_uffici_oggi": blocchi,
           "come_riparare": "Formato cambiato: leggere data/diagnosi_fonti/<fonte>.json (struttura della pagina) e correggere "
                            "il lettore in scraper/ (scrape.py, uffici.py, profonda_b.py), poi provare con il workflow "
                            "'Diagnosi scansione profonda' passando l'indirizzo. Blocchi: robots/403 si rispettano e la fonte "
                            "si sostituisce (ufficio provinciale, aggregatore); 429/509 si rallenta; certificato/dominio si "
                            "cerca l'indirizzo nuovo (Indice PA, Scuola in Chiaro)."}
    OUT.write_text(json.dumps(rap, ensure_ascii=False, indent=1) + "\n", "utf-8")
    STORIA.write_text(json.dumps(storia, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    print(f"fonti: {rap['stato']} · canarini ok {sum(1 for c in can if c.get('esito') == 'ok')}/{len(can)} · allarmi {len(allarmi)}")
    for a in allarmi[:15]:
        print("  -", a["gravita"], a["tipo"], a.get("fonte") or a.get("url") or a.get("area"), "·", a.get("motivo"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
