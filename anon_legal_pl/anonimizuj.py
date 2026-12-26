"""Polish Presidio recognizers from anon-legal-pl."""

import re
from bisect import bisect_right
from collections.abc import Iterable
from heapq import heappop, heappush
from itertools import pairwise

# ───────────────────────── walidatory (zweryfikowane) ─────────────────────────
def _d(s): return re.sub(r"\D", "", s)

def pesel_ok(p):
    p = _d(p)
    if len(p) != 11 or len(set(p)) == 1:
        return False
    w = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    return (10 - sum(int(p[i]) * w[i] for i in range(10)) % 10) % 10 == int(p[10])

def nip_ok(n):
    n = _d(n)
    if len(n) != 10 or len(set(n)) == 1:
        return False
    w = [6, 5, 7, 2, 3, 4, 5, 6, 7]
    s = sum(int(n[i]) * w[i] for i in range(9)) % 11
    return s != 10 and s == int(n[9])

def regon_ok(r):
    r = _d(r)
    if len(r) not in (9, 14) or len(set(r)) == 1:
        return False
    if len(r) == 9:
        w = [8, 9, 2, 3, 4, 5, 6, 7]
        s = sum(int(r[i]) * w[i] for i in range(8)) % 11
        return (0 if s == 10 else s) == int(r[8])
    w = [2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8]
    s = sum(int(r[i]) * w[i] for i in range(13)) % 11
    return (0 if s == 10 else s) == int(r[13])

# ───────────────────────── Presidio: analizator PL ─────────────────────────
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import EmailRecognizer
from tldextract import TLDExtract

