"""The presenter-layout phase of a template import: plan, draft, check, render, review, keep or drop.

`run_presenter_phase` never raises (except `asyncio.CancelledError`): any failure means fewer
or no presenter layouts, never a failed import.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
import uuid
from contextvars import copy_context
from typing import Any, Awaitable, Callable

from pydantic import ValidationError

from services.template_presenter.contract import MIN_SIDE, allowed_fonts, check_presenter_layout
from services.template_presenter.count import presenter_layout_count
from services.template_presenter.derive import derive_layouts
from services.template_presenter.designer import design_presenter_layout
from services.template_presenter.models import (
    ContractIssue,
    PresenterBrief,
    PresenterLayoutState,
    PresenterPhaseResult,
    ReviewIssue,
)
from services.template_presenter.planner import plan_presenter_layouts
from services.template_presenter.render import render_presenter_candidate
from services.template_presenter.reviewer import MAX_REFERENCES, review_presenter_layout
from services.template_presenter.style import TemplateStyle, extract_style
from templates.v2.generation import MAX_PARALLEL_SLIDE_LAYOUTS
from templates.v2.models.layouts import MergedComponents, SlideLayout, SlideLayouts
from utils.asset_directory_utils import (
    filesystem_image_path_to_app_data_url,
    get_images_directory,
    resolve_app_path_to_filesystem,
)

LOGGER = logging.getLogger(__name__)

MAX_ATTEMPTS = 3  # the draft plus at most two fix rounds
TIMEOUT_ENV = "TEMPLATE_PRESENTER_PHASE_TIMEOUT_SECONDS"
DEFAULT_TIMEOUT_SECONDS = 360.0

OnProgress = Callable[[PresenterPhaseResult], Awaitable[None]]


def _phase_timeout(timeout_seconds: float | None) -> float:
    if timeout_seconds is not None:
        return timeout_seconds
    try:
        value = float(os.getenv(TIMEOUT_ENV) or DEFAULT_TIMEOUT_SECONDS)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return value if value > 0 else DEFAULT_TIMEOUT_SECONDS


async def _in_thread(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    # The owner context vars (owner id, admin flag) must reach the agents and the asset
    # helpers they call, as the ThreadPoolExecutor code in templates.v2.generation does.
    return await asyncio.to_thread(copy_context().run, fn, *args, **kwargs)


def _template_dict(layouts: list[dict], theme: dict | None, fonts: dict[str, str]) -> dict[str, Any]:
    return {"layouts": layouts, "theme": theme or {}, "fonts": fonts}


def _dump(layout: SlideLayout) -> dict[str, Any]:
    return layout.model_dump(mode="json", exclude_none=True)


def _references(brief: PresenterBrief, layout_ids: list[str], slide_paths: list[str | None]) -> list[str]:
    """The style source's slide image first, then other slides, at most MAX_REFERENCES."""
    first = None
    if brief.style_source_layout_id in layout_ids:
        index = layout_ids.index(brief.style_source_layout_id)
        if index < len(slide_paths):
            first = slide_paths[index]
    ordered = ([first] if first else []) + [p for p in slide_paths if p and p != first]
    return ordered[:MAX_REFERENCES]


def _serve_preview(silhouette_png: str) -> str | None:
    """Copy the silhouette render into the app-data images dir and return its /app_data URL."""
    try:
        target = os.path.join(get_images_directory(), f"presenter_preview_{uuid.uuid4().hex}.png")
        shutil.copyfile(silhouette_png, target)
        return filesystem_image_path_to_app_data_url(target)
    except Exception:
        LOGGER.warning("[template.presenter] could not serve preview %s", silhouette_png, exc_info=True)
        return None


def _final_ids(briefs: list[PresenterBrief], kept: dict[int, SlideLayout], taken: set[str]) -> list[SlideLayout]:
    """Kept layouts in brief order, renamed `<archetype>_presenter_NN` (NN counted across all kept)."""
    out = []
    used = set(taken)
    n = 0
    for index in sorted(kept):
        n += 1
        while (layout_id := f"{briefs[index].archetype}_presenter_{n:02d}") in used:
            n += 1
        used.add(layout_id)
        out.append(kept[index].model_copy(update={"id": layout_id}, deep=True))
    return out


