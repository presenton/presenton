# Template audit — all bundled templates

Date: 2026-12-02. Tools: `validate_layout.py` (backend Pydantic models + static checks) and `render_layouts.mjs` (real renderer, headless Chromium, variants `sample`, `max`, `avatar`).

**Status legend**
- **FAIL**: validator ERROR, or a measured defect in the `sample`/`avatar` render (normal content), or a broken asset.
- **MAX**: clean at sample content, but overflows when fields are filled to `max_length` (worst case the generator may produce).
- **OK**: no validator error and no measured issue in any variant.

Validator WARNINGs (sample length outside min/max, capacity estimates) are counted per template but not repeated per layout.

## Summary (after fixes)

| Template | Layouts | FAIL | MAX | OK | Validator (err/warn) |
|---|---|---|---|---|---|
| civic | 36 | 2 | 7 | 27 | 1/70 |
| dynamic | 39 | 2 | 1 | 36 | 2/13 |
| editorial | 31 | 2 | 12 | 17 | 2/35 |
| executive | 39 | 2 | 4 | 33 | 0/23 |
| general | 19 | 0 | 2 | 17 | 0/11 |
| horizon | 35 | 3 | 6 | 26 | 2/63 |
| modern | 17 | 0 | 1 | 16 | 0/1 |
| momentum | 38 | 1 | 0 | 37 | 1/24 |
| mosaic | 41 | 3 | 15 | 23 | 2/83 |
| pulse | 35 | 1 | 2 | 32 | 0/140 |
| standard | 18 | 0 | 1 | 17 | 0/1 |
| studio | 16 | 0 | 0 | 16 | 0/1 |
| swift | 16 | 0 | 3 | 13 | 0/10 |
| verdant | 34 | 1 | 1 | 32 | 1/134 |

## Progress

| Phase | Status |
|---|---|
| 1. Audit of all 14 templates (validate + render sample/max/avatar) | Done |
| 2. Fix confirmed defects | Done, see "Fixes applied (lead)" |
| 3. Sweep remaining FAIL then MAX layouts, template by template | Done: 13 templates, one Sonnet agent each (studio needed nothing). Per-template logs are in the appendix. |
| 4. Fresh re-audit of all templates + full template test suite | Done: `pytest tests/unit -k template` passes (591). The per-layout tables below come from this fresh run. |

## Before / after

| Template | Layouts | FAIL before → after | MAX before → after | OK before → after | Validator err/warn before → after | Measured render issues before → after |
|---|---|---|---|---|---|---|
| civic | 36 | 3 → **2** | 9 → **7** | 24 → **27** | 1/71 → **1/70** | 41 → **18** |
| dynamic | 39 | 6 → **2** | 29 → **1** | 4 → **36** | 2/37 → **2/13** | 133 → **4** |
| editorial | 31 | 10 → **2** | 17 → **12** | 4 → **17** | 2/83 → **2/35** | 204 → **61** |
| executive | 39 | 10 → **2** | 21 → **4** | 8 → **33** | 1/65 → **0/23** | 162 → **22** |
| general | 19 | 0 → **0** | 14 → **2** | 5 → **17** | 0/14 → **0/11** | 56 → **7** |
| horizon | 35 | 9 → **3** | 13 → **6** | 13 → **26** | 2/82 → **2/63** | 63 → **17** |
| modern | 17 | 2 → **0** | 12 → **1** | 3 → **16** | 0/2 → **0/1** | 43 → **1** |
| momentum | 38 | 7 → **1** | 22 → **0** | 9 → **37** | 6/95 → **1/24** | 110 → **0** |
| mosaic | 41 | 3 → **3** | 30 → **15** | 8 → **23** | 2/113 → **2/83** | 106 → **32** |
| pulse | 35 | 1 → **1** | 19 → **2** | 15 → **32** | 0/162 → **0/140** | 58 → **26** |
| standard | 18 | 1 → **0** | 9 → **1** | 8 → **17** | 1/7 → **0/1** | 23 → **6** |
| studio | 16 | 0 → **0** | 0 → **0** | 16 → **16** | 0/1 → **0/1** | 0 → **0** |
| swift | 16 | 0 → **0** | 6 → **3** | 10 → **13** | 0/15 → **0/10** | 18 → **11** |
| verdant | 34 | 4 → **1** | 14 → **1** | 16 → **32** | 1/166 → **1/134** | 50 → **6** |
| **total** | 414 | 56 → **17** | 215 → **55** | 143 → **342** | 18/913 → **11/609** | 1067 → **211** |

**What is left**

- **11 validator ERRORs** (civic 1, dynamic 2, editorial 2, horizon 2, momentum 1, mosaic 2, verdant 1). All are "image leaves the stage" on photos cropped inside a clipped frame. They are deliberate bleeds, and the sweep agents confirmed each one on the render.
- **6 sample-level false positives.** The measured overflow isn't visible in the PNG: civic "THANK YOU.", executive `large_title_list_footer_2424` and the `testimonial_card_image_footer_9315` quote glyph, the horizon 3434 title, and the mosaic 6136 and 4677 titles (ink a few px wider than the box).
- **55 MAX layouts** still overflow only under the max stress fill. Most of it comes from the filler: long unbreakable words, or letters in digit-only fields like "01" and "500". The rest are 2-line titles that wrap to 3 lines at the extreme. The appendix lists them per template. Fixing them needs layout decisions (moving body text down), not data fixes.
- **Pulse `tiered_model_with_split_title_and_side_rail_7500` icons**: kept on S3 by decision. Broken only in the offline render. See "Visual review".
- **Pre-existing sample-length warnings.** These are sample texts outside their own min/max. They dropped from 288 to 211 (layout, field) pairs, and the sweep added none. The ones left predate this work and were out of scope.

**How capacity changed.** Most fixes grew or widened a box. Where a box had no room, `max_length` was lowered, which shortens what the generator may write in that field. Mosaic and dynamic rely most on `max_length` cuts. Repeat caps changed in three places: executive `title_cards_chart_panel_9233` (inner text stack 4→2, a real defect that duplicated text), momentum `title_over_cards_layout_8558` / `title_timeline_cards_9036` (max 4 / 3), and civic `dated_title_with_icon_led_comparison_table_9465` (2/2, matching its real row count).

## Regression review after the sweep

The overflow checker measures text against its own box. It can't see one box sitting on another, or a sample text that was trimmed badly. So after the sweep:

- **Merged-variant parity**: every `merged_components` variant that was a copy of a layout component at HEAD was compared with that component now. One was stale: editorial `header_text_block`, from `title_with_row_of_image_heading_subheading_cards`, edited by an agent outside the helper. It is synced now.
- **Pixel diff**: 114 sample/avatar renders changed. The 16 that changed most were opened side by side, before and after. That found 2 regressions, both fixed and re-rendered:
  - executive `title_metrics_image_layout_9576` (+ `_pv07`): `intro_statement` had been pushed down onto the metrics block (box 256–339 vs metrics at 325). Moved to y=190 with height 80, so it ends at 321.
  - momentum `title_metrics_cards_25_2120`: a sample trim left the subtitle ending in "… performance. This.". The stray word is removed; the text is 155 chars, inside 145–165.
- Also checked and not a defect: general `title_quote_image` shows a large "Replaceable Template Image" label behind the quote. It is the full-bleed background photo placeholder (a real deck fills it with an image) and was the same before the sweep.
- **Tests**: `pytest tests/unit -k template` → 591 passed. The skill's §5 list (`test_default_templates`, `test_templates_v2_schema`, `test_template_layout_length_hints`, `test_bundled_template_video_layouts`, `test_bundled_template_video_selection`, `test_image_target`) → 204 passed.

## Deployment

- The API was restarted after the fixes, so the bundled templates were re-imported. The container log shows a clean start, and the app loaded every edited template (HTTP 200). I did not inspect each layout in the app UI.
- Committed on `dev`.

## Fixes applied (lead)

All edits keep element `name`s stable. Each one is mirrored into the layout's `_pvNN` derivatives and into matching `merged_components` variants, so the editor's variant swap can't restore the old version. The template test suite (`pytest tests/unit -k template`) passes after each batch.

| Template | Layout | Problem | Change | Verified |
|---|---|---|---|---|
| momentum | `title_charts_card_grid_4598` | Heading box 8px tall; 80px heading collided with the description | `main_heading` moved up 26px, box height 82px | sample + max render viewed |
| momentum | `video_left_title_points_7401`, `title_steps_video_right_7402`, `centered_video_side_callouts_7403`, `quote_panel_video_7404`, `video_band_title_cards_7405` | Description lacked "presenter avatar video", so layout selection for presenter decks could not find them | "portrait avatar video" → "portrait presenter avatar video" | validator 0 errors |
| editorial | `title_description_with_four_items_on_arch` | Step markers "01–04" wrapped to two lines | Each `step_marker` widened to 50px around its own centre | sample render viewed |
| editorial | `quote_panel_video_pv04` | Quote body rendered in a serif fallback | `quote_body_text` was `DM Sans Bold` + `bold:false`; the template's convention is `bold:true` (element-model §3). Set `bold:true` | sample render viewed, 0 issues |
| executive | `title_cards_footer_layout_3220` | `main_heading_start` had min_length 27 > max_length 25; second run color `5F4F9B` lacked `#` | min/max 40/80 (sample is 77 chars, fits 2 lines); color `#5F4F9B` | validator 0 errors |
| standard | `center_title_cards_2395` | `centered_heading` 1282px wide at x=0, off stage | width 1280 | validator 0 errors |

## Visual review (renders opened and inspected)

The automated totals are only a screen. I opened these renders and judged them by eye.