_ODSTEP = r"[^\S\r\n]*(?:\r?\n[^\S\r\n]*)?"
_DYZYWIZ = r"[-‐‑–]"
_ETYKIETA_RACHUNKU = (
    r"(?:(?:nr\.?|numer)\s+(?:rachunku|konta)|z\s+rachunku|na\s+rachunek|rachunek(?:\s+(?:źródłowy|docelowy|bankowy|"
    r"nadawcy|odbiorcy|płatnika|beneficjenta|zleceniodawcy|obciążany|uznawany))?)"
)
_PO_ETYKIECIE_RACHUNKU = rf"(?<=\b{_ETYKIETA_RACHUNKU}{_ODSTEP}:?{_ODSTEP})"
_NRB = rf"\d{{2}}(?:{_ODSTEP}\d{{4}}){{6}}(?!\w)"
_IBAN_PL = (
    rf"(?<!\w)(?:PL{_ODSTEP}|{_PO_ETYKIECIE_RACHUNKU}){_NRB}"
    rf"|{_PO_ETYKIECIE_RACHUNKU}(?:PL{_ODSTEP})?"
    rf"\d(?:{_ODSTEP}\d){{23}}(?!\w|{_ODSTEP}\d)"
)
_PRZED_NUMEREM_TED = (
    r"\b(?:(?:numer\s+ogłoszenia\s+)?TED(?:\s+nr\.?)?|numer\s+publikacji\s+ogłoszenia"
    r"|(?:numer\s+)?ogłoszenia\s+w\s+Dzienniku\s+Urzędowym\s+(?:UE|Unii\s+Europejskiej))"
    rf"(?=[\s:]){_ODSTEP}:?{_ODSTEP}"
)
# Krótkie numery bez zer wiodących mogą przypominać miesiąc i rok lub zakres lat.
_TED = (
    rf"(?<![\w/-])(?:\d{{6,8}}{_DYZYWIZ}20\d{{2}}"
    rf"|(?<={_PRZED_NUMEREM_TED})[1-9]\d{{0,4}}{_DYZYWIZ}20\d{{2}}"
    rf"|20\d{{2}}\s*/\s*S\s*\d{{1,3}}\s*{_DYZYWIZ}\s*\d{{1,8}})(?![\w/-])"
)
# Powtórzenie bez etykiety nie może być fragmentem daty ani zakresem lat.
_POWTORZENIE_TED = re.compile(rf"(?!(?:19|20)\d{{2}}{_DYZYWIZ})[1-9]\d{{2,4}}{_DYZYWIZ}20\d{{2}}")
_BZP = r"(?<![\w/-])20\d{2}\s*/\s*BZP\s*\d{8}(?:\s*/\s*\d{2}(?:\s*/\s*P)?)?(?![\w/-])"
_KOD_SPRAWY = r"(?=[A-Z0-9./-]*\d)[A-Z][A-Z0-9]*(?:[./-][A-Z0-9]+)+"
_ETYKIETA_SPRAWY = (
    r"(?:(?:nr\.?|numer)\s+(?:referencyjny(?:\s+sprawy)?|wewnętrzny|postępowania)"
    r"|(?:postępowani[eu]|przetargu)\s+nr\.?|w\s+przetargu|wewnętrzny\s+identyfikator|identyfikator\s+postępowania)"
)
_NUMER_SPRAWY = (
    r"(?<![\w./@-])(?-i:[A-Z]{1,10}\.){1,3}\d{1,5}(?:\.\d{1,5}){0,3}\.20\d{2}"
    r"(?:\.[A-Z]{1,6})?(?![\w/@-]|\.[A-Z0-9])"
    r"|(?<![\w./@-])(?-i:[A-Z]{2,12}(?:/[A-Z]{1,10}){0,2})/\d{1,8}/20\d{2}"
    r"(?![\w/@-]|\.[A-Z0-9])"
    rf"|(?<=\b{_ETYKIETA_SPRAWY}\s*:?\s*){_KOD_SPRAWY}(?![\w/-])"
)
_ETYKIETA_TRANSAKCJI = r"(?:nr\.?|numer|identyfikator)\s+(?:transakcji(?:\s+operacji)?|operacji(?:\s+bankowej)?)"
_NUMER_TRANSAKCJI = (
    r"\bCEN\d{13}\b"
    rf"|(?<=\b{_ETYKIETA_TRANSAKCJI}\b{_ODSTEP}:?{_ODSTEP})"
    r"(?!(?:\d{4}[./-]\d{2}[./-]\d{2}|\d{2}[./-]\d{2}[./-]\d{4})(?![\w/-]))"
    r"(?=(?:[A-Z]+[._/-])*[A-Z]*\d)[A-Z0-9](?:[A-Z0-9]|[._/-](?=[A-Z0-9])){5,}(?![\w/-])"
)
_SLOWO_PROPRIUM = r"(?-i:[A-ZĄĆĘŁŃÓŚŹŻ][^\W\d_]*(?:[-’'][A-ZĄĆĘŁŃÓŚŹŻ][^\W\d_]*)*)"
_MIASTO = rf"{_SLOWO_PROPRIUM}(?:[ \t]+(?:nad|pod|w|{_SLOWO_PROPRIUM})){{0,3}}"
_FORMA_PRAWNA = (
    r"\b(?:sp\.\s*(?:z\s+o\.\s*o\.?(?:\s+sp\.\s*k\.?)?|[kjp]\.?)|s\.\s*a\.?"
    r"|spółk[aiąę]\s+(?:z\s+ograniczoną\s+odpowiedzialnością|akcyjn[ąa]|komandytow[ąa]|jawn[ąa]))"
    r"(?!\w)"
)
# Nagłówki powinny pozostać czytelne także wtedy, gdy model rozpozna tylko ich część.
_ROLE = r"zamawiający|odwołujący|mocodawc[ay]|nadawca|adresat przelewu|płatnik|beneficjent|wykonawca|odbiorca|zleceniodawca"
_TYTUL_DOKUMENTU = (
    r"pełnomocnictwo(?:[ \t]+(?:procesowe|ogólne|szczególne))?"
    r"|potwierdzenie(?:[ \t]+(?:wykonania|realizacji|zlecenia))?[ \t]+przelewu"
    r"|odwołanie"
)
_KONIEC_NAGLOWKA = r"[ \t]*:?[ \t]*(?=\r?\n|\Z)"
_SLOWO_FIRMY = (
    rf"(?!(?:{_ROLE}|adres|KRS|NIP|REGON|nr|numer|tytuł|zakres)\b)"
    rf"(?!(?:{_TYTUL_DOKUMENTU}){_KONIEC_NAGLOWKA}){_SLOWO_PROPRIUM}"
)
_LACZNIK_FIRMY = r"(?-i:i|w|we|im\.|dr\.|prof\.)"
_CZESC_NAZWY = rf"(?:{_LACZNIK_FIRMY}|{_SLOWO_FIRMY})"
_NAZWA_FIRMY = rf"{_SLOWO_FIRMY}(?:\s+{_CZESC_NAZWY}){{0,9}}\s+{_FORMA_PRAWNA}"
_NAZWA_URZEDU = (
    r"(?-i:Gmina|Powiat|Miasto|Centrum|Szpital|Zarząd|Zakład|Urząd|Uniwersytet|Politechnika"
    r"|(?:Państwowa\s+)?Akademia|(?:Państwową\s+)?Akademię)"
    rf"(?:\s+{_CZESC_NAZWY}){{0,9}}\s+{_SLOWO_FIRMY}"
)
_NAZWA_JDG = (
    rf"(?-i:[A-ZĄĆĘŁŃÓŚŹŻ]{{2,}}(?:-[A-ZĄĆĘŁŃÓŚŹŻ]{{2,}})+)"
    rf"\s+{_SLOWO_PROPRIUM}\s+{_SLOWO_PROPRIUM}"
)
_FIRMA = (
    rf"(?m)(?<=^[ \t]*|\b(?:{_ROLE}|oficjalna nazwa|nazwa)[ \t]*[:\r\n]\s*"
    r"|\b(?:przez|prowadzi|dla|oraz|mocodawcą\s+jest|w\s+imieniu(?:\s+wykonawcy)?|pod\s+firmą)\s+"
    r"|\b\d{1,2}\)[ \t]+)"
    rf"(?:{_NAZWA_FIRMY}|{_NAZWA_URZEDU}|{_NAZWA_JDG})"
    r"|(?<=\badres\s+do\s+korespondencji\s*:\s*)"
    rf"(?:{_NAZWA_FIRMY}|Kancelaria[^\r\n,:]{{2,90}}(?=,|\r?$))"
)
_ZNAK_TYTULU_CYTOWANEGO = r'[^„“”«»"\r\n]'
# Etykieta nowego pola kończy tytuł. Dwukropek po cudzysłowie należy już do następnego pola.
_KONTYNUACJA_TYTULU = r'\r?\n(?![ \t]*(?:\r?$|[^„“”«»":\r\n]{1,45}:))'
_TYTUL_ZAMOWIENIA = (
    r"(?m)(?<=\b(?:pn\.|pod\s+nazwą|postępowani[aeu]|zamówieni[aeu]|tytuł\s+zamówienia)"
    r'\s*:?\s*[„“«"])'
    rf'(?:(?:{_ZNAK_TYTULU_CYTOWANEGO}|{_KONTYNUACJA_TYTULU}){{1,500}}(?=[“”»"])'
    rf'|{_ZNAK_TYTULU_CYTOWANEGO}+(?=\r?$))'
    r"|(?<=^[ \t]*tytuł[ \t]*:[ \t]*)[^\r\n]+"
    r"(?:\r?\n(?![ \t]*[^\r\n:]{1,45}:)[^\r\n]+){0,3}?(?=\r?\n[ \t]*opis[ \t]*:)"
    r'|(?<=^[ \t]*tytuł zamówienia[ \t]*:[ \t]*)(?![ \t]*[„“«"])[^\r\n]+'
    r"(?:\r?\n(?![ \t]*(?:nr\b|numer\b|[^\r\n:]{1,45}:|$))[^\r\n]+){0,3}"
    r"|(?<=^[ \t]*postępowanie[ \t]*\r?\n)(?-i:[A-ZĄĆĘŁŃÓŚŹŻ])[^\r\n]+"
    r"(?:\r?\n(?![ \t]*(?:nr\b|numer\b|[^\r\n:]{1,45}:|$))[^\r\n]+){0,3}?"
    r"(?=\r?\n[ \t]*(?:nr\.?|numer)[ \t]+[A-Z0-9])"
)

