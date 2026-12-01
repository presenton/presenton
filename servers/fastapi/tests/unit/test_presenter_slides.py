import asyncio
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from api.v1.ppt.endpoints.presentation import add_presenter_slides
from api.v1.ppt.endpoints.template import _apply_presenter_layouts, _template_presenter_layouts
from models.presentation_import import AddPresenterSlidesRequest, PresenterInsert
from models.sql.presentation import PresentationModel
from models.sql.slide import SlideModel
from models.sql.template_v2 import TemplateV2
from services.pptx_import.service import _corner_slides
from services.slide_video_service import ensure_video_placeholder, find_video_placeholder
from services.template_presenter.models import PresenterLayoutState, PresenterPhaseResult
from templates.v2.models.layouts import SlideLayouts
from tests.unit.test_template_api import TEMPLATE_LAYOUTS

ENDPOINT = "api.v1.ppt.endpoints.presentation"


def _template() -> TemplateV2:
    layout = ensure_video_placeholder(dict(TEMPLATE_LAYOUTS["layouts"][0]), x=900, y=400, width=240, height=240)
    layout["id"] = "presenter_title"
    return TemplateV2(id="tpl", name="Acme", layouts={"layouts": [layout]}, assets={"hidden": True})


class _Session:
    def __init__(self, presentation, slides, template):
        self.rows = {presentation.id: presentation, template.id: template}
        self.slides, self.added, self.commits = slides, [], 0

    async def get(self, _model, key):
        return self.rows.get(key)

    async def scalars(self, _query):
        return list(self.slides)

    def add(self, row):
        self.added.append(row)

    def add_all(self, rows):
        self.added.extend(rows)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    async def refresh(self, row):
        # What the database would have filled in.
        if isinstance(row, PresentationModel):
            row.created_at = row.updated_at = datetime.now(timezone.utc)


def _deck(source="pptx", count=3):
    presentation = PresentationModel(
        id=uuid.uuid4(), version="v2-standard", source=source, content="", n_slides=count, language="English", title="Acme"
    )
    slides = [
        SlideModel(
            presentation=presentation.id, layout_group="blank", layout="__blank_slide__", index=i, content={},
            speaker_note=f"note {i}", ui={"components": [], "elements": []},
        )
        for i in range(count)
    ]
    return presentation, slides


def _call(presentation, session, inserts, content=None):
    with patch(f"{ENDPOINT}.get_slide_content_from_type_and_outline", content or AsyncMock(return_value={})), patch(
        f"{ENDPOINT}.process_slide_and_fetch_assets", AsyncMock(return_value=[])
    ), patch(f"{ENDPOINT}.ImageGenerationService"):
        return asyncio.run(
            add_presenter_slides(
                id=presentation.id,
                request=AddPresenterSlidesRequest(template_id="tpl", inserts=inserts),
                sql_session=session,
            )
        )


def test_inserts_slides_at_their_places_and_keeps_the_originals():
    presentation, slides = _deck()
    originals = [(s.id, s.ui) for s in slides]
    session = _Session(presentation, slides, _template())

    result = _call(
        presentation, session,
        [PresenterInsert(layout_id="presenter_title", after=3), PresenterInsert(layout_id="presenter_title", after=1)],
    )

    ids = [s.id for s in result.slides]
    assert [s.index for s in result.slides] == [0, 1, 2, 3, 4]
    assert [ids[0], ids[2], ids[3]] == [i for i, _ in originals]
    assert [s.ui for s in result.slides if s.id in ids[:1]] == [originals[0][1]]
    new = [result.slides[1], result.slides[4]]
    for slide in new:
        assert find_video_placeholder(slide.ui) is not None
        assert (slide.layout_group, slide.layout, slide.content) == ("blank", "__blank_slide__", {})
    assert presentation.n_slides == 5
    assert presentation.layout is None
    assert session.commits == 1


def test_a_slide_whose_text_cannot_be_written_is_left_out():
    presentation, slides = _deck()
    session = _Session(presentation, slides, _template())
    content = AsyncMock(side_effect=[RuntimeError("llm down"), {}])

    result = _call(
        presentation, session,
        [PresenterInsert(layout_id="presenter_title", after=1), PresenterInsert(layout_id="presenter_title", after=2)],
        content,
    )

    assert len(result.slides) == 4


def test_only_imported_decks_take_presenter_slides():
    presentation, slides = _deck(source=None)
    with pytest.raises(HTTPException) as error:
        _call(presentation, _Session(presentation, slides, _template()), [PresenterInsert(layout_id="presenter_title", after=1)])
    assert error.value.status_code == 409


def test_unknown_layout_and_too_many_slides_are_refused():
    presentation, slides = _deck(count=100)
    session = _Session(presentation, slides, _template())
    for inserts in ([PresenterInsert(layout_id="nope", after=1)], [PresenterInsert(layout_id="presenter_title", after=1)]):
        with pytest.raises(HTTPException) as error:
            _call(presentation, session, inserts)
        assert error.value.status_code == 400
    assert session.commits == 0


def test_template_keeps_and_reports_each_presenter_layouts_archetype():
    template = TemplateV2(id="t", name="n", layouts=TEMPLATE_LAYOUTS, assets={})
    generated = SlideLayouts.model_validate(TEMPLATE_LAYOUTS)
    kept = generated.layouts[0].model_copy(update={"id": "presenter_closing"})
    _apply_presenter_layouts(
        template, generated,
        PresenterPhaseResult(
            status="done", total=2, kept_layouts=[kept],
            layouts=[PresenterLayoutState(status="dropped"), PresenterLayoutState(status="kept", archetype="closing")],
        ),
    )
    assert [r.model_dump() for r in _template_presenter_layouts(template.assets)] == [
        {"id": "presenter_closing", "archetype": "closing"}
    ]
    assert _template_presenter_layouts({}) == []


@pytest.mark.parametrize(
    "count,avoid,expected",
    [
        (2, [], [0, 9]),
        # Inserted slides stand next to 0, 1 and 9: corners stay away from them.
        (2, [0, 1, 9], [2, 8]),
        # Not enough other slides for the count asked: every slide is a candidate again.
        (9, [0, 1, 9], [0, 1, 2, 3, 5, 6, 7, 8, 9]),
    ],
)
def test_corner_slides_keep_away_from_where_slides_are_inserted(count, avoid, expected):
    assert _corner_slides(10, count, avoid) == expected
