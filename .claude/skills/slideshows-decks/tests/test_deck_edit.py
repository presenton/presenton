import json
import tempfile
import unittest
import uuid
from pathlib import Path

from stub_server import StubServer, run_deck, sequence

import decklib

P = "/api/v1/ppt/presentation"
DECK_ID = "22222222-2222-2222-2222-222222222222"
THEME = {"primary": "#0b5cff", "background": "#ffffff", "fonts": {"textFont": {"name": "Inter"}}}


def deck(source=None, ids=("s0", "s1", "s2")):
    return {
        "id": DECK_ID, "title": "Q3 update", "source": source, "theme": THEME,
        "slides": [
            {"id": ids[0], "presentation": DECK_ID, "index": 0, "layout": "title_slide", "layout_group": "modern",
             "content": {"title_block": {"title": "Q3 update", "subtitle": "Growth"}}, "ui": {"components": []},
             "speaker_note": "Hello", "properties": None},
            {"id": ids[1], "presentation": DECK_ID, "index": 1, "layout": "image_right", "layout_group": "modern",
             "content": {"body": {"heading": "Editor",
                                  "photo": {"image_url": "/app_data/images/old.png", "image_prompt": "editor"},
                                  "badge": {"icon_url": "/static/icons/star.svg", "icon_query": "star"}}},
             "ui": {"components": []}, "speaker_note": "Note 1", "properties": {"name": "Editor"}},
            {"id": ids[2], "presentation": DECK_ID, "index": 2, "layout": "kpis", "layout_group": "modern",
             "content": {"stats": {"items": [{"value": "12", "label": "teams"}]}}, "ui": {"components": []},
             "speaker_note": "Note 2", "properties": None},
        ],
    }


def spec(**over):
    base = {"content": "A sales deck about Slideshows", "template": "modern",
            "slides_markdown": ["# Title", "# Problem", "# Solution"],
            "include_title_slide": True, "include_table_of_contents": False}
    base.update(over)
    return base


class GenerateBodyTests(unittest.TestCase):
    def test_build_generate_body_appends_no_invented_numbers(self):
        body = decklib.build_generate_body(spec())
        self.assertEqual(body["instructions"], decklib.NO_INVENTED_NUMBERS)
        self.assertEqual(body["export_as"], "pptx")
        self.assertEqual(body["slides_markdown"], ["# Title", "# Problem", "# Solution"])
        body = decklib.build_generate_body(spec(instructions="Audience: CTOs."))
        self.assertTrue(body["instructions"].startswith("Audience: CTOs."))
        self.assertEqual(body["instructions"].count(decklib.NO_INVENTED_NUMBERS), 1)
        again = decklib.build_generate_body(spec(instructions=body["instructions"]))
        self.assertEqual(again["instructions"].count(decklib.NO_INVENTED_NUMBERS), 1)

    def test_build_generate_body_rejects_smart_and_unknown_keys(self):
        with self.assertRaises(ValueError):
            decklib.build_generate_body(spec(generation_mode="smart"))
        with self.assertRaises(ValueError):
            decklib.build_generate_body(spec(foo=1))

    def test_build_generate_body_requires_explicit_title_and_toc(self):
        for key in ("include_title_slide", "include_table_of_contents"):
            s = spec()
            del s[key]
            with self.assertRaisesRegex(ValueError, key):
                decklib.build_generate_body(s)

    def test_build_generate_body_limits(self):
        with self.assertRaises(ValueError):
            decklib.build_generate_body(spec(slides_markdown=[]))
        with self.assertRaises(ValueError):
            decklib.build_generate_body(spec(slides_markdown=["# s"] * 51))
        for missing in ("content", "template"):
            s = spec()
            del s[missing]
            with self.assertRaisesRegex(ValueError, missing):
                decklib.build_generate_body(s)