class RachunekBezEtykiety(PatternRecognizer):
    def validate_result(self, pattern_text):
        # Jeden podział mieści zawinięty rachunek. Więcej może połączyć wiersze tabeli.
        return pattern_text.count("\n") <= 1


class EmailOffline(EmailRecognizer):
    _domeny = TLDExtract(suffix_list_urls=(), cache_dir=None)

    def validate_result(self, pattern_text):
        return bool(self._domeny(pattern_text).fqdn)


class Walidowany(PatternRecognizer):
    """Pattern + suma kontrolna. Poprawna suma -> wynik 1.0.
    Brak/zła suma -> zwracam None (zostawiam wynik wzorca; recall > precyzja)."""
    def __init__(self, entity, patterns, walidator, context=None):
        super().__init__(supported_entity=entity, patterns=patterns,
                         context=context, supported_language="pl")
        self._w = walidator
    def validate_result(self, pattern_text):
        return True if self._w(pattern_text) else None

def zbuduj_analizator(model="pl_core_news_lg"):
    # Polski spaCy używa etykiet persName/placeName/geogName/orgName/date — NIE
    # OntoNotes (PERSON/GPE). Bez tego mapowania NER nie zadziała. Gdyby Twoja
    # wersja Presidio różniła się składnią, sprawdź docs: "Customizing the NLP models".
    conf = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "pl", "model_name": model}],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": {
                "persName": "PERSON",
                "placeName": "LOCATION",
                "geogName": "LOCATION",
                "orgName": "ORGANIZATION",

            },
        },
    }
    nlp = NlpEngineProvider(nlp_configuration=conf).create_engine()
    a = AnalyzerEngine(nlp_engine=nlp, supported_languages=["pl"])
    # Wzorzec Presidio, z walidacją domen na liście dostarczonej w pakiecie.
    a.registry.remove_recognizer("EmailRecognizer")
    a.registry.add_recognizer(EmailOffline(supported_language="pl"))

    # 11 cyfr są na tyle charakterystyczne, że redaguję zawsze (też zepsute OCR-em).
    a.registry.add_recognizer(Walidowany(
        "PL_PESEL", [Pattern("pesel", r"\b\d{11}\b", 0.4)], pesel_ok,
        context=["pesel", "ur", "urodzon"]))
    # NIP/REGON: bare numer redaguję tylko przy poprawnej sumie LUB słowie-kontekście,
    # inaczej zalałoby Cię każdy 9/10-cyfrowy ciąg.
    a.registry.add_recognizer(Walidowany(
        "PL_NIP", [Pattern("nip", r"\b\d{3}-?\d{3}-?\d{2}-?\d{2}\b|\b\d{10}\b", 0.05)],
        nip_ok, context=["nip"]))
    a.registry.add_recognizer(Walidowany(
        "PL_REGON", [Pattern("regon", r"\b\d{14}\b|\b\d{9}\b", 0.05)],
        regon_ok, context=["regon"]))
    # IBAN i sygnatura — po formacie, bez sumy kontrolnej (dla redakcji to bezpieczniejsze).
    a.registry.add_recognizer(PatternRecognizer(
        supported_entity="PL_IBAN", supported_language="pl",
        patterns=[Pattern("iban", _IBAN_PL, 1.0)],
        context=["rachunek", "konto", "iban", "nr rachunku"]))
    a.registry.add_recognizer(RachunekBezEtykiety(
        supported_entity="PL_IBAN", supported_language="pl",
        patterns=[Pattern("nrb", rf"(?<!\w){_NRB}", 1.0)]))
    a.registry.add_recognizer(PatternRecognizer(
        supported_entity="PL_SYGN", supported_language="pl",
        patterns=[Pattern("sygn", r"\b[IVXLC]+\s+[A-Z][a-zA-Z]{0,3}\s+\d+/\d{2,4}\b", 0.45)],
        context=["sygn", "sygnatura", "akt"]))
    a.registry.add_recognizer(PatternRecognizer(
        supported_entity="PL_ADRES", supported_language="pl",
        patterns=[Pattern("ulica",
            r"\b(?:ul\.|ulica|al\.|aleja|pl\.|plac|os\.|osiedle)\s+"
            r"[^\W\d_][^\W\d_’-]*(?:(?:[ \t]+[^\W\d_][^\W\d_’-]*){0,4}"
            r"(?:[ \t]+|[ \t]*\r?\n[ \t]*)\d{1,4}[A-Za-z]?(?:/\d+)?(?![\w/-]))?", 0.6)]))
    # W polskich pismach etykieta rozróżnia telefon od daty i KRS od NIP-u.
    for typ, wzorzec in (
        ("PL_EMAIL", r"[\w.%+-]+@(?:[a-z0-9-]+\.)+[a-z]{2,}\b"),
        ("PL_TELEFON",
         r"(?<=\b(?:tel\.?|telefonu?|fax|faks)(?:[ \t]*/[ \t]*(?:fax|faks))?[ \t]*:?[ \t]*)"
         r"(?:\+\d(?:[ \t()-]*\d){7,14}|\(?\d{2}\)?(?:[ \t-]*\d){7})(?![ \t-]*\d)"),
        ("PL_KRS", r"(?<=\bKRS[ \t]*[:.]?[ \t]*(?:\n[ \t]*)?)\d{10}\b"),
        ("PL_KOD_POCZTOWY", r"(?<![\w-])\d{2}-\d{3}(?![\w-])"),
        ("PL_KLIENT", r"(?<=\b(?:nr|numer)[ \t]+klienta[ \t]*:?[ \t]*(?:\n[ \t]*)?)\d+\b"),
        ("PL_TRANSAKCJA", _NUMER_TRANSAKCJI),
        ("PL_NUMER_SPRAWY", _NUMER_SPRAWY),
        ("PL_TED", _TED),
        ("PL_BZP", _BZP),
        ("PL_NIP", rf"(?m)(?<=^[ \t]*{_MIASTO}\s*/\s*|\bNIP\s*:?\s*)\d{{10}}\b"),
        ("PL_MIEJSCOWOSC",
         rf"(?m)(?<=^[ \t]*miejscowość[ \t]*:[ \t]*|\b\d{{2}}-\d{{3}}\s+)"
         rf"{_MIASTO}(?=[ \t]*(?:[,;/]|$))"
         rf"|(?<=^[ \t]*){_MIASTO}(?=[ \t]*,[ \t]*(?:dnia\s+)?\d)"
         rf"|(?<=^[ \t]*){_MIASTO}(?=\s*/\s*\d{{10}}\b)"),
        ("PL_TYTUL_ZAMOWIENIA", _TYTUL_ZAMOWIENIA),
        ("PL_PODPIS",
         rf"(?m)(?<=^[ \t]*){_SLOWO_PROPRIUM}(?:[ \t]+{_SLOWO_PROPRIUM}){{1,2}}"
         r"(?=\s*\r?\n[ \t]*(?:(?:wice)?prezes|członek)[ \t]+zarządu\b|\s*\r?\n[ \t]*prokurent\b)"),
        ("PL_WPIS_ZAWODOWY",
         r"(?<=\b(?:nr\.?|numer)[ \t]+wpisu(?:[ \t]+na[ \t]+list[ęy]"
         r"(?:[ \t]+(?:adwokatów|radców[ \t]+prawnych))?)?[ \t]*:?[ \t]*(?:\n[ \t]*)?)"
         r"(?:[A-Z]{1,5}(?:[/-][A-Z]{1,5})*[ \t/-]*)?\d{2,}(?:[/-]\d+)?\b"),
        ("PL_FIRMA", _FIRMA),
    ):
        a.registry.add_recognizer(PatternRecognizer(
            supported_entity=typ, supported_language="pl", patterns=[Pattern(typ, wzorzec, 1.0)]
        ))
    # Ogólne rozpoznawacze Presidio brały daty w polskiej pisowni za telefony.
    for _nazwa in ("DateRecognizer", "PhoneRecognizer"):
        try:
            a.registry.remove_recognizer(_nazwa)
        except Exception:
            pass
    return a