class _Phase:
    def __init__(
        self,
        *,
        layouts: SlideLayouts,
        merged_components: MergedComponents | None,
        theme: dict | None,
        fonts: dict[str, str],
        slide_paths: list[str | None],
        style: TemplateStyle,
        briefs: list[PresenterBrief],
        on_progress: OnProgress,
    ) -> None:
        self.layouts = layouts
        self.merged_components = merged_components
        self.theme = theme
        self.fonts = fonts
        self.allowed_fonts = allowed_fonts(fonts, [_dump(layout) for layout in layouts.layouts])
        self.slide_paths = slide_paths
        self.style = style
        self.briefs = briefs
        self.on_progress = on_progress
        self.layout_ids = [layout.id for layout in layouts.layouts]
        self.states = [PresenterLayoutState(status="pending") for _ in briefs]
        self.kept: dict[int, SlideLayout] = {}
        self.progress_lock = asyncio.Lock()

    def result(self, status: str) -> PresenterPhaseResult:
        return PresenterPhaseResult(
            status=status,
            total=len(self.briefs),
            kept_layouts=_final_ids(self.briefs, self.kept, set(self.layout_ids)),
            layouts=[state.model_copy() for state in self.states],
        )

    async def _send_progress(self, snapshot: PresenterPhaseResult) -> None:
        try:
            await self.on_progress(snapshot)
        except Exception:
            LOGGER.warning("[template.presenter] progress update failed", exc_info=True)

    async def report(self) -> None:
        async with self.progress_lock:
            # A progress write is a DB commit: the budget cancel must not cut it in half, or the
            # session is left mid-transaction for the template's own commit. Shield it, and on
            # cancel still wait for it (holding the lock) before giving up.
            write = asyncio.ensure_future(self._send_progress(self.result("running")))
            try:
                await asyncio.shield(write)
            except asyncio.CancelledError:
                await write
                raise

    async def _draft(self, brief: PresenterBrief) -> SlideLayout:
        source = next((l for l in self.layouts.layouts if l.id == brief.derive_from_layout_id), None)
        if source is not None:
            template = _template_dict([_dump(source)], self.theme, self.fonts)
            try:
                derived = await _in_thread(derive_layouts, template, 1, 1, min_width=MIN_SIDE)
            except Exception:
                LOGGER.warning("[template.presenter] deriving from %s failed", source.id, exc_info=True)
                derived = []
            if derived:
                try:
                    return SlideLayout.model_validate(derived[0])
                except ValidationError:
                    LOGGER.warning("[template.presenter] derived layout from %s is invalid", source.id)
        return await self._design(brief)

    async def _design(
        self,
        brief: PresenterBrief,
        previous: SlideLayout | None = None,
        issues: list[ContractIssue | ReviewIssue] | None = None,
    ) -> SlideLayout:
        return await _in_thread(
            design_presenter_layout,
            brief,
            self.layouts,
            self.merged_components,
            self.style,
            self.fonts,
            allowed_fonts=self.allowed_fonts,
            previous=previous,
            issues=issues,
        )

    async def _attempts(self, brief: PresenterBrief) -> tuple[SlideLayout, str] | None:
        """(passing layout, silhouette PNG path), or None once every attempt failed."""
        layout: SlideLayout | None = None
        issues: list[ContractIssue | ReviewIssue] | None = None
        references = _references(brief, self.layout_ids, self.slide_paths)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if attempt == 1:
                layout = await self._draft(brief)
            else:
                layout = await self._design(brief, previous=layout, issues=issues)
            contract_issues = check_presenter_layout(_dump(layout), self.allowed_fonts)
            if contract_issues:
                issues = list(contract_issues)
                LOGGER.info(
                    "[template.presenter] %s attempt %d/%d failed the contract: %s",
                    brief.archetype, attempt, MAX_ATTEMPTS,
                    "; ".join(f"{i.rule}: {i.detail}" for i in contract_issues),
                )
                continue
            empty_png, silhouette_png = await render_presenter_candidate(layout, self.fonts)
            verdict = await _in_thread(
                review_presenter_layout, brief, empty_png, silhouette_png, references
            )
            if verdict.passed:
                return layout, silhouette_png
            issues = list(verdict.issues)
            LOGGER.info(
                "[template.presenter] %s attempt %d/%d failed review: %s",
                brief.archetype, attempt, MAX_ATTEMPTS,
                "; ".join(f"{i.kind}: {i.detail}" for i in verdict.issues),
            )
        return None

    async def run_one(self, index: int, semaphore: asyncio.Semaphore) -> None:
        brief = self.briefs[index]
        async with semaphore:
            try:
                outcome = await self._attempts(brief)
            except Exception:
                LOGGER.warning(
                    "[template.presenter] %s layout failed, dropping it", brief.archetype, exc_info=True
                )
                outcome = None
        if outcome is None:
            self.states[index] = PresenterLayoutState(status="dropped")
        else:
            layout, silhouette_png = outcome
            self.kept[index] = layout
            self.states[index] = PresenterLayoutState(
                status="kept", preview_url=_serve_preview(silhouette_png), archetype=brief.archetype
            )
        await self.report()

    async def run_all(self, timeout: float) -> None:
        semaphore = asyncio.Semaphore(MAX_PARALLEL_SLIDE_LAYOUTS)
        tasks = [asyncio.create_task(self.run_one(i, semaphore)) for i in range(len(self.briefs))]
        try:
            _, pending = await asyncio.wait(tasks, timeout=max(timeout, 0))
        finally:
            unfinished = [task for task in tasks if not task.done()]
            for task in unfinished:
                task.cancel()
            await asyncio.gather(*unfinished, return_exceptions=True)
        if pending:
            LOGGER.warning("[template.presenter] phase budget spent, %d layouts unfinished", len(pending))
        for i, state in enumerate(self.states):
            if state.status == "pending":
                self.states[i] = PresenterLayoutState(status="dropped")


