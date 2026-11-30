import asyncio
import os

import pytest

from services.template_presenter import pipeline
from services.template_presenter.models import (
    ContractIssue,
    PresenterBrief,
    ReviewIssue,
    ReviewVerdict,
)
from templates.v2.models.layouts import SlideLayout, SlideLayouts

FONTS = {"Inter": "/app_data/fonts/inter.ttf"}
URLS = [f"/app_data/slides/s{i}.png" for i in range(10)]
ARCHETYPES = ["title", "content", "section"]


def _layout(id_, description="a layout"):
    return {
        "id": id_,
        "description": description,
        "components": [
            {
                "id": "c",
                "description": "c",
                "position": {"x": 0, "y": 0},
                "elements": [
                    {
                        "type": "text",
                        "data": "x",
                        "position": {"x": 0, "y": 0},
                        "size": {"width": 400, "height": 80},
                        "decorative": False,
                        "name": "t",
                        "font": {"family": "Inter", "size": 20, "color": "#111111"},
                        "runs": [{"text": "x", "font": {"family": "Inter", "size": 20}}],
                        "min_length": 1,
                        "max_length": 40,
                    }
                ],
            }
        ],
    }


# The last existing id collides with the first presenter id the pipeline would pick.
LAYOUTS = SlideLayouts.model_validate(
    {"layouts": [_layout(f"l{i}") for i in range(9)] + [_layout("title_presenter_01")]}
)


def _brief(archetype, **kw):
    return PresenterBrief(
        archetype=archetype,
        style_source_layout_id=kw.pop("style_source_layout_id", "l0"),
        slot_side="right",
        content_outline=f"{archetype} outline",
        **kw,
    )


class Fakes:
    """Records every agent / render call; behaviour is tuned per test."""

    def __init__(self, tmp_path):
        self.tmp_path = tmp_path
        self.briefs = [_brief(a) for a in ARCHETYPES]
        self.plan_calls = []
        self.design_calls = []
        self.derive_calls = []
        self.render_calls = []
        self.review_calls = []
        self.check_calls = []
        self.check_fonts = []
        self.design_fonts = []
        self.plan_error = None
        self.contract_fail_first_for = set()  # archetypes whose first draft breaks the contract
        self.review_fails_for = set()
        self.render_fails_for = set()
        self.render_slow_for = set()
        self.derived = []
        self.derive_error = None

    def plan(self, layouts, slide_image_paths, style, count, **kw):
        self.plan_calls.append((slide_image_paths, count))
        if self.plan_error:
            raise self.plan_error
        return list(self.briefs)

    def design(self, brief, layouts, merged_components, style, fonts, *, previous=None, issues=None, **kw):
        n = sum(1 for b, *_ in self.design_calls if b.archetype == brief.archetype) + 1
        self.design_calls.append((brief, previous, issues))
        self.design_fonts.append((fonts, kw.get("allowed_fonts")))
        return SlideLayout.model_validate(
            _layout(f"draft_{brief.archetype}_{n}", f"{brief.archetype} attempt {n} presenter avatar video")
        )

    def derive(self, template, count, start, *, min_width):
        self.derive_calls.append((template, count, start, min_width))
        if self.derive_error:
            raise self.derive_error
        return [dict(d) for d in self.derived]

    def check(self, layout, fonts):
        self.check_calls.append(layout["id"])
        self.check_fonts.append(fonts)
        archetype = layout["id"].split("_")[1]
        if layout["id"].endswith("_1") and archetype in self.contract_fail_first_for:
            return [ContractIssue(rule="aspect", detail="bad slot")]
        return []

    async def render(self, layout, fonts):
        self.render_calls.append(layout.id)
        archetype = layout.id.split("_")[1]
        if archetype in self.render_fails_for:
            raise RuntimeError("export engine down")
        if archetype in self.render_slow_for:
            await asyncio.sleep(10)
        empty = self.tmp_path / f"{layout.id}_empty.png"
        person = self.tmp_path / f"{layout.id}_person.png"
        empty.write_bytes(b"empty")
        person.write_bytes(b"person")
        return str(empty), str(person)

    def review(self, brief, empty_png, silhouette_png, reference_pngs, **kw):
        self.review_calls.append((brief, empty_png, silhouette_png, reference_pngs))
        if brief.archetype in self.review_fails_for:
            return ReviewVerdict(passed=False, issues=[ReviewIssue(kind="style", detail="off-palette")])
        return ReviewVerdict(passed=True)


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))
    monkeypatch.delenv("NEXT_PUBLIC_FAST_API", raising=False)
    f = Fakes(tmp_path)
    monkeypatch.setattr(pipeline, "plan_presenter_layouts", f.plan)
    monkeypatch.setattr(pipeline, "design_presenter_layout", f.design)
    monkeypatch.setattr(pipeline, "derive_layouts", f.derive)
    monkeypatch.setattr(pipeline, "check_presenter_layout", f.check)
    monkeypatch.setattr(pipeline, "render_presenter_candidate", f.render)
    monkeypatch.setattr(pipeline, "review_presenter_layout", f.review)
    monkeypatch.setattr(
        pipeline,
        "resolve_app_path_to_filesystem",
        lambda url: None if url.endswith("s3.png") else url.replace("/app_data/slides/", "/fs/"),
    )
    return f


