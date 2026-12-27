// FauxLed card: a strip of FauxLed on a dashboard of Home Assistant.
// Licence: MITNC-1.1 (SPDX LicenseRef-MITNC-1.1), see LICENSE.
// Dependencies: none. A browser loads this file as it is; there is nothing to build.
//
// docs/guide.md#the-fauxled-card says how to use it, and docs/adr/0021 why it is made like this. It
// knows Home Assistant only by what a card is given: setConfig(), and `hass` with the states and
// callService(). Everything above the class Control is a plain function, for the tests in tests/js.

const TYPE = "fauxled-card";
const PAUSE = 500; // ms from one service call to the next while a finger is moving
const TAP = 4; // pixels that a finger may move before it is no tap any more

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
const listed = (value) => (Array.isArray(value) ? value : []);
const rgb = (color) => `rgb(${color.join(", ")})`;
const rounded = (number) => Math.round(number * 10) / 10;

// --- the strip and its states ----------------------------------------------------------------------

/** Returns the list that belongs to a strip, such as select.shelf_palette to light.shelf. */
export function companion(light, kind) {
  return `select.${light.slice("light.".length)}_${kind}`;
}

const isUsable = (state) => state !== undefined && !["unavailable", "unknown"].includes(state.state);
const isOn = (light) => light?.state === "on";

/** Returns the brightness in percent: 0 if the strip is off, and 1 or more if it is on. */
export function percentOf(light) {
  if (!isOn(light)) return 0;
  const { brightness } = light.attributes;
  return typeof brightness === "number" ? clamp(Math.round(brightness / 2.55), 1, 100) : 100;
}

/** Returns what goes below the name: on or off, the effect, and how fast a native one is. */
export function statusOf(hass, light) {
  if (!light) return ["Not found"];
  const { state, attributes } = light;
  const parts = [hass.formatEntityState?.(light) ?? state[0].toUpperCase() + state.slice(1)];
  if (isOn(light) && attributes.effect && attributes.effect !== "Solid") {
    parts.push(attributes.effect);
    const seconds = attributes.seconds_per_spot;
    if (typeof seconds === "number" && attributes.controls?.seconds_per_spot !== undefined) {
      parts.push(`${hass.formatEntityAttributeValue?.(light, "seconds_per_spot") ?? seconds} s/spot`);
    }
  }
  return parts;
}

/** Returns the effects of the strip. `refused` is why one does not suit its lights. */
export function effectsOf(light) {
  const attributes = light?.attributes ?? {};
  const unsuitable = listed(attributes.unsuitable_effects);
  return listed(attributes.effect_list).map((name) => ({
    name,
    chosen: name === attributes.effect,
    refused: unsuitable.includes(name)
      ? (attributes.unsuitable_reasons?.[name] ?? "Does not suit the lights of this strip")
      : undefined,
  }));
}

/** Returns the three colours of the strip. What the light does not say is white, or black. */
export function colorsOf(light) {
  const { colors, rgb_color: color, hs_color: hs } = light?.attributes ?? {};
  if (listed(colors).length === 3) return colors;
  return [color ?? hsToRgb(hs ?? [0, 0]), [0, 0, 0], [0, 0, 0]];
}

// Why these palettes have no gradient.
const NOTES = {
  Default: "Every effect has its own",
  "* Random Cycle": "Random colors that keep changing",
};

/** Returns the palettes, each with its gradient, or with a note if it has none. */
export function palettesOf(select, light) {
  const { options, gradients } = select?.attributes ?? {};
  const colors = colorsOf(light);
  return listed(options).map((name) => {
    const stops = gradients?.[name];
    return {
      name,
      chosen: name === select.state,
      css: stops ? gradientCss(stops, colors) : undefined,
      note: stops === null ? (NOTES[name] ?? "No fixed colors") : undefined,
    };
  });
}

// The core blends palettes in Oklab too. Browsers from before 2023 do it in sRGB.
const ACROSS = globalThis.CSS?.supports("background", "linear-gradient(to right in oklab, red, red)")
  ? "to right in oklab"
  : "to right";

/**
 * Returns the CSS of a gradient. A stop is its position, 0-255, and then either red, green and blue
 * or the number of one of the strip's own colours, 1-3.
 */
export function gradientCss(stops, colors, direction = ACROSS) {
  const parts = stops.map(([position, ...color]) => {
    const own = color.length === 1 ? colors[color[0] - 1] : color;
    return `${rgb(own)} ${rounded(position / 2.55)}%`;
  });
  if (parts.length === 1) parts.push(parts[0].replace(/ 0%$/, " 100%"));
  return `linear-gradient(${direction}, ${parts.join(", ")})`;
}

// --- numbers and colours ---------------------------------------------------------------------------

/** Returns the whole number at a part, 0-1, of the way from one to another. */
export function valueAt(fraction, low, high) {
  return Math.round(low + clamp(fraction, 0, 1) * (high - low));
}

/** Returns which part of the way a number is. */
export function fractionOf(value, low, high) {
  return typeof value === "number" && high > low ? clamp((value - low) / (high - low), 0, 1) : 0;
}

/** Returns the brightest colour with a hue, 0-360, and a saturation, 0-100. */
export function hsToRgb([hue, saturation]) {
  return [5, 3, 1].map((shift) => {
    const turn = (shift + hue / 60) % 6;
    const missing = clamp(Math.min(turn, 4 - turn), 0, 1);
    return Math.round(255 * (1 - (saturation / 100) * missing));
  });
}

