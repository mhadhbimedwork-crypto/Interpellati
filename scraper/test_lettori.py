"""Prove dei lettori delle pagine (senza rete). Ogni formato riparato aggiunge qui un campione, cosi' una correzione
futura non rompe quelle passate. Uso: python -m pytest -q scraper/test_lettori.py"""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scrape as S  # noqa: E402

DAL = date(2026, 10, 1)


def test_aggregatore_div_senza_link():
    html = """<div class="entry-content clear"><div>Interpelli VENETO</div><div>Interpelli pubblicati da: VENEZIA</div>
    <div><span>B015</span> – Interpello VEIS004007 – IS L.Luzzatti di VENEZIA – B015 – LABORATORI 16 ore 2026-11-17 2026-12-18;</div>
    <a href="/notifiche">VISUALIZZA INTERPELLI</a><div>Interpelli LOMBARDIA</div><div>Interpelli pubblicati da: LECCO</div>
    <div>ADEE – IC Merate;</div><div>B017 – Interpello <a href="https://scuola.edu.it/b017.pdf">IIS X</a>;</div></div>"""
    r = S.righe_aggregatore(html, "https://www.scuolainterpelli.it/x/")
    b015 = [x for x in r if "B015" in x["testo"]][0]
    b017 = [x for x in r if "B017" in x["testo"]][0]
    assert b015["prov"] == "VENEZIA" and b015["regione"] == "VENETO"
    assert b017["prov"] == "LECCO" and b017["link"] == "https://scuola.edu.it/b017.pdf"


def test_portale_mim_classe_nel_paragrafo():
    html = """<div class="list-posts"><article class="article"><div class="article_wrapper"><h3>
    <a href="/web/lodi/-/i-i-s-codogno-19">I.I.S. Codogno</a></h3><p>Interpello classe di concorso B017 officina meccanica</p>
    <span>25 novembre 2026</span></div></article></div>"""
    r = S.scan_html(None, {"nome": "UST Lodi", "url": "https://www.mim.gov.it/web/lodi/interpelli-ricerca-supplenti",
                           "provincia": "Lodi"}, DAL, html, undated=True)
    assert [(x["classi"], x["pubblicato"]) for x in r] == [(["B017"], "2026-11-25")]


def test_wordpress_elenco_classico():
    html = '<ul><li><a href="https://x.it/2026/12/10/interpello-a042/">Interpello A042 meccanica</a> 10/12/2026</li>' \
           '<li><a href="https://x.it/chi-siamo">Chi siamo</a></li></ul>'
    r = S.scan_html(None, {"nome": "X", "url": "https://x.it/", "provincia": "Lodi"}, DAL, html, undated=True)
    assert [(x["classi"], x["pubblicato"]) for x in r] == [(["A042"], "2026-12-10")]


def test_tabella_ufficio_con_link_piattaforma():
    html = """<table><tr><td>VEIS004007 - IS L.Luzzatti</td><td>VENEZIA</td><td>B015 - LABORATORI DI SCIENZE E TECNOLOGIE
    ELETTRICHE ED ELETTRONICHE</td><td>10/12/2026</td><td>18/12/2026</td>
    <td><a href="https://web.spaggiari.eu/sdg2/Interpelli/VEII0002/abc">https://web.spaggiari.eu/sdg2/Interpelli/VEII0002/abc</a></td></tr></table>"""
    r = S.scan_html(None, {"nome": "UST Venezia", "url": "https://venezia.istruzioneveneto.gov.it/interpelli-supplenze/",
                           "provincia": "Venezia"}, DAL, html, undated=True)
    assert r and "B015" in r[0]["classi"]


def test_classi_b015_b017_varianti():
    for t, c in (("B-017 laboratori", "B017"), ("B15", "B015"),
                 ("Laboratori di scienze e tecnologie meccaniche", "B017"),
                 ("laboratori di scienze e tecnologie elettriche ed elettroniche", "B015")):
        assert c in S.classes_in(t), t
