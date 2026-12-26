import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import spacy

from anon_legal_pl.anonimizuj import _powtorzenia_pol, _rozlaczne, pseudonimizuj, zbuduj_analizator


class RulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as path:
            spacy.blank("pl").to_disk(path)
            cls.analyzer = zbuduj_analizator(path)

    def mask(self, source, *, dodatkowe_osoby=()):
        text, mapping = pseudonimizuj(source, self.analyzer, dodatkowe_osoby=dodatkowe_osoby)
        restored = re.sub(r"\[[A-Z_]+_\d+\]", lambda match: mapping[match[0]], text)
        self.assertEqual(restored, source)
        return text, mapping

    def test_contact_and_registration_fields_keep_labels_and_date(self):
        source = (
            "Odwołujący:\nPrzykładowa Firma sp. z o.o.\n"
            "ul. Nowe Ogrody 17A, 80-001 Gdańsk\n"
            "KRS: 0000123456, tel. +48 58 123 45 67, e-mail: kontakt@example.org\n"
            "Data wniesienia: 01.02.2099\nNr klienta\n987654\nnumer telefonu +48 58 123 45 67."
        )
        text, mapping = self.mask(source)

        for tag, value in {
            "PODMIOT": "Przykładowa Firma sp. z o.o.",
            "ULICA": "ul. Nowe Ogrody 17A",
            "KOD_POCZTOWY": "80-001",
            "KRS": "0000123456",
            "TELEFON": "+48 58 123 45 67",
            "EMAIL": "kontakt@example.org",
            "NR_KLIENTA": "987654",
        }.items():
            with self.subTest(tag=tag):
                self.assertEqual(mapping[f"[{tag}_1]"], value)
                self.assertNotIn(value, text)
        for label in ("Odwołujący:", "KRS:", "tel.", "e-mail:", "01.02.2099"):
            self.assertIn(label, text)
        self.assertEqual(text.count("[TELEFON_1]"), 2)

    def test_public_section_number_is_not_masked_as_ip_address(self):
        text, mapping = self.mask(
            "11.1.3.1\nTytuł ogłoszenia\nW sekcji 11.1.3.1 podano adres IP: 11.1.3.1\n"
            "Adres IP:\n11.1.3.1\nOpis: serwer"
        )
        self.assertTrue(text.startswith("11.1.3.1\n"))
        self.assertIn("sekcji 11.1.3.1", text)
        self.assertEqual(text.count("[IP_ADDRESS_1]"), 2)
        self.assertEqual(mapping["[IP_ADDRESS_1]"], "11.1.3.1")
        self.assertEqual(self.mask("11.1.3.1")[0], "[IP_ADDRESS_1]")

    def test_embedded_list_number_confirmed_by_a_section_reference(self):
        text, _ = self.mask(
            "Warunki podano w pkt. 11.1.3.1.\nWarunek zostaje spełniony, jeżeli: "
            "11.1.3.1. wykonawca potwierdzi dane, 11.1.3.1.2. złoży wniosek.\n"
            "Adres IP: 11.1.3.1. Kolejny wpis."
        )
        self.assertEqual(text.count("11.1.3.1"), 3)
        self.assertIn("Adres IP: [IP_ADDRESS_1].", text)

    def test_builtin_presidio_categories_for_polish(self):
        for label, entity, value in (
            ("Rachunek", "IBAN_CODE", "DE89 3704 0044 0532 0130 00"),
            ("Karta", "CREDIT_CARD", "4111 1111 1111 1111"),
            ("Adres IP", "IP_ADDRESS", "192.0.2.41"),
            ("URL", "URL", "https://example.org/test"),
            ("MAC", "MAC_ADDRESS", "02:00:5e:10:00:00"),
            ("UUID", "UUID", "123e4567-e89b-42d3-a456-426614174000"),
        ):
            with self.subTest(entity=entity):
                text, mapping = self.mask(f"{label}: {value}")
                self.assertEqual(mapping[f"[{entity}_1]"], value)
                self.assertNotIn(value, text)

    def test_builtin_email_validates_the_domain_offline(self):
        value = "test'123@example.org"
        with patch("requests.Session.send") as send:
            text, mapping = self.mask(value)
        send.assert_not_called()
        self.assertEqual(mapping[text], value)

    def test_house_number_on_next_line(self):
        for line_break in ("\n", "\r\n  "):
            with self.subTest(line_break=line_break):
                text, mapping = self.mask(f"ul. Kwiatowa{line_break}12A/3")
                self.assertEqual(text, f"[ULICA_1]{line_break}[ULICA_2]")
                self.assertEqual(mapping["[ULICA_2]"], "12A/3")

    def test_overlapping_registration_and_account(self):
        account = "12 1111 2222 3333 4444 5555 6666"
        text, mapping = self.mask(f"Nr wpisu: TEST {account}\nRachunek: {account}")
        self.assertIn("[NR_WPISU_1] [RACHUNEK_1]", text)
        self.assertEqual(text.count("[RACHUNEK_1]"), 2)
        self.assertEqual(mapping["[RACHUNEK_1]"], account)

    def test_document_label_and_bielik_value_with_the_same_spelling(self):
        text, _ = self.mask("Bank: Bank\nNazwisko: Bank", dodatkowe_osoby=["Bank"])
        self.assertTrue(text.startswith("Bank: ["))
        self.assertEqual(text.count("Bank"), 1)
        authority = "Krajowej Izby Odwoławczej"
        text, _ = self.mask(f"Prezes {authority}\nDotyczy {authority}.", dodatkowe_osoby=[authority])
        self.assertTrue(text.startswith(f"Prezes {authority}\n"))
        self.assertEqual(text.count(authority), 1)

    def test_short_operation_id_leaves_dates_and_amounts_visible(self):
        for short in ("1", "12", "AB123.", "TESTOWY", "ABCDEF..1"):
            with self.subTest(short=short):
                text, mapping = self.mask(f"Identyfikator operacji: {short}\nData: 12.05.2099\nKwota: 12 zł")
                self.assertFalse(any(tag.startswith("[NR_TRANSAKCJI_") for tag in mapping))
                self.assertIn("12.05.2099", text)
                self.assertIn("12 zł", text)
        text, _ = self.mask("Numer transakcji: AB-123. Powtórzenie: AB-123.")
        self.assertEqual(text.count("[NR_TRANSAKCJI_1]"), 2)

    def test_date_with_abbreviation_is_not_a_case_number(self):
        text, mapping = self.mask("Pismo z dn.12.05.2099 dotyczy TEST.12.05.2099.")
        self.assertIn("dn.12.05.2099", text)
        self.assertEqual(mapping["[NR_SPRAWY_1]"], "TEST.12.05.2099")

    def test_numeric_column_is_not_an_unlabelled_account(self):
        groups = "12 1111 2222 3333 4444 5555 6666"
        column = "\n".join(groups.split())
        text, mapping = self.mask(f"Rachunek: {groups}\nKolumna\n{column}")
        self.assertEqual(mapping["[RACHUNEK_1]"], groups)
        self.assertTrue(text.endswith(column))
        wrapped = groups.replace(" 3333", "\n3333")
        text, mapping = self.mask(wrapped)
        self.assertEqual(list(mapping.values()), wrapped.splitlines())
        self.assertEqual(text, "[RACHUNEK_1]\n[RACHUNEK_2]")

    def test_quoted_title_stops_at_its_closing_quote(self):
        title = "Dostawa makiet testowych"
        for label in ("pn.", "Tytuł zamówienia:"):
            for left, right in (("„", "”"), ("„", "“"), ("„", '"'), ('"', '"'), ("“", "”"), ("«", "»")):
                with self.subTest(label=label, left=left, right=right):
                    text, mapping = self.mask(f"{label} {left}{title}{right} oraz „drugi opis”.")
                    self.assertEqual(mapping["[TYTUL_ZAMOWIENIA_1]"], title)
                    self.assertIn(f"{left}[TYTUL_ZAMOWIENIA_1]{right} oraz „drugi opis”", text)

    def test_unclosed_title_keeps_the_following_field(self):
        text, mapping = self.mask('Tytuł zamówienia: „Dostawa makiet\nOpis: odrębne pole”')
        self.assertEqual(mapping["[TYTUL_ZAMOWIENIA_1]"], "Dostawa makiet")
        self.assertIn("\nOpis: odrębne pole”", text)

    def test_transaction_number_uses_the_same_marker_in_both_fields(self):
        text, mapping = self.mask(
            "Tytuł\nOpłata skarbowa CEN2612345678901\n"
            "Numer referencyjny\nCEN2612345678901"
        )
        self.assertEqual(mapping["[NR_TRANSAKCJI_1]"], "CEN2612345678901")
        self.assertEqual(text.count("[NR_TRANSAKCJI_1]"), 2)
        self.assertIn("Numer referencyjny\n[NR_TRANSAKCJI_1]", text)

    def test_professional_registrations_are_masked(self):
        text, mapping = self.mask(
            "adw. Anna Kowalska (nr wpisu na listę: TEST 00001)\n"
            "r. pr. Jan Nowak (numer wpisu na listę radców prawnych: TEST-00002)"
        )
        self.assertEqual(mapping["[NR_WPISU_1]"], "TEST 00001")
        self.assertEqual(mapping["[NR_WPISU_2]"], "TEST-00002")
        self.assertIn("nr wpisu na listę: [NR_WPISU_1]", text)
        self.assertIn("numer wpisu na listę radców prawnych: [NR_WPISU_2]", text)

    def test_kio_address_is_masked(self):
        address = "ul. Postępu 17A\n02-676 Warszawa"
        text, mapping = self.mask(f"Prezes Krajowej Izby Odwoławczej\n{address}")
        self.assertIn("Prezes Krajowej Izby Odwoławczej", text)
        for tag, value in (
            ("[ULICA_1]", "ul. Postępu 17A"),
            ("[KOD_POCZTOWY_1]", "02-676"),
            ("[ADRES_1]", "Warszawa"),
        ):
            self.assertEqual(mapping[tag], value)
            self.assertNotIn(value, text)

    def test_procurement_fields_are_masked_at_each_occurrence(self):
        text, mapping = self.mask(
            "pn. „Dostawa usług\nserwisowania urządzeń” nr referencyjny sprawy: TEST.002.2099\n"
            "Numer ogłoszenia w Dzienniku Urzędowym UE: 000001-2099\n"
            "Powtórzenie: Dostawa usług serwisowania urządzeń; TEST.002.2099; 000001-2099."
        )
        self.assertEqual(text.count("[NR_SPRAWY_1]"), 2)
        self.assertEqual(text.count("[NR_TED_1]"), 2)
        self.assertEqual(
            [value for tag, value in mapping.items() if tag.startswith("[TYTUL_ZAMOWIENIA_")],
            ["Dostawa usług", "serwisowania urządzeń", "Dostawa usług serwisowania urządzeń"],
        )

    def test_notice_title_includes_its_continuation_and_stops_at_description_label(self):
        text, mapping = self.mask(
            'Tytuł: Naprawa urządzenia "Model X"\nw pracowni pomiarowej\n'
            'Opis: Przedmiotem jest naprawa urządzenia "Model X" w pracowni pomiarowej.'
        )
        self.assertIn("Opis: Przedmiotem jest [TYTUL_ZAMOWIENIA_3].", text)
        self.assertEqual(mapping["[TYTUL_ZAMOWIENIA_2]"], "w pracowni pomiarowej")

    def test_bank_accounts_without_prefix_and_across_lines(self):
        bare = "12111122223333444455556666"
        text, mapping = self.mask(
            f"Rachunek obciążany: {bare}\nRachunek beneficjenta:\n"
            "PL23 1234 5678 9012 3456 7890\n1234"
        )
        self.assertEqual(list(mapping.values()), [bare, "PL23 1234 5678 9012 3456 7890", "1234"])
        self.assertIn("Rachunek obciążany: [RACHUNEK_1]", text)
        self.assertIn("[RACHUNEK_2]\n[RACHUNEK_3]", text)

    def test_extended_notice_numbers_and_multiline_case_label(self):
        text, mapping = self.mask(
            "nr referencyjny\nsprawy: TEST/ZP/01/2099\n"
            "Numer ogłoszenia TED: 2099/S\n001-000001\n"
            "Numer ogłoszenia BZP: 2099/BZP\n00000001/01\n"
            "W przetargu TEST/ZP/01/2099 oraz TEST.001.2099."
        )
        self.assertEqual(text.count("[NR_SPRAWY_1]"), 2)
        self.assertEqual(mapping["[NR_SPRAWY_2]"], "TEST.001.2099")
        self.assertIn("[NR_TED_1]\n[NR_TED_2]", text)
        self.assertIn("[NR_BZP_1]\n[NR_BZP_2]", text)

    def test_short_ted_number_and_dates(self):
        dates = "01-02-2099, 2099-02-01, 02-2099, 2098–2099"
        for label in ("TED:", "TED nr.", "Numer ogłoszenia w Dzienniku Urzędowym UE:"):
            with self.subTest(label=label):
                text, mapping = self.mask(
                    f"{label} 9398-2099\nData publikacji: {dates}\n"
                    "Powtórzenie: 9398-2099\n"
                    "Ogłoszenie: 2099/S 001-9398"
                )
                self.assertIn(f"{label} [NR_TED_1]", text)
                self.assertEqual(text.count("[NR_TED_1]"), 2)
                self.assertEqual(mapping["[NR_TED_1]"], "9398-2099")
                self.assertEqual(mapping["[NR_TED_2]"], "2099/S 001-9398")
                self.assertIn(dates, text)

    def test_ambiguous_short_ted_number_needs_a_label_at_each_occurrence(self):
        for value, date in (("12-2099", "31-12-2099"), ("2098–2099", "2098–2099")):
            with self.subTest(value=value):
                text, mapping = self.mask(f"Numer publikacji ogłoszenia: {value}\nOkres: {date}")
                self.assertEqual(mapping["[NR_TED_1]"], value)
                self.assertIn(f"Okres: {date}", text)

    def test_protect_labels_and_distinguish_payment_title(self):
        text, mapping = self.mask(
            "Zamawiający:\nPrzykładowa Firma Spółka z ograniczoną\nodpowiedzialnością\n"
            "2.1. Treść\nTytuł: opłata skarbowa w przetargu TEST.001.2099 CEN2612345678901\n"
            "Numer referencyjny\nCEN2612345678901"
        )
        self.assertIn("Zamawiający:\n[PODMIOT_1]\n2.1.", text)
        self.assertIn("2.1.", text)
        self.assertIn("Tytuł: opłata skarbowa w przetargu [NR_SPRAWY_1] [NR_TRANSAKCJI_1]", text)
        self.assertEqual(
            mapping["[PODMIOT_1]"], "Przykładowa Firma Spółka z ograniczoną\nodpowiedzialnością"
        )

    def test_wrapped_company_name_keeps_one_marker(self):
        examples = (
            ("adres do korespondencji: ", "Kancelaria Przykład Spółka z ograniczoną\nodpowiedzialnością"),
            ("Zamawiający:\n", "Wzorcowe Usługi sp. z\r\n  o.o."),
        )
        for label, name in examples:
            with self.subTest(label=label):
                text, mapping = self.mask(f"{label}{name}, ul. Pogodna 17, 65-001 Zielona Góra")
                self.assertIn(f"{label}[PODMIOT_1], [ULICA_1]", text)
                self.assertEqual(
                    [value for tag, value in mapping.items() if tag.startswith("[PODMIOT_")], [name]
                )

    def test_two_company_names_across_lines_get_separate_markers(self):
        first = "Przykładowa Firma Spółka z ograniczoną\nodpowiedzialnością"
        second = "Wzorcowe Usługi Spółka Akcyjna"
        text, mapping = self.mask(f"Zamawiający:\n{first}\nOdwołujący:\n{second}")
        self.assertEqual(text, "Zamawiający:\n[PODMIOT_1]\nOdwołujący:\n[PODMIOT_2]")
        self.assertEqual(mapping, {"[PODMIOT_1]": first, "[PODMIOT_2]": second})

    def test_document_titles_stay_visible_above_company_names(self):
        for heading in (
            "PEŁNOMOCNICTWO PROCESOWE",
            "Pełnomocnictwo",
            "Potwierdzenie wykonania przelewu",
            "ODWOŁANIE",
        ):
            with self.subTest(heading=heading):
                name = "Wzorcowe Usługi sp. z o.o."
                text, mapping = self.mask(f"{heading}\n{name}")
                self.assertEqual(text, f"{heading}\n[PODMIOT_1]")
                self.assertEqual(mapping, {"[PODMIOT_1]": name})

    def test_unlabelled_adjacent_entities_keep_separate_markers(self):
        for first in (
            "Gmina Przykładowa", "Fundacja Przykład", "Alpha Ogrody",
            "Szpital Miejski", "Bank Północny", "Uniwersytet Warszawski",
        ):
            with self.subTest(first=first):
                second = "Wzorcowe Usługi sp. z o.o."
                text, mapping = self.mask(f"Zamawiający:\n{first}\n{second}")
                self.assertEqual(text, "Zamawiający:\n[PODMIOT_1]\n[PODMIOT_2]")
                self.assertEqual(mapping, {"[PODMIOT_1]": first, "[PODMIOT_2]": second})

    def test_company_starting_with_matching_adjective_is_not_a_continuation(self):
        first = "Alfa Transport"
        second = "Technologiczny Serwis sp. z o.o."
        text, mapping = self.mask(f"Zamawiający:\n{first}\n{second}")
        self.assertEqual(text, "Zamawiający:\n[PODMIOT_1]\n[PODMIOT_2]")
        self.assertEqual(mapping, {"[PODMIOT_1]": first, "[PODMIOT_2]": second})

    def test_one_line_mention_confirms_name_wrapped_before_legal_form(self):
        wrapped = "Lunareth\nAutomatyka sp. z o.o."
        single_line = " ".join(wrapped.split())
        text, mapping = self.mask(f"Zamawiający:\n{wrapped}\nWniosek złożony przez {single_line}")
        self.assertIn("Zamawiający:\n[PODMIOT_1]\nWniosek", text)
        self.assertEqual(mapping, {"[PODMIOT_1]": wrapped, "[PODMIOT_2]": single_line})

    def test_wrapped_sole_trader_name_after_business_label_gets_one_marker(self):
        for name in ("WZOR-TECH\nMaria Kowalska", "WZOR-TECH Maria\nKowalska"):
            with self.subTest(name=name):
                text, mapping = self.mask(f"prowadząca działalność pod firmą {name}, NIP: 0000000007")
                self.assertIn("pod firmą [PODMIOT_1], NIP: [NIP_1]", text)
                self.assertEqual(mapping["[PODMIOT_1]"], name)

    def test_wrapped_sole_trader_name_in_offer_table_requires_corroboration(self):
        name = "WZOR-TECH Maria\nKowalska"
        row = f"1\n{name}\nTestowo /\n0000000007"
        source = "Odwołujący: WZOR-TECH Maria Kowalska\n" + row
        text, mapping = self.mask(source)
        self.assertIn("1\n[PODMIOT_2]\n", text)
        self.assertEqual(mapping["[PODMIOT_2]"], name)

        text, mapping = self.mask(row)
        self.assertIn("1\n[PODMIOT_1]\n[PODMIOT_2]\n", text)
        self.assertEqual([mapping["[PODMIOT_1]"], mapping["[PODMIOT_2]"]], name.splitlines())

    def test_separately_listed_company_and_person_are_not_joined_by_same_name_elsewhere(self):
        text, mapping = self.mask(
            "Wniosek złożony przez WZOR-TECH Maria Kowalska\n"
            "WZOR-TECH\nMaria Kowalska"
        )
        self.assertTrue(text.endswith("[PODMIOT_2]\n[PODMIOT_3]"))
        self.assertEqual(mapping, {
            "[PODMIOT_1]": "WZOR-TECH Maria Kowalska",
            "[PODMIOT_2]": "WZOR-TECH",
            "[PODMIOT_3]": "Maria Kowalska",
        })

    def test_legal_registration_and_tax_identifier_in_offer_table(self):
        text, mapping = self.mask(
            "nr wpisu na listę: TEST/Adw/0001\n"
            "Testowo /\n0000000007\n123 456,78 PLN"
        )
        self.assertEqual(mapping["[NR_WPISU_1]"], "TEST/Adw/0001")
        self.assertEqual(mapping["[NIP_1]"], "0000000007")
        self.assertIn("123 456,78 PLN", text)

    def test_public_entity_name_includes_patron_and_location(self):
        text, mapping = self.mask(
            "Zamawiający:\nSzpital Miejski im. dr. Jana Kowalskiego w Zielonej Górze\n"
            "ul. Pogodna 17, 65-001 Zielona Góra"
        )
        self.assertIn("Zamawiający:\n[PODMIOT_1]", text)
        self.assertEqual(mapping["[PODMIOT_1]"], "Szpital Miejski im. dr. Jana Kowalskiego w Zielonej Górze")

    def test_multiple_public_institutions_in_procurement_description(self):
        hospital = "Szpital Miejski im. dr. Jana Kowalskiego w Zielonym Mieście"
        for prefix, academy in (
            ("Zamawiający:", "Państwowa Akademia Nauk Stosowanych w Zielonym Mieście"),
            ("prowadzonym przez", "Państwową Akademię Nauk Stosowanych w Zielonym Mieście"),
        ):
            with self.subTest(prefix=prefix):
                text, mapping = self.mask(f"{prefix} {academy} oraz {hospital}, a w szczególności do:")
                self.assertIn(f"{prefix} [PODMIOT_1] oraz [PODMIOT_2],", text)
                self.assertEqual(mapping["[PODMIOT_1]"], academy)
                self.assertEqual(mapping["[PODMIOT_2]"], hospital)

    def test_case_numbers_from_expected_fields(self):
        for source, value in (
            ("Numer wewnętrzny: TEST-001.01", "TEST-001.01"),
            ("Numer wewnętrzny:\nXX.TEST.9999.001.2099", "XX.TEST.9999.001.2099"),
            ("WPIS TESTOWY, FIKCJA/0001/2099, MAKIETA PLANETY TESTOWEJ", "FIKCJA/0001/2099"),
        ):
            with self.subTest(source=source):
                text, mapping = self.mask(source)
                self.assertIn("[NR_SPRAWY_1]", text)
                self.assertEqual(mapping["[NR_SPRAWY_1]"], value)
        text, mapping = self.mask("Dokumentacja: https://example.org/TEST/0001/2099")
        self.assertFalse(any(tag.startswith("[NR_SPRAWY_") for tag in mapping))

    def test_short_account_number_requires_a_label(self):
        number = "121111222233334444555566"
        text, mapping = self.mask(f"Rachunek źródłowy: {number}\nPowtórzenie: {number}")
        self.assertEqual(mapping, {"[RACHUNEK_1]": number})
        self.assertEqual(text.count("[RACHUNEK_1]"), 2)

        text, mapping = self.mask("Z rachunku:\n1211 1122 2233\n3344 4455 5566")
        self.assertIn("[RACHUNEK_1]\n[RACHUNEK_2]", text)
        self.assertEqual(mapping["[RACHUNEK_1]"], "1211 1122 2233")
        self.assertEqual(mapping["[RACHUNEK_2]"], "3344 4455 5566")

        _, mapping = self.mask(f"Ciąg kontrolny: {number}")
        self.assertFalse(any(tag.startswith("[RACHUNEK_") for tag in mapping))

    def test_labelled_transactions_outside_cen(self):
        for number in ("TEST-000001-01", "TEST/2099/0001.v2", "12111122223333444455556666"):
            with self.subTest(number=number):
                text, mapping = self.mask(f"Tytuł przelewu: opłata {number}\nNumer transakcji:\n{number}")
                self.assertEqual(text.count("[NR_TRANSAKCJI_1]"), 2)
                self.assertEqual(mapping["[NR_TRANSAKCJI_1]"], number)

        text, mapping = self.mask("Identyfikator operacji: TEST.001/01")
        self.assertIn("Identyfikator operacji: [NR_TRANSAKCJI_1]", text)
        self.assertEqual(mapping["[NR_TRANSAKCJI_1]"], "TEST.001/01")

        _, mapping = self.mask("Numer transakcji: brak danych\nData transakcji: 2099-01-02")
        self.assertFalse(any(tag.startswith("[NR_TRANSAKCJI_") for tag in mapping))


