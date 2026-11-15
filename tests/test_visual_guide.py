import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from PIL import Image

from cain.answers import Mark, parse_extended, validated_mark
from cain.core import CainError
from cain.engine import Engine, command, final_message
from cain.knowledge import explicit_route, game_goal, is_read_question, is_web_question
from cain.visual_guide import RecentCue, arrow_path, crop_box, target_rect, unchanged, zoom_layout
from test_lifecycle import FakeProcess


class VisualAndResearchTests(unittest.TestCase):
    def test_engine_returns_structured_answer_in_guide_mode(self):
        with patch("cain.engine.find_codex", return_value=Path("codex.exe")), \
             patch("cain.engine.subprocess.Popen", return_value=FakeProcess(completed=True)):
            answer = Engine().answer("Find the button", None, threading.Event(), flavor="guide")
        self.assertEqual(answer.spoken, "old answer")
        self.assertIsNone(answer.mark)

    def test_marks_stay_inside_the_capture(self):
        valid = dict(kind="circle", left=100, top=200, right=305, bottom=404)
        self.assertEqual(validated_mark(valid).pixels((800, 500)), (80, 100, 244, 202))
        for invalid in ({**valid, "left": -1}, {**valid, "right": 1001},
                        {**valid, "top": False}, {**valid, "kind": "command"},
                        dict(kind="zoom", left=0, top=0, right=1000, bottom=1000)):
            self.assertIsNone(validated_mark(invalid))

    def test_screen_changes_and_foreground_switch_fail_closed(self):
        original = Image.new("RGB", (50, 40), "black")
        changed = original.copy()
        changed.paste("white", (2, 2, 32, 20))
        self.assertFalse(unchanged(original, changed))
        self.assertTrue(unchanged(original, original.copy()))
        with patch("cain.visual_guide.foreground", return_value=42), patch("cain.visual_guide.monitor_rect") as monitor:
            self.assertIsNone(target_rect(("desktop", ((5, 5), (0, 0, 800, 600))), 15))
            monitor.assert_not_called()

    def test_followup_reuses_only_the_same_visible_target(self):
        frame = Image.new("RGB", (400, 300), "black")
        mark = Mark("circle", (100, 200, 250, 320), "Stash")
        box = mark.pixels(frame.size)
        frame.paste("white", box)
        rect = (-400, 0, 0, 300)
        cue = RecentCue(mark, "desktop", rect, 10, frame.crop(crop_box(box, frame.size, 8)))
        anchor = (("desktop", ((-200, 150), rect)), 10)
        for phrase in ("Where is it?", "Which one?", "Hey Cain, could you show me again?"):
            result = cue.followup(phrase, frame, anchor)
            self.assertEqual(result.mark, mark)
            self.assertIn("Stash is near the upper left", result.spoken)
        for phrase in ("I still can’t see it!", "Could you zoom in a little?"):
            self.assertEqual(cue.followup(phrase, frame, anchor).mark.kind, "zoom")
        self.assertIsNone(cue.followup("Where is the exit?", frame, anchor))
        self.assertIsNone(cue.followup("Which one?", frame, (anchor[0], 11)))
        self.assertIsNone(cue.followup("Which one?", frame, (("desktop", ((50, 50), (0, 0, 400, 300))), 10)))
        frame.paste("black", box)
        self.assertIsNone(cue.followup("Where is it?", frame, anchor))

    def test_zoom_stays_by_the_target_and_arrow_stays_clear(self):
        size, box = (1920, 1080), (800, 760, 930, 800)
        scale, x, y = zoom_layout(box, size, (142, 52))
        inset = (x, y, x+round(142*scale), y+round(52*scale))
        self.assertGreater(scale, 1)
        self.assertEqual(x, box[2]+12)
        self.assertLess(y, box[1])
        self.assertGreater(inset[3], box[3])
        points = arrow_path(box, size, inset)
        self.assertTrue(points)
        for px, py in points:
            self.assertFalse(inset[0] <= px <= inset[2] and inset[1] <= py <= inset[3])
            self.assertFalse(box[0] <= px <= box[2] and box[1] <= py <= box[3])

    def test_only_matching_numeric_observations_produce_stat_deltas(self):
        value = dict(spoken="This is a tradeoff.", mark=None, comparison=[
            dict(stat="fire_resist", equipped=18, candidate=42),
            dict(stat="lightning_resist", equipped=27, candidate=16),
            dict(stat="cold_resist", equipped=None, candidate=16)])
        answer = parse_extended(json.dumps(value), "guide")
        self.assertIn("Fire resistance up by 24 percentage points.", answer.spoken)
        self.assertIn("Lightning resistance down by 11 percentage points.", answer.spoken)
        self.assertNotIn("Cold", answer.spoken)

    def test_research_accepts_only_web_events_and_text(self):
        exe, folder = Path("codex.exe"), Path("fixture")
        self.assertIn('web_search="live"', command(exe, folder, [], research=True))
        with self.assertRaises(CainError):
            command(exe, folder, [Path("image.png")], research=True)
        event = json.dumps({"type":"item.completed", "item":{"type":"web_search"}})
        answer = json.dumps({"type":"item.completed", "item":{"type":"agent_message",
            "text":json.dumps({"spoken":"A sourced answer.", "sources":["https://example.com/patch"], "clarification":None})}})
        result = final_message(event+"\n"+answer, flavor="research")
        self.assertEqual(result.sources, ("https://example.com/patch",))
        self.assertFalse(final_message(answer, flavor="research").sources)
        with self.assertRaises(CainError):
            final_message(event+"\n"+answer)
        forbidden = json.dumps({"type":"item.completed", "item":{"type":"command_execution"}})
        with self.assertRaises(CainError):
            final_message(forbidden+"\n"+answer, flavor="research")
        self.assertIn("couldn't verify",parse_extended(json.dumps({"spoken":"It costs 70.",
                              "sources":["javascript:bad"],"clarification":None}), "research").spoken)

    def test_voice_intents(self):
        self.assertTrue(is_read_question("Cain, could you read this to me?"))
        self.assertFalse(is_read_question("Can you read this map and tell me where to go?"))
        self.assertTrue(is_web_question("What changed this Ladder season?"))
        self.assertFalse(is_web_question("What changed in this file?"))
        self.assertEqual(game_goal("Remember my goal is to finish Nightmare."), "to finish Nightmare.")
        self.assertFalse(game_goal("I might finish Nightmare."))

    def test_catalog_route_gives_one_step_and_respects_classic(self):
        question = "How do I get from Harrogath to Frigid Highlands?"
        self.assertIn("Bloody Foothills", explicit_route(question, "LoD"))
        self.assertIsNone(explicit_route(question, "Classic"))
        self.assertIsNone(explicit_route("How do I get from here to Dark Wood?", ""))