ETYK = {"PERSON": "OSOBA", "LOCATION": "ADRES", "ORGANIZATION": "PODMIOT",
        "PL_PESEL": "PESEL", "PL_NIP": "NIP", "PL_REGON": "REGON",
        "PL_IBAN": "RACHUNEK", "PL_SYGN": "SYGN", "PL_ADRES": "ULICA",
        "PL_EMAIL": "EMAIL", "PL_TELEFON": "TELEFON", "PL_KRS": "KRS",
        "PL_KOD_POCZTOWY": "KOD_POCZTOWY", "PL_KLIENT": "NR_KLIENTA",
        "PL_TRANSAKCJA": "NR_TRANSAKCJI", "PL_WPIS_ZAWODOWY": "NR_WPISU",
        "PL_FIRMA": "PODMIOT", "PL_MIEJSCOWOSC": "ADRES",
        "PL_NUMER_SPRAWY": "NR_SPRAWY", "PL_TED": "NR_TED",
        "PL_TYTUL_ZAMOWIENIA": "TYTUL_ZAMOWIENIA", "PL_BZP": "NR_BZP", "PL_PODPIS": "OSOBA"}

_TYPY_NER = {"PERSON", "LOCATION", "ORGANIZATION"}
_FORMY_PRAWNE = re.compile(_FORMA_PRAWNA, re.IGNORECASE)
_FORMA_PRAWNA_NA_KONCU = re.compile(rf"{_FORMA_PRAWNA}\Z", re.IGNORECASE)
_PELNA_NAZWA_JDG = re.compile(_NAZWA_JDG)
_PRZED_NAZWA_JDG = re.compile(rf"\bpod\b{_ODSTEP}firmą[ \t]*:?{_ODSTEP}\Z", re.IGNORECASE)
_NUMER_WIERSZA_TABELI = re.compile(r"^[ \t]*\d{1,3}[.)]?[ \t]*\r?\n[ \t]*\Z", re.MULTILINE)
_PO_NAZWIE_W_TABELI = re.compile(rf"[ \t]*\r?\n[ \t]*{_MIASTO}[ \t]*/{_ODSTEP}\d{{10}}\b")
_SAMODZIELNY_PODMIOT = re.compile(
    r"(?:gmina|miasto|powiat|fundacja|stowarzyszenie|spółdzielnia|parafia)[ \t]+\S",
    re.IGNORECASE,
)
_POWTARZANE_NAZWY = {"PL_TYTUL_ZAMOWIENIA", "PL_FIRMA"}
_POWTARZANE_POLA = _POWTARZANE_NAZWY | {"PL_NUMER_SPRAWY", "PL_NIP", "PL_TRANSAKCJA", "PL_IBAN", "PL_TED"}
_FORMATY_JEDNOZNACZNE = {"PL_IBAN", "PL_TED", "PL_BZP", "PL_TRANSAKCJA", "PL_WPIS_ZAWODOWY"}
_ETYKIETY_DOKUMENTU = (
    r"adw\.?|adwokat|adres(?:[ \t]+IP)?|bank|e-?mail|fax|KIO|MAC|UUID|URL|IP|numer|odwołującego|odwołującemu"
    r"|nazwisko|pełnomocnicy|radca prawny|sp\.?|tel\.?|telefon|UE|ul\.?|wykonawcy|z o\.o\.?|zamawiającego|zamawiającemu"
    r"|krajowa izba odwoławcza|krajowej izby odwoławczej|krajową izbą odwoławczą"
)
_NAGLOWKI = re.compile(
    rf"(?:^|(?<=[,;|]))[ \t]*(?:pełnomocnictwo[ \t]+)?(?P<chronione>(?:{_ROLE}|pełnomocnik|tytuł(?: zamówienia)?"
    r"|kwota|identyfikator procedury|wewnętrzny identyfikator|nr klienta|data transakcji"
    rf"|{_ETYKIETA_SPRAWY}|{_ETYKIETA_TRANSAKCJI}|{_ETYKIETA_RACHUNKU}"
    r"|numer (?:publikacji )?ogłoszenia|KRS|NIP|REGON|miejscowość)(?:[ \t]*:|(?=[ \t]*\r?$)))"
    rf"|(?:^|(?<=[,;|]))[ \t]*(?P<etykieta>(?:{_ETYKIETY_DOKUMENTU})[ \t]*:)"
    rf"|(?:^|(?<=[,;|]))[ \t]*(?P<etykieta_ted>{_PRZED_NUMEREM_TED})(?=\d)"
    rf"|^[ \t]*(?P<tytul_dokumentu>{_TYTUL_DOKUMENTU}){_KONIEC_NAGLOWKA}"
    r"|^[ \t]*(?P<adresat>(?:do[ \t]+)?prezesa?[ \t]+krajowej izby odwoławczej)[ \t]*\r?$",
    re.IGNORECASE | re.MULTILINE,
)

