export interface SearchableOption {
  value: string;
  label?: string;
  description?: string;
}

const normalize = (text: string | undefined) => (text || "").trim().toLowerCase();

/**
 * Filters picker options by a search query against their value, label and
 * description. The provider pickers filter in React state with this instead of
 * cmdk's built-in filter, whose result count lives in an internal store that can
 * be left stale ("No provider found.") when the search changes while the list
 * is still mounting.
 */
export function filterOptions<T extends SearchableOption>(
  options: readonly T[],
  query: string
): T[] {
  const terms = normalize(query).split(/\s+/).filter(Boolean);
  if (terms.length === 0) return [...options];
  return options.filter((option) => {
    const haystack = [option.value, option.label, option.description]
      .map(normalize)
      .join(" ");
    return terms.every((term) => haystack.includes(term));
  });
}

/**
 * Whether a model picker should be shown. Listing the endpoint's models is
 * optional, so a saved model stays visible and editable without checking first
 * (e.g. straight after reloading Settings).
 */
export function shouldShowModelPicker(
  modelsChecked: boolean,
  savedModel: string | undefined
): boolean {
  return modelsChecked || normalize(savedModel) !== "";
}
