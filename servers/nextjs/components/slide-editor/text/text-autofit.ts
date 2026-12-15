/**
 * Shrink-to-fit for Template V2 text elements.
 *
 * Generated text is trimmed to the field's `max_length`, but some template
 * boxes cannot hold that many characters at the template font size. Without
 * autofit such text wraps onto neighbouring elements, or a single word is
 * broken mid-word. Autofit keeps the box and lowers the font size instead.
 *
 * Every renderer shares the same rules so the editor (Konva, canvas
 * measurement), the HTML/PDF preview and the PPTX export (DOM measurement in
 * `/pdf-maker`, read back by export-core) agree:
 *
 * - a word must never be split across lines;
 * - wrapped text must stay inside the box height. Text that sits on a single
 *   line always passes: templates often size one-line boxes a few pixels
 *   shorter than the line box, and those should keep their design size.
 * - once text has to shrink, it is fitted to 98% of the box width, so
 *   PowerPoint's slightly different text metrics cannot re-wrap a line that
 *   fills the box exactly. Text that fits at full size is left untouched.
 *
 * The functions below are self-contained (no references to module scope) so
 * `template-v2-json-to-html.ts` can inline them into standalone HTML with
 * `Function.prototype.toString`.
 */

export type TemplateV2TextFitCheck = {
  /** No single word is wider than the box. */
  wordsFit: boolean;
  /** Wrapped content stays inside the box height. */
  heightFits: boolean;
};

export const TEMPLATE_V2_TEXT_AUTOFIT_ATTR = "data-presenton-text-autofit";
export const TEMPLATE_V2_TEXT_FIT_SCALE_ATTR = "data-presenton-text-fit-scale";
/** Share of the box width shrunk text is fitted to (see above). */
export const TEMPLATE_V2_TEXT_AUTOFIT_WIDTH_SLACK = 0.98;

/**
 * Returns whether content of `contentHeight` fits a box of `boxHeight`.
 * `singleLineHeight` is the height the same content takes on one line.
 */
export function templateV2TextHeightFits(
  contentHeight: number,
  boxHeight: number,
  singleLineHeight: number,
): boolean {
  if (!(boxHeight > 0) || !(contentHeight > 0)) return true;
  if (contentHeight <= boxHeight + 0.5) return true;
  // One line of text: the box was designed for it, even if a little short.
  if (singleLineHeight > 0 && contentHeight <= singleLineHeight * 1.2) {
    return true;
  }
  // Allow a quarter line of rounding slack before shrinking wrapped text.
  return contentHeight <= boxHeight + Math.max(0, singleLineHeight) * 0.25;
}

/**
 * Finds the largest font scale in `[minScale, 1]` at which `check` passes.
 * Prefers a scale where both words and height fit; when even `minScale`
 * cannot satisfy the height, it still avoids breaking words if possible.
 */
export function findTemplateV2TextAutofitScale(
  check: (scale: number) => TemplateV2TextFitCheck,
  minScale = 0.35,
): number {
  const initial = check(1);
  if (initial.wordsFit && initial.heightFits) return 1;

  const largestPassingScale = (
    passes: (result: TemplateV2TextFitCheck) => boolean,
  ): number | null => {
    if (!passes(check(minScale))) return null;
    let low = minScale;
    let high = 1;
    for (let step = 0; step < 9; step += 1) {
      const middle = (low + high) / 2;
      if (passes(check(middle))) low = middle;
      else high = middle;
    }
    return low;
  };

  const scale =
    largestPassingScale((result) => result.wordsFit && result.heightFits) ??
    largestPassingScale((result) => result.wordsFit) ??
    minScale;
  return Math.max(minScale, Math.floor(scale * 1000) / 1000);
}

type FitDescendant = {
  element: HTMLElement;
  fontSize: number | null;
  letterSpacing: number | null;
};

/**
 * Applies autofit to every `[data-presenton-text-autofit]` box under `root`.
 *
 * The converter marks each text box and keeps its content in the first child
 * element. Font sizes and letter spacing are inline `px` values, so they are
 * rescaled in place; export-core reads the resulting computed sizes when it
 * builds PPTX text. Safe to call repeatedly: the original sizes are kept in
 * data attributes and every call starts from them.
 */
