import copy
import json
import tempfile
import unittest
from pathlib import Path

from stub_server import StubServer, run_deck, sequence

import decklib

P = "/api/v1/ppt/presentation"
DECK_ID = "44444444-4444-4444-4444-444444444444"
SPEC = {"content": "x", "template": "modern", "slides_markdown": ["# a"],
        "include_title_slide": True, "include_table_of_contents": False}


def scorecard(n=2):
    slide_scores = {d: 4 for d in decklib.SCORE_DIMS}
    return {"round": 1,
            "slides": [{"index": i, "scores": dict(slide_scores), "unsourced_claims": [], "issues": []}
                       for i in range(n)],
            "deck": {"scores": {d: 4 for d in decklib.DECK_DIMS}, "issues": []}}


def report(n=2, issues_total=0):
    return {"presentation_id": DECK_ID, "issues_total": issues_total,
            "slides": [{"index": i, "issues": [], "images": []} for i in range(n)]}


class PaidGuardTests(unittest.TestCase):
    def test_paid_commands_need_yes(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.json"
            spec.write_text(json.dumps(SPEC))
            argv_for = {
                "generate": ["generate", "--spec", str(spec)],
                "slide-edit": ["slide-edit", DECK_ID, "1", "use a chart"],
                "image-generate": ["image-generate", "a team at a whiteboard"],
                "tts": ["tts", DECK_ID, "--language", "en"],
                "avatars": ["avatars", DECK_ID],
                "video": ["video", DECK_ID, "--language", "en"],
            }
            self.assertEqual(set(argv_for), decklib.PAID)
            for name, argv in argv_for.items():
                with self.subTest(command=name), StubServer({}) as stub:
                    code, out, err = run_deck(argv, base=stub.url)
                    self.assertEqual(code, 2, err)
                    self.assertEqual(stub.requests, [])
                    self.assertIn("paid operation", err)
                    self.assertGreater(len(err.split("paid operation:", 1)[1].strip()), 10)

    def test_tts_paid_line_names_slide_count(self):
        routes = {("POST", f"{P}/{DECK_ID}/speaker-notes/tts/async"): (200, {"id": "t1", "status": "pending"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["tts", DECK_ID, "--language", "en", "--slides", "1,2", "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("PAID:", err)
        self.assertIn("2 slide(s)", err)
        self.assertEqual(stub.requests[0]["json"]["slide_indexes"], [1, 2])


class GateTests(unittest.TestCase):
    def test_gate_passes_clean(self):
        ok, reasons = decklib.gate(scorecard(), report())
        self.assertTrue(ok, reasons)
        self.assertEqual(reasons, [])

    def test_gate_fails_unsourced_claim_even_with_top_scores(self):
        card = scorecard()
        card["slides"][1]["scores"] = {d: 5 for d in decklib.SCORE_DIMS}
        card["slides"][1]["unsourced_claims"] = ["Used by 10,000 teams"]
        ok, reasons = decklib.gate(card, report())
        self.assertFalse(ok)
        self.assertTrue(any("slide 1" in r and "10,000 teams" in r for r in reasons), reasons)

    def test_gate_fails_low_or_missing_dimension(self):
        low = scorecard()
        low["slides"][0]["scores"]["density"] = 3
        ok, reasons = decklib.gate(low, report())
        self.assertFalse(ok)
        self.assertTrue(any("slide 0" in r and "density" in r for r in reasons), reasons)
        missing = scorecard()
        del missing["slides"][0]["scores"]["layout_fit"]
        ok, reasons = decklib.gate(missing, report())
        self.assertFalse(ok)
        self.assertTrue(any("layout_fit" in r for r in reasons), reasons)
        ok, _ = decklib.gate(low, report(), min_score=3)
        self.assertTrue(ok)

    def test_gate_fails_render_issues(self):
        ok, reasons = decklib.gate(scorecard(), report(issues_total=2))
        self.assertFalse(ok)
        self.assertTrue(any("2 measured" in r for r in reasons), reasons)

    def test_gate_fails_deck_score(self):
        card = scorecard()
        card["deck"]["scores"]["cta"] = 2
        ok, reasons = decklib.gate(card, report())
        self.assertFalse(ok)
        self.assertTrue(any("deck" in r and "cta" in r for r in reasons), reasons)

    def test_gate_fails_unscored_slide(self):
        ok, reasons = decklib.gate(scorecard(n=2), report(n=3))
        self.assertFalse(ok)
        self.assertTrue(any("slide 2" in r and "not scored" in r for r in reasons), reasons)

    def test_gate_command_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            card, rep = Path(tmp) / "card.json", Path(tmp) / "report.json"
            rep.write_text(json.dumps(report()))
            card.write_text(json.dumps(scorecard()))
            code, out, err = run_deck(["gate", str(card), str(rep)], key=None)
            self.assertEqual(code, 0, err)
            self.assertIn("PASS", out)
            bad = scorecard()
            bad["slides"][0]["unsourced_claims"] = ["42% faster"]
            card.write_text(json.dumps(bad))
            code, out, err = run_deck(["gate", str(card), str(rep)], key=None)
            self.assertEqual(code, 1)
            self.assertIn("FAIL", out)
            self.assertIn("42% faster", out)


class FinishCommandTests(unittest.TestCase):
    def test_export_downloads_file(self):
        routes = {
            ("POST", f"{P}/{DECK_ID}/export"): (200, {"presentation_id": DECK_ID, "path": "/app_data/exports/x.pptx",
                                                      "edit_path": "/p"}),
            ("GET", "/app_data/exports/x.pptx"): (200, b"PK\x03\x04pptx-bytes"),
        }
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            dest = Path(tmp) / "exports" / "deck.pptx"
            code, out, err = run_deck(["export", DECK_ID, "--as", "pptx", "--out", str(dest)], base=stub.url)
            self.assertEqual(code, 0, err)
            self.assertEqual(dest.read_bytes(), b"PK\x03\x04pptx-bytes")
            self.assertEqual(stub.calls("POST", f"{P}/{DECK_ID}/export")[0]["json"], {"export_as": "pptx"})
            self.assertTrue(stub.calls("GET", "/app_data/exports/x.pptx")[0]["headers"]["Authorization"]
                            .startswith("Bearer "))

    def test_notes_set_body_shape(self):
        sent = []
        routes = {("PUT", f"{P}/{DECK_ID}/speaker-notes"): lambda r: (sent.append(r["json"]) or (200, {"slides": []}))}
        with tempfile.TemporaryDirectory() as tmp, StubServer(routes) as stub:
            f = Path(tmp) / "notes.json"
            f.write_text(json.dumps([{"slide_index": 0, "speaker_note": "Welcome everyone."},
                                     {"slide_index": 2, "speaker_note": "Here is the pricing."}]))
            code, out, err = run_deck(["notes-set", DECK_ID, str(f)], base=stub.url)
            self.assertEqual(code, 0, err)
            self.assertEqual(sent, [{"notes": [{"slide_index": 0, "speaker_note": "Welcome everyone."},
                                               {"slide_index": 2, "speaker_note": "Here is the pricing."}]}])
            f.write_text(json.dumps([{"index": 0, "note": "wrong keys"}]))
            code, out, err = run_deck(["notes-set", DECK_ID, str(f)], base=stub.url)
            self.assertEqual(code, 1)
            self.assertEqual(len(sent), 1)

    def test_notes_generate_body(self):
        sent = []

        def gen(req):
            sent.append(req["json"])
            return 200, {"id": DECK_ID, "slides": [{"index": 0, "speaker_note": "Hello and welcome."}]}

        with StubServer({("POST", f"{P}/{DECK_ID}/speaker-notes"): gen}) as stub:
            code, out, err = run_deck(["notes", DECK_ID, "--slides", "0", "--regenerate"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(sent[0], {"slide_indexes": [0], "regenerate": True, "verbosity": "high"})
        self.assertIn("Hello and welcome.", out)

    def test_tts_wait_polls_until_completed(self):
        routes = {
            ("POST", f"{P}/{DECK_ID}/speaker-notes/tts/async"): (200, {"id": "tt", "status": "pending"}),
            ("GET", "/api/v1/async-tasks/status/tt"): sequence(
                (200, {"id": "tt", "status": "pending", "message": "Narrating slide 1"}),
                (200, {"id": "tt", "status": "completed", "data": {"generated_slide_indexes": [0, 1]}})),
        }
        with StubServer(routes) as stub:
            code, out, err = run_deck(["tts", DECK_ID, "--language", "en", "--yes", "--wait"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(stub.calls("POST", f"{P}/{DECK_ID}/speaker-notes/tts/async")[0]["json"],
                         {"language": "en", "regenerate": False})
        self.assertGreaterEqual(len(stub.calls("GET", "/api/v1/async-tasks/status/tt")), 2)
        self.assertIn("generated_slide_indexes", out)

    def test_video_body(self):
        routes = {("POST", f"{P}/{DECK_ID}/video-export/async"): (200, {"id": "v1", "status": "pending"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["video", DECK_ID, "--language", "en", "--avatars", "--subtitles", "soft",
                                       "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(stub.requests[0]["json"],
                         {"language": "en", "avatars": True, "animate": False, "subtitles": "soft"})

    def test_avatars_body(self):
        routes = {("POST", f"{P}/{DECK_ID}/videos/generate"): (200, {"id": "a1", "status": "pending"})}
        with StubServer(routes) as stub:
            code, out, err = run_deck(["avatars", DECK_ID, "--slides", "1,3", "--yes"], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertEqual(stub.requests[0]["json"], {"slide_indices": [1, 3], "force": False})

    def test_portrait_missing_is_not_an_error(self):
        with StubServer({("GET", f"{P}/{DECK_ID}/videos/portrait"): (404, {"detail": "no portrait"})}) as stub:
            code, out, err = run_deck(["portrait", DECK_ID], base=stub.url)
        self.assertEqual(code, 0, err)
        self.assertIn("no portrait", out)


if __name__ == "__main__":
    unittest.main()
