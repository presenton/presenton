"""Regression tests for the final-review findings (C1 list patches, C3 slide-edit ui, C4 imported decks,
I4 one-line errors, I7 paid-task recovery)."""

import json
import tempfile
import unittest
from pathlib import Path

from stub_server import RawResponse, StubServer, run_deck, sequence
from test_deck_edit import DECK_ID, THEME, deck

import decklib

P = "/api/v1/ppt/presentation"
NO_MEDIA = {("GET", f"{P}/{DECK_ID}/speaker-notes/tts"): (200, {"audios": []}),
            ("GET", f"{P}/{DECK_ID}/videos"): (200, {"videos": []})}


def patch(index, content):
    return {"slides": [{"index": index, "content": content}]}


class ListPatchTests(unittest.TestCase):
    """C1: /presentation/edit merges lists element by element, so a patch must keep each list's length."""

    def test_check_patch_list_length_mismatch(self):
        errors = decklib.check_patch(deck(), patch(2, {"stats": {"items": [{"value": "1", "label": "a"},
                                                                           {"value": "2", "label": "b"}]}}))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stats.items", errors[0])
        self.assertIn("set-content", errors[0])

    def test_check_patch_empty_list_refused(self):
        errors = decklib.check_patch(deck(), patch(2, {"stats": {"items": []}}))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stats.items", errors[0])

    def test_check_patch_list_element_key_typo(self):
        errors = decklib.check_patch(deck(), patch(2, {"stats": {"items": [{"valu": "40", "label": "teams"}]}}))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("stats.items.0.valu", errors[0])

    def test_check_patch_type_mismatch(self):
        errors = decklib.check_patch(deck(), patch(0, {"title_block": {"title": {"text": "x"}}}))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("title_block.title", errors[0])

    def test_check_patch_new_container_key_refused_even_with_flag(self):
        errors = decklib.check_patch(deck(), patch(0, {"title_block": {"extra": {"a": 1}}}), allow_new_keys=True)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("title_block.extra", errors[0])

    def test_check_patch_same_length_list_ok(self):
        self.assertEqual(decklib.check_patch(deck(), patch(2, {"stats": {"items": [{"value": "40", "label": "teams"}]}})),
                         [])

    def test_check_content_replace_allows_new_lengths_but_not_typos(self):
        current = deck()["slides"][2]["content"]
        ok = {"stats": {"items": [{"value": "1", "label": "a"}, {"value": "2", "label": "b"}]}}
        self.assertEqual(decklib.check_content_replace(current, ok), [])
        typo = {"stats": {"itemz": []}}
        self.assertTrue(any("stats.itemz" in e for e in decklib.check_content_replace(current, typo)))
        bad_item = {"stats": {"items": [{"valu": "1", "label": "a"}]}}
        self.assertTrue(any("stats.items.0.valu" in e for e in decklib.check_content_replace(current, bad_item)))