/** Returns the hue and the saturation of a colour, whatever its brightness. */
export function rgbToHs([red, green, blue]) {
  const top = Math.max(red, green, blue);
  const range = top - Math.min(red, green, blue);
  if (!range) return [0, 0];
  let turn = (red - green) / range + 4;
  if (top === red) turn = ((green - blue) / range + 6) % 6;
  else if (top === green) turn = (blue - red) / range + 2;
  return [turn * 60, (range / top) * 100];
}

/** Returns the colour of white light, along the same curve as `temperature_to_rgb` in the core. */
export function kelvinToRgb(kelvin) {
  const t = clamp(kelvin, 1000, 15000);
  const u =
    (0.860117757 + 1.54118254e-4 * t + 1.28641212e-7 * t * t) /
    (1 + 8.42420235e-4 * t + 7.08145163e-7 * t * t);
  const v =
    (0.317398726 + 4.22806245e-5 * t + 4.20481691e-8 * t * t) /
    (1 - 2.89741816e-5 * t + 1.61456053e-7 * t * t);
  // From CIE 1960 to XYZ for a Y of 1, and from there to the light of sRGB's red, green and blue.
  const x = (1.5 * u) / v;
  const z = (4 - u - 10 * v) / (2 * v);
  const light = [
    3.2404542 * x - 1.5371385 - 0.4985314 * z,
    -0.969266 * x + 1.8760108 + 0.041556 * z,
    0.0556434 * x - 0.2040259 + 1.0572252 * z,
  ];
  return light.map((channel) => {
    const part = Math.max(channel, 0) / Math.max(...light);
    return Math.round(255 * (part <= 0.0031308 ? part * 12.92 : 1.055 * part ** (1 / 2.4) - 0.055));
  });
}

/** Returns the CSS of all whites from the warmest to the coolest. */
export function temperatureCss(low, high) {
  const parts = [0, 0.125, 0.25, 0.375, 0.5, 0.75, 1].map((fraction) => {
    return `${rgb(kelvinToRgb(valueAt(fraction, low, high)))} ${fraction * 100}%`;
  });
  return `linear-gradient(to right, ${parts.join(", ")})`;
}

/** Returns hue and saturation at a place on the wheel, whose edge is 1 away from its middle. */
function wheelAt(x, y) {
  const hue = (Math.atan2(y, x) / Math.PI) * 180;
  return [(hue + 360) % 360, Math.min(Math.hypot(x, y), 1) * 100];
}

/** The same in the whole numbers that a light is told. */
export function hsAt(x, y) {
  const [hue, saturation] = wheelAt(x, y).map(Math.round);
  return [hue % 360, saturation];
}

/** Returns the place on the wheel of a hue and a saturation. */
export function placeOf([hue, saturation]) {
  const angle = (hue / 180) * Math.PI;
  return { x: (Math.cos(angle) * saturation) / 100, y: (Math.sin(angle) * saturation) / 100 };
}

/** Returns the pixels of a picture of the wheel: at each place, what a finger picks there. */
export function wheelPixels(size) {
  const pixels = new Uint8ClampedArray(4 * size * size).fill(255);
  const place = (index) => ((index + 0.5) / size) * 2 - 1;
  for (let row = 0; row < size; row += 1) {
    for (let column = 0; column < size; column += 1) {
      pixels.set(hsToRgb(wheelAt(place(column), place(row))), 4 * (row * size + column));
    }
  }
  return pixels;
}

// --- elements --------------------------------------------------------------------------------------

/** Makes an element. Texts go in as texts, so that no name can ever be taken for HTML. */
function el(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  element.append(...children);
  return element;
}

/** Sets an attribute, or takes it away if there is no value for it. */
function mark(element, name, value) {
  if (value === undefined || value === false) element.removeAttribute(name);
  else element.setAttribute(name, value === true ? "" : value);
}

/** Shows a text, or hides the element if there is none. */
function write(element, text) {
  element.hidden = !text;
  if (text && element.textContent !== text) element.textContent = text;
}

// The drawings, on 24 by 24 units: what is filled, and what is drawn with a line.
const ICONS = {
  bulb: {
    fill: "M12 2.5a6.8 6.8 0 0 0-3.9 12.4c.8.6 1.2 1.3 1.2 2.1h5.4c0-.8.4-1.5 1.2-2.1A6.8 6.8 0 0 0 12 2.5Z",
    line: "M10 20h4",
  },
  spot: { fill: "M8.5 3h7v4l2.5 6H6l2.5-6Z", line: "M7 17l-1.5 3.5M12 17v3.5M17 17l1.5 3.5" },
  strip: {
    fill:
      "M4 8h16a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2Z" +
      "M5.5 10.5v3h3v-3ZM10.5 10.5v3h3v-3ZM15.5 10.5v3h3v-3Z",
  },
};
const CHECK = { line: "M5 12.5l4.5 4.5L19 7.5" };
const CLOSE = { line: "M6 6l12 12M18 6L6 18" };
const MORE = { line: "M7 10l5 5 5-5" };
const POWER = { line: "M12 3.5v8M7.3 6.6a7.5 7.5 0 1 0 9.4 0" };

