/**
 * Arabic-Indic (٠–٩) and Eastern Arabic-Indic (۰–۹, Persian and Urdu keyboards) digits as
 * 0–9. A phone set to Arabic types them in a code or a number field; the platform reads 0–9
 * (UX audit 2026-12-13, item 07: the code field dropped «١٢٣٤٥٦» as not digits).
 */
export function latinDigits(text: string): string {
  return text.replace(/[٠-٩۰-۹]/g, (d) => String(d.charCodeAt(0) & 0xf));
}
