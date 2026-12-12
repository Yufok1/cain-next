import json
from pathlib import Path
import tempfile
import unittest

from cain.character import character_update, character_context
from cain.core import make_prompt
from cain.preferences import Preferences
from cain.answers import parse_extended, research_prompt


class CharacterKnowledgeTests(unittest.TestCase):
    def test_only_explicit_facts_are_remembered(self):
        self.assertEqual(character_update("Remember my character is a level 42 Paladin, offline, Nightmare."),
                         {"class": "Paladin", "difficulty": "Nightmare", "mode": "Offline", "level": 42})
        for text in ("Should I play a Paladin?", "Remember my class is not a Paladin", "Remember my level is 150"):
            self.assertIsNone(character_update(text))
        self.assertEqual(character_update("Forget my character"), {"clear": True})
        self.assertEqual(character_update("Remember my mode is non-ladder"), {"mode": "Online Non-Ladder"})

    def test_character_roundtrip_and_legacy_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preferences.json"
            path.write_text('{"voice_rate": 1}', encoding="utf-8")
            self.assertEqual(Preferences.load(path).character, {})
            self.assertEqual(Preferences.load(path).silence_seconds, 2)
            path.write_text('{"silence_seconds": 2, "talk_key": "F7"}', encoding="utf-8")
            self.assertEqual(Preferences.load(path).silence_seconds, 2)
            path.write_text('{"silence_seconds": 2}', encoding="utf-8")
            self.assertEqual(Preferences.load(path).silence_seconds, 2)
            prefs = Preferences(character={"class": "Paladin", "level": 42})
            prefs.save(path)
            loaded = Preferences.load(path)
            self.assertEqual(loaded.character, prefs.character)
            self.assertIn("Paladin", character_context(loaded))

    def test_catalog_lookup_and_research_keep_subject_and_units(self):
        prompt = make_prompt("ask", "What runes make Enigma?")
        self.assertIn("Jah then Ith then Ber", prompt)
        answer = parse_extended(json.dumps({"spoken": "More life.", "mark": None, "lookup": None,
                    "comparison": [{"stat": "life", "equipped": 20, "candidate": 45}]}), "guide")
        self.assertIn("Life up by 25.", answer.spoken)
        self.assertNotIn("percentage", answer.spoken)
        research = research_prompt("What is this worth?", observation="Spirit sword, 35% faster cast rate")
        self.assertIn("Spirit sword", research)

    def test_visible_item_prompt_stays_short_and_keeps_player_goal(self):
        from cain.knowledge import is_visible_item_question
        question = "What stats does this item have?"
        self.assertTrue(is_visible_item_question(question))
        self.assertFalse(is_visible_item_question("What is this season's new runeword?"))
        short = make_prompt("ask", question, "Paladin", source="game",
                            goal="Improve resistances", visible_item=True)
        self.assertIn("Improve resistances", short)
        self.assertIn(question, short)
        self.assertNotIn("DIABLO REFERENCE", short)