_NUMER_SEKCJI = r"\d{1,2}(?:\.\d{1,2}){1,5}"
_NUMERACJA_SEKCJI = re.compile(
    rf"\bIP(?:v[46])?(?:[ \t]+(?:serwera|hosta))?[ \t]*:?{_ODSTEP}(?P<adres_ip>{_NUMER_SEKCJI})(?!\w|\.\w)"
    rf"|\b(?:sekcj[aię]|rozdział(?:u)?|punkt(?:u)?|pkt\.?)[ \t]+(?P<odeslanie>{_NUMER_SEKCJI})(?!\w|\.\w)"
    rf"|^[ \t]*(?P<naglowek>{_NUMER_SEKCJI})(?=\.[ \t]+(?-i:[A-ZĄĆĘŁŃÓŚŹŻ])"
    r"|\.?(?:[ \t]+|[ \t]*\r?\n[ \t]*)(?:tytuł|opis|przedmiot|nazwa|informacje|warunki|wymagania|zakres|część|treść)\b(?![ \t]*:))"
    rf"|(?:^|(?<=[,:;]))[ \t]*(?P<wyliczenie>{_NUMER_SEKCJI})\.(?=[ \t]+[^\W\d_])",
    re.IGNORECASE | re.MULTILINE,
)


def _numeracja_sekcji(tekst):
    trafienia = list(_NUMERACJA_SEKCJI.finditer(tekst))
    znane = {m[m.lastgroup] for m in trafienia if m.lastgroup in {"odeslanie", "naglowek"}}
    zakresy = []
    for m in trafienia:
        if m.lastgroup == "adres_ip":
            continue
        numer = m[m.lastgroup]
        # W środku zdania wymagaj odrębnego nagłówka lub odesłania do tego punktu albo jego rodzica.
        if m.lastgroup == "wyliczenie" and numer not in znane and numer.rpartition(".")[0] not in znane:
            continue
        zakresy.append(m.span(m.lastgroup))
    return zakresy


