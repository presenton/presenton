const normalize = (text: string | undefined) => (text || "").trim().toLowerCase();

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
