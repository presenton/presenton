"""Keep the skill's prose honest: every command it tells Claude to run must exist,
the rubric's schema must match the gate, and Smart mode must never be documented as usable."""

import argparse
import json
import re
import unittest
from pathlib import Path

import stub_server  # noqa: F401  (puts scripts/ on sys.path)

import deck
import decklib

SKILL = Path(__file__).resolve().parents[1]
DOCS = sorted((SKILL / "references").glob("*.md")) + ([SKILL / "SKILL.md"] if (SKILL / "SKILL.md").exists() else [])
CODE = re.compile(r"```.*?```|`[^`\n]+`", re.S)


def subcommands() -> set[str]:
    parser = deck.build_parser()
    for action in parser._actions:  # noqa: SLF001 (argparse has no public accessor)
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            return set(action.choices)
    return set()


def doc_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class DocsTests(unittest.TestCase):
    def test_reference_files_exist(self):
        names = {p.name for p in (SKILL / "references").glob("*.md")}
        self.assertTrue({"api.md", "rubric.md", "visuals.md", "narratives.md", "research.md",
                         "reviewer-prompt.md"} <= names, names)

    def test_every_deck_command_mentioned_exists(self):
        known = subcommands()
        self.assertIn("edit", known)
        unknown = []
        for path in DOCS:
            for block in CODE.findall(doc_text(path)):
                for cmd in re.findall(r"deck\.py\s+([a-z][a-z-]*)", block):
                    if cmd not in known:
                        unknown.append(f"{path.name}: deck.py {cmd}")
        self.assertEqual(unknown, [])

    def test_script_flags_mentioned_exist(self):
        scripts = {name: (SKILL / "scripts" / name).read_text() for name in ("render_deck.mjs", "shoot.mjs")}
        missing = []
        for path in DOCS:
            for block in CODE.findall(doc_text(path)):
                for name, source in scripts.items():
                    if name not in block:
                        continue
                    tail = block.split(name, 1)[1].split("\n", 1)[0]
                    for flag in re.findall(r"--([a-z][a-z-]*)", tail):
                        if f"'{flag}'" not in source:
                            missing.append(f"{path.name}: {name} --{flag}")
        self.assertEqual(missing, [])

    def test_rubric_schema_matches_gate_dims(self):
        text = doc_text(SKILL / "references" / "rubric.md")
        block = re.search(r"```json\s*(.*?)```", text, re.S)
        self.assertIsNotNone(block, "rubric.md needs a ```json scorecard example")
        card = json.loads(block.group(1))
        self.assertEqual(tuple(card["slides"][0]["scores"]), decklib.SCORE_DIMS)
        self.assertEqual(tuple(card["deck"]["scores"]), decklib.DECK_DIMS)
        self.assertIn("unsourced_claims", card["slides"][0])
        ok, reasons = decklib.gate(card, {"issues_total": 0, "slides": [{"index": 0}]})
        self.assertTrue(ok, reasons)

    def test_no_smart_endpoints_documented(self):
        offending = []
        for path in DOCS:
            for n, line in enumerate(doc_text(path).splitlines(), 1):
                if re.search(r"generate/smart|edit-html|generation_mode", line) and not re.search(r"\b[Nn]ever\b", line):
                    offending.append(f"{path.name}:{n}: {line.strip()}")
        self.assertEqual(offending, [])

    def _skill(self) -> str:
        path = SKILL / "SKILL.md"
        self.assertTrue(path.exists(), "SKILL.md is missing")
        return doc_text(path)

    def test_skill_frontmatter(self):
        text = self._skill()
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(m, "SKILL.md needs YAML frontmatter")
        fields = dict(re.findall(r"^(name|description):\s*(.+)$", m.group(1), re.M))
        self.assertEqual(fields.get("name"), "slideshows-decks")
        description = fields.get("description", "")
        self.assertTrue(1 <= len(description) <= 1024, len(description))
        self.assertTrue(description.startswith("Use when"), description[:40])
        self.assertIn("slideshows-templates", description)

    def test_skill_mentions_every_phase(self):
        headings = "\n".join(l for l in self._skill().splitlines() if l.startswith("#"))
        for phase in ("Setup", "Understand", "Research", "Outline", "CHECKPOINT", "Visuals", "Generate", "Place",
                      "Render", "Assess", "Fix", "Finish", "Report", "Edit mode"):
            self.assertIn(phase, headings)

    def test_skill_size(self):
        self.assertLessEqual(len(self._skill().splitlines()), 250)

    def test_skill_links_every_reference(self):
        text = self._skill()
        for ref in ("api.md", "rubric.md", "visuals.md", "narratives.md", "research.md", "reviewer-prompt.md"):
            self.assertIn(f"references/{ref}", text)

    # ---- final-review regressions: the playbook must match the backend's real behaviour

    def test_skill_does_not_zero_images(self):
        text = self._skill()
        self.assertNotRegex(text, r'"n_images":\s*0')  # n_images 0 swaps every image layout away
        self.assertIn("set-content", text)

    def test_api_doc_states_list_merge_rule(self):
        text = doc_text(SKILL / "references" / "api.md")
        self.assertNotIn("replaced wholesale", text)
        self.assertIn("item by item", text)
        self.assertIn("set-content", text)

    def test_template_preview_runs_without_key(self):
        lines = [l for l in self._skill().splitlines() if "render_layouts.mjs" in l and "--variants" in l]
        self.assertTrue(lines)
        self.assertTrue(all("PRESENTON_API_KEY= node" in l for l in lines), lines)

    def test_imported_decks_are_not_editable_here(self):
        for path in (SKILL / "SKILL.md", SKILL / "references" / "api.md"):
            text = doc_text(path)
            self.assertNotIn("Use `edit` patches only", text, path.name)
            self.assertIn("app editor", text, path.name)

    def test_edit_mode_plans_full_media_and_warns_hand_edits(self):
        text = self._skill()
        section = text[text.index("## Edit mode"):text.index("## Common mistakes")]
        self.assertIn("portrait", section)
        self.assertIn("every slide", section)
        self.assertIn("hand edits", section)

    def test_reviewer_prompt_placeholders(self):
        text = doc_text(SKILL / "references" / "reviewer-prompt.md")
        for ph in ("{{RUN_DIR}}", "{{ROUND}}", "{{RENDERS}}", "{{OUTLINE}}", "{{SOURCES}}", "{{REPORT}}"):
            self.assertIn(ph, text)
        self.assertIn("scorecard-{{ROUND}}.json", text)


if __name__ == "__main__":
    unittest.main()
