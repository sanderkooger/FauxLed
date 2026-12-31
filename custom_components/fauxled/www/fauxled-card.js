// FauxLed card: a strip of FauxLed on a dashboard of Home Assistant.
// Licence: MITNC-1.1 (SPDX LicenseRef-MITNC-1.1), see LICENSE.
// Dependencies: none. A browser loads this file as it is; there is nothing to build.
//
// The tile and the popup look and behave like Home Assistant's own tile and dialog for a light. The
// popup adds what those lack: the pace of an effect, the palettes, each bulb and the direction.
// All of it is drawn here, with sizes that were measured on Home Assistant's (docs/adr/0022).
//
// docs/guide.md#the-fauxled-card says how to use it, and docs/adr/0021 why it is made like this. It
// knows Home Assistant only by what a card is given: setConfig(), and `hass` with the states, the list
// of entities and callService(). Besides that, it knows two events: "hass-more-info" opens the dialog
// of an entity, and "dialog-closed" says that one is closed. Everything above the class Control is a
// plain function, for the tests in tests/js.

const TYPE = "fauxled-card";
const PAUSE = 500; // ms from one service call to the next while a finger is moving
const HOLD = 500; // ms after which a press is a long one, as on Home Assistant's own cards
const TAP = 4; // pixels that a finger may move before it is no tap any more
const SLIP = 10; // pixels that it may move on a button and still press it

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
const listed = (value) => (Array.isArray(value) ? value : []);
const rgb = (color) => `rgb(${color.join(", ")})`;
const rounded = (number) => Math.round(number * 10) / 10;

// --- the strip and its states ----------------------------------------------------------------------

// The entities of a strip that the popup changes besides its light, by the name of the control that
// each is for. An ID ends like `ending`, and `option` names one that is not found by itself.
const COMPANIONS = {
  palette: { label: "Palette", option: "palette_entity", domain: "select", ending: "palette" },
  direction: { label: "Direction", option: "direction_entity", domain: "select", ending: "direction" },
  seconds_per_spot: {
    label: "Seconds per spot",
    option: "seconds_entity",
    domain: "number",
    ending: "seconds_per_spot",
  },
};

const nameIn = (id) => id.slice(id.indexOf(".") + 1); // "shelf" in light.shelf

/** Returns the usual ID of the entity for a control of a strip, as select.shelf_palette for light.shelf. */
export function companion(light, control) {
  const { domain, ending } = COMPANIONS[control];
  return `${domain}.${nameIn(light)}_${ending}`;
}

/**
 * Returns the ID of the entity for a control of a strip, or undefined if there is none.
 *
 * Home Assistant may have put the name of a room in front of the usual ID. Then it is the entity of
 * this kind on the same device. If nobody knows the device, it is the first one whose ID ends like the
 * usual one, unless that fits a light with a longer name too.
 */
export function entityOf({ states, entities }, light, control) {
  const { domain, ending } = COMPANIONS[control];
  const usual = companion(light, control);
  const deviceOf = (id) => entities?.[id]?.device_id;
  const device = deviceOf(light);
  if (states[usual] && (!device || (deviceOf(usual) ?? device) === device)) return usual;

  const ids = Object.keys(device ? entities : states)
    .filter((id) => id.startsWith(`${domain}.`))
    .sort();
  if (device) {
    const own = ids.filter((id) => deviceOf(id) === device);
    const known = own.find((id) => entities[id].translation_key === control);
    return known ?? own.find((id) => id.endsWith(`_${ending}`));
  }
  const fits = (id, strip) => `_${nameIn(id)}`.endsWith(`_${nameIn(companion(strip, control))}`);
  const longer = Object.keys(states).filter((id) => id.startsWith("light.") && id.length > light.length);
  return ids.find((id) => fits(id, light) && !longer.some((other) => fits(id, other)));
}

const isUsable = (state) => state !== undefined && !["unavailable", "unknown"].includes(state.state);
const isOn = (light) => light?.state === "on";

/** Returns the brightness in percent: 0 if the strip is off, and 1 or more if it is on. */
export function percentOf(light) {
  if (!isOn(light)) return 0;
  const { brightness } = light.attributes;
  return typeof brightness === "number" ? clamp(Math.round(brightness / 2.55), 1, 100) : 100;
}

/** Returns whether an effect is playing. Solid is plain light, and a strip that is off plays none. */
export function isPlaying(light) {
  const effect = light?.attributes.effect;
  return isOn(light) && Boolean(effect) && effect !== "Solid";
}

/** Returns what goes below the name: on or off, the effect, and how fast that is. */
export function statusOf(hass, light) {
  if (!light) return ["Not found"];
  const { state, attributes } = light;
  const parts = [hass.formatEntityState?.(light) ?? state[0].toUpperCase() + state.slice(1)];
  if (isPlaying(light)) {
    parts.push(attributes.effect);
    const seconds = attributes.seconds_per_spot;
    if (typeof seconds === "number" && attributes.controls?.seconds_per_spot !== undefined) {
      parts.push(`${hass.formatEntityAttributeValue?.(light, "seconds_per_spot") ?? seconds} s/spot`);
    }
  }
  return parts;
}

/** Returns whether the effect has a pace, which is its seconds per spot. Solid has none. */
export function hasPace(light) {
  const { controls, effect } = light?.attributes ?? {};
  if (controls) return "seconds_per_spot" in controls;
  return Boolean(effect) && effect !== "Solid"; // a light that does not say what its effect needs
}

/** Returns the effects of the strip, in its order. */
export function effectsOf(light) {
  const { effect, effect_list: names } = light?.attributes ?? {};
  return listed(names).map((name) => ({ name, chosen: name === effect }));
}

