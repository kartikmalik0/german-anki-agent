import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import german_to_anki


class GroqJsonRecoveryTests(unittest.TestCase):
    class JsonValidationError(Exception):
        status_code = 400
        body = {"error": {"code": "json_validate_failed"}}

    @staticmethod
    def card(word):
        return german_to_anki.Card(
            word=word,
            article="",
            part_of_speech="",
            plural="",
            english="",
            front_sentence="",
            front_sentence_en="",
            example_de="",
            example_en="",
        )

    def test_entry_key_normalizes_articles_hints_and_unicode_but_not_meaningful_spelling(self):
        self.assertEqual(
            german_to_anki.entry_key("  DAS  Müsli - breakfast  "),
            german_to_anki.entry_key("müsli"),
        )
        self.assertEqual(german_to_anki.entry_key("Straße"), "straße")
        self.assertNotEqual(
            german_to_anki.entry_key("Straße"),
            german_to_anki.entry_key("Strasse"),
        )
        self.assertEqual(german_to_anki.entry_key("die"), "die")

    def test_entry_context_recognizes_sentence_but_not_english_hint(self):
        self.assertEqual(
            german_to_anki.entry_context("klein - Meine handy ist klein"),
            "Meine handy ist klein",
        )
        self.assertEqual(
            german_to_anki.entry_context("Bahnhof - train station"),
            "",
        )
        self.assertEqual(
            german_to_anki.entry_context("klein - context: Meine Handy ist klein."),
            "Meine Handy ist klein.",
        )

    def test_read_entries_merges_same_word_with_article_and_hint(self):
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False
        ) as input_file:
            input_file.write("das Müsli | breakfast food\n")
            input_file.write("MÜSLI - breakfast | from chapter 2\n")
            path = input_file.name
        try:
            entries, duplicates = german_to_anki.read_entries(path)
        finally:
            os.unlink(path)

        self.assertEqual(duplicates, 1)
        self.assertEqual(len(entries), 1)
        self.assertIn("breakfast food", entries[0][1])
        self.assertIn("from chapter 2", entries[0][1])

    def test_note_word_key_matches_front_sentence_and_legacy_word_front(self):
        generated_note = {
            "fields": {
                "Front": {"value": "Der Tisch steht hier.<br><br><b>Tisch</b>"},
                "Back": {"value": "<b>der Tisch</b><br>table"},
            }
        }
        legacy_note = {
            "fields": {
                "Front": {"value": "Tisch"},
                "Back": {"value": "table"},
            }
        }

        self.assertEqual(german_to_anki.note_word_key(generated_note), "tisch")
        self.assertEqual(german_to_anki.note_word_key(legacy_note), "tisch")

    def test_append_note_to_existing_matches_word_not_sentence(self):
        existing_note = {
            "noteId": 10,
            "fields": {
                "Front": {"value": "Der Tisch steht hier.<br><br><b>Tisch</b>"},
                "Back": {"value": "<b>der Tisch</b><br>table"},
            },
        }
        with patch.object(german_to_anki, "anki") as anki:
            german_to_anki.append_note_to_existing(
                "der Tisch", "wooden", [existing_note]
            )

        anki.assert_called_once_with(
            "updateNoteFields",
            note={
                "id": 10,
                "fields": {
                    "Back": "<b>der Tisch</b><br>table<br><br><b>Note:</b> wooden"
                },
            },
        )

    def test_main_skips_existing_anki_words_before_constructing_groq_client(self):
        note = {
            "noteId": 10,
            "fields": {
                "Front": {
                    "value": "Der Tisch steht hier.<br><br><b>Tisch</b>"
                },
                "Back": {"value": "<b>der Tisch</b><br>table"},
            },
        }

        def fake_anki(action, **_params):
            if action == "findNotes":
                return [10]
            if action == "notesInfo":
                return [note]
            return 1

        with tempfile.TemporaryDirectory() as directory:
            input_path = os.path.join(directory, "words.txt")
            backup_path = os.path.join(directory, "backup.tsv")
            with open(input_path, "w", encoding="utf-8") as words:
                words.write("der Tisch\n")

            with (
                patch.object(sys, "argv", ["german_to_anki.py", input_path]),
                patch.object(german_to_anki, "BACKUP_FILE", backup_path),
                patch.object(german_to_anki, "load_env_file"),
                patch.object(german_to_anki, "anki", side_effect=fake_anki),
                patch.object(german_to_anki, "Groq") as groq,
            ):
                german_to_anki.main()

            groq.assert_not_called()
            with open(input_path, encoding="utf-8") as words:
                self.assertEqual(words.read(), "")
            with open(backup_path, encoding="utf-8", newline="") as backup_file:
                saved_backup = backup_file.read()
            self.assertIn("Tisch\t", saved_backup)

    def test_json_validation_error_splits_batch_without_repeating_same_request(self):
        calls = []

        def fake_call(_client, entries):
            calls.append(entries)
            if len(entries) > 1:
                raise self.JsonValidationError()
            return [self.card(entries[0])]

        with patch.object(german_to_anki, "call_groq", side_effect=fake_call):
            cards = german_to_anki.enrich(object(), ["eins", "zwei", "drei", "vier"])

        self.assertEqual([card.word for card in cards], ["eins", "zwei", "drei", "vier"])
        self.assertEqual(calls.count(["eins", "zwei", "drei", "vier"]), 1)

    def test_single_entry_json_validation_error_names_input_without_retrying(self):
        with patch.object(
            german_to_anki, "call_groq", side_effect=self.JsonValidationError()
        ) as call:
            with self.assertRaisesRegex(RuntimeError, "problematisches Wort"):
                german_to_anki.enrich(object(), ["problematisches Wort"])

        call.assert_called_once()

    def test_batch_with_empty_word_is_split_and_retried(self):
        calls = []

        def fake_call(_client, entries):
            calls.append(entries)
            if len(entries) > 1:
                return [self.card("") for _ in entries]
            return [self.card(entries[0])]

        with patch.object(german_to_anki, "call_groq", side_effect=fake_call):
            cards = german_to_anki.enrich(object(), ["Banane", "Keks"])

        self.assertEqual([card.word for card in cards], ["Banane", "Keks"])
        self.assertIn(["Banane"], calls)
        self.assertIn(["Keks"], calls)

    def test_single_empty_word_fails_before_anki_with_input_named(self):
        with patch.object(
            german_to_anki, "call_groq", return_value=[self.card("")]
        ) as call:
            with self.assertRaisesRegex(RuntimeError, "empty word for input 'Keks'"):
                german_to_anki.enrich(object(), ["Keks"])

        call.assert_called_once()

    def test_call_groq_sends_entries_as_json(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps(
                            {
                                "cards": [
                                    {
                                        "word": "Müsli",
                                        "article": "das",
                                        "part_of_speech": "noun",
                                        "plural": "Müslis",
                                        "english": "muesli",
                                        "pronunciation": "MOOS-li",
                                        "irregular_verb": False,
                                        "front_sentence": "Zum Frühstück esse ich gern Müsli.",
                                        "front_sentence_en": (
                                            "I like eating muesli for breakfast."
                                        ),
                                        "example_de": (
                                            "Ich esse Müsli. / Heute kauft meine Mutter Müsli."
                                        ),
                                        "example_en": (
                                            "I eat muesli. / My mother is buying muesli today."
                                        ),
                                    }
                                ]
                            }
                        )
                    )
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_kwargs: response)
            )
        )
        with patch.object(
            client.chat.completions,
            "create",
            wraps=client.chat.completions.create,
        ) as create:
            cards = german_to_anki.call_groq(client, ["das Müsli | muesli"])

        user_content = create.call_args.kwargs["messages"][1]["content"]
        self.assertEqual(json.loads(user_content), ["das Müsli | muesli"])
        self.assertEqual(cards[0].front_sentence, "Zum Frühstück esse ich gern Müsli.")
        self.assertEqual(
            cards[0].front_sentence_en,
            "I like eating muesli for breakfast.",
        )
        self.assertEqual(cards[0].pronunciation, "MOOS-li")

    def test_call_groq_uses_supplied_sentence_as_front_context_verbatim(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps(
                            {
                                "cards": [
                                    {
                                        "word": "klein",
                                        "article": "",
                                        "part_of_speech": "adjective",
                                        "plural": "",
                                        "english": "small",
                                        "front_sentence": "Der Hund ist klein.",
                                        "front_sentence_en": "My phone is small.",
                                    }
                                ]
                            }
                        )
                    )
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_kwargs: response)
            )
        )

        cards = german_to_anki.call_groq(
            client, ["klein - Meine handy ist klein"]
        )

        self.assertEqual(cards[0].front_sentence, "Meine handy ist klein")
        self.assertEqual(cards[0].front_sentence_en, "My phone is small.")

    def test_to_note_uses_front_sentence_and_formats_paired_examples(self):
        card = german_to_anki.Card(
            word="Tisch",
            article="der",
            part_of_speech="noun",
            plural="Tische",
            english="table",
            pronunciation="TISH",
            front_sentence="Der Tisch steht am Fenster.",
            front_sentence_en="The table stands at the window.",
            example_de="Ich kaufe einen Tisch. / Der Tisch ist alt.",
            example_en="I am buying a table. / The table is old.",
        )

        note = german_to_anki.to_note(card, "class word")

        self.assertEqual(note["deckName"], "German Vocab a2")
        self.assertEqual(
            note["fields"]["Front"],
            "Der Tisch steht am Fenster.<br><br><b>Tisch</b>",
        )
        self.assertIn("<b>der Tisch</b>", note["fields"]["Back"])
        self.assertIn("Plural: Tische", note["fields"]["Back"])
        self.assertIn("<b>Pronunciation:</b> TISH", note["fields"]["Back"])
        self.assertIn("Front sentence:", note["fields"]["Back"])
        self.assertIn("The table stands at the window.", note["fields"]["Back"])
        self.assertIn("Ich kaufe einen Tisch.", note["fields"]["Back"])
        self.assertIn("I am buying a table.", note["fields"]["Back"])
        self.assertIn("<b>Note:</b> class word", note["fields"]["Back"])

    def test_to_note_uses_deck_from_environment(self):
        with patch.dict(os.environ, {"ANKI_DECK": "My German Deck"}):
            note = german_to_anki.to_note(self.card("Tisch"), "")

        self.assertEqual(note["deckName"], "My German Deck")

    def test_load_env_file_loads_anki_deck(self):
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False
        ) as env_file:
            env_file.write("ANKI_DECK=German Vocab a2\n")
            path = env_file.name
        try:
            with (
                patch.object(german_to_anki, "ENV_FILE", path),
                patch.dict(os.environ, {}, clear=True),
            ):
                german_to_anki.load_env_file()
                self.assertEqual(german_to_anki.get_deck(), "German Vocab a2")
        finally:
            os.unlink(path)

    def test_to_note_falls_back_to_word_for_blank_front_sentence(self):
        card = self.card("Tisch")

        self.assertEqual(german_to_anki.to_note(card, "")["fields"]["Front"], "Tisch")

    def test_to_note_marks_irregular_verb_on_front(self):
        card = german_to_anki.Card(
            word="gefallen",
            article="",
            part_of_speech="verb",
            plural="",
            english="to please",
            pronunciation="ge-FAL-en",
            irregular_verb=True,
            front_sentence="Das Essen hat allen gut gefallen.",
        )

        note = german_to_anki.to_note(card, "")

        self.assertEqual(
            note["fields"]["Front"],
            "Das Essen hat allen gut gefallen.<br><br><b>gefallen *</b>",
        )


if __name__ == "__main__":
    unittest.main()
