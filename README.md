# anon-legal-pl

**Local-first PII pseudonymizer for Polish legal documents — built on [Microsoft Presidio](https://github.com/microsoft/presidio) + spaCy, with Polish-specific recognizers, an optional local-LLM pass, and built-in OCR. Documents are processed on your machine; once the models are installed, no internet connection is needed.**

**Lokalna pseudonimizacja akt spraw i dokumentów prawnych (PL) — na bazie [Microsoft Presidio](https://github.com/microsoft/presidio) + spaCy, z polskimi rozpoznawaczami, opcjonalnym dopięciem lokalnego LLM-a i wbudowanym OCR. Dokumenty przetwarzasz na własnym komputerze; po instalacji modeli narzędzie nie potrzebuje internetu.**

> ⚠️ Wynik **zawsze** wymaga przeglądu przez prawnika. Narzędzie może pozostawić niewykryte dane osobowe — służy do *pierwszego* przejścia, nie ostatniego.

> 🔐 **Pseudonimizacja, nie anonimizacja.** Narzędzie zastępuje wykryte dane znacznikami i zawsze zapisuje mapę `znacznik → oryginał` (w CLI domyślnie `mapa.json`, w UI `<plik>_mapa.json`). Kto ma mapę, odtworzy dane, więc wynik nadal zawiera dane osobowe (art. 4 pkt 5 i motyw 26 RODO). Mapę przechowuj osobno od wyniku i chroń jak oryginał akt.
>
> 🌐 **Praca bez internetu:** przed nią zainstaluj potrzebne pakiety i model spaCy. Do OCR zainstaluj też Tesseracta z danymi językowymi, a do drugiego przebiegu Ollamę i model Bielik. Drugi przebieg łączy się z Ollamą pod `http://localhost:11434`. Streamlit domyślnie wysyła statystyki użycia (bez treści dokumentów). Aby je wyłączyć, w katalogu, z którego uruchamiasz Streamlit, utwórz lub uzupełnij plik `.streamlit/config.toml`:
>
> ```toml
> [browser]
> gatherUsageStats = false
> ```

---

## Co dokłada na bazie Presidio

Presidio daje framework wykrywania PII; tutaj jest **dostosowany do polskich akt spraw i dokumentów prawnych**:

- ✅ **Polskie identyfikatory z sumą kontrolną** — PESEL / NIP / REGON (walidacja checksum → mniej fałszywych trafień niż goły regex).
- ⚖️ **Wzorce prawnicze** — sygnatura akt, IBAN, obok osób/adresów/podmiotów.
- 🧠 **spaCy NER** (`pl_core_news_lg`) — rozpoznaje nazwy osób i miejsc, także **w odmianie**, choć nie wszystkie.
- 🇵🇱 **Opcjonalny drugi przebieg LLM** — [Bielik](https://huggingface.co/speakleash) (polski model) lokalnie przez **Ollamę**, dopina osoby/adresy, których NER nie złapał.
- 📄 **OCR wbudowany** — PDF z warstwą tekstową czytany wprost (PyMuPDF), skany przez Tesseract (`pol`), z automatyczną korektą orientacji (OSD).
- 🔁 **Pseudonimizacja odwracalna** — spójne tagi (`[OSOBA_1]`, `[PESEL_1]`…) + mapa `tag → oryginał`, dzięki czemu odpowiedź modelu zmapujesz z powrotem na realne dane.

---

## Instalacja

```bash
pip install presidio-analyzer spacy python-docx
python -m spacy download pl_core_news_lg

# OCR (skany PDF) — opcjonalnie:
pip install "PyMuPDF>=1.24.3" pytesseract pillow
#  + Tesseract z danymi 'pol' i 'osd' (Windows: build UB-Mannheim; Linux: apt install tesseract-ocr tesseract-ocr-pol)

# UI (opcjonalnie):
pip install streamlit

# Drugi przebieg LLM (opcjonalnie): zainstaluj Ollamę i pobierz model Bielik
```

Lub: `pip install -r requirements.txt`.

## Użycie

**API Pythona**

Zainstaluj pakiet z tego repozytorium poleceniem `pip install '.[pdf]'`. Model spaCy oraz Tesseract instaluj osobno. Pakiet udostępnia funkcje odczytu całego PDF-a i podstawiania znaczników wraz z mapą.

```python
from anon_legal_pl.anonimizuj import pseudonimizuj, zbuduj_analizator
from anon_legal_pl.ocr import pdf_na_tekst

analizator = zbuduj_analizator("pl_core_news_lg")
tekst, mapa = pseudonimizuj(pdf_na_tekst("akta.pdf"), analizator)
```

Reguły rozpoznają m.in. polskie telefony z etykietą, KRS, numery wpisów zawodowych i numery transakcji w formacie `CEN` oraz 13 cyfr i identyfikatory w innych formatach pod etykietami transakcji lub operacji. Powtórzenia tego samego numeru transakcji dostają ten sam znacznik.

Reguły maskują tytuły zamówień, numery spraw z etykietą wielowierszową i numery BZP. Rozpoznają numery TED w formatach `009398-2099` i `2099/S 001-9398`. Przy etykiecie TED rozpoznają też krótsze numery bez zer wiodących, np. `TED: 9398-2099`. Powtórzenia dostają ten sam znacznik. Jeśli zapis może oznaczać datę lub zakres lat, każde wystąpienie wymaga etykiety.

Rachunki krajowe mogą występować z prefiksem `PL` albo bez niego, również z podziałem na wiersze. Reguły maskują też 24-cyfrowe ciągi przy etykiecie rachunku. Adres KIO jest maskowany według tych samych zasad co pozostałe adresy.

**CLI:**
```bash
python anonimizuj.py akta.docx wynik.txt
python anonimizuj.py akta.txt  wynik.txt --bielik SpeakLeash/bielik-11b-v2.3-instruct:Q4_K_M
python ocr.py skan.pdf akta.txt            # PDF/skan → tekst (OCR offline)
```
Flagi: `--mapa` (plik mapy do odwrócenia), `--model` (spaCy lg/md/sm), `--prog` (próg pewności wykrycia), `--bielik` (model Ollama).

**UI (Streamlit, wsad wielu plików):**
```bash
streamlit run ui.py
```

> Ścieżka do Tesseracta: ustaw `TESSERACT_CMD` (env), albo zostaw domyślną (Windows). Na Linux/macOS `tesseract` w PATH wystarcza.

## Testy

`python -m unittest` sprawdza reguły, wbudowane rozpoznawacze Presidio i odwracalność mapy bez pobierania modelu. Jeśli w środowisku jest zainstalowany `pl_core_news_lg`, uruchamia także testy z tym modelem. Inny zainstalowany model można wybrać poleceniem `SPACY_MODEL=pl_core_news_md python -m unittest`.

## Built on / Stack

[Microsoft Presidio](https://github.com/microsoft/presidio) · [spaCy](https://spacy.io) (`pl_core_news_lg`) · [Bielik / SpeakLeash](https://huggingface.co/speakleash) przez [Ollama](https://ollama.com) · [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) · [PyMuPDF](https://pymupdf.readthedocs.io).

## Ekosystem / Related

Część zestawu otwartych narzędzi LegalTech (PL):
- **[legal-cite-pl](https://github.com/apiotrowski-afk/legal-cite-pl)** — MCP: weryfikacja brzmienia przepisu PL/UE ze źródła.
- **[commercial-legal-pl](https://github.com/apiotrowski-afk/commercial-legal-pl)** — Claude skill: redakcja i analiza umów (PL).
- **[anon-legal-pl](https://github.com/apiotrowski-afk/anon-legal-pl)** — *(ten projekt)* lokalna pseudonimizacja akt spraw (PL).
- **[kancelaria-dms](https://github.com/apiotrowski-afk/kancelaria-dms)** — DMS/CRM dla kancelarii (Google Workspace).

## Licencja

Kod tego repozytorium: Apache License 2.0 — zob. [LICENSE](LICENSE).

Zależności mają własne licencje:
- **PyMuPDF** (odczyt PDF): GNU AGPL 3.0 albo licencja komercyjna Artifex;
- **model spaCy `pl_core_news_lg`**: GNU GPL 3.0;
- Presidio, spaCy, python-docx: MIT; Pillow: MIT-CMU; pytesseract, Tesseract, Streamlit: Apache 2.0.

Jeśli rozpowszechniasz narzędzie razem z PyMuPDF lub modelem spaCy albo udostępniasz zmodyfikowaną wersję innym przez sieć, sprawdź obowiązki wynikające z tych licencji. Przy redystrybucji zachowaj noty licencyjne zależności.
