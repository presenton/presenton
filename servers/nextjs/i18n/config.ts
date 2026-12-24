export const LOCALE_COOKIE = "NEXT_LOCALE";

export const SUPPORTED_LOCALES = [
  { code: "en", label: "English", short: "EN", dir: "ltr" },
  { code: "zh", label: "简体中文", short: "中", dir: "ltr" },
  { code: "de", label: "Deutsch", short: "DE", dir: "ltr" },
  { code: "ar", label: "العربية", short: "ع", dir: "rtl" },
] as const;

export type AppLocale = (typeof SUPPORTED_LOCALES)[number]["code"];

export const DEFAULT_LOCALE: AppLocale = "en";

const LANGUAGE_RANGE = /^([a-z]{1,8}(?:-[a-z0-9]{1,8})*)(?:\s*;\s*q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?))?$/i;

export function isAppLocale(value: string | null | undefined): value is AppLocale {
  return SUPPORTED_LOCALES.some((locale) => locale.code === value);
}

export function getLocaleDir(locale: string): "ltr" | "rtl" {
  return SUPPORTED_LOCALES.find((entry) => entry.code === locale)?.dir ?? "ltr";
}

/**
 * Resolution order: explicit cookie preference, then Accept-Language, then English.
 * Accept-Language is matched on the base tag so "ar-EG" resolves to "ar".
 */
export function resolveLocale(
  cookieLocale: string | null | undefined,
  acceptLanguage: string | null | undefined,
): AppLocale {
  if (isAppLocale(cookieLocale)) {
    return cookieLocale;
  }

  const ranked = (acceptLanguage ?? "")
    .split(",")
    .flatMap((part) => {
      const match = LANGUAGE_RANGE.exec(part.trim());
      if (!match) return [];

      const [, tag, weight = "1"] = match;
      const locale = tag.toLowerCase().split("-")[0];
      const quality = Number(weight);
      return isAppLocale(locale) && quality > 0 ? [{ locale, quality }] : [];
    })
    .sort((a, b) => b.quality - a.quality);

  return ranked[0]?.locale ?? DEFAULT_LOCALE;
}
