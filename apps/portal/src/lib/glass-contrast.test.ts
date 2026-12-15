/// <reference types="node" />
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

// The glass bars and menus (docs/06 §5) let what scrolls under them show through. Whatever it
// is (a black picture, a white page, the navy header card), the words on the glass keep WCAG AA
// in every mode: checked here by arithmetic, since axe cannot see through a translucent layer.

const UI = join(dirname(fileURLToPath(import.meta.url)), "../../../../packages/ui/src");
const read = (file: string) => readFileSync(join(UI, file), "utf8");
const theme = read("theme.css");
const tokens = read("tokens.css");

const declarations = (block: string) =>
  Object.fromEntries(
    [...block.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1]!, m[2]!.trim()]),
  );
const block = (re: RegExp) => declarations(re.exec(tokens)![1]!);

const scales = declarations(/@theme static \{([\s\S]*?)\n\}/.exec(theme)![1]!);
const light = block(/^:root \{([\s\S]*?)\n\}/m);
const modes = {
  light,
  warm: { ...light, ...block(/:root\[data-theme="warm"\] \{([\s\S]*?)\n\}/) },
  dark: { ...light, ...block(/:root\[data-theme="dark"\] \{([\s\S]*?)\n\}/) },
};

function value(mode: Record<string, string>, name: string): string {
  let v = mode[name] ?? scales[name];
  for (let hops = 0; v?.startsWith("var("); hops++) {
    if (hops > 5) throw new Error(`--${name}: var() loop`);
    const next = /var\(--([\w-]+)\)/.exec(v)![1]!;
    v = mode[next] ?? scales[next];
  }
  if (!v) throw new Error(`--${name} is not defined`);
  return v;
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
function luminance([r, g, b]: number[]): number {
  const [lr, lg, lb] = [r!, g!, b!].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * lr! + 0.7152 * lg! + 0.0722 * lb!;
}
const ratio = (a: number[], b: number[]) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
};

const BEHIND = { black: "#000000", white: "#ffffff", navy: "#1f2b47" };

describe.each(Object.entries(modes))("glass in %s mode", (_name, mode) => {
  const mix = parseFloat(value(mode, "glass-mix")) / 100;
  const surface = rgb(value(mode, "surface"));

  it.each(Object.entries(BEHIND))("keeps AA over %s content", (_behind, hex) => {
    // glass-bar is the thinnest glass; glass-pop keeps 4% more of the surface.
    const ground = surface.map((s, i) => mix * s + (1 - mix) * rgb(hex)[i]!);
    for (const ink of ["text", "text-muted"]) {
      expect(ratio(rgb(value(mode, ink)), ground), ink).toBeGreaterThanOrEqual(4.5);
    }
  });
});

// The admission card over the home page's picture (glass-header): 85% of the header's navy,
// with white and navy-200 words on it, whatever the photograph is.
describe.each(Object.entries(modes))("navy glass in %s mode", (_name, mode) => {
  const share = parseFloat(/var\(--header-bg\) (\d+)%/.exec(theme)![1]!) / 100;
  const navy = rgb(value(mode, "header-bg"));

  it.each(Object.entries(BEHIND))("keeps AA over %s picture", (_behind, hex) => {
    const ground = navy.map((n, i) => share * n + (1 - share) * rgb(hex)[i]!);
    for (const ink of ["#ffffff", value(mode, "color-navy-200")]) {
      expect(ratio(rgb(ink), ground), ink).toBeGreaterThanOrEqual(4.5);
    }
  });
});