def _rozlaczne(zakresy):
    """Zachowaj pokrycie wszystkich trafień. Na części wspólnej wygrywa dłuższe."""
    granice = {}
    for start, koniec, typ in set(zakresy):
        # Przy remisie preferuj etykietę transakcji, potem pozostałe reguły lokalne.
        priorytet = (start - koniec, typ != "PL_TRANSAKCJA", typ not in _FORMATY_JEDNOZNACZNE,
                     not typ.startswith("PL_"), start)
        granice.setdefault(start, []).append((priorytet, koniec, typ))
        granice.setdefault(koniec, [])

    aktywne, scalone = [], []
    poprzednie = None
    for lewy, prawy in pairwise(sorted(granice)):
        for trafienie in granice[lewy]:
            heappush(aktywne, trafienie)
        while aktywne and aktywne[0][1] <= lewy:
            heappop(aktywne)
        if not aktywne:
            continue
        trafienie = aktywne[0]
        typ = trafienie[2]
        if trafienie == poprzednie:
            scalone[-1] = (scalone[-1][0], prawy, typ)
        else:
            scalone.append((lewy, prawy, typ))
        poprzednie = trafienie
    return scalone


def _wykluczenia_nlp(tekst, dokladne, numeracja):
    chronione = [m.span(m.lastgroup) for m in _NAGLOWKI.finditer(tekst)]
    chronione.extend(numeracja)
    chronione.extend((start, koniec) for start, koniec, _ in dokladne)
    polaczone = []
    for start, koniec in sorted(chronione):
        if polaczone and start <= polaczone[-1][1]:
            polaczone[-1] = (polaczone[-1][0], max(koniec, polaczone[-1][1]))
        else:
            polaczone.append((start, koniec))
    return polaczone


