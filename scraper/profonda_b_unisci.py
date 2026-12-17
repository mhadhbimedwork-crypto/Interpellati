#!/usr/bin/env python3
"""Unisce le parti della scansione profonda B015/B017 in un rapporto unico:
data/profonda_b015_b017.json (tutto), data/profonda_b015_b017.md (leggibile, per regione)
e data/scuole/profondaB_trovati.json (solo avvisi veri e recenti, importati nell'app dalla scansione principale)."""
from __future__ import annotations
import json, sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape as S  # noqa: E402

ROOT = S.ROOT
IN = ROOT / "data" / "profonda_b"


def main() -> int:
    parti = [json.loads(p.read_text("utf-8")) for p in sorted(IN.glob("parte*.json"))]
    siti = [s for p in parti for s in p.get("siti", [])]
    avvisi = []
    for s in siti:
        for a in s.get("avvisi", []):
            avvisi.append(a)
    for p in parti:
        avvisi += p.get("aggregatore", [])
    per = {}
    for a in avvisi:  # stesso avviso trovato da piu' fonti: si tiene il primo, si annotano le altre
        k = a.get("allegato") or a["link"]
        if k in per:
            per[k].setdefault("ancheDa", []).append(a.get("fonte"))
        else:
            per[k] = a
    avvisi = sorted(per.values(), key=lambda a: a.get("pubblicato") or "", reverse=True)
    oggi = date.today()
    dal = parti[0]["dal"] if parti else (oggi - timedelta(days=60)).isoformat()
    import re
    rumore = re.compile(r"graduatori|esclusion|bollettin|\bnomin|turno|movimenti|decreto|concorso ordinario|prova (?:orale|pratica|scritta)|"
                        r"\bDD\s*\d|esito|rettifica punteggi|disponibilit\w+\s+(?:sc\.|posti|scuola sec)|calendario", re.I)
    for a in avvisi:
        t = f"{a.get('scuola', '')} {a.get('evidenza', '')}"
        if rumore.search(t) and not re.search(r"interpell", a.get("scuola", ""), re.I):
            a["nonInterpello"] = True
        # pagine elenco (categorie, «Interpelli docenti», notizie) e bollettini di nomina non sono un avviso
        lk = (a.get("allegato") or a["link"]).lower()
        if (re.search(r"/(category|categoria|tag|argomento)/|/notizie/?$|/interpelli-docenti/?$", lk)
                or re.fullmatch(r"\s*(\d+\s+)?(interpelli( docenti)?|notizie|sezione|reclutamento)\s*", a.get("scuola", ""), re.I)
                or re.search(r"conferimento delle supplenze|bollettino", t, re.I)):
            a["nonInterpello"] = True
    avvisi = [a for a in avvisi if (a.get("pubblicato") or "") >= dal]
    limite = (oggi - timedelta(days=30)).isoformat()
    def vero(a):
        return not a.get("interno") and not a.get("nonInterpello")
    def aperto(a):
        return not a.get("scadenza") or a["scadenza"] >= oggi.isoformat()
    importabili = [a for a in avvisi if vero(a) and (a.get("pubblicato") or "") >= limite]
    # stesso avviso visto sull'ufficio e sull'aggregatore: si tiene la fonte ufficiale
    uff = {(a.get("provincia"), tuple(a["classi"]), a.get("pubblicato")) for a in importabili if a.get("tipoFonte") != "esterno"}
    importabili = [a for a in importabili if a.get("tipoFonte") != "esterno" or (a.get("provincia"), tuple(a["classi"]), a.get("pubblicato")) not in uff]
    imp = []
    for a in importabili:
        x = {k: v for k, v in a.items() if k in ("classi", "scuola", "pubblicato", "link", "fonte", "provincia", "regione",
                                                 "codiceScuola", "comune", "scadenza", "oraScadenza")}
        x["note"] = "Trovato dalla scansione profonda B015/B017" + (f" · supplenza {a['periodo']}" if a.get("periodo") else "") + ": " + (a.get("evidenza") or "")[:200]
        x["_visto"] = datetime.now().isoformat(timespec="seconds")
        imp.append(x)
    (ROOT / "data" / "scuole" / "profondaB_trovati.json").write_text(json.dumps(imp, ensure_ascii=False, indent=0) + "\n", "utf-8")
    tipi = {}
    for s in siti:
        t = tipi.setdefault(s.get("tipo", "?"), {"siti": 0, "letti": 0, "pagine": 0, "documenti": 0})
        t["siti"] += 1
        t["letti"] += 1 if s.get("ok") else 0
        t["pagine"] += s.get("pagine", 0)
        t["documenti"] += s.get("documenti_aperti", 0)
    usr = [{"nome": s["nome"], "url": s["url"], "ok": s.get("ok"), "errore": s.get("errore"), "avvisi": len(s.get("avvisi", []))}
           for s in siti if s.get("tipo") == "USR"]
    rap = {"aggiornato": datetime.now(S.TZ).isoformat(timespec="seconds"), "dal": parti[0]["dal"] if parti else None,
           "tipi": tipi, "usr": usr, "avvisi": avvisi, "importati_nell_app": len(imp)}
    (ROOT / "data" / "profonda_b_siti.json").write_text(json.dumps(
        [{k: s.get(k) for k in ("nome", "url", "tipo", "ok", "errore", "pagine", "documenti_aperti")} | {"avvisi": len(s.get("avvisi", []))}
         for s in siti], ensure_ascii=False, indent=0) + "\n", "utf-8")
    (ROOT / "data" / "profonda_b015_b017.json").write_text(json.dumps(rap, ensure_ascii=False, indent=1) + "\n", "utf-8")
    righe = [f"# Scansione profonda B015/B017 — {rap['aggiornato'][:16].replace('T', ' ')}", "",
             f"Periodo: dal {rap['dal']} a oggi.", ""]
    for t, v in tipi.items():
        righe.append(f"- {t}: {v['letti']}/{v['siti']} siti letti, {v['pagine']} pagine, {v['documenti']} documenti aperti")
    righe += ["", f"Avvisi B015/B017 trovati: {len(avvisi)} (veri interpelli: {sum(1 for a in avvisi if vero(a))}, "
              f"ancora aperti: {sum(1 for a in avvisi if vero(a) and aperto(a))}). Importati nell'app: {len(imp)}.", ""]
    perreg = {}
    for a in avvisi:
        perreg.setdefault(a.get("regione") or "Regione non indicata", []).append(a)
    for r in sorted(perreg):
        righe += [f"## {r}", ""]
        for a in perreg[r]:
            stato = "interno/non interpello" if not vero(a) else ("scaduto" if not aperto(a) else "aperto")
            righe.append(f"- **{'/'.join(a['classi'])}** · {a.get('pubblicato') or 'data ?'} · {a.get('provincia') or ''} · "
                         f"{a.get('scuola', '')[:110]} · scad. {a.get('scadenza') or '?'} · {stato} · fonte: {a.get('fonte')} · {a.get('allegato') or a['link']}")
        righe.append("")
    righe += ["## USR regionali", ""]
    for u in usr:
        righe.append(f"- {u['nome']}: {'letto' if u['ok'] else 'NON letto (' + str(u['errore']) + ')'} · avvisi {u['avvisi']} · {u['url']}")
    (ROOT / "data" / "profonda_b015_b017.md").write_text("\n".join(righe) + "\n", "utf-8")
    print(f"avvisi {len(avvisi)} · importati {len(imp)} · siti {len(siti)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