| Template / layout | Verdict | Notes |
|---|---|---|
| momentum / `title_charts_card_grid_4598` | Fixed | See "Fixes applied". |
| editorial / `title_description_with_four_items_on_arch` | Fixed | See "Fixes applied". |
| editorial / `quote_panel_video_pv04` | Fixed | See "Fixes applied". The 404 for `localhost:5001/static/DM Sans Bold.ttf` came from `theme.fonts.textFont.url` (relative `static/...`, a pattern 8 templates share). It went away once the weight convention was fixed. |
| (close-out) | Fixed | 25 sample texts the sweep left outside their new min/max were repaired (min lowered to the sample, or the sample trimmed). Verdant `quadrant_axis_with_cards_and_side_copy_4491` and `title_intro_with_alternating_vertical_process_2095`, plus mosaic `title_with_winding_icon_process_9782`, got hand-written samples, so repeated cards keep one shared limit. |
| executive / `title_with_stacked_cards_2967` | Cosmetic | The measured title overflow isn't visible. The sample shows a single card and a large empty area. |
| horizon / `bold_title_with_rounded_photo_collage_and_details_panel_3434` | OK | Title fits. Photos bleed off the right edge on purpose (the validator's "leaves stage" ERROR is a bleed). The clipped "Replaceable Template Image" label is the placeholder, not content. |
| civic / `abstract_background_with_right_aligned_closing_message_8439` | OK | "THANK YOU." is slightly wider than its box but not clipped. |
| momentum / `centered_video_side_callouts_7403` (avatar) | OK visually | Callout values measure 57px against a 52px box, but nothing visibly clips. |
| pulse / `tiered_model_with_split_title_and_side_rail_7500` | **Kept as is (user decision)** | Row icons are broken in the offline render because `/api/update-svg` isn't served there. The 3 SVGs are on a user-scoped S3 path from a pptx import (`presenton-public-eu…/users/1d5ec2f2…/pptx-to-json/…`). They return 200 today, so this isn't broken in the app, but a shipped template depends on an external user object. Decision (2026-12-02): keep the S3-hosted icons as they are. |

## Patterns across templates

1. **"Leaves the stage" image ERRORs** (civic, dynamic, editorial, horizon, mosaic and others) are mostly intentional bleed crops. I confirmed this for the horizon cover. Don't treat them as bugs without looking.
2. **Max-length overflow** was the bulk of the original findings (215 MAX layouts, now 55). The stress text is the worst case, so what's left is risk, not current breakage. Most of it is in mosaic (15) and editorial (12).
3. **Boxes sized for the sample, not for `max_length`** was the most common root cause. A related pattern: text-hint metadata that contradicted itself (min > max, or a sample far outside its own range).
4. **Clean**: `studio` and `momentum` render with 0 measured issues. `dynamic`, `modern`, `standard` and `verdant` are clean apart from false positives.

## Limits of this audit

- The per-layout tables below come from the fresh automated run after all fixes. FAIL/MAX rows are candidates to open, not confirmed defects, unless they're listed above.
- Contact-sheet paths point to the session scratchpad and may be cleared. Re-render with the command below to regenerate them.
- Rendering ran with the stack off, so anything that needs the API or renderer routes is unverified.
- Reproduce: `servers/fastapi/.venv/bin/python .claude/skills/slideshows-templates/scripts/validate_layout.py templates/<t>/template.json --quiet` and `node .claude/skills/slideshows-templates/scripts/render_layouts.mjs templates/<t>/template.json --variants sample,max,avatar --out <dir>`.


## civic

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/civic/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `abstract_arch_background_with_title_and_metadata_footer_9851` | OK | 1 validator warn |
| `left_copy_with_right_image_mosaic_9942` | OK |  |
| `alternating_image_overview_sequence_2589` | MAX | 4 overflow in max (e.g. overflow: text "Im" @(66,205) needs 52px, box is 25px)<br>8 validator warn |
| `asymmetrical_photo_collage_with_right_copy_8684` | OK |  |
| `diagonal_image_text_cards_with_summary_6734` | MAX | 2 overflow in max (e.g. overflow: text "Infrastructure sustainability co…" @(499,321) needs 66px, box is)<br>9 validator warn |
| `intro_copy_with_abstract_feature_cards_9715` | MAX | 3 overflow in max (e.g. overflow: card_number "Im" @(653,189) needs 120px, box is 60px)<br>5 validator warn |
| `side_badges_with_comparison_rows_6038` | OK | 3 validator warn |
| `hanging_numbered_nodes_with_summary_cards_6120` | OK |  |
| `hero_image_with_summary_title_and_gallery_6929` | OK |  |
| `circular_topic_nodes_with_header_7603` | OK | 2 validator warn |
| `dated_title_with_comparison_cards_7389` | OK |  |
| `editorial_heading_with_image_mosaic_1405` | OK |  |
| `offset_title_summary_with_framed_image_7616` | OK |  |
| `centered_header_with_stepped_process_roadmap_6835` | OK | 4 validator warn |
| `intro_copy_with_vertical_approach_cards_9074` | MAX | 5 overflow in max (e.g. overflow: card_number "Im" @(637,216) needs 153px, box is 76px)<br>2 validator warn |
| `split_header_with_metric_cards_5884` | OK | 1 validator warn |
| `split_hero_with_feature_list_and_summary_card_9506` | OK |  |
| `editorial_cover_with_capsule_image_and_summary_6927` | FAIL | V: image 'hero_image' leaves the 1280x720 stage (x=703, y=105, w=722, h=307) |
| `title_summary_with_alternating_image_timeline_7905` | OK | 2 validator warn |
| `asymmetric_photo_collage_with_metric_cards_9842` | OK | 1 validator warn |
| `dark_sidebar_with_intro_and_comparison_table_3150` | MAX | 1 overflow in max (e.g. overflow: text "Implementation organizational tr…" @(38,619) needs 79px, box is )<br>1 validator warn |
| `alternating_icon_cards_with_process_ribbon_4188` | OK | 10 validator warn |
| `staggered_metric_cards_with_intro_4366` | MAX | 1 overflow in max (e.g. overflow: text "Implementation organizational tr…" @(40,262) needs 70px, box is ) |
| `metric_cards_with_chart_and_summary_panel_5083` | OK | 2 validator warn |
| `dated_title_with_staggered_image_cards_2285` | OK |  |
| `dated_title_with_icon_led_comparison_table_9465` | MAX | 1 overflow in max (e.g. overflow: text "Implementation org" @(436,255) needs 43px, box is 21px)<br>16 validator warn |
| `header_with_chart_and_progress_metric_cards_1649` | OK | 1 validator warn |
| `framed_photos_with_centered_editorial_columns_9462` | OK | 1 validator warn |
| `abstract_background_with_right_aligned_closing_message_8439` | FAIL | R: overflow-x: text "THANK YOU." @(743,258) ink 526px wider than box 497px |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `asymmetrical_photo_collage_with_right_copy_8684_pv06` | OK |  |
| `editorial_cover_with_capsule_image_and_summary_6927_pv07` | OK | 1 validator warn |

## dynamic

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/dynamic/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `cover_title_left_image_right_8271` | FAIL | V: image 'feature_photo' leaves the 1280x720 stage (x=706, y=72, w=576, h=576) |
| `content_column_overview_3481` | MAX | 4 overflow in max (e.g. overflow: text "Im" @(148,85) needs 198px, box is 104px) |
| `center_title_description_indicator_9624` | OK |  |
| `top_image_bottom_text_columns_7836` | OK |  |
| `title_cards_bottom_5364` | OK | 1 validator warn |
| `left_text_center_image_right_text_2105` | OK |  |
| `left_title_right_card_grid_2044` | OK |  |
| `center_visual_callouts_5621` | OK |  |
| `center_title_cards_2592` | OK | 2 validator warn |
| `title_image_right_callouts_4153` | OK |  |
| `image_comparison_panels_4102` | OK |  |
| `title_chart_right_info_panel_2580` | OK | 2 validator warn |
| `title_stepped_cards_1046` | OK | 1 validator warn |
| `left_title_right_chart_panel_1475` | OK | 1 validator warn |
| `title_chart_layout_4067` | OK |  |
| `center_title_review_cards_1880` | OK | 1 validator warn |
| `large_title_bottom_image_3101` | FAIL | V: image 'main_photo' leaves the 1280x720 stage (x=72, y=252, w=1136, h=758) |
| `left_title_right_media_rows_6461` | OK | 1 validator warn |
| `center_title_image_columns_2104` | OK |  |
| `center_pyramid_callouts_6308` | OK |  |
| `center_title_cards_4771` | OK | 1 validator warn |
| `left_title_right_text_sections_3504` | OK | 1 validator warn |
| `closing_title_description_1992` | OK |  |
| `title_staggered_cards_right_image_8296` | OK |  |
| `left_title_description_overlay_4828` | OK | 1 validator warn |
| `title_metric_callouts_2098` | OK |  |
| `title_staggered_cards_4818` | OK |  |
| `left_title_right_metric_rows_4802` | OK | 1 validator warn |
| `center_title_metric_cards_3569` | OK |  |
| `title_donut_chart_right_table_1700` | OK |  |
| `center_title_chart_panels_3982` | OK |  |
| `title_left_chart_right_list_6203` | OK |  |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `title_image_right_callouts_4153_pv06` | OK |  |
| `left_text_center_image_right_text_2105_pv07` | OK |  |

## editorial

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/editorial/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `title_slide_with_image_collage_and_footer` | OK |  |
| `title_with_numbered_list_in_two_columns` | OK | 2 validator warn |
| `large_title_with_curved_side_image` | FAIL | V: image 'curved_primary_image' leaves the 1280x720 stage (x=-110, y=281, w=659, h=439) |
| `title_description_list_of_items_with_heading_description` | MAX | 4 overflow in max (e.g. overflow: text "Me" @(568,136) needs 34px, box is 21px)<br>1 validator warn |
| `title_with_four_callouts_around_center_graphic` | OK |  |
| `title_with_stacked_rows_and_side_graphic` | OK | 1 validator warn |
| `title_with_five_items_on_vertical_branching_path` | MAX | 4 overflow in max (e.g. overflow: milestone_description "Strategy partnerships performan" @(417,370) nee) |
| `title_description_with_four_items_on_arch` | OK | 4 validator warn |
| `title_with_side_image_and_bottom_callout_cards` | OK |  |
| `title_description_with_six_alternating_timeline_callouts` | MAX | 1 overflow in max (e.g. overflow: text "Governance implementation organi…" @(1059,558) needs 78px, box i)<br>1 validator warn |
| `title_description_left_chart_right` | OK |  |
| `title_with_large_chart_metric_cards_and_callouts` | MAX | 2 overflow in max (e.g. overflow: text "Sustainability collaboration mea…" @(759,492) needs 53px, box is)<br>1 validator warn |
| `title_with_center_graphic_and_four_side_metric_callouts` | MAX | 6 overflow in max (e.g. overflow: center_topic_label "Measurement o" @(605,417) needs 60px, box is 40px)<br>2 validator warn |
| `title_with_four_callouts_on_wave_timeline` | MAX | 5 overflow in max (e.g. overflow: metric_description "Strategy partnerships performanc…" @(217,272) need)<br>1 validator warn |
| `title_with_multi_panel_chart_and_metric_grid` | MAX | 1 overflow in max (e.g. overflow: section_heading "Performance governancex" @(807,114) needs 38px, box i)<br>2 validator warn |
| `title_with_three_chart_panels_and_three_gauge_cards` | OK | 1 validator warn |
| `title_with_two_upper_charts_lower_description_and_metrics` | MAX | 6 overflow in max (e.g. overflow: text "Customers revenue platfor" @(614,672) needs 37px, box is 25px)<br>2 validator warn |
| `title_with_concentric_circles_and_linked_side_cards` | MAX | 5 overflow in max (e.g. overflow: card_label "Customers revenue platfor" @(701,219) needs 50px, box is 3)<br>5 validator warn |
| `title_description_with_row_of_gauge_cards` | MAX | 4 overflow in max (e.g. overflow: text "Strategy partnerships performanc…" @(159,517) needs 88px, box is)<br>2 validator warn |
| `title_description_above_full_width_line_chart` | OK |  |
| `large_text_block_with_side_image` | FAIL | V: image 'primary_rounded_image' leaves the 1280x720 stage (x=528, y=67, w=868, h=578) |
| `title_description_with_metric_list_and_bottom_timeline` | MAX | 8 overflow in max (e.g. overflow: text "Implement" @(394,369) needs 40px, box is 20px)<br>2 validator warn |
| `title_with_row_of_image_heading_subheading_cards` | OK | 2 validator warn |
| `title_description_with_items_along_winding_path` | MAX | 14 overflow in max (e.g. overflow: step_index "Im" @(705,123) needs 40px, box is 20px)<br>6 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `title_slide_with_image_collage_and_footer_pv06` | OK |  |
| `title_with_side_image_and_bottom_callout_cards_pv07` | OK |  |

## executive

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/executive/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `centered_title_metadata_6418` | OK |  |
| `large_title_list_footer_2424` | FAIL | R: overflow: text "01.Introduction" @(53,187) needs 40px, box is 33px |
| `title_copy_right_image_footer_6858` | OK |  |
| `title_text_right_image_footer_8576` | OK |  |
| `title_with_card_grid_footer_1945` | OK | 1 validator warn |
| `title_with_stacked_cards_2967` | MAX | 1 overflow in max (e.g. overflow: intro_headline "Implementation organizational tr…" @(53,53) needs 176p)<br>1 validator warn |
| `header_curve_callouts_footer_7432` | OK | 1 validator warn |
| `title_comparison_cards_footer_2257` | OK | 2 validator warn |
| `title_cards_chart_footer_2861` | OK | 1 validator warn |
| `title_metrics_image_layout_9576` | OK |  |
| `title_with_metric_bubbles_9090` | OK |  |
| `title_staggered_metric_cards_3768` | OK |  |
| `title_cards_chart_panel_9233` | OK | 1 validator warn |
| `title_cards_footer_layout_3220` | OK | 1 validator warn |
| `title_with_chart_cards_footer_7145` | OK |  |
| `title_chart_cards_footer_3693` | OK | 1 validator warn |
| `title_chart_side_cards_8164` | OK | 1 validator warn |
| `title_chart_metrics_cards_8029` | OK |  |
| `title_metrics_cards_footer_1626` | OK | 1 validator warn |
| `title_card_chart_footer_9567` | OK |  |
| `testimonial_card_image_footer_9315` | FAIL | R: overflow: quote_accent "“" @(145,186) needs 311px, box is 283px |
| `title_text_with_right_image_8911` | MAX | 1 overflow in max (e.g. overflow: headline_text "Implementation organizational tr…" @(53,51) needs 183px) |
| `title_team_cards_2650` | OK |  |
| `title_timeline_sections_footer_6488` | MAX | 3 overflow in max (e.g. overflow: text "Implementat" @(284,283) needs 75px, box is 34px)<br>1 validator warn |
| `intro_pricing_cards_grid_5022` | OK | 1 validator warn |
| `title_with_phase_cards_1554` | MAX | 4 overflow in max (e.g. overflow: text "Implemen" @(650,108) needs 64px, box is 31px) |
| `image_text_footer_layout_5494` | OK | 1 validator warn |
| `title_summary_with_cards_4840` | OK |  |
| `title_workflow_cards_footer_1837` | OK | 2 validator warn |
| `title_risk_sections_map_7549` | OK | 2 validator warn |
| `title_diagram_callouts_footer_9350` | OK | 4 validator warn |
| `title_text_right_illustration_9898` | OK | 1 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `title_copy_right_image_footer_6858_pv06` | OK |  |
| `title_metrics_image_layout_9576_pv07` | OK |  |

## general

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/general/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `title_intro` | MAX | 1 overflow in max (e.g. overflow: avatar_initials "Co" @(711,510) needs 38px, box is 24px) |
| `title_description_image` | OK |  |
| `title_image_bullet_points_1` | OK |  |
| `title_description_bullet_points` | OK |  |
| `title_description_chart_cards` | OK |  |
| `title_metrics_description` | OK |  |
| `title_image_description_metrics` | OK |  |
| `title_image_bullet_points` | MAX | 6 overflow in max (e.g. overflow: text "Im" @(80,272) needs 77px, box is 48px)<br>8 validator warn |
| `title_quote_image` | OK |  |
| `title_table_description` | OK |  |
| `table_of_contents` | OK |  |
| `title_description_team_cards` | OK | 1 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `title_quote_image_pv06` | OK | 1 validator warn |
| `title_image_description_metrics_pv07` | OK | 1 validator warn |

## horizon

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/horizon/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `branded_cover_with_paired_images_and_metadata_6045` | OK | 3 validator warn |
| `bold_title_with_rounded_photo_collage_and_details_panel_3434` | FAIL | R: overflow: title "HORIZON HEIGHTS RESIDENCES" @(47,213) needs 228px, box is 157px |
| `cover_with_offset_photos_and_metadata_9496` | MAX | 1 overflow in max (e.g. overflow: text "Implementation or" @(47,654) needs 35px, box is 17px) |
| `staggered_image_cards_with_title_and_header_3102` | MAX | 5 overflow in max (e.g. overflow: text "Implemen" @(60,392) needs 70px, box is 34px)<br>1 validator warn |
| `asymmetric_image_collage_with_title_and_item_grid_2587` | MAX | 6 overflow in max (e.g. overflow: text "Imp" @(318,470) needs 45px, box is 23px)<br>1 validator warn |
| `split_image_collage_with_right_title_block_4465` | OK |  |
| `title_image_with_staggered_metric_cards_1440` | OK | 8 validator warn |
| `branded_hero_with_metric_cards_1228` | OK | 2 validator warn |
| `asymmetric_image_collage_with_header_and_copy_8143` | OK | 1 validator warn |
| `asymmetric_image_galleries_with_title_and_summary_6774` | OK |  |
| `branded_header_title_with_staggered_icon_cards_8974` | OK | 5 validator warn |
| `editorial_showcase_with_feature_image_and_highlight_card_9634` | OK |  |
| `tinted_hero_with_overlapping_detail_cards_3302` | OK | 1 validator warn |
| `comparison_title_with_image_gallery_and_metric_cards_1440` | OK |  |
| `headered_overview_with_image_metrics_and_highlight_card_5965` | OK | 2 validator warn |
| `intro_with_photo_collage_and_proximity_list_5348` | OK | 1 validator warn |
| `branded_header_with_intro_and_mosaic_feature_cards_5920` | OK |  |
| `split_hero_with_summary_and_metric_cards_9666` | OK | 3 validator warn |
| `title_chart_with_metric_cards_and_trend_summary_2569` | MAX | 2 overflow in max (e.g. overflow: metric_value "Imple" @(618,357) needs 141px, box is 78px)<br>1 validator warn |
| `split_intro_with_overlapping_image_cards_4724` | OK | 1 validator warn |
| `header_branding_title_with_rising_bar_chart_8644` | OK |  |
| `header_brand_title_image_with_analytics_cards_7163` | OK | 2 validator warn |
| `split_photo_with_floating_metric_cards_1651` | FAIL | V: image 'hero_image' leaves the 1280x720 stage (x=538, y=-35, w=500, h=785)<br>7 validator warn |
| `asymmetric_chart_cards_with_header_summary_6603` | OK | 4 validator warn |
| `branded_title_with_projection_matrix_6160` | MAX | 1 overflow in max (e.g. overflow: text "Measurement opera" @(998,301) needs 45px, box is 23px) |
| `branded_title_above_connected_timeline_cards_9439` | OK | 6 validator warn |
| `branded_zigzag_progress_timeline_4639` | MAX | 1 overflow in max (e.g. overflow: text "Performance governance implement…" @(299,501) needs 70px, box is) |
| `split_process_list_with_photo_closing_panel_2372` | FAIL | V: image 'hero_image' leaves the 1280x720 stage (x=631, y=-88, w=678, h=453)<br>4 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `split_photo_with_floating_metric_cards_1651_pv06` | OK | 7 validator warn |
| `branded_cover_with_paired_images_and_metadata_6045_pv07` | OK | 3 validator warn |

## modern

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/modern/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `title_slide` | OK |  |
| `title_description_bullet_points_grid_with_icon` | OK |  |
| `title_description_bullet_points_list_with_icon` | OK |  |
| `title_description_chart` | OK |  |
| `title_description_chart_table` | OK |  |
| `title_description_image` | OK |  |
| `title_list_of_cards_with_alternating_image` | OK |  |
| `title_list_of_cards_with_image` | OK |  |
| `title_image_description_list_with_highlighted_text_heading_description` | OK |  |
| `table_of_contents` | MAX | 1 overflow in max (e.g. overflow: text "Accountability infrastructure su…" @(36,36) needs 193px, box is ) |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `title_slide_pv06` | OK |  |
| `title_description_image_pv07` | OK | 1 validator warn |

## momentum

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/momentum/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `title_with_accent_footer_6891` | OK |  |
| `center_title_agenda_grid_wave_7815` | OK |  |
| `title_text_image_columns_5015` | OK |  |
| `title_with_side_callouts_2594` | OK | 1 validator warn |
| `title_intro_cards_decorative_frame_6592` | OK | 1 validator warn |
| `photo_collage_title_steps_1029` | OK |  |
| `title_process_cards_9539` | OK |  |
| `title_image_metrics_4860` | OK | 1 validator warn |
| `title_over_cards_layout_8558` | OK |  |
| `title_table_with_accents_1720` | OK | 1 validator warn |
| `title_intro_staggered_cards_4014` | OK | 1 validator warn |
| `title_metrics_cards_8330` | OK | 2 validator warn |
| `title_chart_callout_footer_4748` | OK | 1 validator warn |
| `title_text_chart_panel_cards_5852` | OK |  |
| `title_chart_cards_grid_2766` | OK | 1 validator warn |
| `title_chart_analysis_sections_9322` | OK | 2 validator warn |
| `title_charts_card_grid_4598` | OK |  |
| `title_infographic_sections_6705` | OK | 4 validator warn |
| `title_quote_with_portrait_3397` | OK |  |
| `image_sidebar_title_cards_7863` | OK | 1 validator warn |
| `title_team_cards_grid_3062` | OK | 1 validator warn |
| `title_timeline_cards_9036` | OK |  |
| `title_text_with_staggered_cards_4998` | OK | 1 validator warn |
| `title_with_pricing_cards_6716` | OK | 1 validator warn |
| `title_metrics_cards_25_2120` | OK | 1 validator warn |
| `title_timeline_cards_26_8744` | OK | 1 validator warn |
| `title_text_image_metric_layout_3492` | FAIL | V: image 'strip_image_narrow' leaves the 1280x720 stage (x=412, y=221, w=337, h=505)<br>2 validator warn |
| `branded_title_wave_footer_8702` | OK |  |
| `video_left_title_points_7401` | OK |  |
| `title_steps_video_right_7402` | OK |  |
| `centered_video_side_callouts_7403` | OK |  |
| `quote_panel_video_7404` | OK |  |
| `video_band_title_cards_7405` | OK |  |
| `title_quote_with_portrait_3397_pv01` | OK | 1 validator warn |
| `video_left_title_points_alt_pv02` | OK |  |
| `title_steps_video_right_alt_pv03` | OK |  |
| `centered_video_side_callouts_alt_pv04` | OK |  |
| `quote_panel_video_alt_pv05` | OK |  |

## mosaic

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/mosaic/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `asymmetric_image_cover_with_vertical_metadata_5172` | OK |  |
| `copy_blocks_with_framed_image_2795` | OK | 1 validator warn |
| `full_bleed_image_cover_with_header_metadata_and_centered_title_9718` | OK | 3 validator warn |
| `hanging_icons_with_title_summary_and_item_row_1959` | OK | 1 validator warn |
| `layered_hero_image_with_title_summary_and_marker_4198` | MAX | 2 overflow in max (e.g. overflow: bottom_marker "Im" @(1149,610) needs 122px, box is 64px) |
| `header_with_icon_card_row_2691` | OK | 1 validator warn |
| `left_intro_with_vertical_step_sequence_5785` | OK | 1 validator warn |
| `title_summary_metrics_with_image_callouts_7839` | MAX | 3 overflow in max (e.g. overflow: text "Governance implementation organi…" @(78,567) needs 87px, box is )<br>1 validator warn |
| `headline_summary_cards_and_metric_stack_4264` | OK | 1 validator warn |
| `title_metrics_grid_with_nested_icon_diagram_7251` | OK | 2 validator warn |
| `dashboard_panels_with_title_and_summary_2833` | MAX | 1 overflow in max (e.g. overflow: main_title "Collaboration measurement operat" @(49,514) needs 183px, b)<br>4 validator warn |
| `asymmetric_image_collage_with_header_and_divided_list_5511` | OK | 1 validator warn |
| `hero_panel_with_progress_cards_6136` | FAIL | R: overflow-x: text "Tracking Progress Against Key Go…" @(74,181) ink 392px wider than box 382px<br>1 validator warn |
| `title_hero_with_summary_metrics_and_detail_cards_6768` | MAX | 2 overflow in max (e.g. overflow: metric_value "Measu" @(259,426) needs 68px, box is 36px)<br>4 validator warn |
| `title_hero_chart_with_metric_cards_4471` | MAX | 1 overflow in max (e.g. overflow: text "Organizational transformation ac…" @(47,94) needs 183px, box is )<br>4 validator warn |
| `paired_charts_with_header_and_metric_strip_4677` | FAIL | R: overflow-x: text "Where Performance Is Coming From" @(590,98) ink 661px wider than box 646px |
| `area_chart_with_metrics_and_summary_cards_2433` | OK | 7 validator warn |
| `narrative_with_scatter_chart_and_metric_cards_6416` | MAX | 1 overflow in max (e.g. overflow: text "Implementation organizationalx" @(46,386) needs 244px, box is 18)<br>4 validator warn |
| `heading_with_chart_cards_and_summary_1548` | OK | 1 validator warn |
| `line_chart_with_summary_cards_and_title_3283` | MAX | 1 overflow in max (e.g. overflow: text "Customers revenue platform" @(737,454) needs 183px, box is 125px)<br>1 validator warn |
| `side_by_side_metric_chart_panels_with_center_image_5138` | MAX | 1 overflow in max (e.g. overflow: text "Strategy partnerships perform" @(41,57) needs 183px, box is 125p) |
| `header_with_comparison_chart_and_metric_summary_6608` | OK | 2 validator warn |
| `title_with_comparison_image_and_metric_cards_4890` | OK | 2 validator warn |
| `title_with_metric_image_cards_5779` | MAX | 4 overflow in max (e.g. overflow: text "Measurement" @(637,177) needs 62px, box is 30px)<br>5 validator warn |
| `section_headings_with_staggered_metric_cards_1455` | OK | 5 validator warn |
| `interlocking_metric_cards_with_image_collage_9614` | MAX | 2 overflow in max (e.g. overflow: text "Partnerships performance governa…" @(91,535) needs 87px, box is )<br>4 validator warn |
| `title_funnel_with_flanking_metric_cards_8909` | OK |  |
| `title_with_connected_stage_cards_and_metrics_2115` | MAX | 3 overflow in max (e.g. overflow: text "Infrastructure sustainability co…" @(70,340) needs 87px, box is )<br>4 validator warn |
| `editorial_header_with_profile_mosaic_and_detail_list_8394` | OK | 3 validator warn |
| `header_with_profile_panels_photo_and_metrics_6115` | MAX | 1 overflow in max (e.g. overflow: text "Strategy partnerships performanc…" @(957,258) needs 75px, box is) |
| `staggered_pill_image_collage_with_metric_badges_and_copy_3678` | FAIL | V: image 'photo_panel_image' leaves the 1280x720 stage (x=495, y=604, w=164, h=319)<br>V: image 'photo_panel_image' leaves the 1280x720 stage (x=851, y=458, w=164, h=319)<br>2 validator warn |
| `image_panel_with_metric_rows_9380` | MAX | 1 overflow in max (e.g. overflow: text "Revenue platform strategy" @(62,450) needs 123px, box is 84px)<br>3 validator warn |
| `title_with_winding_icon_process_9782` | OK | 8 validator warn |
| `centered_closing_copy_with_contact_pills_and_wide_image_7668` | MAX | 2 overflow in max (e.g. overflow: text "Measurement opera" @(750,297) needs 35px, box is 17px)<br>1 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `full_bleed_image_cover_with_header_metadata_and_centered_title_9718_pv06` | OK | 4 validator warn |
| `centered_closing_copy_with_contact_pills_and_wide_image_7668_pv07` | MAX | 2 overflow in max (e.g. overflow: text "Measurement opera" @(750,297) needs 35px, box is 17px)<br>2 validator warn |

## pulse

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/pulse/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `cover_title_with_vertical_sidebar_and_metadata_footer_6779` | OK | 6 validator warn |
| `split_intro_with_mosaic_image_and_vertical_sidebar_7210` | OK | 1 validator warn |
| `centered_title_photo_panel_with_side_rail_8960` | OK | 4 validator warn |
| `full_bleed_image_cover_with_centered_title_and_vertical_side_rail_1823` | OK | 1 validator warn |
| `title_copy_with_media_collage_and_vertical_tabs_4155` | OK | 1 validator warn |
| `split_headline_with_editorial_images_and_vertical_sidebar_1751` | OK | 1 validator warn |
| `split_title_with_alternating_vertical_timeline_6035` | OK | 1 validator warn |
| `centered_title_with_staggered_image_agenda_and_side_rail_7087` | MAX | 6 overflow in max (e.g. overflow: text "Me" @(58,298) needs 89px, box is 46px)<br>11 validator warn |
| `split_title_with_zigzag_process_and_vertical_footer_rail_2191` | OK | 8 validator warn |
| `split_heading_with_featured_and_standard_cards_7029` | MAX | 4 overflow in max (e.g. overflow: card_marker "Mea" @(85,380) needs 62px, box is 33px)<br>4 validator warn |
| `image_mosaic_with_headline_and_staggered_item_list_8875` | OK | 3 validator warn |
| `split_hero_with_heading_and_image_cards_1766` | OK | 2 validator warn |
| `split_title_with_metric_cards_photo_card_and_side_rail_6765` | OK | 18 validator warn |
| `staggered_image_cards_with_vertical_page_rail_1273` | OK | 7 validator warn |
| `split_title_summary_chart_with_vertical_sidebar_6043` | OK | 2 validator warn |
| `split_title_with_bubble_metrics_and_side_rail_3088` | OK | 4 validator warn |
| `branded_title_with_alternating_process_timeline_4005` | OK | 7 validator warn |
| `mirrored_comparison_with_category_spine_1639` | OK | 9 validator warn |
| `split_title_with_feature_image_and_stacked_summary_cards_8183` | OK | 2 validator warn |
| `split_title_cards_with_chart_and_sidebar_3642` | OK | 10 validator warn |
| `collage_header_with_metric_cards_and_side_rail_7796` | OK | 6 validator warn |
| `split_title_with_metric_cards_chart_and_summary_7780` | OK | 9 validator warn |
| `split_headline_summary_with_comparison_table_6598` | OK | 2 validator warn |
| `tiered_model_with_split_title_and_side_rail_7500` | FAIL | R: broken image: /api/update-svg?url=https%3A%2F%2Fpresenton-public-eu.s3.eu-central-1.amazonaws.com%2Fusers%2F1d<br>R: broken image: /api/update-svg?url=https%3A%2F%2Fpresenton-public-eu.s3.eu-central-1.amazonaws.com%2Fusers%2F1d<br>1 validator warn |
| `split_title_with_connected_relationship_nodes_5194` | OK | 5 validator warn |
| `split_title_with_alternating_process_timeline_2180` | OK | 8 validator warn |
| `split_hero_with_title_and_image_cards_4429` | OK | 5 validator warn |
| `full_bleed_image_closing_with_vertical_sidebar_8372` | OK | 1 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `split_intro_with_mosaic_image_and_vertical_sidebar_7210_pv06` | OK | 1 validator warn |
| `video_left_title_points_alt_pv07` | OK |  |

## standard

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/standard/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `left_image_right_cover_text_7212` | OK |  |
| `left_chart_right_title_description_5880` | OK |  |
| `left_image_right_details_2189` | OK |  |
| `left_image_right_title_strategy_cards_6875` | OK |  |
| `left_text_list_right_title_note_4909` | OK |  |
| `title_image_background_center_card_1475` | OK |  |
| `center_title_cards_2395` | OK |  |
| `title_metric_card_grid_7973` | MAX | 6 overflow in max (e.g. overflow: text "Imp" @(60,194) needs 77px, box is 48px) |
| `left_timeline_center_image_right_title_6170` | OK |  |
| `title_index_grid_3810` | OK |  |
| `title_description_metric_cards_2015` | OK |  |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `left_image_right_title_strategy_cards_6875_pv06` | OK | 1 validator warn |
| `left_image_right_cover_text_7212_pv07` | OK |  |

## studio

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/studio/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `cover_title_image` | OK |  |
| `agenda_numbered_list` | OK |  |
| `section_divider_dark` | OK |  |
| `title_text_bullets_image` | OK |  |
| `title_three_icon_cards` | OK | 1 validator warn |
| `title_key_metrics` | OK |  |
| `title_chart_insights` | OK |  |
| `title_comparison_table` | OK |  |
| `presenter_cover_pv01` | OK |  |
| `presenter_points_pv02` | OK |  |
| `presenter_metrics_pv03` | OK |  |
| `presenter_spotlight_pv04` | OK |  |
| `presenter_quote_pv05` | OK |  |
| `presenter_chart_pv06` | OK |  |
| `presenter_steps_pv07` | OK |  |
| `presenter_closing_pv08` | OK |  |

## swift

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/swift/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `left_cover_text_right_image_2459` | MAX | 1 overflow in max (e.g. overflow: badge_secondary_label "Measurement" @(171,253) needs 34px, box is 21px)<br>1 validator warn |
| `title_note_icon_cards_2844` | OK |  |
| `title_cards_color_band_3936` | OK |  |
| `left_intro_image_cards_2981` | OK |  |
| `left_title_right_stacked_cards_2710` | OK |  |
| `left_title_right_text_sections_1377` | OK |  |
| `title_index_grid_6248` | MAX | 9 overflow in max (e.g. overflow: text "Im" @(48,141) needs 77px, box is 48px)<br>3 validator warn |
| `title_table_panel_6574` | OK | 1 validator warn |
| `center_title_timeline_cards_9667` | OK | 4 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `left_cover_text_right_image_2459_pv06` | MAX | 1 overflow in max (e.g. overflow: badge_secondary_label "Measurement" @(171,253) needs 34px, box is 21px)<br>1 validator warn |
| `video_left_title_points_alt_pv07` | OK |  |

## verdant

Contact sheet: `/tmp/claude-1000/-var-www-presenton-frontend/ec3136a5-e8ae-4ac8-a5cf-3348c7244564/scratchpad/final/render/verdant/contact-sheet.png`

| Layout | Status | Findings |
|---|---|---|
| `corner_ribbons_with_centered_title_and_footer_metadata_3547` | OK | 2 validator warn |
| `corner_accents_with_left_copy_and_right_image_2392` | OK | 1 validator warn |
| `title_above_image_cards_2217` | OK | 6 validator warn |
| `title_with_connected_timeline_cards_7437` | OK | 5 validator warn |
| `asymmetric_headline_with_layered_images_and_summary_card_5736` | FAIL | V: image 'secondary_image' leaves the 1280x720 stage (x=1023, y=437, w=400, h=362)<br>2 validator warn |
| `overlapping_circular_metric_cards_with_corner_title_4255` | OK | 5 validator warn |
| `circular_photo_with_metric_badges_1025` | OK | 4 validator warn |
| `intro_copy_with_vertical_step_sequence_2747` | OK | 9 validator warn |
| `chart_with_header_and_summary_cards_2617` | OK | 4 validator warn |
| `centered_pie_chart_with_surrounding_summary_cards_8052` | OK | 2 validator warn |
| `chart_panel_with_metric_cards_and_summary_7997` | OK | 4 validator warn |
| `title_chart_with_metric_card_and_summary_9551` | OK | 2 validator warn |
| `title_with_comparison_chart_panels_9843` | OK | 2 validator warn |
| `headline_copy_with_donut_and_metric_cards_7763` | OK | 6 validator warn |
| `title_with_circular_chart_collection_3159` | OK | 4 validator warn |
| `dashboard_header_with_metric_card_grid_1467` | OK | 10 validator warn |
| `editorial_title_metric_cards_with_funnel_6013` | OK | 5 validator warn |
| `title_metric_cards_chart_and_summary_panel_7084` | OK | 14 validator warn |
| `centered_title_with_trend_chart_and_metric_gauges_8271` | OK | 5 validator warn |
| `title_summary_with_metric_cards_and_chart_6720` | OK | 5 validator warn |
| `centered_overlap_comparison_with_side_item_lists_3277` | OK | 7 validator warn |
| `centered_title_with_comparison_cards_and_image_2076` | OK | 3 validator warn |
| `bar_chart_with_right_aligned_copy_and_corner_flourish_8583` | OK | 1 validator warn |
| `title_chart_with_summary_cards_8009` | OK | 5 validator warn |
| `asymmetric_dashboard_with_chart_table_and_insight_card_9568` | OK |  |
| `title_intro_with_alternating_vertical_process_2095` | MAX | 6 overflow in max (e.g. overflow: step_marker "Me" @(858,576) needs 45px, box is 25px)<br>10 validator warn |
| `quadrant_axis_with_cards_and_side_copy_4491` | OK | 10 validator warn |
| `video_left_title_points_pv01` | OK |  |
| `title_steps_video_right_pv02` | OK |  |
| `centered_video_side_callouts_pv03` | OK |  |
| `quote_panel_video_pv04` | OK |  |
| `video_band_title_cards_pv05` | OK |  |
| `corner_accents_with_left_copy_and_right_image_2392_pv06` | OK | 1 validator warn |
| `video_left_title_points_alt_pv07` | OK |  |

# Appendix: sweep logs per template

Written by the per-template agents. Edits were made through a helper that keeps `_pvNN` copies and `merged_components` variants identical.

### civic — sweep results
Status: done (4 layouts fixed, 11 false positives / left as is, 0 open)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `alternating_icon_cards_with_process_ribbon_4188` | subtitle wraps to 2 lines (sample + max) in a 17px box | `subtitle` height 16.91→35.1; `centered_title_column` height 132.02→150 (free room above cards) | sample+max viewed, no collision |
| `dated_title_with_icon_led_comparison_table_9465` | max render cloned `comparison_table_layout` (heading row + records, 2 children) to 3, producing 8 record rows that left the stage | `comparison_table_layout` min/max_children 3/3→2/2 | max viewed, 4 rows on stage |
| `title_summary_with_alternating_image_timeline_7905` | title max 36 caps chars wraps to 3 lines and collides with summary | `title` max_length 36→30, min 18→16, sample "INSTITUTIONALIZING BEHAVIORAL PUBLIC"→"LASTING BEHAVIORAL CHANGE" | sample+max viewed |
| `video_band_title_cards_pv05` (source) | card_N_text wraps to 4 lines in 49px box, cards have room | `card_1/2/3_text` height 49→72 | sample+max+avatar rendered, no issues |

#### False positives / left as is
- `abstract_background_with_right_aligned_closing_message_8439`: "THANK YOU." not clipped (known).
- `editorial_cover_with_capsule_image_and_summary_6927`: hero_image stage-leaving ERROR is the intentional capsule bleed.
- `alternating_image_overview_sequence_2589`, `intro_copy_with_abstract_feature_cards_9715`, `intro_copy_with_vertical_approach_cards_9074`: "Im" card_number/item_marker overflows are letter filler in digit-only fields (max 2 digits fit). Description 3-line wraps are not clipped and have free room.
- `diagonal_image_text_cards_with_summary_6734`: filler words are unbreakable; realistic text wraps within the boxes, nothing clipped.
- `dark_sidebar_with_intro_and_comparison_table_3150`, `staggered_metric_cards_with_intro_4366`: extra line at max sits in free space, no collision.
- `dated_title_with_icon_led_comparison_table_9465` max: remaining "Implementation org" heading overflow is unbreakable filler in 2-line header.
- Validator warnings on sample lengths outside [min,max] are pre-existing and untouched.

#### Not fixed / needs a decision
- none

### dynamic — sweep results
Status: done (35 layouts fixed incl. `_pv` copies, 4 false positives / left, 0 overflow issues left except the number-field artifact)

All fixes are `max_length`/`min_length` reductions (brief option b) plus sample text trimmed where it fell outside the new range (the bundled samples are Lorem ipsum, so they were cut at a word boundary), applied through `fx.py` (a tedit equivalent that patches `_pvNN` copies and identical `merged_components` variants). Max-render reduced until the baseline overflow disappeared; values chosen from the max render, not just estimates.

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `cover_title_left_image_right_8271` | caption lines wrapped to 2 lines in max | caption_primary max 36→28, caption_secondary 50→38 | max render clean |
| `content_column_overview_3481` | column_body 5 lines in max | column_body max 69→52; sample trimmed to "High growth in financial services and tech startups" | max clean |
| `center_title_description_indicator_9624` | supporting_text 3 lines in 2-line box | max 118→100 (sample 102→ max 102) | max clean |
| `top_image_bottom_text_columns_7836` | large_heading line box 85.8px vs 78px box (sample+max); ink was not clipped | large_heading height 78.3→88 | sample+max clean |
| `title_cards_bottom_5364` | heading 5 lines, labels wrapped | heading_text max 75→52, primary_label 24→18, secondary_label 25→18 | max clean |
| `left_text_center_image_right_text_2105` (+ `_pv07`) | 64px heading broke mid-word to 4 lines; the second element named `item_heading` is a paragraph with max 7 vs 90-char sample | primary_heading (nth 0) max 24→18; paragraph item_heading min/max 4/7→40/90 | max clean |
| `left_title_right_card_grid_2044` | card_body 6+ lines | card_body_text max 129→82, sample trimmed | max clean |
| `center_visual_callouts_5621` | label, supporting heading and bodies overflowed | supporting_heading 112→80, callout_label 21→14, callout_body 109→78 | max clean |
| `center_title_cards_2592` | main_title and card_title wrapped | main_title 30→26, card_title 24→14 | max clean |
| `title_image_right_callouts_4153` (+ `_pv06`) | sample AND max: section_body 6 lines (sample text had forced line breaks / too long); pv06 title covered the presenter (max) | primary_title max 60→40; section_body 102→70, min 40, sample shortened | sample+max+avatar clean, no "covers presenter" |
| `image_comparison_panels_4102` | panel_caption 4 lines | panel_caption max 158→120 | max clean |
| `title_chart_right_info_panel_2580` | title, summary, card titles overflowed | primary_title 31→26, supporting_summary 127→102, upper/lower_card_title 15→10 | max clean |
| `title_stepped_cards_1046` | title, heading and bodies overflowed | primary_title 22→18, card_heading 7→6 (sample "Heading"→"Phase"), card_body 100→80 (samples trimmed) | max clean |
| `left_title_right_chart_panel_1475` | heading 3 lines | primary_heading max 30→26, sample trimmed to "LOREM IPSUM DO\nCONSE CETUR" | max clean |
| `title_chart_layout_4067` | headline 3 lines | headline_text max 28→24, sample "LOREM IPSUM\nCONSE CETUR" | max clean |
| `center_title_review_cards_1880` | main_title 4 lines | max 84→60 | max clean |
| `left_title_right_media_rows_6461` | main_title_text 3 lines | max 27→20 | max clean |
| `center_title_image_columns_2104` | heading, label, body (sample too: forced lorem line breaks) | main_heading 44→32, item_label 12→7, item_body 72→48 (sample "Clear roles and steady governance across all teams.") | sample+max clean |
| `center_pyramid_callouts_6308` | callout_heading/body overflow | callout_heading 27/20/28→18, callout_body 109→60/70/44 per callout (min 30, samples trimmed) | max clean |
| `center_title_cards_4771` | heading/value wrapped | main_header_text 25→22, card_heading_text 17→12, card_large_value 9→8 (sample "$1 / Month"→"$1/Month") | max clean |
| `left_title_right_text_sections_3504` | title 3 lines | primary_title max 34→28 | max clean |
| `closing_title_description_1992` | headline/support overflow | headline_text 29→22, supporting_text 216→150 | max clean |
| `title_staggered_cards_right_image_8296` | title, subtitle, heading, body overflow | main_title 19→16, subtitle_text 123→90, card_heading 12/13→8, card_body 103→90 | max clean |
| `left_title_description_overlay_4828` | headline 4 lines | primary_headline 52→42 | max clean |
| `title_metric_callouts_2098` | title/value/description overflow | main_title 66→40, metric_value 14→9, metric_description 70→56 | max clean |
| `title_staggered_cards_4818` | support text, card body overflow | heading_support_text 151→110, card_body_text 64→48 (sample trimmed) | max clean |
| `left_title_right_metric_rows_4802` | metric_description 3 lines in 2-line box | max 78→56 (sample trimmed) | max clean |
| `center_title_metric_cards_3569` | heading and descriptions overflow | main_heading 80→64, metric_description 90→78 | max clean |
| `title_donut_chart_right_table_1700` | 13 overflows in the tiny table column boxes | main_heading 24→20; headers 14/12/12→9/7/6 (right header sample "Percent"→"Share"); row titles→6/7/8/9; row descriptions 32→11/12/13/15; secondary values 6→4/5 | sample+max clean, sample render viewed |
| `center_title_chart_panels_3982` | title 3 lines | main_title_text 62→44 | max clean |
| `title_left_chart_right_list_6203` | section_body 2 lines in 1-line box | max 51→44 (sample trimmed) | max clean |
| `video_band_title_cards_pv05` | card text 5 lines | card_1/2/3_text max 56→44 | max clean |

#### False positives / left as is
- `cover_title_left_image_right_8271`: validator ERROR on `feature_photo` (576x576 photo inside a clipped frame, rendered inside the stage). Intentional crop.
- `large_title_bottom_image_3101`: validator ERROR on `main_photo` (1136x758 photo clipped by a 396px rounded frame). Intentional crop.
- `content_column_overview_3481` [max]: "Im" in `column_number` (max 2 chars at 97px in a 125px box). The max-render filler is letters; real values are digits ("01" renders fine in sample).
- Placeholder image label text clipping ("Replaceable Template Image") and the pre-existing sample-length WARNINGs on elements I did not touch (e.g. `center_title_cards_2592` subtitle_text, `title_stepped_cards_1046` supporting_statement) left as is.

#### Not fixed / needs a decision
- The renderer shows only one column/card in the sample variant of the repeat layouts (e.g. `content_column_overview_3481`, `center_title_image_columns_2104`); that is how sample is built, not changed.

### editorial — sweep results
Status: done (about 24 layouts touched, many false positives left, K=13 layouts still show max-variant filler overflow)

Method: lowered `max_length` to what the measured max render needs (validator "chars fit" estimate, then render-driven ratio loop); floored every `max_length` at the sample's own length (a sample that renders clean in the sample variant proves that length fits); grew boxes where there was free room; shortened a few samples. All edits via `tedit.py`, so `_pv06`/`_pv07` copies and merged variants match. Sample and avatar variants are now clean everywhere except one 4px line-box case (see false positives).

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `title_description_with_row_of_gauge_cards` | sample: 2-line subtitle in a 20px box; max: card text spilled out of gauge cards | `slide_subtitle` height 20→40; `card_description` max 69→55; `card_title` max 18→16 | sample+max viewed |
| `title_description_with_metric_list_and_bottom_timeline` | sample: "Renewable Energy Adoption" wrapped in 20px box; max: 3-line headline hit the summary; timeline heading wrapped onto body | `metric_label` height 20→42; `timeline_heading` width 200→347; `headline_text` max 35→30 and sample "Renewable Energy Transition Program"→"Renewable Energy Program" (min 18→12) | sample+max viewed |
| `title_with_two_upper_charts_lower_description_and_metrics` | sample: description 3 lines in a 40px box; max: heading wrapped onto description | `supporting_description` height 40→80, max 46→110 (min 40); `supporting_heading` width 199→330 | sample+max viewed |
| `title_with_center_graphic_and_four_side_metric_callouts` | sample: `metric_description` 80 chars overflowed 72px box | sample shortened to "Cut in operational greenhouse gas emissions versus the prior year." (max 87→60, min 40→35) | sample viewed |
| `title_with_side_image_and_bottom_callout_cards` (+ `_pv07`) | sample: callout text taller than its box (inside the card but past the box) | both `callout_text` height →60; max 48→40 (card 1) / 30 (card 2); `slide_title` max 30→25 | sample+max viewed |
| `title_description_with_six_alternating_timeline_callouts` | max: 3-line title ran into subtitle; callout bodies overflowed | `slide_title` max 36→30, sample "Traditional vs ESG Driven Business"→"Traditional vs ESG Business" (min 17→15); `slide_subtitle` 174→78; `callout_body` per-item 100→51..84 | sample+max viewed |
| `title_description_above_full_width_line_chart` | max: 2-line headline overlapped subtitle | `headline` width 521→1000; max 23 kept (sample length) | max viewed |
| `title_with_four_callouts_on_wave_timeline` | max: 2-line title in 53px box | `slide_title` height 53→105 (free room), max 29 kept | max viewed |
| `title_with_concentric_circles_and_linked_side_cards` | max: 2-line heading in 53px box; card text | `slide_heading` height 53→105; `card_label` max 25→17(sample floor), `card_description` max 73→32..(floor) | max viewed |
| `title_with_five_items_on_vertical_branching_path` | max: milestone titles/descriptions overflow | `milestone_title` max 17→12 (min 4), `milestone_description` max 55→26..37 (floored to samples), `slide_title` min 15→8 (sample is 11 chars; pre-existing warning) | max viewed |
| `title_slide_with_image_collage_and_footer` (+ `_pv06`) | max: heading wrapped into accent heading | `main_heading` sample "ESG Performance"→"ESG Report", max 15→13, min 8→6; `accent_heading`/`profile_*` max lowered (28→23, 16→13, 11→9, floored to samples) | max viewed |
| `title_with_numbered_list_in_two_columns` | max: agenda labels 4 lines in 106px box | `agenda_label` height 106→116, max 65→50 | max viewed |
| `title_description_list_of_items_with_heading_description` | max: heading/cards overflow | `intro_headline` 31→26, `intro_description` 220→202, `card_heading` 25→21 (sample "Environmental Challenges"→"Environmental Risks"), `card_body` 83→70 (sample shortened) | max viewed |
| `title_with_four_callouts_around_center_graphic` | max: callout text overflow | `callout_heading` max →22-24 and samples shortened (Reduce Emissions, Empower Communities, Drive Innovation); `callout_body` 88-92→74-78, two samples shortened | max viewed |
| `title_with_stacked_rows_and_side_graphic` | max: row descriptions 3 lines in 48px | `section_description` 120→92 | max viewed |
| `title_description_left_chart_right` | max: 3-line headline over body | `headline` 36→26 | max viewed |
| `large_title_with_curved_side_image` | max: 3-line headline | `headline` 39→33 | max viewed |
| `title_with_three_chart_panels_and_three_gauge_cards` | max: titles/subtitles | `slide_title` →30, `section_title` sample "ESG Investment Distribution"→"ESG Investment Mix" (max 22), `slide_subtitle` sample shortened (max 78) | max viewed |
| `title_with_multi_panel_chart_and_metric_grid`, `title_with_large_chart_metric_cards_and_callouts`, `title_with_row_of_image_heading_subheading_cards`, `title_description_with_four_items_on_arch`, `title_description_with_items_along_winding_path`, `large_text_block_with_side_image` | max overflows (titles, descriptions, labels) | `max_length` lowered to the sample-proven or measured fit (e.g. arch `section_title` 26→21, row-cards `section_title` 30→23, large-chart `slide_title` 50→33, quote_statement 137→118, winding `step_description` 112→112 kept) | sample+max viewed |

Already fixed by lead (not redone): `title_description_with_four_items_on_arch` step_marker widths, `quote_panel_video_pv04` bold flag.

#### False positives / left as is
- `large_title_with_curved_side_image`, `large_text_block_with_side_image`: image "leaves the stage" ERRORs are intentional bleed crops.
- Digit-only fields flagged in max only because the filler is letters: `step_index` (winding path, 2-digit box 20-25px), `milestone_label` (wave, years), `metric_value` (various), `badge_label` ("Me" in 22px).
- Max-variant filler overflows left where the sample length already fits (max_length is floored to the sample): `title_description_with_items_along_winding_path` (step headings/descriptions, 14 issues), `title_with_five_items_on_vertical_branching_path` (4 small, 5-10px), `title_with_center_graphic_and_four_side_metric_callouts` (center_topic_label "Measurement" in an 82px circle label, category_label, metric_description), `title_with_four_callouts_on_wave_timeline` (metric_description), `title_with_two_upper_charts_lower_description_and_metrics` (6 tiny `metric_label`), `title_with_concentric_circles_and_linked_side_cards` (card_label/card_description inside pills, no collision), `title_description_with_row_of_gauge_cards` (4), `title_description_with_metric_list_and_bottom_timeline` (8, metric_value/timeline_label), `title_description_with_six_alternating_timeline_callouts` (1 callout_body), `title_with_large_chart_metric_cards_and_callouts` (2 callout_text), `title_with_multi_panel_chart_and_metric_grid` (1 section_heading), `large_text_block_with_side_image` (quote ends 1 line past box, nothing below), `title_description_list_of_items_with_heading_description` (4 badge_label).
- `title_description_with_metric_list_and_bottom_timeline` sample: "Renewable Energy Adoption" needs 40px, box 42px was raised; the remaining 36/40 report is from before the final height patch.
- Placeholder image labels ("eplaceable Template Ima") are clipped by design.

#### Not fixed / needs a decision
- Titles at 47px italic serif are width-sensitive. Several max_lengths (e.g. wave 29, concentric 24, line chart 23) are only sample-proven; worst-case filler wraps to 2 lines, which now fits where I grew the box (wave, concentric) but not under `title_description_above_full_width_line_chart` (subtitle sits right below).
- `title_description_with_items_along_winding_path`: step_description max 112 with sample-length texts of 70-112 chars; shortening samples would be needed to make max render clean.

### executive — sweep results
Status: done (about 30 layouts fixed, 5 false positives, 6 stress-only residuals). Measured issues 162 -> 22 across sample/max/avatar renders. Validate: 0 errors, 23 warnings. Tests pass (14 template+executive, 127 video-layout).

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `centered_title_metadata_6418` | presenter_name wrapped to 2 lines (box 104px); stress overlaps | presenter_name width 103.77->300, max 30->24; presenter_label max 30->22; main_headline max 46->36; supporting_tagline max 109->80; date_value x 0->-50, width 140->190 | sample+max viewed |
| `large_title_list_footer_2424` | section_title max 26 wrapped into list | section_title max 26->22 | sample+max viewed |
| `title_text_right_image_footer_8576` | headline 126 and 3 body paragraphs collide; sample paragraph 5 lines in 109px box | headline max 126->80, height 118->300; body_text_stack max_children 3->2; paragraph 1 max 267->250, height 108.8->125, sample shortened to 237 chars; paragraph 2 height 97.8->100; run color 5F4F9B->#5F4F9B | sample+max viewed |
| `title_with_card_grid_footer_1945` | card_index max 4 wrapped; line-box needs 100 | card_index max 4->2, height 81->100; card_body height 78->95 | sample+max viewed |
| `title_staggered_metric_cards_3768` | sample description had a hard `\n` (3 lines in 56px); label wraps | metric_description sample `\n`->space, height 56->70; metric_label x 62->41, width 158->200 | sample+max viewed |
| `title_risk_sections_map_7549` | section_body samples 220/229/282 chars (outside range, overflow box); headings wrapped | section_body samples shortened (~165 chars), max 210->180; section_heading (left, right) max 34->24 | sample+max viewed |
| `title_diagram_callouts_footer_9350` | lower_right description 3 lines in 39px box | lower_right_callout_description height 39->63 | sample+max viewed |
| `title_copy_right_image_footer_6858` (+_pv06) | headline max 149 -> 11 lines over paragraph | headline_text max 149->100 | max viewed |
| `title_comparison_cards_footer_2257` | title lines max 43/40 wrapped over description | title_primary_line and title_emphasis_line max ->33 | max viewed |
| `header_curve_callouts_footer_7432` | callout titles wrapped into descriptions | callout_title widths 225/261/256 -> 300/300/280, max 18/23/22/20 -> 20/20/18/16; 4th sample "Cloud Infrastructure"->"Cloud Platform"; callout_description height ->128 | max viewed |
| `title_cards_chart_footer_2861` | heading 3 lines onto summary; card_title wrapped | main_heading max 46->40; card_title max 30->24; summary_text height 48->75 | max viewed |
| `title_metrics_image_layout_9576` (+_pv07) | 3-line heading over intro; metric_value wrapped in circle; footer wrap | headline max 44->40, height 123->185; intro_statement y 144.7->205, max 170->140; metric_description height 69->82; metric_value max 5->4; footer_label max 8->4, footer_number max 3->2 | max viewed |
| `title_with_metric_bubbles_9090` | headline over supporting text; metric_value wrapped into caption | main_headline height 124->185; supporting_description y 145->205, height 228->250; metric_value x3 max 6->4; captions max 48/42/45->51 (sample was 51), height ->45 | max viewed |
| `title_cards_chart_panel_9233` | `card_text_stack` flex had max_children 4, so each card repeated heading+description 4x (17 overlaps) | card_text_stack min/max_children 1/4 -> 2/2; card_description max 122->100, sample shortened; main_headline sample shortened (was 53 > max 49); footer_label max 4, footer_value max 2; supporting_statement height 110->126 | sample+max viewed |
| `title_timeline_sections_footer_6488` | heading 3 lines over subtitle; descriptions 7 lines into marker lines; run color `5F4F9B` without `#` | main_headline max 93->70, height 62->122; section_description max 101->64 (sample shortened); section_title max 14->11; supporting_subtitle height 61->75; footer_label/number max 4/2; color ->#5F4F9B | sample+max viewed |
| `title_with_phase_cards_1554` | stage_label/stage_title wrapped; description spilled out of pill; heading 4 lines | main_heading max 59->44 (sample shortened to "Project Breakdown / that keeps scope / & quality"); stage_label max 9->8; stage_title max 34->28; stage_description max 219->150; supporting_summary height 90->100 | max viewed |
| `title_workflow_cards_footer_1837` | step_title wrapped over description | step_title max 21->18; step_description height 55->75 | max viewed |
| `title_metrics_cards_footer_1626` | heading 3 lines over subtitle; run color without `#` | headline_text max 99->80; card_description height 42->64; color ->#5F4F9B | max viewed |
| `intro_pricing_cards_grid_5022` | plan_name wrapped into price | plan_name max 14->10; intro_description height 155->176 | max viewed |
| `title_chart_metrics_cards_8029` | headline split into 4 fragment boxes with min=max lengths (19/11/15/15) while sample puts 49 chars in the first, so max renders collided; metric description element (named metric_value) limited to 2-4 chars | headline_leading_text min/max 19/19 -> 20/49; the three spacer fragments min/max 11,15,15 -> 1/1 (sample is " "); 2nd metric_value (description) min/max 2-4 -> 40-110, height 92->113; summary_text height 127->152; color ->#5F4F9B | sample+max viewed |
| `title_card_chart_footer_9567` | 4-line heading over intro | headline_text max 80->64 | max viewed |
| `title_team_cards_2650` | slide_heading sample 12 chars outside [50,92]; 3 lines over portraits | slide_heading min 50->6, max 92->60 | max viewed |
| `title_chart_cards_footer_3693` | description element (named card_title) limited to 5-9 chars (sample 122) | 2nd card_title min/max 5/9 -> 40/125, height 80->100 | max viewed |
| `testimonial_card_image_footer_9315` | testimonial_body 187 needed vs 163 | height 163->190 | max viewed |
| `image_text_footer_layout_5494` | supporting description 124 vs 102 | height 102->124 | max viewed |
| `title_chart_side_cards_8164` | card_description 4 lines vs 58 box | height 58->80 | max viewed |
| `title_cards_footer_layout_3220` | feature_description 82 vs 64 (the lead's earlier main_heading_start fix left untouched) | feature_description height 64->82 | max viewed |
| `video_band_title_cards_pv05` | card text 78 vs 61 | card_1/2/3_text height 61->78 | max viewed |

#### False positives / left as is
- `title_with_stacked_cards_2967` sample: intro_headline box is 8px high but text renders fine (2 lines); not visible.
- `large_title_list_footer_2424` sample/max: "needs 40, box 33" is line-box only. Raising the item height pushed the 10th item off-stage, so left at 32.54.
- `testimonial_card_image_footer_9315`: quote_accent glyph "“" (needs 311, box 283) is a glyph box, not visible.
- `title_with_card_grid_footer_1945`, `title_text_right_image_footer_8576`: sample line-box flags removed by box growth, otherwise not visible.
- Cards in `title_with_card_grid_footer_1945`, `title_metrics_cards_footer_1626`, `intro_pricing_cards_grid_5022` bleed off the bottom edge by design; the "Replaceable Template Image" label clipping is a placeholder artifact.
- Single-card sample renders are sample data.
- Footer "Pagexx"/"Im" pairs in max renders are stress text in the page marker; limits set where it collided.

#### Not fixed / needs a decision (stress text only, 22 issues remain in max renders)
- `title_text_with_right_image_8911`: headline max 43 gives 3 lines in the worst case (183 vs 123); fixing needs moving the paragraph down, which opens a gap in the normal 2-line case.
- `title_with_stacked_cards_2967`: same trade-off (headline max 45, description anchored at y 199).
- `title_timeline_sections_footer_6488`, `title_with_phase_cards_1554`: narrow title/label boxes (167px / 105px) wrap 1 char in the all-wide-letter stress; real words fit.
- `intro_pricing_cards_grid_5022`: feature_list items (max_item_length 31) wrap to 2 lines in stress and the list runs past the card; samples are 29 chars, so I did not lower it.
- `title_cards_chart_panel_9233` max: summary 125 vs 126 box (resolved) / headline 2 lines OK.
- Validator warnings (23) are "likely overflows" estimates, all confirmed by renders as acceptable.

### general — sweep results
Status: done (14 layouts fixed, 2 false-positive items, 0 left)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `title_intro` | headline 3 lines hit underline; body 6 lines (max) | headline_text max 25→16; body_copy max 275→235 | sample+max viewed |
| `title_description_image` | heading 3 lines (max) | primary_heading max 25→16 | max viewed |
| `title_image_bullet_points_1` | headline 3 lines, feature title wraps, desc 4 lines (max) | slide_headline max 30→22; feature_title max 23→18; feature_description height 68.25→75 | max viewed |
| `title_description_chart_cards` | card_body 3 lines in 45.5 box | card_body height 45.5→56, max 63→70 (matches samples); card_title max 27→30 (matches samples) | max viewed |
| `title_metrics_description` | metric_value wraps; description 6 lines | metric_value max 10→6; metric_description max 200→170 | re-render clean |
| `title_image_description_metrics` (+`_pv07`) | metric_value wraps | metric_value max 8→6 | re-render clean |
| `title_image_bullet_points` | header 2 lines on underline; item_body 3 lines in 52 box | header_title max 21→17; item_body height 52/78→64 (all 4) | max viewed |
| `title_quote_image` (+`_pv06`) | quote 4 lines in 108 box; attribution wraps in 164px box | quote_body_text height 108→116; attribution_text x 366.78→249, width 164.44→400 (centered, same centre) | max viewed |
| `title_table_description` | supporting_note 3 lines in 48 box | supporting_note height 48→58 | re-render clean |
| `title_description_team_cards` | heading 3 lines | intro_heading max 25→16 | re-render clean |
| `video_left_title_points_pv01` | main_title 3 lines over intro | main_title max 48→42 | re-render clean |
| `video_band_title_cards_pv05` | card text 4 lines in 55 box | card_{1,2,3}_text height 55→70 | re-render clean |

#### False positives / left as is
- `title_intro`: avatar_initials "Co" (letter filler in 24px circle); real value is 2 initials like "JD".
- `title_image_bullet_points`: item_number "Im"/"Co" (letter filler); real values are "01".."04".
- Validator warnings left: placeholder <200px on pv06/pv07 (video layouts), team cards flex child count, pre-existing sample lengths in title_image_bullet_points.

#### Not fixed / needs a decision
- none

### horizon — sweep results
Status: done (14 layouts fixed, 7 false positives / synthetic-only, 0 left real)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `branded_cover_with_paired_images_and_metadata_6045` (+ `_pv07`, merged variant) | metadata labels "Property Type:", "Prepared For:" wrapped onto the value (sample) | metadata_label width 111/114/102/106 -> 136, max_length 8 -> 14; metadata_value width -> 224; rows gap (33/3.3) -> 8 and width 368, so labels/values align in one column | sample+max viewed |
| `cover_with_offset_photos_and_metadata_9496` | max title overran subtitle; "Reporting Period:" touched its value (sample); labels wrapped (max) | title max_length 56 -> 48; labels rows 1-2 width 102 -> 116 (values x 94 -> 120, w 410); row 3 label width 127 -> 132, max 12 -> 17, value x 121 -> 136 w 340 | sample+max viewed |
| `staggered_image_cards_with_title_and_header_3102` | card_heading wrapped over card_description (sample) | card_heading max_length 15 -> 14, min 7 -> 6; samples "Riverfront Resident/Valley View Towers/Square Apartments/Horizon Heights" -> "Riverfront Row/Valley Towers/Square Flats/Horizon Court"; card_metric max 7 -> 8 (sample was 8) | sample+max viewed |
| `split_image_collage_with_right_title_block_4465` | max title overlapped description | title max_length 43 -> 36 | max viewed |
| `branded_header_title_with_staggered_icon_cards_8974` | card_heading boxes 179/223 wide wrapped in cards 1,3,4 (max) | card_heading width -> 238 on cards 1, 3, 4 | max viewed |
| `editorial_showcase_with_feature_image_and_highlight_card_9634` | highlight card_heading wrapped into description (max) | card_heading max_length 28 -> 24; sample "Premium living room interior" -> "Premium living room view" | max viewed |
| `tinted_hero_with_overlapping_detail_cards_3302` | feature_card_heading is 3 lines in a 45px box (sample) | feature_card_heading height 45 -> 67 (free room in the card) | sample+max viewed |
| `comparison_title_with_image_gallery_and_metric_cards_1440` | max title 4 lines | slide_title max_length 30 -> 26 | validated, no render issue |
| `intro_with_photo_collage_and_proximity_list_5348` | item_value "Custom" wrapped (max) | item_value x 304 -> 296, width 49 -> 57; item_heading width 257 -> 262 | max viewed |
| `branded_header_with_intro_and_mosaic_feature_cards_5920` | 2-line subtitle in 23px box (max) | subtitle height 23 -> 45; introductory_title_and_subtitle height 83 -> 105 | validated, no render issue |
| `title_chart_with_metric_cards_and_trend_summary_2569` | metric_label wrapped onto value (max) | metric_label max_length 17/19 -> 16; sample "Annual Price Growth" -> "Annual Growth" | max viewed (label fixed) |
| `split_intro_with_overlapping_image_cards_4724` | card_value wrapped (max) | property_card_details_column, card_value width -> 230; card_heading width -> 200 | max viewed |
| `split_photo_with_floating_metric_cards_1651` (+ `_pv06`) | "Acquisition Value" wrapped (sample); featured value/heading wrapped (max) | card_heading[0] width 131 -> 177; card_value width 130 -> 170; featured_card_value/heading width 131/130 -> 192 | sample+max viewed |
| `branded_zigzag_progress_timeline_4639` | 3-line step_description in 36px box (sample/max) | step_copy height 66 -> 83 (steps 1,2,3,5); step_description height 36 -> 53, max_length 53 -> 68; step_heading max 11 -> 15, widths of steps 1,5 -> 199/205; sample step 4 text shortened to 65 chars | sample+max viewed |
| `video_left_title_points_pv01` | max main_title 3 lines overlapped intro | main_title max_length 48 -> 38; sample -> "A clear message from the presenter" | max viewed |
| `video_band_title_cards_pv05` | card_N_text 4 lines in 61px box (max) | card_1/2/3_text height 61 -> 80 | max viewed |

#### False positives / left as is
- `bold_title_with_rounded_photo_collage_and_details_panel_3434`: title fits visually; photo bleed is deliberate. Placeholder label clipping ignored.
- `split_photo_with_floating_metric_cards_1651` / `_pv06` and `split_process_list_with_photo_closing_panel_2372`: "image leaves the stage" ERROR on hero_image is a deliberate bleed.
- `asymmetric_image_collage_with_title_and_item_grid_2587`: item_marker is numeric ("01."), max render uses wide letters ("Imp"); real values fit.
- `title_chart_with_metric_cards_and_trend_summary_2569`: metric_value max render with wide letters; digit values ("11.2%") fit in sample.
- `branded_title_with_projection_matrix_6160`: last column header "Cumulative Return" wraps to 2 lines only with max text; no collision.
- `staggered_image_cards_with_title_and_header_3102` max: card_metric/heading still wrap with wide-letter filler; real "NPR 1.8B"-style values fit.
- `cover_with_offset_photos_and_metadata_9496` max: row-3 label wraps with 17 wide letters; sample fits.
- `branded_zigzag_progress_timeline_4639` max step 2: 4th line 17px past the box but nothing below; harmless.
- Remaining validator WARNINGs are sample-length-outside-[min,max] notes on samples that render fine (not changed).

#### Not fixed / needs a decision
- None.

Tests: `pytest -k "template and horizon"` 15 passed; `test_bundled_template_video_layouts.py` 127 passed.
Final validate --quiet: 35 layout(s) checked: 2 error(s) (both intentional image bleeds), 63 warning(s) (was 82), 106 info.

### modern — sweep results
Status: done (11 layouts fixed, 1 false positive, 0 left)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `title_list_of_cards_with_alternating_image` | sample: lower_text_heading wraps (2 lines in 31px box); max: headings/upper body overflow | upper/lower_text_heading widened 202→230 (x shifted -14/-5, within 240px card), lower max_length 19→16 and samples "Analytics Dashboard"→"Analytics Suite", "Smart Home Platform"→"Smart Home Hub"; upper_text_body height 113.75→130 | sample+max viewed |
| `title_list_of_cards_with_image` | sample: section_heading "Our\nTeam" 96px in 65px box; max: card_title 3 lines, card_body | section_heading height 65→96; card_title height→54 and max_length 40→32; card_body height→118 | sample+max viewed |
| `title_slide` (+ `_pv06`) | max: paragraph 6 lines collides with card; card_primary_text wraps | supporting_paragraph max_length 300→250; card_primary_text 29→25 | rendered 0 issues |
| `title_description_bullet_points_grid_with_icon` | max: heading 3 lines, paragraph, card_title wrap | large_heading max 30→24, supporting_paragraph 374→330, card_title 22→19 | rendered 0 issues |
| `title_description_bullet_points_list_with_icon` | max: heading, card_title, description | section_heading max 33→24, card_title 36→30, card_description height 45.5→56 | rendered 0 issues |
| `title_description_chart` | max: heading 3 lines in 120px | primary_heading height 120→144, supporting_paragraph y 136→160 | viewed |
| `title_description_chart_table` | max: heading + intro | main_heading max 28→22, intro_paragraph max 406→340 | rendered 0 issues |
| `title_description_image` (+ `_pv07`) | max: heading 3 lines | stack_heading height 128.25→144 | viewed |
| `title_image_description_list_with_highlighted_text_heading_description` | max: heading 2 lines in 60px, paragraph, metric label/desc; validator warn sample 34 > 28 | section_heading max 18→14, supporting_paragraph 473→440, first metric_label width 206→255.33, first metric_description height 52→64.63, sample "Serviceable Available Market (SAM)"→"Serviceable Market (SAM)" | rendered 0 issues |
| `table_of_contents` | max: header 2 lines in 60px | header_text height 60→96 (grid starts at y 201, header ends 176) | viewed |
| `video_left_title_points_pv01` | max: main_title 3 lines collides with intro | main_title max 48→42 | rendered 0 issues |
| `video_band_title_cards_pv05` | max: card_N_text 4 lines in 57px box | card_1/2/3_text height 57→80 (cards 220 tall) | viewed |

#### False positives / left as is
- `table_of_contents` max: "text @(36,36) needs 193px, box is 96px" is not visible in the PNG (all entries single line, nothing clipped); measurement artifact.
- `title_description_image_pv07`: validator warning "placeholder is small (<200px)" is intentional design of the video placeholder; not touched.

#### Not fixed / needs a decision
- none

Tests: `pytest -k "template and modern"` 15 passed; `test_bundled_template_video_layouts.py` 127 passed.
Final validate --quiet: 17 layout(s) checked: 0 error(s), 1 warning(s), 27 info

### momentum — sweep results
Status: done (22 layouts fixed, 3 false positives/left, 1 open note)

Method: first pass lowered max_length on every text element the validator flagged to max(validator-fit, sample length) (never above the old max; the sample already renders fine at its own length), then fixed the rest by hand. Final max/sample/avatar render: 86 renders, 0 measured issues (baseline 120+).

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `title_with_accent_footer_6891` | presenter/date metadata wrapped (max) | presenter_metadata, date_metadata max_length 31→28; cover_subtitle max 182→147 | max viewed, 0 issues |
| `title_text_image_columns_5015` | main_title 2 lines in 92px box | main_title max 13→11, sample "Sales Cycle"; supporting_description max 400→332 | render clean |
| `title_with_side_callouts_2594` | section_title/description overflow | section_title max 12→9; section_description max 164→157 | clean |
| `title_intro_cards_decorative_frame_6592` | card_title wrapped in 25px box | card_title height 25→46 (both cards, free gap above body); intro_description/card_body max lowered, samples cut | clean |
| `photo_collage_title_steps_1029` | step heading/description overflow | max_length lowered to validator fit; headline sample "Sales Growth Plan" | clean |
| `title_process_cards_9539` | step_description overflow | height 72→96, max 100→80, sample shortened | clean |
| `title_image_metrics_4860` | slide_title wrapped, caption overflow | slide_title max 18→15, sample "Our Key Goals"; metric caption max lowered | clean |
| `title_over_cards_layout_8558` | card_description overflow; max_children 6 pushed cards off-stage | card_description height 74→100 (x4), cards_row max_children 6→4, heading sample "Core Strengths" | clean |
| `title_intro_staggered_cards_4014` | card_title 3 lines, card_body overflow | card_title max 30→22 (+5 samples shortened), card_body height →72 (x5) | clean |
| `title_metrics_cards_8330` | metric_value wrapped | metric_value max 8→7; subtitle/description max lowered | clean |
| `title_chart_callout_footer_4748` | supporting_paragraph overflow | height 198→230; heading sample "Sales\nAnalysis" | clean |
| `title_text_chart_panel_cards_5852` | intro_summary and card_body overflow | intro_summary height 61→84; card_body max 179→150 | clean |
| `title_chart_cards_grid_2766` | card_description 2 lines in 16px box | height 16→32 (legend starts 20px below); max lowered | clean |
| `title_chart_analysis_sections_9322` | heading/description over range | intro sample cut to 139, title sample "Quarterly Sales Results" | clean |
| `title_infographic_sections_6705` | section_heading wrapped | width 385→626 (x3); body/subtitle samples cut to max | clean |
| `image_sidebar_title_cards_7863` | metric_value/label/description overflow | value max 10→7, label max 33→26, description height 33→50; headline sample cut 187 | clean |
| `title_team_cards_grid_3062` | profile_bio overflow | bio height 65→85; intro max 110→170 | clean |
| `title_timeline_cards_9036` | descriptions overflow; 4th milestone off-stage | milestone_description height 54→90 (x4), flow max_children 4→3, paragraph max 239, 2 titles shortened | max viewed, clean |
| `title_text_with_staggered_cards_4998` | card_body overflow | card_body height →212 (x3); description max 218 area, sample cut 254 | clean |
| `title_with_pricing_cards_6716` | price/features label wrapped | card_price max 13→9, features_label width 73→120, list item max 16→40, headline sample "Pricing Plans", paragraph cut | clean |
| `title_metrics_cards_25_2120` | page_marker wrapped | marker width 18→30; title sample "Sales Channel Mix"; samples cut | clean |
| `title_timeline_cards_26_8744` | main_title 3 lines, description overflow, marker | main_title max 21→18 sample "Immediate\nActions", description height 61→84, marker width 30 | clean |
| `title_text_image_metric_layout_3492` | metric_description, marker | description height 33→50, marker width 30, headline "Key Highlights" | clean |
| `quote_panel_video_7404` | main_title 2 lines in 1-line box | max 17→14 | clean |
| `centered_video_side_callouts_7403` | callout values 57px in 52px box | callout_1/2/3_value height 52→57 | avatar render clean |
(+ derived `_pvNN` copies and merged_components synced identically)

#### False positives / left as is
- `title_text_image_metric_layout_3492`: validator ERROR "strip_image_narrow leaves the stage" is a deliberate bottom-bleed photo strip.
- `title_timeline_cards_9036` max: stress description touches the connector line by a few px; sample is fine.
- Remaining ~24 validator "likely overflows" warnings are heuristic (conservative estimate); measured max renders show no overflow.

#### Not fixed / needs a decision
- Video-layout description errors and `title_charts_card_grid_4598` were done by the lead (not touched).

### mosaic — sweep results
Status: done (29 layouts fixed, 5 false-positive groups, ~25 residual worst-case max overflows left)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `asymmetric_image_cover_with_vertical_metadata_5172` | max-variant text overflow (stress filler) | max_length: primary_title 33->28; summary_text 443->411 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `hanging_icons_with_title_summary_and_item_row_1959` | max-variant text overflow (stress filler) | max_length: item_description 191->177; summary_description 217->200 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `layered_hero_image_with_title_summary_and_marker_4198` | max-variant text overflow (stress filler) | max_length: main_title 42->33 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `header_with_icon_card_row_2691` | max-variant text overflow (stress filler) | max_length: description 159->133 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `left_intro_with_vertical_step_sequence_5785` | max-variant text overflow (stress filler) | max_length: step_description 161->144 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_summary_metrics_with_image_callouts_7839` | max-variant text overflow (stress filler) | max_length: metric_description 85->73 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `headline_summary_cards_and_metric_stack_4264` | max-variant text overflow (stress filler) | max_length: summary_card_description 200->184; headline 51->41 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_metrics_grid_with_nested_icon_diagram_7251` | max-variant text overflow (stress filler) | max_length: center_label 28->21 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `dashboard_panels_with_title_and_summary_2833` | max-variant text overflow (stress filler) | max_length: metric_label_and_change 42->32; card_description 145->129 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `asymmetric_image_collage_with_header_and_divided_list_5511` | max-variant text overflow (stress filler) | max_length: list_item_text 66->54, 72->54; title 25->19 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `hero_panel_with_progress_cards_6136` | max-variant text overflow (stress filler) | max_length: card_heading_and_description 64->50; card_value 19->13 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_hero_with_summary_metrics_and_detail_cards_6768` | max-variant text overflow (stress filler) | max_length: detail_card_content 85->65 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_hero_chart_with_metric_cards_4471` | max-variant text overflow (stress filler) | max_length: metric_label_with_delta 42->32; intro_description 96->70 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `paired_charts_with_header_and_metric_strip_4677` | max-variant text overflow (stress filler) | max_length: metric_details 63->57 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `area_chart_with_metrics_and_summary_cards_2433` | max-variant text overflow (stress filler) | max_length: summary_metric_label 35->27 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `heading_with_chart_cards_and_summary_1548` | max-variant text overflow (stress filler) | max_length: slide_title 30->22 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `line_chart_with_summary_cards_and_title_3283` | max-variant text overflow (stress filler) | max_length: metric_description 43->36; takeaway_description 138->123 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `side_by_side_metric_chart_panels_with_center_image_5138` | max-variant text overflow (stress filler) | max_length: primary_metric_label 21->16; title 30->29; subtitle 460->412 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `header_with_comparison_chart_and_metric_summary_6608` | max-variant text overflow (stress filler) | max_length: title 37->32 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_with_comparison_image_and_metric_cards_4890` | max-variant text overflow (stress filler) | max_length: title 37->29; subtitle 67->48 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_with_metric_image_cards_5779` | max-variant text overflow (stress filler) | max_length: title 30->28 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `interlocking_metric_cards_with_image_collage_9614` | max-variant text overflow (stress filler) | max_length: card_label 19->14 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_funnel_with_flanking_metric_cards_8909` | max-variant text overflow (stress filler) | max_length: subtitle 238->200; card_label 20->15 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `editorial_header_with_profile_mosaic_and_detail_list_8394` | max-variant text overflow (stress filler) | max_length: circle_card_text 38->31; profile_card_text 45->35; title 33->31; detail_value 31->24 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `header_with_profile_panels_photo_and_metrics_6115` | max-variant text overflow (stress filler) | max_length: metric_description 57->42 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `title_with_winding_icon_process_9782` | max-variant text overflow (stress filler) | max_length: step_description 34->31 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `centered_closing_copy_with_contact_pills_and_wide_image_7668` | max-variant text overflow (stress filler) | max_length: supporting_description 83->62 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `video_band_title_cards_pv05` | max-variant text overflow (stress filler) | max_length: card_1_text 56->48; card_2_text 56->48; card_3_text 56->48 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |
| `centered_closing_copy_with_contact_pills_and_wide_image_7668_pv07` | max-variant text overflow (stress filler) | max_length: supporting_description 83->62 (min_length clamped; samples untouched except where noted) | max re-rendered per round; sample unchanged |

Also: sample text shortened + max/min lowered by hand for single-line fields: 5511 list_item_text (max 54, 4 samples), 4471 intro_description (70), 4890 subtitle (48), 9614 card_label (14), 8909 card_label (15), 7668 supporting_description (62), 5138 primary_metric_label (16). Same edits on _pv07 copy and merged variants via helper logic.
Method: automated loop (render max, match overflowing text to element by length+box, shrink max_length by (box/needed)^0.6, never below the sample length), then hand edits above.

#### False positives / left as is
- `hero_panel_with_progress_cards_6136` sample overflow-x (ink 392 vs box 382): not clipped, heading stays inside its card.
- `paired_charts_with_header_and_metric_strip_4677` sample overflow-x (ink 661 vs 646): ends at x=1234, inside the stage.
- `staggered_pill_image_collage_with_metric_badges_and_copy_3678` 2 image ERRORs: deliberate pill-photo bleed crops.
- `layered_hero_image_with_title_summary_and_marker_4198` bottom_marker (max 2, restored after an over-reduction): '02' fits; worst-case filler 'Im' wraps.
- `title_hero_with_summary_metrics_and_detail_cards_6768` metric_value (max 5): real values like 1.86M fit; filler 'Measu' is wide. title_with_metric_image_cards_5779 card_value (7) likewise.
- centered_closing_copy ... contact_value (+_pv07): emails/phones need ~17 chars; real values fit.
- Placeholder image label clipping: ignored per brief.

#### Not fixed / needs a decision
- Titles/headings whose box holds 2 lines (or 3 for the 244px ones) overflow only with long-word filler at a length equal to the sample (7839 headline, 2833 main_title, 4471/4677/3283/5138/7668 titles, 6768 title, 6416/5779 headline). Lowering max below the sample length would force absurdly short titles; growing needs layout redesign.
- Multi-line body fields one line over under filler (7839 metric_description, 9614 card_description, 2115 stage_description, 6115 metric_description (75 vs 70), 4677 metric_details (80 vs 58, first card box is 58 vs 78 on others), 9380 panel_title, 6136 hero_heading).
- Post-sweep validator still reports sample-outside-[min,max] warnings that pre-dated this work (samples shorter than min).

### pulse — sweep results
Status: done (19 layouts touched, 4 false positives noted, 1 open decision)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `cover_title_with_vertical_sidebar_and_metadata_footer_6779` | subtitle 10 lines vs 9-line box (max) | subtitle max_length 1041→800 | max rendered, clean |
| `centered_title_photo_panel_with_side_rail_8960` | 2-line subtitle in 1-line box (max) | subtitle height 20→40 (free room below) | clean |
| `full_bleed_image_cover_with_centered_title_and_vertical_side_rail_1823` | summary 4 lines in 3-line box | summary max_length 337→260 | clean |
| `title_copy_with_media_collage_and_vertical_tabs_4155` | title 3 lines in 2-line box, collided with description; 2-line callout labels in 1-line box | title max 30→24 (sample "MEDICAL FACILITY LAYOUT"); both callout_label height 20→40, y 15.7→5.7 (still vertically centered in pill) | max viewed, clean |
| `split_title_with_alternating_vertical_timeline_6035` | step_description 7 lines in 6-line box, last item clipped at slide bottom | step_description min 54→25 / max 107→90 (sample 29 was below min); step_heading max 14→18 (sample 17 > max) | max viewed, clean |
| `centered_title_with_staggered_image_agenda_and_side_rail_7087` | only digit-field "Me" flags | none (see false positives) | tried raising heading/desc max, caused real overflow, reverted |
| `split_title_with_zigzag_process_and_vertical_footer_rail_2191` | summary 5 lines in 4-line box | summary max 446→380 | clean |
| `split_heading_with_featured_and_standard_cards_7029` | only card_marker digit flags; heading sample 25 > max 24 | card_heading max 24→26 | clean except digit false positives |
| `image_mosaic_with_headline_and_staggered_item_list_8875` | summary_text 6 lines in 5-line box; item_description 9 lines near slide bottom | summary_text max 115→95; item_description max 162→130 | clean |
| `split_hero_with_heading_and_image_cards_1766` | card_description 5-6 lines in 4-line boxes (max), sample > max | max 81→56; samples shortened to ≤56 chars (3 cards) | sample+max clean |
| `split_title_with_metric_cards_photo_card_and_side_rail_6765` | summary_description 8 lines in 6-line box; first photo tag wrapped | summary_description max 192→130; photo_card_tag[0] max 9→8, min 4, sample "Treatment"→"Therapy" | clean |
| `staggered_image_cards_with_vertical_page_rail_1273` | card 1 description box 2 lines, text is 3 lines (card has free room) | card_description[0] height 24.43→37.5 | clean |
| `split_title_with_bubble_metrics_and_side_rail_3088` | bubble 5 description 4 lines in 3-line box (room in circle) | metric_description[4] height 36.81→48.81 | clean |
| `split_title_with_feature_image_and_stacked_summary_cards_8183` | title_primary wrapped and overlapped title_accent; card headings 2-3 lines in 1-2 line boxes | title_primary max 14→11; card_heading max 27→24; featured_card_heading max 39→30, sample → "Flexible, Future-Ready Layout" | max viewed, clean |
| `split_title_cards_with_chart_and_sidebar_3642` | chart_description 2 lines in 1-line box | chart_description max 52→42 | clean |
| `collage_header_with_metric_cards_and_side_rail_7796` | featured_metric_description 4 lines in 3-line box | max 135→105 | clean |
| `split_title_with_metric_cards_chart_and_summary_7780` | 3rd card value ("35 hrs") and unit wrapped (fixed-width slots) | metric_value[2] width 88→110; metric_unit x 91.7→114, width 126→101, max 15→9 | clean |
| `split_title_with_connected_relationship_nodes_5194` | first tier_description 4 lines in 3-line box (free room) | tier_description[0] height 60.62→72 | clean |
| `video_band_title_cards_pv05` | card_N_text 4 lines in 3-line box (card has free room) | card_1/2/3_text height 57→90 | clean |

#### False positives / left as is
- `centered_title_with_staggered_image_agenda_and_side_rail_7087`: "Me" digit-only card_marker (box 46, filler letters); real values are "01".."06".
- `split_heading_with_featured_and_standard_cards_7029`: "Mea" digit-only card_marker, same reason.
- `split_title_with_alternating_vertical_timeline_6035`: step_number "Im" digit filler, not changed.
- Validator sample-length warnings (162 -> 145 after sweep): left unless tied to overflow. Pre-existing contradictory samples left in 7087 (card_heading max 9 vs samples 12-19, card_description max 29 vs samples 33-45) because raising max caused real overflow in the max variant; the samples render fine.
- Metric/photo tag pills in 6765 are fixed-width pills sized to their sample text; other tags' max_length is below their sample length but they render fine.

#### Not fixed / needs a decision
- `tiered_model_with_split_title_and_side_rail_7500`: S3-hosted row icons via /api/update-svg (offline render artifact), left untouched per lead.

### standard — sweep results
Status: done

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `left_image_right_cover_text_7212` (+pv07) | max: supporting_paragraph 4 lines needs 90px, box 84 | supporting_paragraph size.height 84→92 | max viewed, 0 issues |
| `left_image_right_title_strategy_cards_6875` (+pv06) | max: item_description 4 lines overflow | item_description h 84→92, column_item h 172→180, four_column_items h 172→180 | max viewed, 0 issues |
| `left_image_right_details_2189` | max: large_heading 3 lines needs 173, box 143 (collided with list) | large_heading h 143.34→173; stacked_detail_groups y 175.34→205 | max viewed, 0 issues |
| `center_title_cards_2395` | max: card_caption 3 lines needs 53px, box 44 | card_caption size.height 44→54 (image starts 15px lower, no collision) | max viewed, 0 issues |
| `left_text_list_right_title_note_4909` | max: large_heading ink 10px wider than box | large_heading size.width 458→490 (ends x=1234) | max viewed, 0 issues |
| `left_timeline_center_image_right_title_6170` | max: large_heading 3 lines (146px) in 122px box, overlapped paragraph | large_heading h 121.59→150; copy_stack h 224→252 | max viewed, 0 issues |
| `title_description_metric_cards_2015` | max: main_headline wrapped to 2 lines over paragraph | main_headline max_length 38→34; sample text "Our Vision And Strategy For Excellence"→"Our Vision And Strategy For Growth" (34) | sample+max viewed, 0 issues |
| `title_metric_card_grid_7973` | sample values (2-3 digits) had per-card widths 48-80 so any wider value wrapped | uniform geometry on all 6 cards: metric_value w→80 + right-aligned, metric_unit x→101.53 w26, card_heading/card_body x→133.27 w428.73 | sample viewed (looks consistent); max still flags letter filler "Imp" (see below) |

Already fixed by lead: `center_title_cards_2395` centered_heading width 1282→1280.

#### False positives / left as is
- `title_metric_card_grid_7973` max: filler "Imp" is letters; field is digit-only (max 3 digits, e.g. "500" fits 80px box in sample). 6 measured overflows remain in the max render only.
- Validator warnings on metric_value "~1 char fits" were about the old 48px boxes; gone after widening.
- Placeholder image label clipping ("Replaceable Template Image") ignored.

#### Not fixed / needs a decision
- `left_image_right_title_strategy_cards_6875_pv06`: validator warning "presenter placeholder small (<200px)"; avatar design choice, left as is.

Final: validate --quiet 0 errors, 1 warning, 146 info (18 layouts). Pytest `-k "template and standard"` 14 passed; test_bundled_template_video_layouts 127 passed.
Status: done (8 layouts fixed, 1 false positive, 1 open note)

### swift — sweep results
Status: done (4 layouts fixed, 2 false positives, 0 left)

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `title_cards_color_band_3936` | card_body 2-4 wrapped in 24px box (max) | card_body #2-4 height 24→48 (matches card 1) | sample+max viewed, tests pass |
| `left_title_right_stacked_cards_2710` | supporting_label wrapped to 3 lines (max) | width 139→260 | max viewed, fits one line |
| `title_table_panel_6574` | row two/three middle cells wrapped; footer max too long | table_row_two_middle width 150→300, table_row_three_middle 180→300; footer_label max_length 30→20 | sample+max render clean |
| `title_index_grid_6248` | footer_label max 40 too long for 145px box | footer_label max_length 40→20 | max render: footer clean |

#### False positives / left as is
- `left_cover_text_right_image_2459` (+ `_pv06`): badge_secondary_label is a date (max filler is letters); sample "Jan 1, 2025" fits.
- `title_index_grid_6248` entry_number: 2-digit numbers; letters filler "Im"/"Me" overflow, digits fit.
- `center_title_timeline_cards_9667`: validator warnings only, max render clean.

#### Not fixed / needs a decision
- none. Remaining footer_label heuristic warning (18 chars fit vs 20) passes the max render.

### verdant — sweep results
Status: done (17 layouts fixed, 2 false positives, 0 overflow issues left except the step_marker filler artifact)

All edits via tedit.py. Re-rendered sample+max: 0 measured issues except step_marker. Tests: 14 passed (template and verdant), 127 passed (video layouts). Validate: 34 layouts, 1 error (bleed image), 140 warnings (was 166).

| Layout | Issue | Change | Verified |
|---|---|---|---|
| `corner_accents_with_left_copy_and_right_image_2392` (+ `_pv06`) | headline 3 lines in 2-line box (max) | headline height 142→205 (free room above body) | sample+max+avatar viewed |
| `title_with_connected_timeline_cards_7437` | card_description 5 lines vs 70px box (max) | card_description height →90 (room inside card) | max viewed |
| `overlapping_circular_metric_cards_with_corner_title_4255` | card_description 5 lines vs 70px (max) | card_description height →90 | rendered, 0 issues |
| `centered_pie_chart_with_surrounding_summary_cards_8052` | card_heading wrapped, description 3 lines overran card (max) | card_heading width →300; card_description width →300, max 104→76; 4 samples trimmed to <=76 | max viewed |
| `chart_panel_with_metric_cards_and_summary_7997` | summary_text clipped at stage bottom (max) | summary_text max 244→170 | rendered, 0 issues |
| `title_chart_with_metric_card_and_summary_9551` | summary_text clipped at bottom (max) | summary_text max 213→170 | rendered, 0 issues |
| `headline_copy_with_donut_and_metric_cards_7763` | headline wrapped over description; card_heading and top_metric_value wrapped | headline width 614→675; card_heading width 128→200; top_metric_value width 67→103 | max viewed |
| `dashboard_header_with_metric_card_grid_1467` | title wrapped over subtitle; card_primary_value broke mid-word | title max 44→40; card_primary_value width 137→170 | rendered, 0 issues |
| `title_metric_cards_chart_and_summary_panel_7084` | sample card_description 3 lines in 2-line box (sample 57 > max 49) | 3rd card sample shortened to "Alerts from messaging apps and social media." | rendered, 0 issues |
| `title_summary_with_metric_cards_and_chart_6720` | primary_title ink 572 > box 559 | primary_title width 559→600 (gap to next element) | rendered, 0 issues |
| `centered_overlap_comparison_with_side_item_lists_3277` | left item_description max 168 gave 5 lines colliding with next heading | left item_description max 168→132 (matches right) | max viewed |
| `centered_title_with_comparison_cards_and_image_2076` | card_description 6 lines at 37px line-height overran | card_description max 233→190 | rendered, 0 issues |
| `title_chart_with_summary_cards_8009` | main_title wrapped over body; summary_body overran into cards | main_title x 0→-142, width 1052→1194 (right edge fixed); summary_body max 273→200 | max viewed |
| `asymmetric_dashboard_with_chart_table_and_insight_card_9568` | chart_summary_text clipped at bottom | max 346→240 | rendered, 0 issues |
| `asymmetric_headline_with_layered_images_and_summary_card_5736` | headline 5 lines vs 4-line box, ran off stage (max) | headline max 75→56, width 557→590, sample shortened to "Students spend more time on social and video apps." | max viewed, 0 issues |
| `title_intro_with_alternating_vertical_process_2095` | title wrapped over intro; left step_description 3 lines in 37px box | title width 643→780; step_description (nth 0,4) height 36.7→57 | rendered, only step_marker left |
| `quadrant_axis_with_cards_and_side_copy_4491` | title 2 lines in 1-line box; copy_description 3 lines in 31-47px boxes (sample+max) | title height 79→145; copy_description height →50 | rendered, 0 issues |

#### False positives / left as is
- `title_intro_with_alternating_vertical_process_2095`: step_marker "Me" filler in a 2-digit number badge (max); realistic values "01"-"06" fit.
- `asymmetric_headline_with_layered_images_and_summary_card_5736`: validator ERROR "secondary_image leaves the stage" is an intentional bleed photo; left.
- `dashboard_header_with_metric_card_grid_1467` card_primary_value was a digit field ("6.2 h"); widened only as a cheap safety.
- Sample-length validator warnings (140 left): not touched unless tied to an overflow.

#### Not fixed / needs a decision
- none