def _run(fakes=None, *, enabled=True, timeout_seconds=30, progress=None, urls=URLS):
    async def on_progress(result):
        if progress is not None:
            progress.append(result)

    return asyncio.run(
        pipeline.run_presenter_phase(
            layouts=LAYOUTS,
            merged_components=None,
            theme=None,
            fonts=FONTS,
            slide_image_urls=urls,
            enabled=enabled,
            on_progress=on_progress,
            timeout_seconds=timeout_seconds,
        )
    )


def test_phase_disabled_is_skipped(fakes):
    result = _run(fakes, enabled=False)
    assert result.status == "skipped"
    assert result.kept == 0
    assert not (fakes.plan_calls or fakes.design_calls or fakes.render_calls or fakes.review_calls)


def test_phase_keeps_all_passing_layouts(fakes):
    result = _run(fakes)

    assert result.status == "done"
    assert result.total == 3
    assert result.kept == 3
    ids = [layout.id for layout in result.kept_layouts]
    # title_presenter_01 already exists in the template, so numbering moves on.
    assert ids == ["title_presenter_02", "content_presenter_03", "section_presenter_04"]
    existing = {layout.id for layout in LAYOUTS.layouts}
    assert not existing & set(ids)
    assert all("presenter avatar video" in layout.description for layout in result.kept_layouts)
    assert [s.status for s in result.layouts] == ["kept"] * 3
    for state in result.layouts:
        assert state.preview_url.startswith("/app_data/images/")
        copied = os.path.join(os.environ["APP_DATA_DIRECTORY"], state.preview_url[len("/app_data/"):])
        with open(copied, "rb") as fh:
            assert fh.read() == b"person"
    # Planner: count from N=10, unresolvable URLs skipped.
    paths, count = fakes.plan_calls[0]
    assert count == 3
    assert paths == [u.replace("/app_data/slides/", "/fs/") for u in URLS if not u.endswith("s3.png")]


def test_review_references_start_with_style_source(fakes):
    fakes.briefs = [_brief("title", style_source_layout_id="l5"), _brief("content"), _brief("section")]
    _run(fakes)
    refs = {brief.archetype: r for brief, _, _, r in fakes.review_calls}
    assert refs["title"] == ["/fs/s5.png", "/fs/s0.png", "/fs/s1.png"]
    assert refs["content"] == ["/fs/s0.png", "/fs/s1.png", "/fs/s2.png"]


def test_layout_dropped_after_three_attempts(fakes):
    fakes.review_fails_for = {"content"}
    result = _run(fakes)

    content_designs = [c for c in fakes.design_calls if c[0].archetype == "content"]
    assert len(content_designs) == 3
    assert content_designs[0][1] is None and content_designs[0][2] is None
    assert content_designs[1][1].id == "draft_content_1"
    assert content_designs[1][2][0].kind == "style"
    assert result.status == "done"
    assert result.kept == 2
    assert [s.status for s in result.layouts] == ["kept", "dropped", "kept"]
    assert result.layouts[1].preview_url is None


def test_contract_failure_skips_render(fakes):
    fakes.contract_fail_first_for = {"title"}
    result = _run(fakes)

    assert "draft_title_1" not in fakes.render_calls
    assert "draft_title_2" in fakes.render_calls
    title_designs = [c for c in fakes.design_calls if c[0].archetype == "title"]
    assert len(title_designs) == 2
    assert title_designs[1][2][0].rule == "aspect"
    assert result.kept == 3


def test_render_failure_drops_layout(fakes):
    fakes.render_fails_for = {"section"}
    result = _run(fakes)

    assert result.status == "done"
    assert result.kept == 2
    assert result.layouts[2].status == "dropped"
    assert not any(b.archetype == "section" for b, *_ in fakes.review_calls)


def test_phase_planner_failure_saves_nothing_extra(fakes):
    fakes.plan_error = RuntimeError("model has no vision")
    result = _run(fakes)

    assert result.status == "failed"
    assert result.kept == 0
    assert result.kept_layouts == []
    assert fakes.design_calls == []


def test_phase_without_derivable_layouts_uses_designer(fakes):
    result = _run(fakes)
    assert len(fakes.design_calls) == 3
    assert fakes.derive_calls == []
    assert result.kept == 3


