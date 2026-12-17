#!/usr/bin/env python3
"""Scansione profonda solo per B015 e B017, uno per uno: USR regionali, UST/ATP provinciali, tutti gli istituti
dell'elenco B015/B017 e i siti esterni che raccolgono interpelli.

Differenza rispetto alla scansione normale: qui si aprono anche gli avvisi e i PDF che NON dichiarano la classe nel
titolo («Interpello prot. 1234», «Avviso di disponibilita' ITP»), e si cerca B015/B017 nel testo del documento.
Bot dichiarato, robots.txt rispettato, TLS attivo, una richiesta alla volta per sito (motore di scrape.py).

Uso: python scraper/profonda_b.py <k> <n>   (parte k di n, in parallelo)
Esce: data/profonda_b/parte<k>.json (tutto: avvisi, siti letti, errori)."""
from __future__ import annotations
import json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape as S  # noqa: E402

ROOT = S.ROOT
OUT = ROOT / "data" / "profonda_b"
GIORNI = int(os.environ.get("GIORNI", "60"))
BUDGET = int(os.environ.get("BUDGET_S", "2100"))
THREADS = int(os.environ.get("THREADS", "12"))
CLASSI = ("B015", "B017")
RX = {c: S.class_rx(c) for c in CLASSI}
NOMI = {c: S.NOMI[c] for c in CLASSI}
SOTTO = re.compile(r"interpell|supplenz|albo|avvis|notizi|news|comunicat|circolar|bandi|reclutament|personale|docent|"
                   r"messa.a.disposiz|disponibilit|incarich|graduatori", re.I)
CANDIDATO = re.compile(r"interpell|supplenz|disponibilit|incaric|reclutament|individuazion|avviso|\bitp\b|"
                       r"insegnant\w*\s+tecnico|laborator", re.I)
DOC_EXT = (".pdf", ".doc", ".docx", ".odt", ".zip", ".p7m", ".rtf")

# USR regionali (sedi principali e pagine dedicate quando note). Un indirizzo non raggiungibile resta nel rapporto.
USR = [
    ("USR Piemonte", "Piemonte", "https://www.istruzionepiemonte.it/"),
    ("USR Piemonte – interpelli", "Piemonte", "https://www.istruzionepiemonte.it/interpelli/"),
    ("USR Lombardia", "Lombardia", "https://usr.istruzione.lombardia.gov.it/"),
    ("USR Veneto", "Veneto", "https://istruzioneveneto.gov.it/"),
    ("USR Emilia-Romagna", "Emilia-Romagna", "https://www.istruzioneer.gov.it/"),
    ("USR Liguria", "Liguria", "https://www.istruzioneliguria.gov.it/"),
    ("USR Toscana", "Toscana", "https://www.toscana.istruzione.it/"),
    ("USR Umbria", "Umbria", "https://www.istruzione.umbria.it/"),
    ("USR Marche", "Marche", "https://www.marche.istruzione.it/"),
    ("USR Lazio", "Lazio", "https://www.usrlazio.it/"),
    ("USR Abruzzo", "Abruzzo", "https://www.usr.abruzzo.it/"),
    ("USR Molise", "Molise", "https://www.istruzionemolise.it/"),
    ("USR Campania", "Campania", "https://www.campania.istruzione.it/"),
    ("USR Puglia", "Puglia", "https://www.pugliausr.gov.it/"),
    ("USR Basilicata", "Basilicata", "https://www.istruzionebasilicata.it/"),
    ("USR Calabria", "Calabria", "https://www.istruzione.calabria.it/"),
    ("USR Sicilia", "Sicilia", "https://www.usr.sicilia.it/"),
    ("USR Sicilia – interpelli nazionali", "Sicilia", "https://www.usr.sicilia.it/index.php/category/interpelli-nazionali/"),
    ("USR Sardegna", "Sardegna", "https://www.sardegna.istruzione.it/"),
    ("USR Sardegna (MIM)", "Sardegna", "https://www.mim.gov.it/web/usr-sardegna"),
    ("USR Friuli Venezia Giulia", "Friuli Venezia Giulia", "https://www.usrfvg.gov.it/"),
    ("Sovrintendenza Valle d'Aosta", "Valle d'Aosta", "https://www.scuole.vda.it/"),
    ("USR Marche – interpelli nazionali (MIM)", "Marche", "https://www.mim.gov.it/web/miur-usr-marche/interpelli-nazionali"),
]
# sedi degli USR sul portale del Ministero (alcune regioni sono gia' migrate)
for _r in ("lombardia", "piemonte", "veneto", "liguria", "toscana", "umbria", "lazio", "abruzzo", "molise", "campania",
           "puglia", "basilicata", "calabria", "sicilia", "sardegna", "emilia-romagna", "friuli-venezia-giulia", "marche"):
    _reg = {"emilia-romagna": "Emilia-Romagna", "friuli-venezia-giulia": "Friuli Venezia Giulia"}.get(_r, _r.title())
    USR.append((f"USR {_reg} (MIM)", _reg, f"https://www.mim.gov.it/web/usr-{_r}"))