/** Returns the bulbs of the strip in their order, each with its state. One that is gone is left out. */
export function membersOf(light, states) {
  return listed(light?.attributes.members)
    .map(({ entity_id: id, name = id }) => ({ id, name, state: states[id] }))
    .filter(({ state }) => state);
}

/**
 * Returns what a tap does on the icon and on the name of a bulb, in words for a screen reader. They
 * work also while an effect is playing: the effect takes a bulb back over with its next command, but
 * the press itself is never swallowed. A bulb without a connection cannot be switched, though one
 * can look at it.
 */
export function tapsOf(bulb) {
  return { icon: isUsable(bulb) ? "switch on or off" : undefined, name: "all controls" };
}

/** Returns the three colours of the strip. What the light does not say is white, or black. */
export function colorsOf(light) {
  const { colors, rgb_color: color, hs_color: hs } = light?.attributes ?? {};
  if (listed(colors).length === 3) return colors;
  return [color ?? hsToRgb(hs ?? [0, 0]), [0, 0, 0], [0, 0, 0]];
}

const COLORFUL = ["hs", "rgb", "rgbw", "rgbww", "xy"];

/** Returns whether a light has colours, and whether it has whites of its own. */
export function abilitiesOf(light) {
  const modes = listed(light?.attributes.supported_color_modes);
  return { color: modes.some((mode) => COLORFUL.includes(mode)), white: modes.includes("color_temp") };
}

/** Returns the control that says what a light shows now: its colour, its white or its brightness. */
export function controlOf(light) {
  const mode = light?.attributes.color_mode;
  if (COLORFUL.includes(mode)) return "color";
  return mode === "color_temp" ? "white" : "level";
}

/** Returns the warmest and the coolest white of a light, in kelvins. */
function whitesOf(light) {
  const { min_color_temp_kelvin: low, max_color_temp_kelvin: high } = light?.attributes ?? {};
  return [low ?? 2000, high ?? 6500];
}

/** Returns hue and saturation of the first colour of the strip, also if the effect does not use it. */
function hueOf(light) {
  return light?.attributes.hs_color ?? rgbToHs(colorsOf(light)[0]);
}

const WARM = 2000; // kelvins of warm white, which is also the light of a new strip

// What Home Assistant's own dialog offers as long as nobody has chosen other favourites. The first
// four are whites: `part` is how far each is from the warmest to the coolest white of the light, and
// `color` is for lights that have to mix it.
export const PRESETS = [
  { name: "Warm white", part: 0, color: [255, 137, 14] },
  { name: "Neutral white", part: 1 / 3, color: [255, 193, 141] },
  { name: "Cool white", part: 2 / 3, color: [255, 228, 206] },
  { name: "Coolest white", part: 1, color: [255, 254, 250] },
  { name: "Light blue", color: [127, 172, 255] },
  { name: "Lavender", color: [215, 150, 255] },
  { name: "Pink", color: [255, 158, 243] },
  { name: "Coral", color: [255, 110, 84] },
];

// Whites that are as near as this to each other look the same.
const alike = (kelvin, other) => Math.abs(kelvin / other - 1) < 0.01;

/**
 * Returns the presets that a light can show, with the data of the action for each. A bulb may round a
 * colour or a white a little, and it is still `chosen` then.
 *
 * Some lights have whites that are warmer than warm white. They get their warmest one as well, in the
 * place of neutral white.
 */
