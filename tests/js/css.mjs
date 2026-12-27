// As much of CSS as the tests need: what the lengths in the stylesheet of the card come to in a theme.
//
// The page in dom.mjs has no sizes, and that has hidden a mistake before: some themes write
// `ha-card-border-width: 0`. To a browser, the 0 in calc(12px - 0) is a number and no length, so it
// takes the whole line for an error and leaves it out. The tile then had no margins at all.

const DEPTH = { "(": 1, ")": -1 };

/** Splits a text, but not between brackets. */
function split(text, separator) {
  const parts = [""];
  let depth = 0;
  for (const letter of text) {
    depth += DEPTH[letter] ?? 0;
    if (letter === separator && !depth) parts.push("");
    else parts[parts.length - 1] += letter;
  }
  return parts.map((part) => part.trim()).filter(Boolean);
}

/** Returns the declarations of every selector, without those for certain screens or browsers only. */
export function rulesOf(css) {
  const everywhere = css.replace(/\/\*.*?\*\//gs, "").replace(/@[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g, "");
  const rules = {};
  for (const [, selectors, body] of everywhere.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const declarations = split(body, ";").map((one) => {
      const colon = one.indexOf(":");
      return [one.slice(0, colon).trim(), one.slice(colon + 1).trim()];
    });
    for (const selector of split(selectors, ",")) Object.assign((rules[selector] ??= {}), Object.fromEntries(declarations));
  }
  return rules;
}

/** Puts values in the place of variables. */
export function filled(text, variables) {
  const start = text.indexOf("var(");
  if (start < 0) return text;
  let end = start + 4;
  for (let depth = 1; depth; end += 1) depth += DEPTH[text[end]] ?? 0;
  const [name, ...fallback] = split(text.slice(start + 4, end - 1), ",");
  const value = variables[name] ?? fallback.join(", ");
  return filled(text.slice(0, start) + value + text.slice(end), variables);
}

/**
 * Returns the pixels of a length, or undefined for what a browser takes for an error. A part of 100 %
 * is a part of `whole`.
 */
export function pixels(text, whole = 0) {
  if (text === "0") return 0; // the only number that is a length too, but not inside of calc()
  const tokens = text.replaceAll("calc", "").match(/[-+]?[\d.]+(?:px|%)?|[-+*/()]/g) ?? [];

  const same = (one, other) => one !== undefined && other !== undefined && one.length === other.length;
  const one = () => {
    const token = tokens.shift();
    if (token === "(") {
      const inner = sum();
      tokens.shift();
      return inner;
    }
    const [, number, unit] = token.match(/^(.+?)(px|%)?$/);
    return { size: unit === "%" ? (Number(number) / 100) * whole : Number(number), length: unit !== undefined };
  };
  const product = () => {
    let left = one();
    while (["*", "/"].includes(tokens[0])) {
      const times = tokens.shift() === "*";
      const right = one();
      if (left && right && !(left.length && right.length)) {
        left = { size: times ? left.size * right.size : left.size / right.size, length: left.length || right.length };
      } else left = undefined;
    }
    return left;
  };
  const sum = () => {
    let left = product();
    while (["+", "-"].includes(tokens[0])) {
      const sign = tokens.shift() === "+" ? 1 : -1;
      const right = product();
      left = same(left, right) ? { size: left.size + sign * right.size, length: left.length } : undefined;
    }
    return left;
  };

  const result = sum();
  return result?.length ? result.size : undefined;
}

/**
 * Returns a function that says how large something is in a theme: `size(".row", "padding")` is
 * [top, right, bottom, left] in pixels. What a browser leaves out counts as 0, as margins do.
 */
export function measure(css, theme = {}) {
  const rules = rulesOf(css);
  const themed = Object.fromEntries(Object.entries(rules[":host"]).map(([name, value]) => [name, filled(value, theme)]));
  return (selector, property, whole) => {
    const rule = rules[selector];
    const variables = { ...theme, ...themed, ...rules[".slider"], ...rule };
    const sizes = split(filled(rule[property], variables), " ").map((part) => pixels(part, whole));
    if (sizes.includes(undefined)) return [0, 0, 0, 0];
    const [top, right = top, bottom = top, left = right] = sizes;
    return [top, right, bottom, left];
  };
}