function drawing(icon) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  for (const [name, path] of Object.entries(icon)) {
    const shape = document.createElementNS("http://www.w3.org/2000/svg", "path");
    shape.setAttribute("class", name);
    shape.setAttribute("d", path);
    svg.append(shape);
  }
  return svg;
}

// --- what a finger or a key can change -------------------------------------------------------------

/**
 * What the sliders and the wheel have in common. The user sees a new value at once. Home Assistant
 * is told of it when the finger lifts or, with a pause, now and then in between. Until it has
 * answered, the control does not go back to what the light says.
 *
 * A subclass knows which value is `at` a place, which one a key leads to, and how to `draw` one.
 */
class Control {
  #known; // the value of the light
  #held; // the one that the user has chosen instead
  #unsent = false;
  #calls = 0; // that Home Assistant has not answered yet
  #timer;
  #finger;
  #key = false; // whether one is down

  constructor(element, send, pause) {
    this.element = element;
    this.disabled = false;
    this.send = send;
    this.pause = pause;
    element.addEventListener("pointerdown", (event) => this.#touched(event));
    element.addEventListener("pointermove", (event) => this.#moved(event));
    element.addEventListener("pointerup", (event) => this.#lifted(event));
    element.addEventListener("pointercancel", (event) => {
      if (event.pointerId === this.#finger?.id) this.drop();
    });
    element.addEventListener("keydown", (event) => this.#pressed(event));
    for (const type of ["keyup", "focusout"]) {
      element.addEventListener(type, () => {
        if (this.#key) this.#release();
      });
    }
  }

  /** Shows the value of the light, unless the user is choosing another one. */
  show(value) {
    this.#known = value;
    this.draw(this.#held ?? value);
  }

  /** Forgets what the user has chosen but nobody was told yet. */
  drop() {
    this.#unsent = false;
    this.#release();
  }

  #choose(value) {
    if (String(value) === String(this.#held)) return;
    this.#held = value;
    this.#unsent = true;
    this.draw(value);
    if (this.pause) this.#timer ??= setTimeout(() => this.#tell(), this.pause);
  }

  #release() {
    this.#finger = undefined;
    this.#key = false;
    mark(this.element, "data-held", false);
    this.#tell();
    this.#settle();
  }

  async #tell() {
    clearTimeout(this.#timer);
    this.#timer = undefined;
    if (!this.#unsent) return;
    this.#unsent = false;
    this.#calls += 1;
    await this.send(this.#held);
    this.#calls -= 1;
    this.#settle();
  }

  #settle() {
    if (this.#finger || this.#key || this.#unsent || this.#calls) return;
    this.#held = undefined;
    this.draw(this.#known);
  }

  // A touch may still become a scroll of the page. So it counts once the finger moves or lifts.
  #touched(event) {
    if (this.disabled || this.#finger || event.button) return;
    this.#finger = { id: event.pointerId, x: event.clientX, y: event.clientY, moving: false };
    this.element.setPointerCapture(event.pointerId);
  }

  #moved(event) {
    const finger = this.#finger;
    if (event.pointerId !== finger?.id) return;
    finger.moving ||= Math.hypot(event.clientX - finger.x, event.clientY - finger.y) > TAP;
    if (!finger.moving) return;
    mark(this.element, "data-held", true);
    this.#choose(this.#under(event));
  }

  #lifted(event) {
    if (event.pointerId !== this.#finger?.id) return;
    this.#choose(this.#under(event));
    this.#release();
  }

  #under(event) {
    const { left, top, width, height } = this.element.getBoundingClientRect();
    return this.at((event.clientX - left) / width, (event.clientY - top) / height);
  }

  #pressed(event) {
    if (this.disabled || event.altKey || event.ctrlKey || event.metaKey) return;
    const value = this.step(event.key, this.#held ?? this.#known);
    if (value === undefined) return;
    event.preventDefault(); // or the page would scroll
    this.#key = true;
    this.#choose(value);
  }
}

const STEPS = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 10, PageDown: -10 };

/** A slider for whole numbers. `text` is what a value is called. */
class Slider extends Control {
  constructor({ label, low, high, step = 1, text, send, pause }) {
    const attributes = { class: "slider", role: "slider", tabindex: "0", "aria-label": label };
    super(el("div", attributes, el("div", { class: "bar" })), send, pause);
    this.stride = step;
    this.text = text;
    this.range(low, high);
  }

  range(low, high) {
    this.low = low;
    this.high = high;
    mark(this.element, "aria-valuemin", low);
    mark(this.element, "aria-valuemax", high);
  }

  disable(disabled) {
    this.disabled = disabled;
    mark(this.element, "aria-disabled", disabled && "true");
  }

  at(x) {
    return valueAt(x, this.low, this.high);
  }

  step(key, value = this.low) {
    if (key === "Home") return this.low;
    if (key === "End") return this.high;
    if (!(key in STEPS)) return undefined;
    return clamp(value + STEPS[key] * this.stride, this.low, this.high);
  }

  draw(value) {
    this.element.style.setProperty("--at", fractionOf(value, this.low, this.high));
    mark(this.element, "data-empty", !value);
    mark(this.element, "aria-valuenow", value ?? this.low);
    mark(this.element, "aria-valuetext", this.text(value));
  }
}

const brightness = (send) =>
  new Slider({
    label: "Brightness",
    low: 0,
    high: 100,
    text: (percent) => (percent ? `${percent} %` : "Off"),
    send: (percent) => send("light.turn_on", { brightness_pct: percent }),
  });

const TURNS = { ArrowRight: 5, ArrowLeft: -5, PageUp: 30, PageDown: -30 }; // degrees of hue
const PURER = { ArrowUp: 5, ArrowDown: -5, Home: -100, End: 100 }; // percent of saturation
const WHEEL = 240; // pixels; a sharp screen has more, but nobody sees that in a smooth picture

/** The colour wheel: hues round about, and the whiter the nearer to its middle. */
class Wheel extends Control {
  constructor(send) {
    const canvas = el("canvas", { width: WHEEL, height: WHEEL });
    const thumb = el("div", {
      class: "thumb",
      role: "slider",
      tabindex: "0",
      "aria-label": "Color wheel",
      "aria-valuemin": 0,
      "aria-valuemax": 360,
    });
    super(el("div", { class: "wheel" }, canvas, thumb), send, PAUSE);
    this.thumb = thumb;
    const context = canvas.getContext("2d");
    const picture = context.createImageData(WHEEL, WHEEL);
    picture.data.set(wheelPixels(WHEEL));
    context.putImageData(picture, 0, 0);
  }

  at(x, y) {
    return hsAt(x * 2 - 1, y * 2 - 1);
  }

  step(key, [hue, saturation]) {
    if (key in TURNS) return [(hue + TURNS[key] + 360) % 360, saturation];
    if (key in PURER) return [hue, clamp(saturation + PURER[key], 0, 100)];
    return undefined;
  }

  draw([hue, saturation] = [0, 0]) {
    const { x, y } = placeOf([hue, saturation]);
    this.thumb.style.setProperty("--x", x);
    this.thumb.style.setProperty("--y", y);
    this.thumb.style.setProperty("--picked", rgb(hsToRgb([hue, saturation])));
    mark(this.thumb, "aria-valuenow", hue);
    mark(this.thumb, "aria-valuetext", `Hue ${hue}°, saturation ${saturation} %`);
  }
}

// --- lists to choose from --------------------------------------------------------------------------

/** Shows a gradient in an element, or hides it if there is none. */
function paint(element, css) {
  element.hidden = !css;
  if (css && element.painted !== css) element.style.background = css;
  element.painted = css; // a browser returns the CSS in a form of its own
}

/** One line of a list. */
class Option {
  constructor(choose) {
    this.name = el("span", { class: "name" });
    this.strip = el("span", { class: "gradient" });
    this.note = el("span", { class: "note" });
    this.element = el(
      "div",
      { class: "option", role: "option", tabindex: "-1" },
      el("span", { class: "text" }, this.name, this.note, this.strip),
      drawing(CHECK),
    );
    this.element.addEventListener("click", () => this.choose());
    this.choose = () => {
      if (!this.what.refused) choose(this.what.name);
    };
  }

  /** `text` is what people read instead of the name. */
  show(what) {
    const { name, text = name, chosen, css, note, refused } = what;
    this.what = what;
    this.text = text;
    write(this.name, text);
    write(this.note, refused ?? note);
    paint(this.strip, css);
    mark(this.element, "aria-selected", String(chosen));
    mark(this.element, "aria-disabled", refused && "true");
    mark(this.element, "title", refused);
  }
}

/** A button that says what is chosen, and a list below it that comes when one taps it. */
class Choice {
  #options = [];
  #typed = "";
  #timer;

  constructor(label, choose) {
    const id = `${label.toLowerCase()}-list`;
    this.label = label;
    this.choose = choose;
    this.onopen = () => {};
    this.value = el("span", { class: "value" });
    this.preview = el("span", { class: "gradient large" });
    this.button = el(
      "button",
      { class: "choose", type: "button", "aria-expanded": "false", "aria-controls": id },
      el("span", { class: "label" }, label),
      this.value,
      drawing(MORE),
      this.preview,
    );
    this.note = el("p", { class: "note" });
    this.list = el("div", { class: "list", role: "listbox", id, "aria-label": label });
    this.element = el("section", {}, this.button, this.note, this.list);
    this.open(false);
    this.button.addEventListener("click", () => this.open(this.list.hidden));
    this.list.addEventListener("keydown", (event) => this.#pressed(event));
    this.list.addEventListener("focusin", ({ target }) => {
      // The Tab key goes to one line of the list only: the one that had the focus last.
      for (const { element } of this.#options) mark(element, "tabindex", element === target ? "0" : "-1");
    });
  }

  open(open) {
    this.list.hidden = !open;
    this.button.setAttribute("aria-expanded", String(open));
    if (!open) return;
    this.onopen(this);
    this.#focus(Math.max(this.#options.findIndex((option) => option.what.chosen), 0));
    this.element.scrollIntoView({ block: "nearest" });
  }

  /** Shows what there is to choose from. The whole section is hidden if that is nothing. */
  show(choices, note) {
    this.element.hidden = !choices.length;
    if (choices.length !== this.#options.length) {
      this.#options = choices.map(() => new Option((name) => this.choose(name, this)));
      this.list.replaceChildren(...this.#options.map((option) => option.element));
      this.#options[0]?.element.setAttribute("tabindex", "0");
    }
    this.#options.forEach((option, i) => option.show(choices[i]));
    const chosen = choices.find((choice) => choice.chosen);
    const text = chosen?.text ?? chosen?.name ?? "None";
    write(this.value, text);
    paint(this.preview, chosen?.css);
    this.button.setAttribute("aria-label", `${this.label}: ${text}`);
    write(this.note, note);
  }

  #focus(index) {
    this.#options[clamp(index, 0, this.#options.length - 1)].element.focus();
  }

  #pressed(event) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const { key, target } = event;
    const at = this.#options.findIndex(({ element }) => element === target);
    const places = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: this.#options.length - 1 };
    if (key === "Enter" || (key === " " && !this.#typed)) this.#options[at].choose();
    else if (key in places) this.#focus(places[key]);
    else if (key.length === 1) this.#type(key);
    else return;
    event.preventDefault();
  }

  /** Goes to the first name that begins with what was typed, with or without its "L-" or "* ". */
  #type(letter) {
    this.#typed += letter.toLowerCase();
    clearTimeout(this.#timer);
    this.#timer = setTimeout(() => {
      this.#typed = "";
    }, 800);
    const index = this.#options.findIndex(({ text }) => {
      const name = text.toLowerCase();
      return [name, name.replace(/^(l-|\* )/, "")].some((one) => one.startsWith(this.#typed));
    });
    if (index >= 0) this.#focus(index);
  }
}

// --- the popup -------------------------------------------------------------------------------------

// A dashboard has shortcuts for single letters, and may listen to fingers too.
const PRIVATE = [
  "click",
  "contextmenu",
  "keydown",
  "keyup",
  "mousedown",
  "pointerdown",
  "touchend",
  "touchmove",
  "touchstart",
  "wheel",
];
const COLORFUL = ["hs", "rgb", "rgbw", "rgbww", "xy"];

/** A label with a value at its right, above a control. */
function section(label, control) {
  const value = el("span", { class: "value" });
  const note = el("p", { class: "note" });
  const heading = el("div", { class: "heading" }, el("span", { class: "label" }, label), value);
  return { value, note, element: el("section", {}, heading, control.element, note) };
}

class Popup {
  constructor(send) {
    this.name = el("h2", { id: "popup-name" });
    this.state = el("p", { class: "state" });
    const close = el("button", { class: "round", type: "button", "aria-label": "Close" }, drawing(CLOSE));
    this.power = el(
      "button",
      { class: "round power", type: "button", role: "switch", "aria-label": "Power" },
      drawing(POWER),
    );

    this.level = brightness(send);
    this.wheel = new Wheel((color) => send("light.turn_on", { hs_color: color }));
    this.white = new Slider({
      label: "Color temperature",
      low: 2000,
      high: 6500,
      step: 50,
      text: (kelvin) => (kelvin ? `${kelvin} K` : "Not in use"),
      send: (kelvin) => send("light.turn_on", { color_temp_kelvin: kelvin }),
      pause: PAUSE,
    });
    this.white.element.setAttribute("class", "slider scale");
    this.sections = {
      level: section("Brightness", this.level),
      color: section("Color", this.wheel),
      white: section("Color temperature", this.white),
    };

    this.effects = new Choice("Effect", (effect) => send("light.turn_on", { effect }));
    const select = (option, { entity }) => send("select.select_option", { option }, entity);
    this.palettes = new Choice("Palette", select);
    this.directions = new Choice("Direction", select);
    const choices = [this.effects, this.palettes, this.directions];
    for (const choice of choices) {
      choice.onopen = () => choices.filter((other) => other !== choice).forEach((other) => other.open(false));
    }

    this.element = el(
      "dialog",
      { "aria-labelledby": "popup-name" },
      el("header", {}, close, el("div", { class: "title" }, this.name, this.state), this.power),
      el(
        "div",
        { class: "body" },
        ...[...Object.values(this.sections), ...choices].map((part) => part.element),
      ),
    );
    close.addEventListener("click", () => this.close());
    this.power.addEventListener("click", () => {
      if (this.usable) send(this.on ? "light.turn_off" : "light.turn_on");
    });
    let beside = false; // whether the finger came down there too, and not only went there
    this.element.addEventListener("pointerdown", (event) => {
      beside = this.#isBeside(event);
    });
    this.element.addEventListener("click", (event) => {
      if (beside && this.#isBeside(event)) this.close();
    });
    for (const type of PRIVATE) {
      this.element.addEventListener(type, (event) => event.stopPropagation(), { passive: true });
    }
  }

  #isBeside({ target, clientX, clientY }) {
    const { left, top, width, height } = this.element.getBoundingClientRect();
    const inside = clientX >= left && clientX <= left + width && clientY >= top && clientY <= top + height;
    return target === this.element && !inside;
  }

  open() {
    // The browser keeps the focus in here, closes it with Escape, and then gives the focus back.
    this.element.showModal();
  }

  close() {
    for (const control of [this.level, this.wheel, this.white]) control.drop();
    this.element.close();
  }

  show({ hass, light, name, status, palette, direction }) {
    const { attributes = {} } = light ?? {};
    const { effect, controls } = attributes;
    const modes = listed(attributes.supported_color_modes);
    const [colorful, whites] = [modes.some((mode) => COLORFUL.includes(mode)), modes.includes("color_temp")];
    const { level, color, white } = this.sections;
    const unused = (what) => `${effect} does not use ${what}`;
    this.on = isOn(light);
    this.usable = isUsable(light);

    write(this.name, name);
    write(this.state, status.join(" · "));
    mark(this.power, "aria-checked", String(this.on));
    mark(this.power, "aria-disabled", !this.usable && "true");

    this.level.disable(!this.usable);
    this.level.show(percentOf(light));
    write(level.value, this.on ? `${percentOf(light)} %` : "");
    write(level.note, "");

    color.element.hidden = !this.usable || !colorful;
    const [hue, saturation] = attributes.hs_color ?? rgbToHs(colorsOf(light)[0]);
    this.wheel.show([Math.round(hue) % 360, Math.round(saturation)]);
    // A light that shows colours says that only its brightness counts if the effect ignores them.
    const ignored = this.on && effect && attributes.color_mode === "brightness";
    write(color.value, "");
    write(color.note, ignored ? unused("this color") : "");

    white.element.hidden = !this.usable || !whites;
    const { min_color_temp_kelvin: low = 2000, max_color_temp_kelvin: high = 6500 } = attributes;
    const kelvin = attributes.color_mode === "color_temp" ? attributes.color_temp_kelvin : undefined;
    this.white.range(low, high);
    this.white.element.style.setProperty("--track", temperatureCss(low, high));
    this.white.show(kelvin ?? undefined);
    write(white.value, kelvin ? `${kelvin} K` : "");
    write(white.note, "");

    const matters = (control) => !this.on || !effect || !controls || control in controls;
    this.effects.show(this.usable ? effectsOf(light) : []);
    this.palettes.entity = palette.id;
    const palettes = isUsable(palette.state) ? palettesOf(palette.state, light) : [];
    this.palettes.show(palettes, matters("palette") ? "" : unused("the palette"));
    this.directions.entity = direction.id;
    const ways = isUsable(direction.state) && matters("direction") ? direction.state : undefined;
    this.directions.show(
      listed(ways?.attributes.options).map((way) => ({
        name: way,
        text: hass.formatEntityState?.(ways, way) ?? way.replaceAll("_", " "),
        chosen: way === ways.state,
      })),
    );
  }
}

// --- the card --------------------------------------------------------------------------------------

export class FauxledCard extends (globalThis.HTMLElement ?? class {}) {
  #config;
  #hass;
  #popup;
  #send = (service, data = {}, entity = this.#config.entity) => {
    const [domain, name] = service.split(".");
    const call = this.#hass.callService(domain, name, { entity_id: entity, ...data });
    return Promise.resolve(call).catch(() => {}); // Home Assistant shows the error itself
  };

  constructor() {
    super();
    this.name = el("span", { class: "name", id: "name" });
    this.state = el("span", { class: "first" });
    this.more = el("span");
    this.icon = el("span", { class: "icon" });
    this.level = brightness(this.#send);
    const open = el("button", {
      class: "open",
      type: "button",
      "aria-labelledby": "name state",
      "aria-haspopup": "dialog",
    });
    open.addEventListener("click", () => this.#open());
    // The button lies under everything else, so the whole tile opens the popup, save the slider.
    this.tile = el(
      "div",
      { class: "tile" },
      open,
      el(
        "div",
        { class: "row" },
        this.icon,
        el("span", { class: "text" }, this.name, el("span", { class: "state", id: "state" }, this.state, this.more)),
      ),
      this.level.element,
    );
    this.attachShadow({ mode: "open" }).append(el("style", {}, STYLE), this.tile);
  }

  // --- what Home Assistant asks of a card ---

  setConfig(config) {
    const { entity, icon, palette_entity: palette, direction_entity: direction } = config ?? {};
    if (!/^light\./.test(entity)) throw new Error("Name the strip, as in entity: light.my_strip");
    if (icon && !Object.hasOwn(ICONS, icon)) {
      throw new Error(`The icon can be one of ${Object.keys(ICONS).join(", ")}`);
    }
    for (const [key, id] of Object.entries({ palette_entity: palette, direction_entity: direction })) {
      if (id && !/^select\./.test(id)) throw new Error(`The ${key} has to be a select entity`);
    }
    this.#popup?.close();
    this.#config = {
      entity,
      name: config.name,
      palette: palette || companion(entity, "palette"),
      direction: direction || companion(entity, "direction"),
    };
    this.icon.replaceChildren(drawing(ICONS[icon || "bulb"]));
    this.#show();
  }

  /** Home Assistant sets this with every change of anything, so most of them mean nothing here. */
  set hass(hass) {
    const before = this.#hass;
    this.#hass = hass;
    const { entity, palette, direction } = this.#config ?? {};
    const same = [entity, palette, direction].every((id) => before?.states[id] === hass.states[id]);
    if (!before || !same || before.formatEntityState !== hass.formatEntityState) this.#show();
  }

  getCardSize() {
    return 2;
  }

  getGridOptions() {
    return { columns: 6, rows: 2, min_columns: 6, min_rows: 2 };
  }

  static getStubConfig(hass) {
    const strips = Object.entries(hass.states).filter(
      ([id, state]) => id.startsWith("light.") && "master_speed" in state.attributes,
    );
    return { entity: strips[0]?.[0] ?? "" };
  }

  static getConfigForm() {
    const icons = Object.keys(ICONS).map((icon) => ({ value: icon, label: icon[0].toUpperCase() + icon.slice(1) }));
    const select = { entity: { domain: "select", integration: "fauxled" } };
    const labels = {
      palette_entity: "Palette, if it is not found by itself",
      direction_entity: "Direction, if it is not found by itself",
    };
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "light", integration: "fauxled" } } },
        { name: "name", selector: { text: {} } },
        { name: "icon", selector: { select: { options: icons, mode: "dropdown" } } },
        { name: "palette_entity", selector: select },
        { name: "direction_entity", selector: select },
      ],
      computeLabel: ({ name }) => labels[name],
    };
  }

  disconnectedCallback() {
    this.level.drop();
    this.#popup?.close();
  }

  // --- what one sees ---

  #open() {
    if (!this.#popup) {
      this.#popup = new Popup(this.#send);
      this.shadowRoot.append(this.#popup.element);
      this.#show();
    }
    this.#popup.open();
  }

  #show() {
    if (!this.#config || !this.#hass) return;
    const { entity, name, palette, direction } = this.#config;
    const { states } = this.#hass;
    const light = states[entity];
    const seen = {
      hass: this.#hass,
      light,
      name: name || light?.attributes.friendly_name || entity,
      status: statusOf(this.#hass, light),
      palette: { id: palette, state: states[palette] },
      direction: { id: direction, state: states[direction] },
    };
    const color = isOn(light) && light.attributes.rgb_color;
    const [hue, saturation] = rgbToHs(color || [0, 0, 0]);
    write(this.name, seen.name);
    const [state, ...more] = seen.status;
    write(this.state, state);
    write(this.more, more.join(" · "));
    mark(this.tile, "data-more", more.length > 0);
    mark(this.tile, "data-on", isOn(light));
    // Nobody could see an icon that is as good as white, so then it has the colour of the theme.
    this.style.setProperty("--tint", saturation > 40 ? rgb(hsToRgb([hue, saturation])) : "");
    this.level.disable(!isUsable(light));
    this.level.show(percentOf(light));
    this.#popup?.show(seen);
  }
}

// --- its looks -------------------------------------------------------------------------------------

// Every colour and size comes from the theme of Home Assistant. Behind it is what it is without one.
const STYLE = `
:host {
  display: block;
  height: 100%;
  --on: var(--tint, var(--state-light-active-color, var(--state-light-on-color, #ffc107)));
  --off: var(--state-inactive-color, var(--state-icon-color, #9e9e9e));
  --text: var(--primary-text-color, #212121);
  --faint: var(--secondary-text-color, #727272);
  --accent: var(--primary-color, #03a9f4);
  --line: var(--divider-color, rgb(0 0 0 / 12%));
  --border: var(--ha-card-border-width, 1px);
  --space: var(--ha-space-1, 4px);
  --corner: var(--ha-card-features-border-radius, 12px);
  color: var(--text);
  font-family: var(--ha-font-family-body, Roboto, Noto, sans-serif);
  font-size: var(--ha-font-size-m, 14px);
  line-height: 1.4;
  -webkit-tap-highlight-color: transparent;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
button { margin: 0; padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
h2, p { margin: 0; font-size: inherit; font-weight: inherit; }
svg { display: block; width: 24px; height: 24px; flex: none; }
.fill { fill: currentColor; fill-rule: evenodd; }
.line { fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

.tile {
  container-type: inline-size;
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  border: var(--border) solid var(--ha-card-border-color, var(--line));
  border-radius: var(--ha-card-border-radius, 12px);
  background: var(--ha-card-background, var(--card-background-color, #fff));
  box-shadow: var(--ha-card-box-shadow, none);
}
.tile, .power { --color: var(--off); }
.tile[data-on], .power[aria-checked="true"] { --color: var(--on); }
.open { position: absolute; inset: 0; border-radius: inherit; }
.row {
  display: flex;
  flex: 1;
  align-items: center;
  gap: calc(2.5 * var(--space));
  min-height: 56px;
  margin-top: calc(-1 * var(--border));
  padding: 0 calc(2.5 * var(--space) - var(--border));
  pointer-events: none;
}
.icon, .round {
  position: relative;
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: var(--color, var(--text));
}
.icon::before, .power::before {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background: currentColor;
  content: "";
  opacity: 0.2;
}
.row .text { display: grid; min-width: 0; }
.name, .state { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row .name { font-weight: var(--ha-font-weight-medium, 500); letter-spacing: 0.1px; line-height: 1.6; }
.row .state { letter-spacing: 0.4px; line-height: 1.2; }
[data-more] .first::after { content: " · "; }
.state, .note { font-size: var(--ha-font-size-s, 12px); }

.slider {
  position: relative;
  overflow: hidden;
  height: 42px;
  border-radius: var(--corner);
  color: var(--color, var(--on));
  cursor: pointer;
  direction: ltr;
  touch-action: pan-y;
}
.tile > .slider {
  --edge: calc(3 * var(--space) - var(--border));
  flex: none;
  margin: 0 var(--edge) var(--edge);
}
.slider::before { position: absolute; inset: 0; background: currentColor; content: ""; opacity: 0.2; }
.bar {
  position: absolute;
  inset: 0 auto 0 0;
  width: calc(16px + var(--at) * (100% - 16px));
  border-radius: var(--corner);
  background: currentColor;
  transition: width 180ms ease-in-out;
}
.bar::after {
  position: absolute;
  top: 25%;
  right: 6px;
  width: 4px;
  height: 50%;
  border-radius: 2px;
  background: #fff;
  box-shadow: 0 0 2px rgb(0 0 0 / 50%);
  content: "";
}
.scale::before { border-radius: inherit; background: var(--track); box-shadow: inset 0 0 0 1px var(--line); opacity: 1; }
.scale .bar { background: none; }
[data-held] .bar { transition: none; }
[data-empty] .bar { display: none; }
[aria-disabled="true"] { cursor: default; opacity: 0.5; }

dialog {
  flex-direction: column;
  width: 400px;
  max-width: 100vw;
  max-height: 90vh;
  padding: 0;
  border: 0;
  border-radius: var(--ha-dialog-border-radius, 24px);
  background: var(--ha-dialog-surface-background, var(--card-background-color, #fff));
  color: inherit;
  box-shadow: 0 8px 32px rgb(0 0 0 / 40%);
}
dialog[open] { display: flex; }
dialog::backdrop { background: rgb(0 0 0 / 50%); }
header { display: flex; flex: none; align-items: center; gap: calc(3 * var(--space)); padding: calc(4 * var(--space)); }
.title { flex: 1; min-width: 0; }
h2 {
  overflow: hidden;
  font-size: var(--ha-font-size-xl, 20px);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.body {
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 0 calc(5 * var(--space)) calc(5 * var(--space));
}
section { margin-top: calc(4 * var(--space)); scroll-margin: calc(4 * var(--space)); }
section:first-child { margin-top: 0; }
.heading { display: flex; justify-content: space-between; margin-bottom: calc(2 * var(--space)); }
.value, .note, .title .state { color: var(--faint); }
.wheel { position: relative; width: 240px; height: 240px; margin: 0 auto; cursor: pointer; touch-action: none; }
canvas { display: block; width: 100%; height: 100%; border-radius: 50%; }
.thumb {
  position: absolute;
  top: calc(50% + 50% * var(--y));
  left: calc(50% + 50% * var(--x));
  width: 32px;
  height: 32px;
  margin: -16px;
  border: 3px solid #fff;
  border-radius: 50%;
  background: var(--picked);
  box-shadow: 0 0 4px rgb(0 0 0 / 60%);
}
.note { margin-top: var(--space); }

.choose {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: calc(2 * var(--space));
  width: 100%;
  min-height: 48px;
  padding: calc(2 * var(--space)) calc(3 * var(--space));
  border: 1px solid var(--line);
  border-radius: var(--corner);
  text-align: start;
}
.choose .value { flex: 1; text-align: end; }
.choose svg { transition: transform 180ms ease-in-out; }
.choose[aria-expanded="true"] svg { transform: rotate(180deg); }
.gradient { height: 14px; border-radius: 7px; }
.gradient.large { width: 100%; height: 32px; border-radius: 8px; }
.list { overflow-y: auto; overscroll-behavior: contain; max-height: 320px; margin-top: calc(2 * var(--space)); }
.option {
  display: flex;
  align-items: center;
  gap: calc(2 * var(--space));
  min-height: 44px;
  padding: calc(1.5 * var(--space)) calc(3 * var(--space));
  border-radius: var(--corner);
  cursor: pointer;
}
.option:focus-visible { outline-offset: -2px; }
.option .text { display: grid; flex: 1; gap: var(--space); min-width: 0; }
.option .note { margin: 0; }
.option svg { color: var(--accent); visibility: hidden; }
.option[aria-selected="true"] svg { visibility: visible; }
.option[aria-selected="true"] .name { font-weight: var(--ha-font-weight-medium, 500); }
.option[aria-selected="true"] .gradient { height: 28px; border-radius: 8px; }

/* A narrow tile has no room for "On" if there is more to say. Its colour says that too. */
@container (max-width: 240px) {
  [data-more] .first { position: absolute; clip-path: inset(50%); }
}
@media (hover: hover) {
  .open:hover ~ .row .icon::before { opacity: 0.35; }
  .option:hover, .choose:hover, .round:hover { background: var(--line); }
}
@media (max-width: 450px) {
  dialog { width: 100%; margin-bottom: 0; border-radius: 24px 24px 0 0; padding-bottom: env(safe-area-inset-bottom); }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; }
}
`;

// --- telling Home Assistant ------------------------------------------------------------------------

/** Makes the card known. Somebody may have added it to a dashboard, and then the page loads it twice. */
function define() {
  if (!customElements.get(TYPE)) customElements.define(TYPE, FauxledCard);
}

if (globalThis.customElements && !customElements.get(TYPE)) {
  define();
  // Up to 2026.10, pages do not wait for their own script before they load this one. That script puts
  // another list of elements in the place of the browser's, and the card has to be on that one too.
  customElements.whenDefined("home-assistant").then(define);
  globalThis.customCards ??= [];
  globalThis.customCards.push({
    type: TYPE,
    name: "FauxLed",
    description: "A strip of FauxLed, with its effects and palettes",
    preview: true,
    documentationURL: "https://github.com/sanderkooger/FauxLed/blob/main/docs/guide.md#the-fauxled-card",
  });
}