async def run_presenter_phase(
    *,
    layouts: SlideLayouts,
    merged_components: MergedComponents | None,
    theme: dict | None,
    fonts: dict[str, str],
    slide_image_urls: list[str],
    enabled: bool,
    on_progress: OnProgress,
    timeout_seconds: float | None = None,
) -> PresenterPhaseResult:
    """Design, check, review and keep presenter layouts for an imported template.

    Returns `skipped` when disabled, `failed` when planning fails (nothing kept), else `done`
    with whatever passed within the time budget. Never raises except on cancellation.
    """
    if not enabled:
        return PresenterPhaseResult(status="skipped", total=0)

    deadline = time.monotonic() + _phase_timeout(timeout_seconds)
    try:
        count = presenter_layout_count(len(slide_image_urls))
        slide_paths = [resolve_app_path_to_filesystem(url) for url in slide_image_urls]
        style = extract_style(
            _template_dict([_dump(layout) for layout in layouts.layouts], theme, fonts)
        )
        briefs = await asyncio.wait_for(
            _in_thread(
                plan_presenter_layouts,
                layouts,
                [path for path in slide_paths if path],
                style,
                count,
            ),
            timeout=max(deadline - time.monotonic(), 0),
        )
    except Exception:
        # TimeoutError included: without a plan there is nothing to build.
        LOGGER.warning("[template.presenter] planning failed, no presenter layouts", exc_info=True)
        return PresenterPhaseResult(status="failed", total=0)

    phase = _Phase(
        layouts=layouts,
        merged_components=merged_components,
        theme=theme,
        fonts=fonts,
        slide_paths=slide_paths,
        style=style,
        briefs=briefs,
        on_progress=on_progress,
    )
    try:
        await phase.report()
        await phase.run_all(deadline - time.monotonic())
        return phase.result("done")
    except Exception:
        # Unexpected: keep nothing rather than layouts from a phase in an unknown state.
        LOGGER.warning("[template.presenter] presenter phase failed", exc_info=True)
        return PresenterPhaseResult(status="failed", total=len(briefs))