def _poza_zakresami(start, koniec, typ, wykluczenia, konce):
    for i in range(bisect_right(konce, start), len(wykluczenia)):
        poczatek, kres = wykluczenia[i]
        if poczatek >= koniec:
            break
        if start < poczatek:
            yield start, poczatek, typ
        start = kres
    if start < koniec:
        yield start, koniec, typ


def _zakresy_nlp(tekst, start, koniec, typ, wykluczenia, konce):
    if typ == "ORGANIZATION":
        for forma in _FORMY_PRAWNE.finditer(tekst, start, min(len(tekst), koniec + 24)):
            if start < forma.start() <= koniec or tekst[koniec:forma.start()].isspace():
                koniec = max(koniec, forma.end())
                break

    # Dopasowanie modelu nie może przeciąć numeru lub ulicy wykrytych przez regułę.
    yield from _poza_zakresami(start, koniec, typ, wykluczenia, konce)


def _zgodnosc_na_lamaniu(nazwa, start, slowa):
    granice = list(re.finditer(r"\S+(?=[ \t]*\r?\n[ \t]*(?P<dalej>\S+)(?P<ogon>[^\r\n]*))", nazwa))
    if len(granice) != len(nazwa.splitlines()) - 1:
        return False
    for granica in granice:
        lewe = slowa.get(start + granica.start())
        prawe = slowa.get(start + granica.start("dalej"))
        if lewe is None or prawe is None:
            return False
        if lewe.pos_ == "ADP":
            continue
        if {lewe.pos_, prawe.pos_} != {"NOUN", "ADJ"} or not all(
            lewe.morph.get(cecha) and lewe.morph.get(cecha) == prawe.morph.get(cecha)
            for cecha in ("Case", "Gender", "Number")
        ):
            return False

        # Przymiotnik jest samodzielnym dopowiedzeniem, jeśli jego wiersz nie ma innych słów.
        # Wielowyrazowy wiersz może stanowić osobną nazwę, np. „Technologiczny Serwis”.
        if lewe.pos_ == "ADJ":
            poczatek_wiersza = nazwa.rfind("\n", 0, granica.start()) + 1
            if nazwa[poczatek_wiersza:granica.start()].strip():
                return False
        elif granica["ogon"].strip():
            return False
    return True


def _wystepuje_w_jednym_wierszu(tekst, nazwa):
    wzorzec = r"[ \t]+".join(map(re.escape, nazwa.split()))
    return re.search(rf"(?<!\w){wzorzec}(?!\w)", tekst, re.IGNORECASE) is not None


def _potwierdzona_nazwa_jdg(tekst, start, nazwa):
    if not _PELNA_NAZWA_JDG.fullmatch(nazwa):
        return False
    if _PRZED_NAZWA_JDG.search(tekst, max(0, start - 100), start):
        return True

    # W tabeli powiąż nazwę z numerem pozycji oraz miejscowością i NIP-em.
    # Wystąpienie w jednym wierszu potwierdza, że osoba należy do nazwy.
    return bool(
        _NUMER_WIERSZA_TABELI.search(tekst, max(0, start - 40), start)
        and _PO_NAZWIE_W_TABELI.match(tekst, start + len(nazwa))
        and _wystepuje_w_jednym_wierszu(tekst, nazwa)
    )


def _jest_jedna_nazwa(tekst, start, wartosc, slowa):
    if "\n" not in wartosc or not all(linia.strip() for linia in wartosc.splitlines()):
        return False
    forma = _FORMA_PRAWNA_NA_KONCU.search(wartosc)
    if forma is None:
        return _potwierdzona_nazwa_jdg(tekst, start, wartosc)

    nazwa = wartosc[:forma.start()].rstrip()
    wiersze = [linia.strip() for linia in nazwa.splitlines()]
    if not wiersze or _FORMY_PRAWNE.search(nazwa):
        return False
    if len(wiersze) == 1:
        # Podział nastąpił przy formie prawnej lub w środku samej formy.
        return True
    if any(_SAMODZIELNY_PODMIOT.match(linia) for linia in wiersze[:-1]):
        return False

    # Samo dopasowanie nazwy zakończonej formą prawną może objąć dwa podmioty.
    # Potwierdzeniem jest zapis w jednym wierszu lub ciągłość gramatyczna na przełamaniu.
    if _wystepuje_w_jednym_wierszu(tekst, wartosc):
        return True
    return _zgodnosc_na_lamaniu(nazwa, start, slowa)