class CheckPatchTests(unittest.TestCase):
    def test_check_patch_unknown_index(self):
        errors = decklib.check_patch(deck(), {"slides": [{"index": 7, "content": {}}]})
        self.assertEqual(len(errors), 1)
        self.assertIn("7", errors[0])
        dup = decklib.check_patch(deck(), {"slides": [{"index": 1, "content": {}}, {"index": 1, "content": {}}]})
        self.assertTrue(any("duplicate" in e for e in dup), dup)

    def test_check_patch_unknown_key(self):
        patch = {"slides": [{"index": 0, "content": {"title_block": {"title_text": "New"}}}]}
        errors = decklib.check_patch(deck(), patch)
        self.assertEqual(len(errors), 1)
        self.assertIn("title_block.title_text", errors[0])
        self.assertIn("title", errors[0])  # names the keys that do exist
        ok = {"slides": [{"index": 0, "content": {"title_block": {"title": "New"}}},
                         {"index": 2, "content": {"stats": {"items": [{"value": "40", "label": "teams"}]}}}]}
        self.assertEqual(decklib.check_patch(deck(), ok), [])  # same-length lists merge element by element

    def test_check_patch_allows_new_keys_flag(self):
        patch = {"slides": [{"index": 0, "content": {"title_block": {"title_text": "New"}}}]}
        self.assertEqual(decklib.check_patch(deck(), patch, allow_new_keys=True), [])

    def test_check_patch_image_needs_url(self):
        patch = {"slides": [{"index": 1, "content": {"body": {"photo": {"image_prompt": "new editor"}}}}]}
        errors = decklib.check_patch(deck(), patch)
        self.assertEqual(len(errors), 1)
        self.assertIn("body.photo", errors[0])
        self.assertIn("image_url", errors[0])
        ok = {"slides": [{"index": 1, "content": {"body": {"photo": {"image_url": "/app_data/images/new.png",
                                                                     "image_prompt": "new editor"}}}}]}
        self.assertEqual(decklib.check_patch(deck(), ok), [])


