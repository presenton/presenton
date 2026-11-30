/** How many presenter-avatar layouts a template import designs for a deck of `slideCount` slides (mirrors the backend). */
export function presenterLayoutCount(slideCount: number): number {
  const n = Number.isFinite(slideCount) ? Math.max(0, Math.floor(slideCount)) : 0
  // floor(0.2 * n + 0.5) in integer arithmetic, clamped to 3..10.
  return Math.min(10, Math.max(3, Math.floor((2 * n + 5) / 10)))
}