class RebuildTests(unittest.TestCase):
    """set-content and slide-edit rebuild the slide's ui: PATCH /update with ui=null, then an empty /edit."""

    def _routes(self, first, updates, edits, after=None):
        routes = dict(NO_MEDIA)
        routes[("GET", f"{P}/{DECK_ID}")] = sequence((200, first), (200, after or first))
        routes[("PATCH", f"{P}/update")] = lambda r: (updates.append(r["json"]) or (200, {**first, "slides": []}))
        routes[("POST", f"{P}/edit")] = lambda r: (edits.append(r["json"]) or (200, {"path": "/x.pptx"}))
        return routes

    def test_set_content_rebuilds_ui(self):
        updates, edits = [], []
        new = {"stats": {"items": [{"value": "40", "label": "teams"}, {"value": "12", "label": "templates"}]}}
        with tempfile.TemporaryDirectory() as tmp, StubServer(self._routes(deck(), updates, edits)) as stub:
            f = Path(tmp) / "c.json"
            f.write_text(json.dumps(new))
            code, out, err = run_deck(["set-content", DECK_ID, "2", str(f)], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(updates), 1)
        body = updates[0]
        self.assertEqual(body["theme"], THEME)
        target = next(s for s in body["slides"] if s["index"] == 2)
        self.assertIsNone(target["ui"])
        self.assertEqual(target["content"], new)
        self.assertEqual([s["ui"] for s in body["slides"] if s["index"] != 2], [{"components": []}] * 2)
        self.assertEqual(edits, [{"presentation_id": DECK_ID, "slides": [{"index": 2, "content": {}}],
                                  "export_as": "pptx"}])

    def test_set_content_rejects_unknown_keys(self):
        updates, edits = [], []
        with tempfile.TemporaryDirectory() as tmp, StubServer(self._routes(deck(), updates, edits)) as stub:
            f = Path(tmp) / "c.json"
            f.write_text(json.dumps({"statz": {}}))
            code, out, err = run_deck(["set-content", DECK_ID, "2", str(f)], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("statz", err)
        self.assertEqual((updates, edits), ([], []))

    def test_slide_edit_rebuilds_ui_after_llm_edit(self):
        updates, edits = [], []
        after = deck(ids=("s0", "new1", "s2"))
        after["slides"][1]["layout"] = "chart_right"
        routes = self._routes(deck(), updates, edits, after=after)
        routes[("POST", "/api/v1/ppt/slide/edit")] = (200, {"id": "new1", "index": 1, "layout": "chart_right"})
        with StubServer(routes) as stub:
            code, out, err = run_deck(["slide-edit", DECK_ID, "1", "use a chart layout", "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(stub.calls("POST", "/api/v1/ppt/slide/edit")), 1)
        target = next(s for s in updates[0]["slides"] if s["index"] == 1)
        self.assertIsNone(target["ui"])
        self.assertEqual(target["layout"], "chart_right")
        self.assertEqual(edits[0]["slides"], [{"index": 1, "content": {}}])
        self.assertIn("chart_right", out)

    def test_slide_edit_refuses_slide_with_media(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck()),
                  ("GET", f"{P}/{DECK_ID}/speaker-notes/tts"): (200, {"audios": [{"slide_index": 1}]}),
                  ("GET", f"{P}/{DECK_ID}/videos"): (200, {"videos": []})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["slide-edit", DECK_ID, "1", "x", "--yes"], base=stub.url)
        self.assertEqual(code, 2)
        self.assertIn("narration", err)
        self.assertEqual(stub.calls("POST", "/api/v1/ppt/slide/edit"), [])


class ImportedDeckTests(unittest.TestCase):
    """C4: imported decks have no template layout and empty content, so content edits can't change them."""

    def test_edit_refuses_imported_deck(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck(source="pptx")), **NO_MEDIA}
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            f = Path(tmp) / "p.json"
            f.write_text(json.dumps(patch(0, {"title_block": {"title": "x"}})))
            code, out, err = run_deck(["edit", DECK_ID, str(f)], base=stub.url)
            self.assertEqual(code, 1)
            self.assertIn("PowerPoint", err)
            self.assertEqual(stub.calls("POST", f"{P}/edit"), [])

    def test_set_content_refuses_imported_deck(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck(source="pptx")), **NO_MEDIA}
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            f = Path(tmp) / "c.json"
            f.write_text(json.dumps({"title_block": {"title": "x", "subtitle": "y"}}))
            code, out, err = run_deck(["set-content", DECK_ID, "0", str(f)], base=stub.url)
            self.assertEqual(code, 1)
            self.assertIn("PowerPoint", err)
            self.assertEqual(stub.calls("PATCH", f"{P}/update"), [])


class OneLineErrorTests(unittest.TestCase):
    """I4: a wrong base URL or a cut connection gives one readable line, not a traceback."""

    def test_html_response_is_one_line_error(self):
        routes = {("GET", "/api/v1/ppt/template/all"): (200, RawResponse(b"<!doctype html><title>Sign in</title>"))}
        for argv in (["whoami"], ["templates"]):
            with self.subTest(argv=argv), StubServer(routes) as stub:
                code, out, err = run_deck(argv, base=stub.url)
                self.assertEqual(code, 1, err)
                self.assertNotIn("Traceback", err)
                self.assertIn(stub.url, err)
                self.assertIn("not JSON", err)

    def test_truncated_body_is_one_line_error(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, RawResponse(b'{"id": "x"', "application/json", 5000))}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["show", DECK_ID], base=stub.url)
        self.assertEqual(code, 1, err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)


class PaidTaskRecoveryTests(unittest.TestCase):
    """I7: a blip while waiting on a paid task must not lose the task id or invite a paid re-run."""

    def test_task_wait_retries_transient_errors(self):
        route = sequence((502, {"detail": "bad gateway"}), (200, {"id": "t1", "status": "completed"}))
        with StubServer({("GET", "/api/v1/async-tasks/status/t1"): route}) as stub:
            code, out, err = run_deck(["task", "t1", "--wait"], base=stub.url)
        self.assertEqual(code, 0, err)

    def test_paid_wait_failure_names_task_and_forbids_rerun(self):
        routes = {("POST", f"{P}/{DECK_ID}/speaker-notes/tts/async"): (200, {"id": "t5", "status": "pending"}),
                  ("GET", "/api/v1/async-tasks/status/t5"): (503, {"detail": "down"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["tts", DECK_ID, "--language", "en", "--yes", "--wait"], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("t5", err)
        self.assertIn("deck.py task t5 --wait", err)
        self.assertIn("re-run", err)
        self.assertEqual(len(stub.calls("POST", f"{P}/{DECK_ID}/speaker-notes/tts/async")), 1)

    def test_edit_server_error_says_may_be_applied(self):
        routes = {("GET", f"{P}/{DECK_ID}"): (200, deck()), **NO_MEDIA,
                  ("POST", f"{P}/edit"): (500, {"detail": "export failed"})}
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            f = Path(tmp) / "p.json"
            f.write_text(json.dumps(patch(0, {"title_block": {"title": "New"}})))
            code, out, err = run_deck(["edit", DECK_ID, str(f)], base=stub.url)
        self.assertEqual(code, 1)
        self.assertIn("re-pull", err)


if __name__ == "__main__":
    unittest.main()
