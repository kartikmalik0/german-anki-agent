import json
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

    def test_to_note_uses_front_sentence_and_formats_paired_examples(self):
        card = german_to_anki.Card(
            word="Tisch",
            article="der",
            part_of_speech="noun",
            plural="Tische",
            english="table",
            pronunciation="TISH",
        )

        note = german_to_anki.to_note(card, "class word")

        self.assertEqual(
            note["fields"]["Front"],
            "Tisch",
        )
        self.assertIn("<b>der Tisch</b>", note["fields"]["Back"])
        self.assertIn("Plural: Tische", note["fields"]["Back"])
        self.assertIn("<b>Pronunciation:</b> TISH", note["fields"]["Back"])
        self.assertIn("<b>Note:</b> class word", note["fields"]["Back"])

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
        )

        note = german_to_anki.to_note(card, "")

        self.assertEqual(note["fields"]["Front"], "gefallen *")


if __name__ == "__main__":
    unittest.main()