export function presetsOf(light) {
  const can = abilitiesOf(light);
  const [low, high] = whitesOf(light);
  const { color_mode: mode, color_temp_kelvin: shown } = light?.attributes ?? {};
  const place = placeOf(hueOf(light));
  const [warm, , ...others] = PRESETS;
  const warmer = can.white && low < WARM && !alike(low, WARM);
  const presets = warmer
    ? [{ ...warm, name: "Warmest white" }, { ...warm, part: fractionOf(WARM, low, high) }, ...others]
    : PRESETS;
  return presets.filter(({ part }) => can.color || (can.white && part !== undefined)).map(({ name, part, color }) => {
    if (can.white && part !== undefined) {
      const kelvin = valueAt(part, low, high);
      const chosen = isOn(light) && mode === "color_temp" && alike(shown, kelvin);
      return { name, chosen, css: rgb(kelvinToRgb(kelvin)), data: { color_temp_kelvin: kelvin } };
    }
    const { x, y } = placeOf(rgbToHs(color));
    const chosen = isOn(light) && mode !== "color_temp" && Math.hypot(x - place.x, y - place.y) < 0.05;
    return { name, chosen, css: rgb(color), data: { rgb_color: color } };
  });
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

// The scale of a slider: what is even along it, and the way back from there. On a logarithmic one, the
// same way always makes a number so many times larger. So there is room for the small ones too.
const EVEN = [(number) => number, (even) => even];
const LOGARITHMIC = [Math.log, Math.exp];

// Nothing is so many times larger than 0, so only an even scale can begin there.
const scaleFrom = (min) => (min > 0 ? LOGARITHMIC : EVEN);

/** Returns the nearest number that an entity takes, in whole steps from its lowest one. */
function inSteps(number, { min, max, step }) {
  const near = min + Math.round((number - min) / step) * step;
  return clamp(Number(near.toPrecision(12)), min, max); // 0.1 + 2 * 0.1 is 0.30000000000000004
}

/** Returns the number of an entity at a part of its slider, which is 0-1, or beyond its ends. */
export function numberAt(part, limits) {
  const [to, from] = scaleFrom(limits.min);
  const [low, high] = [to(limits.min), to(limits.max)];
  return inSteps(from(low + part * (high - low)), limits);
}

/** Returns at which part of its slider a number is. */
export function partOf(number, { min, max }) {
  const [to] = scaleFrom(min);
  return typeof number === "number" ? fractionOf(to(number), to(min), to(max)) : 0;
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

/**
 * Returns the CSS of the colour that a light shows, at its brightest. Nobody could see one that is
 * as good as white. Then it is nothing, and the light has the colour of the theme.
 */
function tintOf(light) {
  const [hue, saturation] = rgbToHs((isOn(light) && light.attributes.rgb_color) || [0, 0, 0]);
  return saturation > 40 ? rgb(hsToRgb([hue, saturation])) : "";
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
const SUN = {
  fill: "M12 6.5a5.5 5.5 0 0 1 0 11Z",
  line:
    "M12 6.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11ZM12 2v.8M12 21.2v.8M2 12h.8M21.2 12h.8" +
    "M4.9 4.9l.6.6M18.5 18.5l.6.6M4.9 19.1l.6-.6M18.5 5.5l.6-.6",
};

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
 * Has a button tell a short press from a long one. A long one does its work while the finger is still
 * down, and then nothing happens when it lifts. A finger that slips away or leaves the button does
 * neither, also if it comes back. For a keyboard, Shift+Enter is a long press, and so are the keys
 * that open a menu. Returns a function that ends a press before anything comes of it.
 */
function pressable(button, tap, hold) {
  let timer;
  let from; // where the finger came down, as long as this can become a long press
  let over = false; // whether nothing comes of lifting it: the press was a long one, or went astray
  const stop = () => {
    clearTimeout(timer);
    from = undefined;
  };
  const end = () => {
    if (!from) return; // a finger that has lifted leaves the button as well, and that was a tap
    stop();
    over = true;
  };
  button.addEventListener("pointerdown", ({ button: which, clientX: x, clientY: y }) => {
    stop();
    over = false;
    if (which) return;
    from = { x, y };
    timer = setTimeout(() => {
      end();
      hold();
    }, HOLD);
  });
  button.addEventListener("pointermove", ({ clientX, clientY }) => {
    if (from && Math.hypot(clientX - from.x, clientY - from.y) > SLIP) end();
  });
  button.addEventListener("pointerup", stop);
  for (const type of ["pointercancel", "pointerleave"]) button.addEventListener(type, end);
  button.addEventListener("click", ({ detail }) => {
    if (!over || detail === 0) tap(); // 0 is a click by a key or a screen reader, and not by a finger
    over = false;
  });
  button.addEventListener("keydown", (event) => {
    over = false;
    if (event.key !== "Enter") return;
    if (event.shiftKey && !event.repeat) hold();
    if (event.shiftKey || event.repeat) event.preventDefault(); // or the browser would click as well
  });
  button.addEventListener("contextmenu", (event) => {
    event.preventDefault(); // a touch screen asks for this menu during a long press, too
    if (!from && !over && event.button !== 2) hold();
  });
  return end;
}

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
    this.onsay = () => {}; // is told what the value is called, whenever it changes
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
  constructor({ label, kind = "", low, high, step = 1, text, send, pause }) {
    const attributes = { class: `slider ${kind}`.trim(), role: "slider", tabindex: "0", "aria-label": label };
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

  /** Returns which part of it is filled. If that is undefined, it has no handle either. */
  part(value) {
    return value ? fractionOf(value, this.low, this.high) : undefined;
  }

  draw(value) {
    const part = this.part(value);
    this.element.style.setProperty("--at", part ?? 0);
    mark(this.element, "data-empty", part === undefined);
    mark(this.element, "aria-valuenow", value ?? this.low);
    mark(this.element, "aria-valuetext", this.text(value));
    this.onsay(this.text(value));
  }
}

/** A thin slider for the number of an entity: within its limits, and in its steps. */
class NumberSlider extends Slider {
  constructor(label, send) {
    super({ label, kind: "thin", text: () => "", send });
    this.limit({});
  }

  limit({ min = 0, max = 100, step = 1 }) {
    this.limits = { min, max, step };
    this.stride = step;
    this.range(min, max);
  }

  at(x) {
    return numberAt(x, this.limits);
  }

  step(key, value) {
    const next = super.step(key, value);
    return next === undefined ? undefined : inSteps(next, this.limits);
  }

  part(value) {
    return partOf(value, this.limits);
  }
}

const brightness = (send, kind) =>
  new Slider({
    label: "Brightness",
    kind,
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
    this.choose = () => choose(this.what.name);
  }

  /** `text` is what people read instead of the name. */
  show(what) {
    const { name, text = name, chosen, css, note } = what;
    this.what = what;
    this.text = text;
    write(this.name, text);
    write(this.note, note);
    paint(this.strip, css);
    mark(this.element, "aria-selected", String(chosen));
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
    this.preview = el("span", { class: "gradient" });
    this.button = el(
      "button",
      { class: "choose", type: "button", "aria-expanded": "false", "aria-controls": id },
      el("span", { class: "label" }, label),
      this.preview,
      this.value,
      drawing(MORE),
    );
    this.note = el("p", { class: "note" });
    this.list = el("div", { class: "list", role: "listbox", id, "aria-label": label });
    this.element = el("section", { class: "choice" }, this.button, this.note, this.list);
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

  /** Goes to the first name that begins with what was typed, with or without its "* ". */
  #type(letter) {
    this.#typed += letter.toLowerCase();
    clearTimeout(this.#timer);
    this.#timer = setTimeout(() => {
      this.#typed = "";
    }, 800);
    const index = this.#options.findIndex(({ text }) => {
      const name = text.toLowerCase();
      return [name, name.replace(/^\* /, "")].some((one) => one.startsWith(this.#typed));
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

/** A control with a line above it that says its value, and a note below it. */
function panel(id, label, control) {
  const line = el("p", { class: "says" }, label);
  const note = el("p", { class: "note" });
  write(note, "");
  control.onsay = (text) => write(line, `${label} · ${text}`);
  return { id, label, control, note, element: el("section", { class: "panel", id }, line, control.element, note) };
}

/** A row for the pace of an effect: what that is called, its number, and a slider for it. */
class Pace {
  constructor(send) {
    const { label } = COMPANIONS.seconds_per_spot;
    const says = el("span", { class: "value" });
    this.slider = new NumberSlider(label, (value) => send("number.set_value", { value }, this.entity));
    this.slider.onsay = (text) => write(says, text);
    this.element = el("section", { class: "pace" }, el("p", {}, el("span", {}, label), says), this.slider.element);
  }

  /** The row is only there for a `number`. `written` turns a value into what people read. */
  show(number, written) {
    this.element.hidden = !number;
    if (!number) {
      this.slider.drop(); // a finger may still be on it
      return;
    }
    const { state, attributes } = number.state;
    const unit = attributes.unit_of_measurement;
    this.entity = number.id;
    this.slider.text = (value) => (unit ? `${written(value)} ${unit}` : `${written(value)}`);
    this.slider.limit(attributes);
    this.slider.show(Number(state));
  }
}

const PATIENCE = 1000; // milliseconds, after which nobody waits any more until a bulb says that it is on

/**
 * A row for one bulb: an icon that switches it, its name, and a slider for its brightness.
 *
 * The icon works like the one on the tile: a tap switches the bulb on or off. A tap on the name opens
 * Home Assistant's own dialog for it, which has everything else. A long press on either opens that
 * dialog too, at any time.
 */
class Bulb {
  #taps = {}; // what a tap does now, as tapsOf() has it
  #stops;
  #last; // the button that has opened the dialog last
  #on = false; // whether the bulb says that it is
  #lit; // tells whoever waits for that
  #waking; // whether it could be switched on, while that takes
  #choices = 0; // how often a brightness was chosen

  constructor(id, send, ask) {
    this.id = id;
    this.send = send;
    const both = { type: "button", "aria-keyshortcuts": "Shift+Enter" };
    this.icon = el("button", { ...both, class: "icon", role: "switch" }, drawing(ICONS.bulb));
    // The other one goes from the name to the end of the row, below the slider.
    this.button = el("button", { ...both, class: "open", "aria-haspopup": "dialog" });
    this.#last = this.button;
    const open = (button) => {
      this.#last = button;
      ask(id);
    };
    const toggle = () => {
      if (this.#taps.icon) send("light.toggle", {}, id);
    };
    const look = () => {
      if (this.#taps.name) open(this.button);
    };
    this.#stops = [
      pressable(this.icon, toggle, () => open(this.icon)),
      pressable(this.button, look, () => open(this.button)),
    ];
    this.name = el("span", { class: "name" });
    this.slider = brightness((service, data) => this.#dim(service, data), "thin");
    this.element = el("div", { class: "bulb" }, this.icon, this.button, this.name, this.slider.element);
  }

  /**
   * Tells the bulb how bright it has to be. Some bulbs lose that while they are off, or lose the
   * connection. So one that is off comes on first, by itself (docs/adr/0003).
   */
  async #dim(service, data) {
    const choice = (this.#choices += 1);
    if (data.brightness_pct && !this.#on) {
      this.#waking ??= this.#wake().finally(() => (this.#waking = undefined));
      if (!(await this.#waking) || choice !== this.#choices) return; // or something else was chosen since
    }
    await this.send(service, data, this.id);
  }

  /** Switches the bulb on, and waits until it says so. Returns whether there was no error. */
  async #wake() {
    if (!(await this.send("light.turn_on", {}, this.id))) return false;
    if (!this.#on) {
      await new Promise((resolve) => {
        this.#lit = resolve;
        setTimeout(resolve, PATIENCE);
      });
    }
    return true;
  }

  show({ name, state }) {
    const hold = "hold for its own card";
    const taps = tapsOf(state);
    this.#taps = taps;
    this.#on = isOn(state);
    if (this.#on) this.#lit?.();
    mark(this.icon, "aria-label", `${name}: ${[taps.icon, hold].filter(Boolean).join(", ")}`);
    mark(this.icon, "aria-checked", String(isOn(state)));
    mark(this.icon, "aria-disabled", !isUsable(state) && "true");
    mark(this.button, "aria-label", `${name}: ${taps.name}`);
    write(this.name, name);
    mark(this.element, "title", name); // a long one is cut off
    mark(this.element, "data-on", isOn(state));
    this.element.style.setProperty("--own", tintOf(state));
    mark(this.slider.element, "aria-label", name);
    this.slider.disable(!isUsable(state));
    this.slider.show(percentOf(state));
  }

  /** Goes back to the button that has opened the dialog of the bulb. */
  focus() {
    this.#last.focus({ preventScroll: true });
  }

  /** Forgets a finger that is still down. */
  drop() {
    for (const stop of this.#stops) stop();
    this.slider.drop();
  }
}

/** The bulbs of the strip. Each is a light of Home Assistant, and is told so by itself (docs/adr/0023). */
class Bulbs {
  #rows = [];

  constructor(send, ask) {
    this.send = send;
    this.ask = ask;
    this.list = el("div");
    this.element = el("section", { class: "bulbs", role: "group", "aria-label": "Bulbs" }, el("p", {}, "Bulbs"), this.list);
  }

  show(members) {
    this.element.hidden = !members.length;
    if (members.map(({ id }) => id).join() !== this.#rows.map(({ id }) => id).join()) {
      this.drop(); // a finger may still be on one that goes away
      this.#rows = members.map(({ id }) => new Bulb(id, this.send, this.ask));
      this.list.replaceChildren(...this.#rows.map((row) => row.element));
    }
    this.#rows.forEach((row, i) => row.show(members[i]));
  }

  focus(id) {
    this.#rows.find((row) => row.id === id)?.focus();
  }

  drop() {
    for (const row of this.#rows) row.drop();
  }
}

/** A round button for one of Home Assistant's preset colours. */
class Preset {
  constructor(choose) {
    this.element = el("button", { class: "preset", type: "button" });
    this.element.addEventListener("click", () => choose(this.data));
  }

  show(preset) {
    this.element.hidden = !preset;
    if (!preset) return;
    this.data = preset.data;
    this.element.setAttribute("aria-label", preset.name);
    this.element.setAttribute("aria-pressed", String(preset.chosen));
    this.element.style.setProperty("--preset", preset.css);
  }
}

class Popup {
  #control = "level"; // the one that was chosen: a key of `panels`

  constructor(send, ask) {
    this.name = el("h2", { id: "popup-name" });
    this.state = el("p", { class: "state" });
    const close = el("button", { class: "round", type: "button", "aria-label": "Close" }, drawing(CLOSE));
    this.power = el(
      "button",
      { class: "round power", type: "button", role: "switch", "aria-label": "Power" },
      drawing(POWER),
    );

    this.white = new Slider({
      label: "Color temperature",
      kind: "large scale",
      low: 2000,
      high: 6500,
      step: 50,
      text: (kelvin) => (kelvin ? `${kelvin} K` : "Not in use"),
      send: (kelvin) => send("light.turn_on", { color_temp_kelvin: kelvin }),
      pause: PAUSE,
    });
    this.panels = {
      level: panel("level", "Brightness", brightness(send, "large")),
      color: panel("color", "Color", new Wheel((color) => send("light.turn_on", { hs_color: color }))),
      white: panel("white", "Color temperature", this.white),
    };
    const dot = (label, picture) => el("button", { class: "dot", type: "button", "aria-label": label }, picture);
    this.toggle = dot("Toggle", drawing(POWER));
    this.toggle.addEventListener("click", () => {
      if (this.usable) send("light.toggle");
    });
    this.dots = {
      level: dot("Brightness", drawing(SUN)),
      color: dot("Color", el("span", { class: "disc hues" })),
      white: dot("Color temperature", el("span", { class: "disc whites" })),
    };
    for (const [control, element] of Object.entries(this.dots)) {
      element.setAttribute("aria-controls", control);
      element.addEventListener("click", () => this.#turn(control));
    }
    this.presets = PRESETS.map(
      () =>
        new Preset((data) => {
          this.#turn("color_temp_kelvin" in data ? "white" : "color");
          send("light.turn_on", data);
        }),
    );
    this.group = el(
      "div",
      { class: "presets", role: "group", "aria-label": "Preset colors" },
      ...this.presets.map((preset) => preset.element),
    );

    this.effects = new Choice("Effect", (effect) => send("light.turn_on", { effect }));
    this.pace = new Pace(send);
    const select = (option, { entity }) => send("select.select_option", { option }, entity);
    this.palette = new Choice("Palette", select);
    this.bulbs = new Bulbs(send, ask);
    this.direction = new Choice("Direction", select);
    this.choices = [this.effects, this.palette, this.direction];
    for (const choice of this.choices) {
      choice.onopen = () => this.#close((other) => other !== choice);
    }

    this.body = el(
      "div",
      { class: "body" },
      ...Object.values(this.panels).map((one) => one.element),
      el(
        "div",
        { class: "dots", role: "group", "aria-label": "What to change" },
        this.toggle,
        el("span", { class: "gap" }),
        ...Object.values(this.dots),
      ),
      this.group,
      this.effects.element,
      this.pace.element,
      this.palette.element,
      this.bulbs.element,
      this.direction.element,
    );
    this.element = el(
      "dialog",
      { "aria-labelledby": "popup-name" },
      el("header", {}, close, el("div", { class: "title" }, this.name, this.state), this.power),
      this.body,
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
      beside = false; // the next click may belong to a finger that came down on the tile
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

  /** Opens it, as if it was new: with the control for what the strip shows, and all lists closed. */
  open() {
    if (this.element.open) return;
    this.#close(() => true);
    this.#turn(controlOf(this.light));
    // The browser keeps the focus in here, closes it with Escape, and then gives the focus back.
    this.element.showModal();
    this.body.scrollTop = 0; // the browser remembers how far it was scrolled
  }

  /** Opens it as it was when it was closed, with the focus on the row of a bulb. */
  reopen(id) {
    this.element.showModal();
    this.bulbs.focus(id);
  }

  close() {
    this.#drop();
    this.pace.slider.drop();
    this.bulbs.drop();
    this.element.close();
  }

  /** Closes some of the lists. */
  #close(which) {
    for (const choice of this.choices.filter(which)) choice.open(false);
  }

  #drop() {
    for (const { control } of Object.values(this.panels)) control.drop();
  }

  /** Lets the user change something else: "level", "color" or "white". */
  #turn(control) {
    this.#drop(); // another finger may still be on the control that goes away
    this.#control = control;
    this.#arrange();
  }

  /** Shows the control that was chosen, or the brightness as long as the lights have no such thing. */
  #arrange() {
    const can = { level: true, ...(this.usable && abilitiesOf(this.light)) };
    const shown = can[this.#control] ? this.#control : "level";
    for (const [control, { element }] of Object.entries(this.panels)) {
      element.hidden = control !== shown;
      this.dots[control].hidden = !can[control];
      this.dots[control].setAttribute("aria-pressed", String(control === shown));
    }
  }

  show({ hass, light, name, status, companions: { palette, direction, seconds_per_spot: seconds } }) {
    const { effect, controls, color_mode: mode, color_temp_kelvin: kelvin } = light?.attributes ?? {};
    const { level, color, white } = this.panels;
    const unused = (what) => `${effect} does not use ${what}`;
    this.light = light;
    this.on = isOn(light);
    this.usable = isUsable(light);

    write(this.name, name);
    write(this.state, status.join(" · "));
    mark(this.element, "data-on", this.on);
    mark(this.power, "aria-checked", String(this.on));
    for (const button of [this.power, this.toggle]) mark(button, "aria-disabled", !this.usable && "true");
    this.#arrange();

    level.control.disable(!this.usable);
    level.control.show(percentOf(light));

    const [hue, saturation] = hueOf(light);
    color.control.show([Math.round(hue) % 360, Math.round(saturation)]);
    // A light that shows colours says that only its brightness counts if the effect ignores them.
    write(color.note, this.on && effect && mode === "brightness" ? unused("this color") : "");

    const whites = whitesOf(light);
    white.control.range(...whites);
    white.control.element.style.setProperty("--track", temperatureCss(...whites));
    white.control.show(mode === "color_temp" ? (kelvin ?? undefined) : undefined);

    const presets = this.usable ? presetsOf(light) : [];
    this.group.hidden = !presets.length;
    this.presets.forEach((preset, i) => preset.show(presets[i]));

    const matters = (control) => !this.on || !effect || !controls || control in controls;
    this.effects.show(this.usable ? effectsOf(light) : []);
    this.pace.show(
      hasPace(light) && isUsable(seconds.state) ? seconds : undefined,
      (value) => hass.formatEntityAttributeValue?.(light, "seconds_per_spot", value) ?? value,
    );
    this.palette.entity = palette.id;
    const palettes = isUsable(palette.state) ? palettesOf(palette.state, light) : [];
    this.palette.show(palettes, matters("palette") ? "" : unused("the palette"));
    this.bulbs.show(membersOf(light, hass.states));
    this.direction.entity = direction.id;
    const ways = isUsable(direction.state) && matters("direction") ? direction.state : undefined;
    this.direction.show(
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
  #watched = []; // the IDs of all entities that the card shows
  #popup;
  #away; // an AbortController while Home Assistant shows its own dialog instead of the popup
  #letGo;
  #send = (service, data = {}, entity = this.#config.entity) => {
    const [domain, name] = service.split(".");
    const call = this.#hass.callService(domain, name, { entity_id: entity, ...data });
    const [done, failed] = [() => true, () => false]; // Home Assistant shows the error itself
    return Promise.resolve(call).then(done, failed);
  };

  constructor() {
    super();
    this.name = el("span", { class: "name", id: "name" });
    this.state = el("span", { class: "first" });
    this.more = el("span");
    this.icon = el("button", {
      class: "icon",
      type: "button",
      role: "switch",
      "aria-labelledby": "name",
      "aria-keyshortcuts": "Shift+Enter",
    });
    this.#letGo = pressable(
      this.icon,
      () => this.#toggle(),
      () => this.#open(),
    );
    this.level = brightness(this.#send);
    this.opener = el("button", {
      class: "open",
      type: "button",
      "aria-labelledby": "name state",
      "aria-haspopup": "dialog",
    });
    this.opener.addEventListener("click", () => this.#open());
    // The button lies under everything else, so the whole tile opens the popup, save the icon and the
    // slider.
    const state = el("span", { class: "state", id: "state" }, this.state, this.more);
    const row = el("div", { class: "row" }, this.icon, el("span", { class: "text" }, this.name, state));
    this.tile = el("div", { class: "tile" }, this.opener, el("div", { class: "content" }, row, this.level.element));
    this.attachShadow({ mode: "open" }).append(el("style", {}, STYLE), this.tile);
  }

  // --- what Home Assistant asks of a card ---

  setConfig(config) {
    const { entity, icon } = config ?? {};
    if (!/^light\./.test(entity)) throw new Error("Name the strip, as in entity: light.my_strip");
    if (icon && !Object.hasOwn(ICONS, icon)) {
      throw new Error(`The icon can be one of ${Object.keys(ICONS).join(", ")}`);
    }
    for (const { option, domain } of Object.values(COMPANIONS)) {
      const id = config[option];
      if (id && !`${id}`.startsWith(`${domain}.`)) throw new Error(`The ${option} has to be a ${domain} entity`);
    }
    this.#leave();
    this.#config = config;
    this.icon.replaceChildren(drawing(ICONS[icon || "bulb"]));
    this.#show();
  }

  /** Home Assistant sets this with every change of anything, so most of them mean nothing here. */
  set hass(hass) {
    const before = this.#hass;
    this.#hass = hass;
    const same =
      before &&
      ["entities", "formatEntityState"].every((part) => before[part] === hass[part]) &&
      this.#watched.every((id) => before.states[id] === hass.states[id]);
    if (!same) this.#show();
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
    const one = (domain) => ({ entity: { domain, integration: "fauxled" } });
    const others = Object.values(COMPANIONS);
    return {
      schema: [
        { name: "entity", required: true, selector: one("light") },
        { name: "name", selector: { text: {} } },
        { name: "icon", selector: { select: { options: icons, mode: "dropdown" } } },
        ...others.map(({ option, domain }) => ({ name: option, selector: one(domain) })),
      ],
      computeLabel: ({ name }) => {
        const other = others.find(({ option }) => option === name);
        return other && `${other.label}, if it is not found by itself`;
      },
    };
  }

  disconnectedCallback() {
    this.#letGo();
    this.level.drop();
    this.#leave();
  }

  // --- what one sees ---

  #toggle() {
    if (isUsable(this.#hass.states[this.#config.entity])) this.#send("light.toggle");
  }

  #open() {
    if (!this.#popup) {
      this.#popup = new Popup(this.#send, (id) => this.#ask(id));
      this.shadowRoot.append(this.#popup.element);
      this.#show();
    }
    this.#away?.abort();
    this.#popup.open();
  }

  /** Closes the popup for good. */
  #leave() {
    this.#away?.abort();
    this.#popup?.close();
  }

  /**
   * Has Home Assistant open its own dialog for a bulb. The popup makes room, because in older
   * versions it would cover that dialog. It comes back when that is closed, so that one can go on
   * with the next bulb. If somebody goes on to something else, it stays closed.
   */
  #ask(id) {
    this.#leave();
    const what = { bubbles: true, composed: true, detail: { entityId: id } };
    this.dispatchEvent(new CustomEvent("hass-more-info", what));
    this.#away = new AbortController();
    const { signal } = this.#away;
    window.addEventListener("hass-more-info", () => this.#away.abort(), { signal });
    window.addEventListener("dialog-closed", (event) => this.#return(event, id), { signal });
  }

  #return({ detail }, id) {
    if (detail?.dialog !== "ha-more-info-dialog") return; // one that was opened from there
    this.#away.abort();
    this.#popup.reopen(id);
    // The browser would give the focus back to the dialog of Home Assistant, which is gone by then.
    this.#popup.element.addEventListener("close", () => this.opener.focus(), { once: true });
  }

  #show() {
    if (!this.#config || !this.#hass) return;
    const { entity, name } = this.#config;
    const { states } = this.#hass;
    const light = states[entity];
    const companions = {};
    this.#watched = [entity];
    for (const [control, { option }] of Object.entries(COMPANIONS)) {
      const id = this.#config[option] || entityOf(this.#hass, entity, control);
      companions[control] = { id, state: states[id] };
      this.#watched.push(id ?? companion(entity, control)); // one that is not there may still come
    }
    this.#watched.push(...listed(light?.attributes.members).map((member) => member.entity_id));
    const seen = {
      hass: this.#hass,
      light,
      name: name || light?.attributes.friendly_name || entity,
      status: statusOf(this.#hass, light),
      companions,
    };
    write(this.name, seen.name);
    const [state, ...more] = seen.status;
    write(this.state, state);
    write(this.more, more.join(" · "));
    mark(this.tile, "data-more", more.length > 0);
    mark(this.tile, "data-on", isOn(light));
    mark(this.icon, "aria-checked", String(isOn(light)));
    mark(this.icon, "aria-disabled", !isUsable(light) && "true");
    this.style.setProperty("--tint", tintOf(light));
    this.level.disable(!isUsable(light));
    this.level.show(percentOf(light));
    this.#popup?.show(seen);
  }
}

// --- its looks -------------------------------------------------------------------------------------

// Every colour and font comes from the theme of Home Assistant. Behind it is what it is without one.
// The sizes are those of Home Assistant's own tile and dialog, as docs/adr/0022 lists them.
//
// Themes may write 0 instead of 0px. In a sum, a browser takes that for an error, and leaves out the
// whole line. So nothing is ever added to a variable of the theme here, or taken off it.
const STYLE = `
:host {
  display: block;
  height: 100%;
  --lit: var(--state-light-active-color, var(--state-light-on-color, #ffc107));
  --on: var(--tint, var(--lit));
  --off: var(--state-inactive-color, var(--state-icon-color, #9e9e9e));
  --text: var(--primary-text-color, #212121);
  --paper: var(--primary-background-color, #fafafa);
  --faint: var(--secondary-text-color, #727272);
  --accent: var(--primary-color, #03a9f4);
  --line: var(--divider-color, rgb(0 0 0 / 12%));
  --soft: rgb(127 127 127 / 10%);
  --border: var(--ha-card-border-width, 1px);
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
  height: 100%;
  border: solid var(--ha-card-border-color, var(--line));
  border-width: var(--border);
  border-radius: var(--ha-card-border-radius, 12px);
  background: var(--ha-card-background, var(--card-background-color, #fff));
  box-shadow: var(--ha-card-box-shadow, none);
}
.tile, dialog { --color: var(--off); }
.tile[data-on], dialog[data-on] { --color: var(--on); }
.open { position: absolute; inset: 0; border-radius: inherit; }
/* It lies over the border, so that the distances below count from the rim of the card. A border of 0
   without a unit makes no margin, which comes to the same. */
.content { display: flex; flex: 1; flex-direction: column; min-width: 0; margin: calc(-1 * var(--border)); }
.row {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 10px;
  min-height: 56px;
  padding: 0 10px;
  pointer-events: none;
}
.icon {
  position: relative;
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: var(--color);
  pointer-events: auto;
  touch-action: manipulation;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
}
.icon::before, .power::before {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background: currentColor;
  content: "";
  opacity: 0.2;
}
.icon::after { position: absolute; inset: -6px; content: ""; } /* 48 pixels for a finger */
.row .text { display: grid; min-width: 0; }
.name, .state { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row .name { font-weight: var(--ha-font-weight-medium, 500); letter-spacing: 0.1px; line-height: 1.6; }
.row .state { font-size: var(--ha-font-size-s, 12px); letter-spacing: 0.4px; line-height: 1.2; }
[data-more] .first::after { content: " · "; }

.slider {
  --least: 11px; /* of the bar, so that there is room for the handle */
  --handle: 4px;
  --beside: 5px; /* the handle */
  --above: 25%;
  position: relative;
  overflow: hidden;
  height: 42px;
  border-radius: var(--corner);
  color: var(--color);
  cursor: pointer;
  direction: ltr;
  touch-action: pan-y;
}
.tile .slider { flex: none; margin: 0 12px 12px; }
.slider::before { position: absolute; inset: 0; background: currentColor; content: ""; opacity: 0.2; }
.bar {
  position: absolute;
  inset: 0 auto 0 0;
  width: calc(var(--least) + var(--at) * (100% - var(--least)));
  border-radius: 8px;
  background: currentColor;
  transition: width 180ms ease-in-out;
}
.bar::after {
  position: absolute;
  inset: var(--above) var(--beside) var(--above) auto;
  width: var(--handle);
  border-radius: 5px;
  background: #fff;
  content: "";
}
.large { --least: 26px; --handle: 10px; --beside: 8px; --above: 8px; width: 100%; height: 48px; border-radius: 24px; }
.scale::before { border-radius: inherit; background: var(--track); box-shadow: inset 0 0 0 1px var(--line); opacity: 1; }
.scale .bar { background: none; }
.scale .bar::after { box-shadow: 0 0 3px rgb(0 0 0 / 60%); }
/* Like Home Assistant's own slider for a number. A finger has more room than the line that one sees. */
.thin { height: 40px; margin: 0 8px; overflow: visible; }
.thin::before, .thin .bar { inset: 18px 0; border-radius: 2px; }
.thin::before { background: var(--text); }
.thin .bar { width: calc(var(--at) * 100%); }
.thin .bar::after {
  inset: -6px -8px auto auto;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: currentColor;
}
.thin:focus-visible { outline: none; }
.thin:focus-visible .bar::after { outline: 2px solid var(--accent); outline-offset: 2px; }
[data-held] .bar { transition: none; }
[data-empty]:not(.thin) .bar { display: none; } /* a thin one keeps its handle, at the very left */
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
header { display: flex; flex: none; align-items: center; gap: 4px; padding: 10px 12px 10px 4px; }
.title { flex: 1; min-width: 0; }
h2 {
  overflow: hidden;
  font-size: var(--ha-font-size-xl, 20px);
  font-weight: var(--ha-font-weight-medium, 500);
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.title .state, .note { color: var(--faint); }
.round, .dot {
  position: relative;
  display: grid;
  flex: none;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
}
.power { color: var(--color); }
.power::before { inset: 4px; }
.body { overflow-y: auto; overscroll-behavior: contain; padding: 8px 16px 24px; }

.panel { display: grid; justify-items: center; }
.says, .panel .note { text-align: center; }
.says { margin-bottom: 12px; font-size: var(--ha-font-size-l, 16px); font-weight: var(--ha-font-weight-medium, 500); }
.panel .note { margin-top: 12px; }
.note { font-size: var(--ha-font-size-s, 12px); }
.wheel { position: relative; width: 240px; height: 240px; cursor: pointer; touch-action: none; }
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

.dots { display: flex; align-items: center; width: max-content; margin: 24px auto; border-radius: 28px; background: var(--soft); }
.gap { width: 1px; height: 40px; margin: 0 1px; background: var(--line); }
.dot[aria-pressed="true"] svg { width: 40px; height: 40px; padding: 8px; border-radius: 50%; background: var(--text); color: var(--paper); }
.disc { position: relative; width: 28px; height: 28px; border-radius: 50%; }
.hues { background: radial-gradient(closest-side, #fff, rgb(255 255 255 / 0%)), conic-gradient(from 90deg, red, yellow, lime, aqua, blue, magenta, red); }
.whites { background: linear-gradient(#ff9d2e, #fff 50%, #a8cbff); }
.dot[aria-pressed="true"] .disc::after, .preset[aria-pressed="true"]::after {
  position: absolute;
  inset: -6px;
  border: 2px solid var(--text);
  border-radius: 50%;
  content: "";
}
.presets { display: grid; grid-template-columns: repeat(4, 40px); justify-content: center; gap: 16px; margin: 24px 0; }
.preset { position: relative; height: 40px; border-radius: 50%; background: var(--preset); box-shadow: inset 0 0 0 1px var(--line); }
.preset[aria-pressed="true"]:focus-visible { outline-offset: 8px; }

.choice, .pace, .bulbs { margin-top: 12px; border-radius: var(--corner); background: var(--soft); }
.choice { overflow: hidden; scroll-margin: 16px; }
.choose { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 48px; padding: 6px 12px; border-radius: inherit; text-align: start; }
.choose .value { overflow: hidden; margin-inline-start: auto; color: var(--faint); text-overflow: ellipsis; white-space: nowrap; }
.choose .gradient { flex: 1 1 40px; min-width: 40px; }
.pace { padding: 10px 12px 0; }
.pace p { display: flex; justify-content: space-between; gap: 12px; }
.pace .value { color: var(--faint); }
.bulbs { padding: 10px 12px 0; }
.bulb {
  --color: var(--off);
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 3fr) minmax(0, 4fr);
  align-items: center;
  gap: 4px;
  min-height: 48px;
}
.bulb[data-on] { --color: var(--own, var(--lit)); }
.bulb .icon { margin-inline-end: 6px; }
.bulb .open { inset-inline: 42px -8px; border-radius: 8px; } /* from where a finger does not hit the icon any more */
.bulb .name { display: -webkit-box; white-space: normal; overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.choose svg { transition: transform 180ms ease-in-out; }
.choose[aria-expanded="true"] svg { transform: rotate(180deg); }
.choose:focus-visible, .option:focus-visible, .bulb .open:focus-visible { outline-offset: -2px; }
.choice > .note { padding: 0 12px 10px; }
.gradient { height: 14px; border-radius: 7px; }
.list { overflow-y: auto; overscroll-behavior: contain; max-height: 320px; }
.option {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 6px 12px;
  border-radius: var(--corner);
  cursor: pointer;
}
.option .text { display: grid; flex: 1; gap: 4px; min-width: 0; }
.option svg { color: var(--accent); visibility: hidden; }
.option[aria-selected="true"] svg { visibility: visible; }
.option[aria-selected="true"] .name { font-weight: var(--ha-font-weight-medium, 500); }
.option[aria-selected="true"] .gradient { height: 28px; border-radius: 8px; }

/* A narrow tile has no room for "On" if there is more to say. Its colour says that too. */
@container (max-width: 240px) {
  [data-more] .first { position: absolute; clip-path: inset(50%); }
}
@media (hover: hover) {
  .open:hover, .option:hover, .choose:hover, .round:hover, .dot:hover { background: var(--soft); }
  .icon:hover::before { opacity: 0.35; }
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