def test_derivable_brief_drafts_from_its_layout(fakes):
    fakes.briefs = [_brief("title", derive_from_layout_id="l4"), _brief("content"), _brief("section")]
    fakes.derived = [_layout("l4_pv01", "Presenter avatar video version: a layout")]
    result = _run(fakes)

    assert len(fakes.derive_calls) == 1
    template, count, _, min_width = fakes.derive_calls[0]
    assert [l["id"] for l in template["layouts"]] == ["l4"]
    assert count == 1
    assert min_width == 200  # the contract's minimum slot side
    assert not any(b.archetype == "title" for b, *_ in fakes.design_calls)
    assert result.kept == 3
    assert result.kept_layouts[0].description.startswith("Presenter avatar video version")


def test_derive_without_result_falls_back_to_designer(fakes):
    fakes.briefs = [_brief("title", derive_from_layout_id="l4"), _brief("content"), _brief("section")]
    result = _run(fakes)

    assert len(fakes.derive_calls) == 1
    assert sum(1 for b, *_ in fakes.design_calls if b.archetype == "title") == 1
    assert result.kept == 3


def test_derive_crash_falls_back_to_designer(fakes):
    fakes.briefs = [_brief("title", derive_from_layout_id="l4"), _brief("content"), _brief("section")]
    fakes.derive_error = RuntimeError("derive blew up")
    result = _run(fakes)

    assert len(fakes.derive_calls) == 1
    assert sum(1 for b, *_ in fakes.design_calls if b.archetype == "title") == 1
    assert result.kept == 3
    assert result.layouts[0].status == "kept"


def test_phase_timeout_keeps_finished(fakes):
    fakes.render_slow_for = {"content", "section"}
    result = _run(fakes, timeout_seconds=1.0)

    assert result.status == "done"
    assert result.kept == 1
    assert [s.status for s in result.layouts] == ["kept", "dropped", "dropped"]


def test_progress_reported(fakes):
    fakes.review_fails_for = {"section"}
    progress = []
    _run(fakes, progress=progress)

    assert progress[0].status == "running"
    assert [s.status for s in progress[0].layouts] == ["pending"] * 3
    assert all(p.status == "running" for p in progress)
    assert len(progress) == 4  # after planning + one per keep/drop
    assert sorted(s.status for s in progress[-1].layouts) == ["dropped", "kept", "kept"]
    assert progress[-1].kept == 2


def test_progress_failure_does_not_break_phase(fakes):
    async def broken(result):
        raise RuntimeError("db down")

    result = asyncio.run(
        pipeline.run_presenter_phase(
            layouts=LAYOUTS,
            merged_components=None,
            theme=None,
            fonts=FONTS,
            slide_image_urls=URLS,
            enabled=True,
            on_progress=broken,
            timeout_seconds=30,
        )
    )
    assert result.status == "done"
    assert result.kept == 3


def test_fonts_used_by_the_imported_layouts_are_allowed(fakes):
    arial = _layout("l_arial")
    arial["components"][0]["elements"][0]["runs"][0]["font"]["family"] = "Arial"
    layouts = SlideLayouts.model_validate({"layouts": [*[l.model_dump(mode="json") for l in LAYOUTS.layouts], arial]})
    asyncio.run(
        pipeline.run_presenter_phase(
            layouts=layouts,
            merged_components=None,
            theme=None,
            fonts=FONTS,
            slide_image_urls=URLS,
            enabled=True,
            on_progress=lambda result: asyncio.sleep(0),
            timeout_seconds=30,
        )
    )
    assert fakes.check_fonts and all(f == {"Inter", "Arial"} for f in fakes.check_fonts)
    # the designer previews with the font files and lists every allowed family
    assert all(files == FONTS and allowed == {"Inter", "Arial"} for files, allowed in fakes.design_fonts)


def test_budget_cancel_does_not_cut_a_progress_write(fakes):
    # title finishes at once; content and section are still rendering when the budget ends,
    # right while title's progress write (a slow DB commit) is in flight.
    fakes.render_slow_for = {"content", "section"}
    events = []

    async def slow_commit(result):
        if any(s.status != "pending" for s in result.layouts):
            events.append("commit started")
            await asyncio.sleep(1.5)
            events.append("commit finished")

    async def main():
        result = await pipeline.run_presenter_phase(
            layouts=LAYOUTS,
            merged_components=None,
            theme=None,
            fonts=FONTS,
            slide_image_urls=URLS,
            enabled=True,
            on_progress=slow_commit,
            timeout_seconds=0.5,
        )
        events.append("phase returned")
        return result

    result = asyncio.run(main())
    assert events == ["commit started", "commit finished", "phase returned"]
    assert result.status == "done"
    assert [s.status for s in result.layouts] == ["kept", "dropped", "dropped"]
