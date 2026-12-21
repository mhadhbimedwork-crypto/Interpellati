# Lezioni apprese (da aggiornare a ogni scoperta)

- **509 (nginx, IP condivisi)**: limite per indirizzo IP, non per sito. Si cura con pause di 25–35 s e ritmo adattivo per IP (`scrape.RitmoIP`); leggere meno pagine per scuola riduce il problema alla radice.
- **503 «A breve on line»** (AWS, circa 400–660 scuole): sito non ancora pubblicato. Non è una lettura riuscita: la scuola resta rossa finché non c'è contenuto.
- **Domini inesistenti** (circa 490): provare Indice PA e le varianti www/http prima di dichiarare rosso. Solo 91 scuole hanno un dominio email proprio, quindi dall'email si recupera poco.
- **robots.txt che vieta il bot** (circa 144): si rispetta; gli avvisi si cercano su UST/USR e aggregatori.
- **Circolari con testo nell'allegato**: la pagina HTML ha solo il titolo; scadenza e «riservato agli interni» sono nel PDF/Word: `enrich()` legge fino a 2 allegati.
- **Esecuzioni programmate GitHub saltate** (ore senza giri): i workflow critici (B015/B017) si rilanciano da soli a fine giro.
- **Prove 26/10**: il modello di priorità con prior per gruppo e pavimento di esplorazione batte il round robin per tempestività; senza pavimento un gruppo senza scoperte veniva abbandonato (bug trovato dalla prova: 87 avvisi invece di 1.700).
- **Classi di concorso**: lista ufficiale = DPR 19/2016 + DM 259/2017 (Tabelle A e B); le sigle L-/LM- sono classi di laurea (titoli di accesso), non posti.
- **Interpelli senza classe nel titolo** (17/12): molti avvisi sono «Interpello prot. N» o «Avviso ITP»; la classe B015/B017 è solo nel PDF. La scansione profonda (`profonda_b.py`) apre questi documenti; la normale li scartava.
- **scuolainterpelli.it cambiato** (17/12): le voci del giorno sono in `<div>` senza link propri; il vecchio parser (li/tr/p) non trovava più nulla. Ora `righe_aggregatore()` legge il testo per voce con provincia/regione dalle intestazioni.
- **Uffici sul portale MIM** (Lombardia e altri, `mim.gov.it/web/<provincia>/interpelli-ricerca-supplenti`): titolo = nome scuola, classe nel paragrafo dentro `<article>`; i link `?p_p_id=` sono filtri per mese, da non seguire.
- **Controllo continuo delle fonti** (17/12): `controllo_fonti.py` (ogni 3 ore dentro la Sentinella) prova i canarini dal vivo, ricorda per 90 giorni gli avvisi per fonte (una fonte attiva che tace = allarme) e registra blocchi e formati per ufficio. Una riparazione aggiunge sempre un campione a `scraper/test_lettori.py`.
- **Piemonte** (istruzionepiemonte.it): 0 link da tutte le pagine dal 12/11 senza errore registrato — il robots.txt vieta il bot; ora l'errore viene scritto. Copertura: aggregatore e portale interpelli USR Piemonte.
- **UST Venezia (TablePress)** (17/12): righe di tabella con 12 colonne superano i 300 caratteri, la classe sta in una cella e il link Spaggiari in un'altra: ora `scan_html` usa la riga `<tr>` fino a 900 caratteri. Trovato dal canarino al primo giro.
- **robots.txt che vieta il bot**: istruzionepiemonte.it (tutto il Piemonte) e csanuoro.it. Si rispetta; copertura da scuolainterpelli.it e dagli altri uffici.
- **UST Venezia ha smesso di aggiornare la tabella interpelli** (ultimo aggiornamento 06/10/2026): ora pubblica in una cartella SharePoint non leggibile dal bot. Il canarino lo distingue («pagina non aggiornata dall'ufficio») da un formato cambiato; Venezia è coperta da scuolainterpelli.it e dai siti delle scuole.
- **UST Rieti muta dal 14/12** (18/12): la home non elenca più gli interpelli (lettore: 0), la pagina `/interpelli/` sì (10 trovati, ultimo 14/12): aggiunta come fonte. UST Frosinone invece legge bene (11 trovati): l'ufficio non pubblica dal 14/12.
- **Canarino aggregatore «irraggiungibile» di lunedì** (21/12): oggi, domenica e sabato danno 404 e il canarino risaliva solo 3 giorni; il sito era raggiungibile (venerdì 18: 367 KB). Ora risale fino a 10 giorni.
