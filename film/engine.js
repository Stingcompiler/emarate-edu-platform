// The film's clock. Nothing here runs on its own: `seek(t)` puts every animated element where it
// is at second `t`, so a frame is the same whenever it is drawn (the renderer asks for frame
// after frame; the preview asks for the current time).

const EASE = {
  linear: (p) => p,
  out: (p) => 1 - (1 - p) ** 3,
  in: (p) => p ** 3,
  inOut: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
  // A little past the end, then back: for things that pop.
  back: (p) => 1 + 2.4 * (p - 1) ** 3 + 1.4 * (p - 1) ** 2,
};

export class Timeline {
  tracks = [];
  duration = 0;

  /** `keys`: [[second, value, ease into this key?], …]; held before the first and after the last. */
  add(element, property, keys) {
    this.tracks.push({ element, property, keys });
    this.duration = Math.max(this.duration, keys[keys.length - 1][0]);
    return this;
  }

  /** Fades in at `from` (rising `dy` px) and out at `to`. */
  show(element, from, to, { dy = 28, fade = 0.5, out = 0.35 } = {}) {
    this.add(element, "o", [
      [from, 0],
      [from + fade, 1, "out"],
      [to - out, 1],
      [to, 0, "in"],
    ]);
    if (dy)
      this.add(element, "y", [
        [from, dy],
        [from + fade + 0.2, 0, "out"],
      ]);
    return this;
  }

  seek(t) {
    for (const { element, property, keys } of this.tracks) {
      element.style.setProperty(`--${property}`, String(valueAt(keys, t)));
    }
  }
}

function valueAt(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [at, value, ease = "inOut"] = keys[i];
    if (t <= at) {
      const [before, start] = keys[i - 1];
      const p = at === before ? 1 : (t - before) / (at - before);
      return start + (value - start) * EASE[ease](p);
    }
  }
  return keys[keys.length - 1][1];
}

export function make(tag, className, parent, html) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (html !== undefined) node.innerHTML = html;
  parent?.append(node);
  return node;
}
