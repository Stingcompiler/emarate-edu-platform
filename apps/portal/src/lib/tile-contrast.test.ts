/// <reference types="node" />
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

// The number tiles (docs/06 §2.7, `tile-tints`) sit on four soft grounds in turn. Whatever ground
// a tile lands on, its figure (the family's strong ink), its caption and note (text-muted), a
// comparison (success/danger strong, `Delta`) and the «يحتاج متابعة» chip keep WCAG AA (4.5:1)
// in every mode. Checked by arithmetic, like the warm and glass tests.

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
  if (!v || !/^#[0-9a-f]{6}$/i.test(v)) throw new Error(`--${name}: ${v}`);
  return v;
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}
const ratio = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
};

// The grounds and inks `tile-tints` hands out, read from theme.css so a change there is tested.
const tints = [...theme.matchAll(/--tile: var\(--([\w-]+)\);\s*--tile-ink: var\(--([\w-]+)\);/g)];

it("tile-tints hands out four grounds", () => {
  expect(tints.map((m) => m[1])).toEqual([
    "color-success-soft",
    "color-danger-soft",
    "color-warning-soft",
    "color-info-soft",
  ]);
});

describe.each(Object.entries(modes))("number tiles in %s mode", (_name, mode) => {
  it.each(tints.map((m) => [m[1]!, m[2]!]))("words on %s keep AA", (ground, ink) => {
    const bg = value(mode, ground);
    for (const word of [ink, "text-muted", "color-success-strong", "color-danger-strong"]) {
      expect(ratio(value(mode, word), bg), word).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("the «يحتاج متابعة» chip keeps AA", () => {
    expect(
      ratio(value(mode, "color-danger-strong"), value(mode, "surface")),
    ).toBeGreaterThanOrEqual(4.5);
  });
});
