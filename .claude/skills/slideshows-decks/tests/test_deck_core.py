import json
import tempfile
import unittest
from pathlib import Path

from stub_server import TEST_KEY, StubServer, run_deck, sequence

T = "/api/v1/ppt/template"
P = "/api/v1/ppt/presentation"
DECK_ID = "11111111-1111-1111-1111-111111111111"


def fixture_deck(source=None, theme=None):
    return {
        "id": DECK_ID,
        "title": "Slideshows for teams",
        "source": source,
        "theme": theme,
        "n_slides": 3,
        "slides": [
            {"id": "s0", "index": 0, "layout": "title_slide",
             "content": {"title_block": {"title": "Slideshows: decks that present themselves"}}},
            {"id": "s1", "index": 1, "layout": "bullets_with_image",
             "content": {"body": {"heading": "Why it matters " + "x" * 80,
                                  "image": {"image_url": "/app_data/images/a.png", "image_prompt": "team"}}}},
            {"id": "s2", "index": 2, "layout": "closing", "content": {}},
        ],
    }


class CoreTests(unittest.TestCase):
    def test_missing_key_message(self):
        code, out, err = run_deck(["list"], key=None)
        self.assertEqual(code, 1)
        self.assertIn("PRESENTON_API_KEY is not set", err)
        self.assertNotIn("Traceback", err)

    def test_unreachable_base_message(self):
        code, out, err = run_deck(["list"], base="http://127.0.0.1:9")
        self.assertEqual(code, 1)
        self.assertIn("cannot reach", err)
        self.assertIn("docker compose up production", err)
        self.assertNotIn("Traceback", err)

    def test_bearer_header_sent(self):
        with StubServer({("GET", f"{T}/all"): (200, {"items": [], "total": 14})}) as stub:
            code, out, err = run_deck(["whoami"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(stub.requests[0]["headers"]["Authorization"], f"Bearer {TEST_KEY}")
        self.assertNotIn(TEST_KEY, out)
        self.assertNotIn(TEST_KEY, err)

    def test_layouts_lists_ids_and_descriptions(self):
        template = {"id": "modern", "layouts": {"layouts": [
            {"id": "title_slide", "description": "Big title with subtitle", "components": []},
            {"id": "bullets_pv01", "description": "Bullets beside the presenter avatar video",
             "components": [{"id": "video_placeholder", "elements": [
                 {"type": "image", "video_placeholder": True}]}]},
        ]}}
        with StubServer({("GET", f"{T}/modern"): (200, template)}) as stub:
            code, out, err = run_deck(["layouts", "modern"], base=stub.url)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        title_line = next(l for l in lines if "title_slide" in l)
        avatar_line = next(l for l in lines if "bullets_pv01" in l)
        self.assertIn("Big title with subtitle", title_line)
        self.assertIn("Bullets beside the presenter avatar video", avatar_line)
        self.assertIn("[avatar]", avatar_line)
        self.assertNotIn("[avatar]", title_line)

    def test_show_summarises_slides(self):
        with StubServer({("GET", f"{P}/{DECK_ID}"): (200, fixture_deck(source="pptx", theme={"primary": "#123456"}))}) as stub:
            code, out, err = run_deck(["show", DECK_ID], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("source=pptx", out)
        self.assertIn("theme: set", out)
        slide_lines = [l for l in out.splitlines() if l.lstrip().startswith(("0 ", "1 ", "2 "))]
        self.assertEqual(len(slide_lines), 3, out)
        self.assertIn("title_slide", slide_lines[0])
        self.assertIn("Slideshows: decks that present themselves", slide_lines[0])
        self.assertIn("bullets_with_image", slide_lines[1])
        quoted = slide_lines[1].split('"')[1]
        self.assertLessEqual(len(quoted), 60)
        self.assertTrue(quoted.startswith("Why it matters"))

    def test_show_reports_missing_theme(self):
        with StubServer({("GET", f"{P}/{DECK_ID}"): (200, fixture_deck())}) as stub:
            code, out, err = run_deck(["show", DECK_ID], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("theme: none", out)

    def test_pull_writes_json(self):
        deck = fixture_deck()
        with tempfile.TemporaryDirectory() as tmp, StubServer({("GET", f"{P}/{DECK_ID}"): (200, deck)}) as stub:
            dest = Path(tmp) / "f.json"
            code, out, err = run_deck(["pull", DECK_ID, "--out", str(dest)], base=stub.url)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(dest.read_text()), deck)

    def test_task_wait_completed(self):
        route = sequence(
            (200, {"id": "t1", "status": "processing", "message": "Generating slides"}),
            (200, {"id": "t1", "status": "completed", "data": {"presentation_id": DECK_ID}}),
        )
        with StubServer({("GET", "/api/v1/async-tasks/status/t1"): route}) as stub:
            code, out, err = run_deck(["task", "t1", "--wait"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(len(stub.requests), 2)
        self.assertIn('"completed"', out)
        self.assertIn(DECK_ID, out)

    def test_task_wait_error(self):
        route = sequence(
            (200, {"id": "t1", "status": "processing"}),
            (200, {"id": "t1", "status": "error", "error": {"detail": "LLM provider quota exceeded"}}),
        )
        with StubServer({("GET", "/api/v1/async-tasks/status/t1"): route}) as stub:
            code, out, err = run_deck(["task", "t1", "--wait"], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("LLM provider quota exceeded", err)

    def test_http_error_is_one_line(self):
        with StubServer({}) as stub:
            code, out, err = run_deck(["show", DECK_ID], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 404", err)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
