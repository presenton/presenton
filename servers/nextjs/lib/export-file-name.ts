const MAX_EXPORT_TITLE_LENGTH = 40;
const DEFAULT_EXPORT_TITLE = "presentation";

/**
 * Builds the file name offered to the user for PPTX/PDF downloads.
 *
 * Letters and digits of any script are preserved so titles such as
 * "2026年市场策略" keep their name; only characters that are unsafe in a file
 * name (punctuation, emoji, path separators, control characters) are
 * collapsed into dashes.
 */
export function buildSafeExportFileName(
  rawTitle: string | null | undefined,
  extension: "pdf" | "pptx"
): string {
  const normalizedTitle = (rawTitle ?? "").trim();
  const titleWithoutExtension = normalizedTitle.replace(
    /\.(pdf|pptx)$/i,
    ""
  );

  let safeBase = titleWithoutExtension
    .normalize("NFC")
    // Replace all punctuation/special chars (including dots) with dashes
    .replace(/[^\p{L}\p{N}\s_-]+/gu, "-")
    // Replace whitespace with single dashes
    .replace(/\s+/g, "-")
    // Collapse repeated separators
    .replace(/[-_]{2,}/g, "-")
    // Trim separators from both ends
    .replace(/^[-_]+|[-_]+$/g, "");

  if (safeBase) {
    // Slice by code point so surrogate pairs are never split.
    const codePoints = Array.from(safeBase);
    if (codePoints.length > MAX_EXPORT_TITLE_LENGTH) {
      safeBase = codePoints
        .slice(0, MAX_EXPORT_TITLE_LENGTH)
        .join("")
        .replace(/[-_]+$/g, "");
    }
  }

  if (!safeBase) {
    safeBase = DEFAULT_EXPORT_TITLE;
  }

  return `${safeBase}.${extension}`;
}