class SpacyIntegrationTest(RulesTest):
    @classmethod
    def setUpClass(cls):
        model = os.environ.get("SPACY_MODEL", "pl_core_news_lg")
        if not (spacy.util.is_package(model) or Path(model).exists()):
            raise unittest.SkipTest(f"Brak modelu {model}")
        cls.analyzer = zbuduj_analizator(model)

    def test_grammatical_agreement_confirms_a_wrapped_name(self):
        name = "Przykładowe Biuro\nTechnologiczne Spółka Akcyjna"
        text, mapping = self.mask(f"Odwołujący:\n{name}, ul. Pogodna 17")
        self.assertIn("Odwołujący:\n[PODMIOT_1], [ULICA_1]", text)
        self.assertEqual(mapping["[PODMIOT_1]"], name)


class SpanTest(unittest.TestCase):
    def test_contained_crossing_and_adjacent_spans(self):
        spans = [(1, 5, "A"), (2, 3, "B"), (4, 10, "C"), (8, 12, "D"), (12, 15, "D")]
        expected = [(1, 4, "A"), (4, 10, "C"), (10, 12, "D"), (12, 15, "D")]
        self.assertEqual(_rozlaczne(spans), expected)
        self.assertEqual(_rozlaczne(reversed(spans)), expected)

    def test_repeats_require_a_distinctive_value(self):
        for entity, value in (
            ("PL_NUMER_SPRAWY", "T-1"), ("PL_TRANSAKCJA", "12"),
            ("PL_TRANSAKCJA", "TESTOWY"), ("PL_TYTUL_ZAMOWIENIA", "Kot"),
        ):
            with self.subTest(entity=entity, value=value):
                spans = [(0, len(value), entity)]
                self.assertEqual(list(_powtorzenia_pol(f"{value} oraz {value}", spans)), [])