ESTERNI = [
    ("InterpelloWeb", "https://interpelloweb.it/interpelli-supplenze/"),
    ("Orizzonte Scuola – interpelli", "https://www.orizzontescuola.it/tag/interpelli/"),
    ("Docenti.it – interpelli", "https://www.docenti.it/interpelli.html"),
]


def slug_prov(nome: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", "-", t).strip("-")


ARTICOLO = re.compile(r"/-/|/20\d\d/\d\d/|/circolar|/notizi|/news/|/avvis|/documenti/|/pagine/|/interpell", re.I)


def b_in(text: str) -> list[str]:
    return [c for c in CLASSI if RX[c].search(text) or NOMI[c].search(text)]


def evidenza(text: str) -> str:
    for c in CLASSI:
        m = RX[c].search(text) or NOMI[c].search(text)
        if m:
            return text[max(0, m.start() - 160): m.end() + 220]
    return ""


def stesso_sito(a: str, b: str) -> bool:
    ha, hb = urlparse(a).netloc.lower().removeprefix("www."), urlparse(b).netloc.lower().removeprefix("www.")
    return ha == hb


def e_doc(u: str) -> bool:
    return u.lower().split("?")[0].endswith(DOC_EXT)


def data_da(*testi: str) -> date | None:
    for t in testi:
        d = S.find_date(t or "")
        if d and d <= date.today() + timedelta(days=1):
            return d
    return None


class Lettore:
    def __init__(self, f: S.Fetcher, since: date):
        self.f, self.since = f, since
        self.lock = threading.Lock()

    def avviso(self, it: dict, testo: str, sito: dict) -> dict:
        cls = b_in(testo) or it["classi"]
        out = {**it, "classi": cls, "evidenza": " ".join(evidenza(testo).split())[:380]}
        low = testo.lower()
        out["interno"] = bool(S.INTERNI_RX.search(low))
        out["nonInterpello"] = bool(S.NON_INTERPELLO_RX.search(low[:1500]))
        sc, ora = S.find_deadline(testo)
        if sc:
            out["scadenza"] = sc
            if ora:
                out["oraScadenza"] = ora
        if not out.get("pubblicato"):
            d = data_da(testo[:700])
            if d:
                out["pubblicato"] = d.isoformat()
                out["dataDa"] = "testo dell'avviso"
        return out

    def sito(self, s: dict, max_sotto: int, max_doc: int, t_fine: float) -> dict:
        f = self.f
        rep = {"nome": s["nome"], "url": s["url"], "tipo": s["tipo"], "regione": s.get("regione"), "ok": False,
               "pagine": 0, "documenti_aperti": 0, "avvisi": []}
        prima = f.pages
        html = f.get(s["url"])
        if not html:
            rep["errore"] = f.errs.get(s["url"], "robots.txt o non raggiungibile")
            return rep
        rep["ok"] = True
        pagine = [(s["url"], html)]
        soup = BeautifulSoup(html, "html.parser")
        sub = []
        for a in soup.find_all("a", href=True):
            h = urljoin(s["url"], a["href"]).split("#")[0]
            t = " ".join(a.get_text(" ", strip=True).split())
            if h == s["url"] or h in sub or e_doc(h) or not stesso_sito(h, s["url"]) or not h.startswith("http"):
                continue
            if SOTTO.search(t) or SOTTO.search(urlparse(h).path):
                sub.append(h)
        # prima le pagine con "interpell"/"supplenz" nel nome
        sub.sort(key=lambda u: 0 if re.search(r"interpell|supplenz", u, re.I) else 1)
        for h in sub[:max_sotto]:
            if time.time() > t_fine:
                break
            h2 = f.get(h)
            if h2:
                pagine.append((h, h2))
        diretti, da_aprire, visti = [], [], set()
        for url, h in pagine:
            sp = BeautifulSoup(h, "html.parser")
            for a in sp.find_all("a", href=True):
                txt = " ".join(a.get_text(" ", strip=True).split())
                href = urljoin(url, a["href"]).split("#")[0]
                if href in visti or not href.startswith("http"):
                    continue
                ctx = S.block_of(a)
                ctx = ctx if len(ctx) < 400 else ""
                hay = f"{txt} {href} {ctx}"
                d = data_da(href, txt, ctx)
                if d and d < self.since:
                    continue
                b = b_in(hay)
                if b:
                    visti.add(href)
                    diretti.append({"classi": b, "scuola": (txt or ctx)[:160], "link": href, "pagina": url,
                                    "pubblicato": d.isoformat() if d else ""})
                    continue
                altre = S.classes_in(f"{txt} {href}", True)
                if altre:
                    continue  # avviso di un'altra classe dichiarata nel titolo
                pagina_interpelli = bool(re.search(r"interpell|supplent|supplenz", url, re.I))
                articolo = stesso_sito(href, url) and ARTICOLO.search(urlparse(href).path) and len(txt) >= 6 and not S.NAV_RX.search(txt)
                if (CANDIDATO.search(f"{txt} {href}") and (S.INTERPELLO_RE.search(hay) or e_doc(href))) or (pagina_interpelli and articolo):
                    visti.add(href)
                    da_aprire.append({"classi": [], "scuola": (txt or ctx)[:160], "link": href, "pagina": url,
                                      "pubblicato": d.isoformat() if d else ""})
        # si aprono prima gli avvisi datati di recente, poi quelli senza data
        da_aprire.sort(key=lambda i: (0 if i["pubblicato"] else 1, i["pubblicato"]), reverse=False)
        da_aprire.sort(key=lambda i: i["pubblicato"] or "0", reverse=True)
        trovati = []
        for it in diretti:
            testo = ""
            if time.time() < t_fine:
                testo = S.doc_text(f, it["link"]) or ""
                rep["documenti_aperti"] += 1
            trovati.append(self.avviso(it, f"{it['scuola']} {testo}", s))
        for it in da_aprire[:max_doc]:
            if time.time() > t_fine:
                break
            testo = S.doc_text(f, it["link"]) or ""
            rep["documenti_aperti"] += 1
            if testo and b_in(testo):
                trovati.append(self.avviso(it, testo, s))
                continue
            # articolo HTML che parla di interpello ma la classe e' nel PDF allegato: si apre al massimo 2 allegati
            if testo and not e_doc(it["link"]) and S.INTERPELLO_RE.search(testo):
                pag = f.get(it["link"])
                allegati = []
                if pag:
                    for a in BeautifulSoup(pag, "html.parser").find_all("a", href=True):
                        u = urljoin(it["link"], a["href"]).split("#")[0]
                        if e_doc(u) and u not in allegati:
                            allegati.append(u)
                for u in allegati[:2]:
                    t2 = S.doc_text(f, u) or ""
                    rep["documenti_aperti"] += 1
                    if b_in(t2):
                        trovati.append(self.avviso({**it, "allegato": u}, f"{testo} {t2}", s))
                        break
        for t in trovati:
            t["fonte"] = s["nome"]
            t["tipoFonte"] = s["tipo"]
            if s.get("codice"):
                t["codiceScuola"] = s["codice"]
                t["comune"] = s.get("comune")
            p = S.provincia_scuola(f"{t['scuola']} {t.get('evidenza', '')}") or s.get("provincia")
            if not p and s.get("codice"):
                p = S.SIGLA.get(s["codice"][:2])
            if p and p in S.PROVINCE:
                t["provincia"], t["regione"] = S.PROVINCE[p]
            elif s.get("regione"):
                t["regione"] = s["regione"]
        rep["avvisi"] = trovati
        rep["pagine"] = f.pages - prima
        return rep


def elenco_siti() -> list[dict]:
    siti = [{"nome": n, "regione": r, "url": u, "tipo": "USR"} for n, r, u in USR]
    uff = json.loads(S.SOURCES.read_text("utf-8"))["uffici"]
    for p in ("uffici_elenco.json", "uffici_scoperti.json"):
        try:
            uff += json.loads((ROOT / "data" / p).read_text("utf-8"))
        except (OSError, ValueError):
            pass
    for u in uff:
        if u["url"].endswith(("/feed/", "/feed")) or "t.me/" in u["url"]:
            continue  # i feed e Telegram li legge gia' la scansione normale
        tipo = "esterno" if any(x in u["url"] for x in ("orizzontescuola", "interpelloweb")) else "UST"
        siti.append({"nome": u.get("nome") or u["url"], "regione": u.get("regione"), "provincia": u.get("provincia"),
                     "url": u["url"], "tipo": tipo})
    siti += [{"nome": n, "url": u, "tipo": "esterno"} for n, u in ESTERNI]
    # uffici territoriali passati sul portale del Ministero (mim.gov.it/web/<provincia>): titoli = nome della scuola,
    # la classe e' nel sottotitolo o nel PDF. Indirizzi inesistenti costano una richiesta e restano nel rapporto.
    for prov, (sig, reg) in S.PROVINCE.items():
        b = f"https://www.mim.gov.it/web/{slug_prov(prov)}"
        for suf in ("/interpelli-ricerca-supplenti", "/interpelli", "/interpelli-docenti"):
            siti.append({"nome": f"UST {prov} (portale MIM)", "regione": reg, "provincia": prov, "url": b + suf, "tipo": "UST"})
    try:
        sc = json.loads((ROOT / "data" / "scuole" / "prioritaB_elenco.json").read_text("utf-8"))["scuole"]
    except (OSError, ValueError):
        sc = {}
    for cod, v in sc.items():
        if v.get("sito"):
            siti.append({"nome": v.get("nome") or cod, "url": v["sito"], "tipo": "scuola", "codice": cod,
                         "comune": v.get("comune")})
    unici, visti = [], set()
    for s in siti:
        k = s["url"].rstrip("/").lower()
        if k not in visti:
            visti.add(k)
            unici.append(s)
    return unici


def aggregatore(f: S.Fetcher, since: date) -> list[dict]:
    """scuolainterpelli.it: una pagina al giorno con tutti gli interpelli segnalati; si tiene solo B015/B017.
    Diversamente dalla scansione normale, si tengono anche le righe senza link proprio: il link diventa il pulsante
    «Visualizza interpelli» della stessa provincia oppure la pagina del giorno."""
    out = []
    d = date.today()
    while d >= since:
        url = f"https://www.scuolainterpelli.it/interpelli-scuola-{d.day}-{S.MESI[d.month - 1]}-{d.year}/"
        html = f.get(url)
        d -= timedelta(days=1)
        if not html:
            continue
        main = BeautifulSoup(html, "html.parser")
        main = main.find("article") or main.find("main") or main
        for blk in main.find_all(["li", "tr", "p"]):
            testo = " ".join(blk.get_text(" ", strip=True).split())
            b = b_in(testo)
            if not b:
                continue
            testa = blk.find_previous(["h3", "h4"])
            reg = blk.find_previous("h2")
            prov = S.find_province(testo) or (S.find_province(testa.get_text(" ", strip=True)) if testa else None)
            links = [urljoin(url, a["href"]) for a in blk.find_all("a", href=True) if "scuolainterpelli.it" not in a["href"]]
            if not links:
                nx = blk.find_next("a", href=True, string=re.compile("visualizza", re.I))
                if nx and "scuolainterpelli.it" not in nx["href"]:
                    links = [urljoin(url, nx["href"])]
            it = {"classi": b, "scuola": testo[:180], "pubblicato": (d + timedelta(days=1)).isoformat(),
                  "link": links[0] if links else url, "fonte": "scuolainterpelli.it", "tipoFonte": "esterno",
                  "evidenza": testo[:380]}
            sc = re.findall(r"20\d\d-\d\d-\d\d", testo)
            if len(sc) >= 2:
                it["scadenza"] = sc[-1]
            if prov and prov in S.PROVINCE:
                it["provincia"], it["regione"] = S.PROVINCE[prov]
            elif reg:
                it["regione"] = reg.get_text(" ", strip=True).replace("Interpelli", "").strip().title()
            it["interno"] = bool(re.search(r"\binterna\b", testo, re.I)) and "esterna" not in testo.lower()
            out.append(it)
    return out


def main() -> int:
    k, n = int(sys.argv[1]), int(sys.argv[2])
    OUT.mkdir(parents=True, exist_ok=True)
    since = date.today() - timedelta(days=GIORNI)
    siti = elenco_siti()
    # USR e uffici prima, poi le scuole; ogni parte prende un sito ogni n
    siti.sort(key=lambda s: ({"USR": 0, "UST": 1, "esterno": 2, "scuola": 3}[s["tipo"]], s["url"]))
    mie = siti[k::n]
    f = S.Fetcher()
    L = Lettore(f, since)
    t0 = time.time()
    t_fine = t0 + BUDGET
    risultato = {"parte": k, "di": n, "dal": since.isoformat(), "siti": [], "aggregatore": []}
    out_p = OUT / f"parte{k}.json"

    def salva(nota: str = ""):
        risultato["aggiornato"] = datetime.now(S.TZ).isoformat(timespec="seconds")
        risultato["nota"] = nota
        out_p.write_text(json.dumps(risultato, ensure_ascii=False, indent=0) + "\n", "utf-8")

    def emergenza():
        salva("tempo massimo: salvato quanto letto")
        os._exit(0)
    threading.Timer(BUDGET + 300, emergenza).start()

    with ThreadPoolExecutor(THREADS) as ex:
        fut = {ex.submit(L.sito, s, 14 if s["tipo"] != "scuola" else 8, 40 if s["tipo"] != "scuola" else 12, t_fine): s for s in mie}
        for i, fu in enumerate(as_completed(fut)):
            s = fut[fu]
            try:
                risultato["siti"].append(fu.result())
            except Exception as e:  # noqa: BLE001  un sito con HTML strano non ferma gli altri
                risultato["siti"].append({"nome": s["nome"], "url": s["url"], "tipo": s["tipo"], "ok": False,
                                          "errore": type(e).__name__, "avvisi": []})
            if i % 25 == 0:
                salva()
    if k == 0:
        try:
            risultato["aggregatore"] = aggregatore(f, since)
        except Exception as e:  # noqa: BLE001
            risultato["aggregatore_errore"] = type(e).__name__
    salva()
    av = sum(len(s["avvisi"]) for s in risultato["siti"]) + len(risultato["aggregatore"])
    print(f"parte {k}/{n}: siti {len(mie)} (ok {sum(1 for s in risultato['siti'] if s.get('ok'))}) · avvisi B015/B017 {av} · {int(time.time()-t0)}s")
    os._exit(0)


if __name__ == "__main__":
    main()
