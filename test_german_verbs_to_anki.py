import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import german_verbs_to_anki


class GermanVerbCardsTests(unittest.TestCase):
    @staticmethod
    def card_fields(**overrides):
        fields = {
            "infinitive": "gehen",
            "english": "to go",
            "part_of_speech": "verb",
            "verb_type": "irregular",
            "praesens_er_sie_es": "geht",
            "praeteritum": "ging",
            "partizip_ii": "gegangen",
            "auxiliary": "sein",
            "auxiliary_meaning": "to be",
            "verb_pattern": "gehen → geht → ging → gegangen",
            "auxiliary_pattern": "sein + gegangen",
            "pronunciation": "GAY-en",
            "front_present": "Ich gehe jeden Tag zur Schule.",
            "front_perfect": "Ich bin jeden Tag zur Schule gegangen.",
            "front_past": "Ich ging jeden Tag zur Schule.",
            "back_present_en": "I go to school every day.",
            "back_perfect_en": "I went to school every day.",
            "back_past_en": "I went to school every day.",
            "example_de": "Er ging nach Hause. / Ich bin nach Hause gegangen.",
            "example_en": "He went home. / I went home.",
        }
        fields.update(overrides)
        return fields

    def test_read_entries_merges_duplicate_infinitives_and_notes(self):
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False
        ) as input_file:
            input_file.write("gehen - Ich gehe zur Schule. | class\n")
            input_file.write("GEHEN - context: Ich gehe nach Hause. | unit 2\n")
            path = input_file.name
        try:
            entries, duplicates = german_verbs_to_anki.read_entries(path)
        finally:
            os.unlink(path)

        self.assertEqual(duplicates, 1)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][0], "gehen - Ich gehe zur Schule.")
        self.assertIn("class", entries[0][1])
        self.assertIn("unit 2", entries[0][1])

    def test_call_groq_preserves_supplied_sentence_as_front_present(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({"cards": [self.card_fields()]})
                    )
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_kwargs: response)
            )
        )

        cards = german_verbs_to_anki.call_groq(
            client, ["gehen - Ich gehe heute zur Schule."]
        )

        self.assertEqual(cards[0].front_present, "Ich gehe heute zur Schule.")

    def test_note_has_only_german_sentences_on_front_and_ordered_back(self):
        card = german_verbs_to_anki.VerbCard(**self.card_fields())

        note = german_verbs_to_anki.to_note(card, "")

        self.assertEqual(note["deckName"], "German Verbs")
        self.assertIn("<b>gehen</b>", note["fields"]["Front"])
        self.assertIn("Ich gehe jeden Tag zur Schule.", note["fields"]["Front"])
        self.assertNotIn("I go to school", note["fields"]["Front"])
        back = note["fields"]["Back"]
        self.assertLess(back.index("gehen → geht → ging → gegangen"), back.index("sein + gegangen"))
        self.assertLess(back.index("sein + gegangen"), back.index("Meaning:"))
        self.assertLess(back.index("Meaning:"), back.index("Infinitiv:"))
        self.assertLess(back.index("Infinitiv:"), back.index("Translations"))
        self.assertLess(back.index("Translations"), back.index("Additional examples"))
        self.assertEqual(note["modelName"], "Basic")

    def test_note_verb_key_uses_bold_infinitive_not_conjugated_sentences(self):
        note = {
            "fields": {
                "Front": {
                    "value": (
                        "<b>gehen</b><br><br><b>Präsens:</b> Ich gehe."
                        "<br><b>Perfekt:</b> Ich bin gegangen."
                    )
                }
            }
        }

        self.assertEqual(german_verbs_to_anki.note_verb_key(note), "gehen")

    def test_existing_backup_verb_is_skipped_without_anki_or_groq(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = os.path.join(directory, "verbs.txt")
            backup_path = os.path.join(directory, "verbs_backup.tsv")
            with open(input_path, "w", encoding="utf-8") as input_file:
                input_file.write("GEHEN\n")
            with open(backup_path, "w", encoding="utf-8", newline="") as backup_file:
                backup_file.write("verb\tadded\ngehen\t2026-12-29\n")

            with (
                patch("sys.argv", ["german_verbs_to_anki.py", input_path]),
                patch.object(german_verbs_to_anki, "BACKUP_FILE", backup_path),
                patch.object(german_verbs_to_anki, "load_env_file"),
                patch.object(german_verbs_to_anki, "anki") as anki,
                patch.object(german_verbs_to_anki, "Groq") as groq,
            ):
                german_verbs_to_anki.main()

            anki.assert_not_called()
            groq.assert_not_called()
            with open(input_path, encoding="utf-8") as input_file:
                self.assertEqual(input_file.read(), "")

    def test_to_note_limits_additional_examples_to_two(self):
        card = german_verbs_to_anki.VerbCard(**self.card_fields(
            example_de="Eins. / Zwei. / Drei.",
            example_en="One. / Two. / Three.",
        ))

        note = german_verbs_to_anki.to_note(card, "")

        self.assertIn("Eins.", note["fields"]["Back"])
        self.assertIn("Zwei.", note["fields"]["Back"])
        self.assertNotIn("Drei.", note["fields"]["Back"])


if __name__ == "__main__":
    unittest.main()