class SlideListTests(unittest.TestCase):
    def test_slides_clone_new_id_and_reindex(self):
        slides = decklib.slides_clone(deck(), 1, after=2)
        self.assertEqual([s["index"] for s in slides], [0, 1, 2, 3])
        clone = slides[3]
        uuid.UUID(clone["id"])  # a real uuid
        self.assertNotIn(clone["id"], {"s0", "s1", "s2"})
        self.assertEqual(clone["layout"], "image_right")
        self.assertEqual(clone["content"], deck()["slides"][1]["content"])
        self.assertEqual(clone["speaker_note"], "")
        self.assertEqual(clone["presentation"], DECK_ID)
        self.assertEqual([s["id"] for s in slides[:3]], ["s0", "s1", "s2"])
        front = decklib.slides_clone(deck(), 2, after=-1)
        self.assertEqual(front[0]["layout"], "kpis")
        self.assertEqual([s["index"] for s in front], [0, 1, 2, 3])
        with self.assertRaises(ValueError):
            decklib.slides_clone(deck(), 9, after=0)

    def test_slides_drop_reindexes(self):
        slides = decklib.slides_drop(deck(), [0])
        self.assertEqual([(s["id"], s["index"]) for s in slides], [("s1", 0), ("s2", 1)])
        with self.assertRaises(ValueError):
            decklib.slides_drop(deck(), [0, 1, 2])

    def test_update_body_keeps_theme(self):
        captured = {}

        def update(req):
            captured.update(req["json"])
            return 200, {**deck(), "slides": req["json"]["slides"]}

        with StubServer({("GET", f"{P}/{DECK_ID}"): (200, deck()), ("PATCH", f"{P}/update"): update}) as stub:
            code, out, err = run_deck(["drop-slide", DECK_ID, "1"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(captured["theme"], THEME)
        self.assertEqual(captured["id"], DECK_ID)
        self.assertEqual([(s["id"], s["index"]) for s in captured["slides"]], [("s0", 0), ("s2", 1)])


class EditCommandTests(unittest.TestCase):
    def _patch_file(self, tmp, slides):
        f = Path(tmp) / "patch.json"
        f.write_text(json.dumps({"slides": slides}))
        return str(f)

    def test_edit_refuses_when_media_exists(self):
        routes = {
            ("GET", f"{P}/{DECK_ID}"): (200, deck()),
            ("GET", f"{P}/{DECK_ID}/speaker-notes/tts"): (200, {"audios": [{"slide_index": 2, "slide_id": "s2"}]}),
            ("GET", f"{P}/{DECK_ID}/videos"): (200, {"videos": []}),
            ("POST", f"{P}/edit"): (200, {"presentation_id": DECK_ID, "path": "/app_data/exports/q3.pptx",
                                          "edit_path": f"/presentation?id={DECK_ID}"}),
        }
        patch = [{"index": 2, "content": {"stats": {"items": [{"value": "40", "label": "teams"}]}}}]
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            pf = self._patch_file(tmp, patch)
            code, out, err = run_deck(["edit", DECK_ID, pf], base=stub.url)
            self.assertEqual(code, 2)
            self.assertEqual(stub.calls("POST", f"{P}/edit"), [])
            self.assertIn("2", err)
            self.assertRegex(err, r"narration|avatar")
            self.assertIn("deleted", err)
            code, out, err = run_deck(["edit", DECK_ID, pf, "--yes"], base=stub.url)
            self.assertEqual(code, 0, err)
            self.assertEqual(len(stub.calls("POST", f"{P}/edit")), 1)

    def test_edit_missing_media_endpoints_mean_no_media(self):
        routes = {
            ("GET", f"{P}/{DECK_ID}"): (200, deck()),
            ("GET", f"{P}/{DECK_ID}/speaker-notes/tts"): (404, {"detail": "none"}),
            ("GET", f"{P}/{DECK_ID}/videos"): (422, {"detail": "not a template deck"}),
            ("POST", f"{P}/edit"): (200, {"presentation_id": DECK_ID, "path": "/x.pptx", "edit_path": "/p"}),
        }
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            pf = self._patch_file(tmp, [{"index": 0, "content": {"title_block": {"title": "New"}}}])
            code, out, err = run_deck(["edit", DECK_ID, pf], base=stub.url)
        self.assertEqual(code, 0, err)

    def test_edit_rejects_invalid_patch_without_calling(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck())}
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            pf = self._patch_file(tmp, [{"index": 0, "content": {"title_block": {"titel": "typo"}}}])
            code, out, err = run_deck(["edit", DECK_ID, pf], base=stub.url)
            self.assertEqual(code, 1)
            self.assertIn("title_block.titel", err)
            self.assertEqual(stub.calls("POST", f"{P}/edit"), [])

    def test_edit_posts_one_batched_request_and_prints_new_ids(self):
        get_route = sequence((200, deck()), (200, deck(ids=("n0", "n1", "n2"))))
        posted = []

        def edit(req):
            posted.append(req["json"])
            return 200, {"presentation_id": DECK_ID, "path": "/app_data/exports/q3.pptx", "edit_path": "/p"}

        routes = {
            ("GET", f"{P}/{DECK_ID}"): get_route,
            ("GET", f"{P}/{DECK_ID}/speaker-notes/tts"): (200, {"audios": []}),
            ("GET", f"{P}/{DECK_ID}/videos"): (200, {"videos": []}),
            ("POST", f"{P}/edit"): edit,
        }
        patch = [{"index": i, "content": {}} for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            pf = self._patch_file(tmp, patch)
            code, out, err = run_deck(["edit", DECK_ID, pf], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0]["presentation_id"], DECK_ID)
        self.assertEqual([s["index"] for s in posted[0]["slides"]], [0, 1, 2])
        for i in range(3):
            self.assertIn(f"{i} → n{i}", out)
        self.assertIn("/app_data/exports/q3.pptx", out)


class SlideEditAndMiscTests(unittest.TestCase):
    def test_slide_edit_refuses_imported_deck(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck(source="pptx"))}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["slide-edit", DECK_ID, "1", "use a chart layout", "--yes"], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("PowerPoint", err)
        self.assertEqual(stub.calls("POST", "/api/v1/ppt/slide/edit"), [])

    def test_slide_edit_resolves_slide_id_by_index(self):
        sent = []

        def edit(req):
            sent.append(req["json"])
            return 200, {"id": "new1", "index": 1, "layout": "chart_right"}

        after = deck(ids=("s0", "new1", "s2"))
        after["slides"][1]["layout"] = "chart_right"
        routes = {("GET", f"{P}/{DECK_ID}"): sequence((200, deck()), (200, after)),
                  ("POST", "/api/v1/ppt/slide/edit"): edit,
                  ("PATCH", f"{P}/update"): (200, after),
                  ("POST", f"{P}/edit"): (200, {"path": "/x.pptx"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["slide-edit", DECK_ID, "1", "use a chart layout", "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(sent, [{"id": "s1", "prompt": "use a chart layout"}])
        self.assertIn("new1", out)
        self.assertIn("chart_right", out)

    def test_duplicate_prints_new_id(self):
        routes = {("POST", f"{P}/{DECK_ID}/duplicate"): (200, {**deck(), "id": "33333333-3333-3333-3333-333333333333"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["duplicate", DECK_ID], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("33333333-3333-3333-3333-333333333333", out)

    def test_generate_posts_body_and_waits(self):
        posted = []

        def gen(req):
            posted.append(req["json"])
            return 200, {"id": "t9", "status": "pending"}

        routes = {
            ("POST", f"{P}/generate/async"): gen,
            ("GET", "/api/v1/async-tasks/status/t9"): sequence(
                (200, {"id": "t9", "status": "pending"}),
                (200, {"id": "t9", "status": "completed", "data": {"presentation_id": DECK_ID}})),
        }
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            f = Path(tmp) / "spec.json"
            f.write_text(json.dumps(spec()))
            code, out, err = run_deck(["generate", "--spec", str(f), "--wait", "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(posted[0]["instructions"], decklib.NO_INVENTED_NUMBERS)
        self.assertIn(DECK_ID, out)

    def test_generate_bad_spec_is_one_line(self):
        with tempfile.TemporaryDirectory() as tmp, StubServer({}) as stub:
            f = Path(tmp) / "spec.json"
            f.write_text(json.dumps(spec(generation_mode="smart")))
            code, out, err = run_deck(["generate", "--spec", str(f), "--yes"], base=stub.url)
            self.assertEqual(code, 1)
            self.assertIn("generation_mode", err)
            self.assertEqual(stub.requests, [])

    def test_upload_sends_multipart_and_prints_url(self):
        got = []

        def upload(req):
            got.append(req)
            return 200, {"id": "a1", "path": "/app_data/images/x.png", "file_url": "/app_data/images/x.png"}

        with tempfile.TemporaryDirectory() as tmp, StubServer({("POST", "/api/v1/ppt/images/upload"): upload}) as stub:
            f = Path(tmp) / "shot.png"
            f.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            code, out, err = run_deck(["upload", str(f)], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("multipart/form-data; boundary=", got[0]["headers"]["Content-Type"])
        self.assertIn(b'name="file"; filename="shot.png"', got[0]["raw"])
        self.assertIn(b"\x89PNG\r\n\x1a\nfake", got[0]["raw"])
        self.assertIn("/app_data/images/x.png", out)

    def test_images_search_prints_urls(self):
        routes = {("GET", "/api/v1/ppt/images/search"): (200, ["https://img/a.jpg", "https://img/b.jpg"])}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["images-search", "team meeting", "--limit", "2"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("query=team+meeting", stub.requests[0]["full_path"])
        self.assertIn("https://img/b.jpg", out)


class ImageSlotTests(unittest.TestCase):
    def test_image_slots_skips_icons_and_joins_boxes(self):
        report = {"slides": [{"index": 1, "images": [
            {"src": "http://localhost:5001/app_data/images/old.png", "box": {"x": 640, "y": 80, "w": 560, "h": 420}},
            {"src": "/static/icons/star.svg", "box": {"x": 10, "y": 10, "w": 32, "h": 32}}]}]}
        slots = decklib.image_slots(deck(), report)
        self.assertEqual(len(slots), 1)
        slot = slots[0]
        self.assertEqual(slot["index"], 1)
        self.assertEqual(slot["path"], ["body", "photo"])
        self.assertEqual(slot["url"], "/app_data/images/old.png")
        self.assertEqual(slot["prompt"], "editor")
        self.assertEqual(slot["box"], {"w": 560, "h": 420})
        self.assertIsNone(decklib.image_slots(deck(), None)[0]["box"])

    def test_slots_command_reads_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "deck.json"
            d.write_text(json.dumps(deck()))
            code, out, err = run_deck(["slots", str(d)], key=None)
        self.assertEqual(code, 0, err)
        self.assertIn("body.photo", out)


if __name__ == "__main__":
    unittest.main()