def _czyste_zakresy(tekst, zakresy, slowa):
    for start, koniec, typ in zakresy:
        wartosc = tekst[start:koniec]
        if ETYK.get(typ) == "PODMIOT":
            poczatek_nazwy = start + len(wartosc) - len(wartosc.lstrip())
            if _jest_jedna_nazwa(tekst, poczatek_nazwy, wartosc.strip(), slowa):
                yield poczatek_nazwy, start + len(wartosc.rstrip()), typ
                continue
        # Dla pozostałych wartości zachowaj podziały wierszy w tekście.
        for linia in re.finditer(r"[^\r\n]+", wartosc):
            segment = linia[0]
            if segment.strip():
                lewy = start + linia.start() + len(segment) - len(segment.lstrip())
                prawy = start + linia.start() + len(segment.rstrip())
                yield lewy, prawy, typ


def _powtorzenia_pol(tekst, zakresy):
    """Rozpoznaj powtórzone wartości również wtedy, gdy PDF łamie je inaczej."""
    pola = {
        (typ, tuple(tekst[start:koniec].split()))
        for start, koniec, typ in zakresy if typ in _POWTARZANE_POLA
    }
    for typ, slowa in pola:
        wartosc = "".join(slowa)
        wymagany_znak = str.isalpha if typ in _POWTARZANE_NAZWY else str.isdigit
        if len(wartosc) < 6 or not any(map(wymagany_znak, wartosc)):
            continue
        if typ == "PL_TED" and not _POWTORZENIE_TED.fullmatch(wartosc):
            continue
        wzorzec = r"\s+".join(map(re.escape, slowa))
        for trafienie in re.finditer(rf"(?<!\w){wzorzec}(?!\w)", tekst, re.IGNORECASE):
            if typ == "PL_IBAN" and trafienie[0].count("\n") > 1:
                continue
            yield trafienie.start(), trafienie.end(), typ


def pseudonimizuj(
    tekst: str, analyzer: AnalyzerEngine, prog: float = 0.4, *, dodatkowe_osoby: Iterable[str] = (),
) -> tuple[str, dict[str, str]]:
    """Return the full text with markers and the original value for each marker."""
    model = analyzer.nlp_engine.nlp["pl"]
    model.max_length = max(model.max_length, len(tekst) + 1)
    artefakty = analyzer.nlp_engine.process_text(tekst, "pl")
    slowa = {token.idx: token for token in artefakty.tokens if not token.is_space}
    wyniki = analyzer.analyze(
        text=tekst, language="pl", score_threshold=prog, nlp_artifacts=artefakty,
    )
    numeracja = _numeracja_sekcji(tekst)
    zakresy_regul = [
        (r.start, r.end, r.entity_type) for r in wyniki if r.entity_type not in _TYPY_NER
        and not (r.entity_type == "IP_ADDRESS" and any(s <= r.start and r.end <= e for s, e in numeracja))
    ]
    dokladne = _rozlaczne([*zakresy_regul, *_powtorzenia_pol(tekst, zakresy_regul)])
    wykluczenia = _wykluczenia_nlp(tekst, dokladne, numeracja)
    konce = [koniec for _, koniec in wykluczenia]
    zakresy_nlp = [(r.start, r.end, r.entity_type) for r in wyniki if r.entity_type in _TYPY_NER]
    for osoba in set(dodatkowe_osoby):
        if osoba:
            zakresy_nlp.extend(
                (trafienie.start(), trafienie.end(), "PERSON")
                for trafienie in re.finditer(re.escape(osoba), tekst)
            )
    nlp = (
        zakres for start, koniec, typ in zakresy_nlp
        for zakres in _zakresy_nlp(tekst, start, koniec, typ, wykluczenia, konce)
    )
    scalone = sorted([
        *_czyste_zakresy(tekst, dokladne, slowa),
        *_rozlaczne(_czyste_zakresy(tekst, nlp, slowa)),
    ])

    licznik, mapa, pseudo = {}, {}, {}

    def tag(txt, typ):
        et = ETYK.get(typ, typ)
        if (et, txt) in pseudo:
            return pseudo[et, txt]
        licznik[et] = licznik.get(et, 0) + 1
        t = f"[{et}_{licznik[et]}]"
        pseudo[et, txt] = t
        mapa[t] = txt
        return t

    fragmenty, ostatni = [], 0
    for start, koniec, typ in scalone:
        fragmenty.extend((tekst[ostatni:start], tag(tekst[start:koniec], typ)))
        ostatni = koniec
    fragmenty.append(tekst[ostatni:])
    return "".join(fragmenty), mapa