export function fitTemplateV2HtmlText(
  root: ParentNode,
  findScale: (
    check: (scale: number) => TemplateV2TextFitCheck,
  ) => number = findTemplateV2TextAutofitScale,
  heightFits: (
    contentHeight: number,
    boxHeight: number,
    singleLineHeight: number,
  ) => boolean = templateV2TextHeightFits,
): number {
  const readPx = (value: string): number | null => {
    if (!/px$/.test(value)) return null;
    const parsed = Number.parseFloat(value);
    return Number.isFinite(parsed) ? parsed : null;
  };
  const stored = (
    element: HTMLElement,
    key: "presentonFitFontSize" | "presentonFitLetterSpacing",
    current: string,
  ): number | null => {
    const saved = element.dataset[key];
    if (saved != null) {
      const parsed = Number.parseFloat(saved);
      return Number.isFinite(parsed) ? parsed : null;
    }
    const value = readPx(current);
    element.dataset[key] = value == null ? "" : String(value);
    return value;
  };

  let shrunk = 0;
  const boxes = Array.from(
    root.querySelectorAll<HTMLElement>("[data-presenton-text-autofit]"),
  );
  boxes.forEach((box) => {
    const content = box.firstElementChild as HTMLElement | null;
    if (!content) return;

    const descendants: FitDescendant[] = [
      box,
      ...Array.from(content.querySelectorAll<HTMLElement>("*")),
    ]
      .filter((element) => element.style)
      .map((element) => ({
        element,
        fontSize: stored(element, "presentonFitFontSize", element.style.fontSize),
        letterSpacing: stored(
          element,
          "presentonFitLetterSpacing",
          element.style.letterSpacing,
        ),
      }))
      .filter((entry) => entry.fontSize != null || entry.letterSpacing != null);

    const apply = (scale: number) => {
      descendants.forEach(({ element, fontSize, letterSpacing }) => {
        if (fontSize != null) element.style.fontSize = `${fontSize * scale}px`;
        if (letterSpacing != null) {
          element.style.letterSpacing = `${letterSpacing * scale}px`;
        }
      });
    };

    apply(1);
    box.removeAttribute("data-presenton-text-fit-scale");
    // Measure with normal word wrapping so a word that is too wide overflows
    // the content box instead of being split; that overflow is the signal.
    content.style.overflowWrap = "normal";
    content.style.wordBreak = "normal";
    const restoreWordBreaking = () => {
      content.style.overflowWrap = "";
      content.style.wordBreak = "";
    };

    const boxHeight = box.clientHeight;
    const boxWidth = content.clientWidth;
    if (!descendants.length || !(boxWidth > 0) || !(boxHeight > 0)) {
      restoreWordBreaking();
      return;
    }
    const contentWidth = content.style.width;

    const check = (scale: number): TemplateV2TextFitCheck => {
      apply(scale);
      // Keep in sync with TEMPLATE_V2_TEXT_AUTOFIT_WIDTH_SLACK.
      content.style.width = scale < 1 ? `${boxWidth * 0.98}px` : contentWidth;
      const contentHeight = content.offsetHeight;
      const wordsFit = content.scrollWidth <= content.clientWidth + 0.5;
      if (contentHeight <= boxHeight + 0.5) return { wordsFit, heightFits: true };
      const whiteSpace = content.style.whiteSpace;
      content.style.whiteSpace = "nowrap";
      const singleLineHeight = content.offsetHeight;
      content.style.whiteSpace = whiteSpace;
      return {
        wordsFit,
        heightFits: heightFits(contentHeight, boxHeight, singleLineHeight),
      };
    };

    const scale = findScale(check);
    const result = check(scale);
    content.style.width = contentWidth;
    // Last resort: when even the smallest scale cannot fit a word, let the
    // original break-anywhere rule keep it inside the box.
    if (!result.wordsFit) restoreWordBreaking();
    if (scale < 1) {
      box.setAttribute("data-presenton-text-fit-scale", String(scale));
      shrunk += 1;
    }
  });
  return shrunk;
}
