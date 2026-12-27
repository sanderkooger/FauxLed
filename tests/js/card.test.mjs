// What a user sees of the card and does with it, on the page that dom.mjs makes up.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, mock, test } from "node:test";

import { click, drag, every, FakeElement, fire, get, lift, look, press, read, Registry } from "./dom.mjs";
import { FauxledCard } from "../../custom_components/fauxled/www/fauxled-card.js";

const STRIP = readFileSync(new URL("strip.json", import.meta.url), "utf8");
const LIGHT = "light.shelf";
const PALETTE = "select.shelf_palette";
const DIRECTION = "select.shelf_direction";
const DIRECTIONS = { forward: "Forward", center_out: "From the center outward" };

let page;
let home;

/** Home Assistant as a card knows it: states, and services that can be called. */
class Home {
  constructor() {
    this.states = JSON.parse(STRIP);
    this.calls = [];
    this.open = []; // the calls that Home Assistant has not answered yet
    this.waits = false;
  }

  hass() {
    return {
      states: { ...this.states },
      formatEntityState: (state, value = state.state) =>
        ({ on: "On", off: "Off", unavailable: "Unavailable", ...DIRECTIONS })[value] ?? value,
      callService: (domain, service, data) => {
        this.calls.push([`${domain}.${service}`, data]);
        if (!this.waits) return Promise.resolve();
        return new Promise((resolve, reject) => {
          this.open.push({ resolve, reject });
        });
      },
    };
  }

  /** Changes the state of an entity, as an event from Home Assistant does. */
  change(entity, state, attributes = {}) {
    const before = this.states[entity];
    this.states[entity] = { state, attributes: { ...before?.attributes, ...attributes } };
  }
}

/** Puts a card on the page. */
function add(config = {}) {
  const card = new FauxledCard();
  page.append(card);
  card.setConfig({ type: "custom:fauxled-card", entity: LIGHT, ...config });
  card.hass = home.hass();
  return card;
}

/** Lets the card know of a change. */
function change(card, ...what) {
  home.change(...what);
  card.hass = home.hass();
}

/** Opens the popup and returns it. */
function opened(card) {
  click(get(card, "button", "Shelf"));
  return get(card, "dialog", "Shelf");
}

/** Lets promises that are fulfilled have their effect. */
const settled = () => new Promise((resolve) => setImmediate(resolve));

const values = (slider) => ["aria-valuemin", "aria-valuenow", "aria-valuemax"].map((name) => Number(slider.getAttribute(name)));
const says = (slider) => slider.getAttribute("aria-valuetext");
const options = (list) => every(list, "option");
const option = (list, name) => get(list, "option", name);
const chosen = (list) => options(list).filter((one) => one.getAttribute("aria-selected") === "true").map((one) => read(one).split("\n")[0]);

const chosenOption = (list) => options(list).find((one) => one.getAttribute("aria-selected") === "true");

/** Returns the lines of the first icon on a card. */
function drawing(root) {
  if (root.localName === "svg") return root.childNodes.map((path) => path.getAttribute("d")).join();
  return [root.shadowRoot, ...root.childNodes].filter(Boolean).map(drawing).find(Boolean);
}

/** Opens one of the lists in the popup. */
function list(popup, name) {
  click(get(popup, "button", name));
  return get(popup, "listbox", name);
}

beforeEach(() => {
  page = new FakeElement("body");
  document.focused = null;
  home = new Home();
  mock.timers.enable({ apis: ["setTimeout"] });
});

afterEach(() => mock.timers.reset());

// --- the configuration ---------------------------------------------------------------------------

test("a card without a light says what is missing", () => {
  const card = new FauxledCard();

  for (const config of [undefined, {}, { entity: "switch.shelf" }, { entity: 3 }]) {
    assert.throws(() => card.setConfig(config), /entity: light\.my_strip/);
  }
  assert.throws(() => card.setConfig({ entity: LIGHT, icon: "mdi:lightbulb" }), /icon.*bulb, spot, strip/);
  assert.throws(() => card.setConfig({ entity: LIGHT, palette_entity: "light.x" }), /palette_entity.*select/);
  assert.throws(() => card.setConfig({ entity: LIGHT, direction_entity: 7 }), /direction_entity.*select/);
});

test("Home Assistant may give the states before the configuration, or none at all", () => {
  const card = new FauxledCard();
  card.hass = home.hass();
  card.setConfig({ entity: LIGHT });
  assert.match(read(card), /Shelf/);

  const other = new FauxledCard();
  other.setConfig({ entity: LIGHT });
  assert.doesNotMatch(read(other), /Shelf/);
});

test("the name and the icon can be chosen", () => {
  const icons = ["bulb", "spot", "strip"].map((icon) => drawing(add({ icon })));

  assert.equal(new Set(icons).size, 3);
  assert.equal(drawing(add()), icons[0]);
  const card = add({ name: "Bookcase" });
  assert.equal(card.icon.childNodes[0].getAttribute("aria-hidden"), "true"); // the name says enough
  assert.match(read(card), /Bookcase/);
  assert.doesNotMatch(read(card), /Shelf/);
});

test("another configuration makes it a card for another strip", () => {
  const card = add();
  opened(card);
  home.change("light.desk", "off", { friendly_name: "Desk" });

  card.setConfig({ entity: "light.desk" });
  card.hass = home.hass();

  assert.match(read(card), /Desk\nOff/);
  assert.equal(look(card, "dialog", ""), undefined);
  const popup = (click(get(card, "button", "Desk")), get(card, "dialog", "Desk"));
  assert.equal(look(popup, "button", "Palette"), undefined); // there is no select.desk_palette
});

test("a change of something else in the house is not looked at", () => {
  const card = add();
  const hass = home.hass();
  card.hass = hass;
  card.style.setProperty("--tint", "as it was");

  card.hass = { ...hass, states: { ...hass.states, "sun.sun": { state: "above_horizon", attributes: {} } } };
  assert.equal(card.style.getPropertyValue("--tint"), "as it was");

  card.hass = { ...hass, formatEntityState: () => "Aan" }; // the user has chosen another language
  assert.match(read(card), /Aan/);
  assert.equal(card.style.getPropertyValue("--tint"), "");
});

// --- the tile ------------------------------------------------------------------------------------

test("the tile says what the strip does, and how bright it is", () => {
  const card = add();

  assert.equal(read(card), "Shelf\nOn\nAurora (native) · 4 s/spot"); // a narrow one leaves out "On"
  const slider = get(card, "slider", "Brightness");
  assert.deepEqual(values(slider), [0, 62, 100]);
  assert.equal(says(slider), "62 %");
  assert.equal(slider.getAttribute("tabindex"), "0");
});

test("the tile follows the strip", () => {
  const card = add();

  change(card, LIGHT, "off", { brightness: null, effect: null });

  assert.match(read(card), /^Shelf\nOff$/);
  assert.equal(says(get(card, "slider", "Brightness")), "Off");
  assert.deepEqual(values(get(card, "slider", "Brightness")), [0, 0, 100]);
});

test("a strip that is not there does no harm", () => {
  const card = add();
  for (const [state, text] of [["unavailable", "Unavailable"], ["unknown", "unknown"]]) {
    home.states = { [LIGHT]: { state, attributes: {} } };
    card.hass = home.hass();

    assert.match(read(card), new RegExp(`^light.shelf\n${text}$`));
  }
  home.states = {};
  card.hass = home.hass();
  assert.match(read(card), /^light\.shelf\nNot found$/);

  const slider = get(card, "slider", "Brightness");
  assert.equal(slider.getAttribute("aria-disabled"), "true");
  drag(slider, [20], [150]);
  lift(slider, [150]);
  press(slider, "ArrowRight");
  assert.deepEqual(home.calls, []);

  click(get(card, "button", "light.shelf"));
  const popup = get(card, "dialog", "light.shelf");
  assert.equal(get(popup, "switch", "Power").getAttribute("aria-disabled"), "true");
  click(get(popup, "switch", "Power"));
  assert.deepEqual(home.calls, []);
  for (const name of ["Color", "Color temperature"]) assert.equal(look(popup, "slider", name), undefined);
  for (const name of ["Effect", "Palette", "Direction"]) assert.equal(look(popup, "button", name), undefined);
});

test("a light that says nothing about itself can still be dimmed", () => {
  home.states = { [LIGHT]: { state: "on", attributes: {} } };
  const card = add();

  assert.match(read(card), /^light\.shelf\nOn$/);
  press(get(card, "slider", "Brightness"), "ArrowLeft");
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 99 }]]);
});

test("the icon has the colour of the light, as long as that is a colour", () => {
  const card = add();
  const tint = () => card.style.getPropertyValue("--tint"); // of the card, so that the popup has it too

  assert.equal(tint(), ""); // the theme decides
  change(card, LIGHT, "on", { color_mode: "rgb", rgb_color: [0, 0, 60], hs_color: [240, 100] });
  assert.equal(tint(), "rgb(0, 0, 255)");
  change(card, LIGHT, "on", { rgb_color: [255, 244, 229], hs_color: [35, 10] });
  assert.equal(tint(), "");
  change(card, LIGHT, "off", { rgb_color: null, hs_color: null });
  assert.equal(tint(), "");
});

// --- a slider ------------------------------------------------------------------------------------

test("a finger on the slider changes what one sees, and lifting it changes the light", () => {
  const card = add();
  const slider = get(card, "slider", "Brightness"); // 200 pixels wide

  drag(slider, [124], [100], [60], [80]);
  mock.timers.tick(5000);

  assert.equal(says(slider), "40 %");
  assert.deepEqual(home.calls, []);

  lift(slider, [80]);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 40 }]]);
  assert.equal(look(card, "dialog", ""), undefined); // it is no tap on the tile
});

test("a tap on the slider is enough", () => {
  const slider = get(add(), "slider", "Brightness");

  drag(slider, [150]);
  assert.equal(says(slider), "62 %"); // it may still become a scroll
  lift(slider, [151]);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 76 }]]);
});

test("the end of the slider switches the strip off", () => {
  const slider = get(add(), "slider", "Brightness");

  drag(slider, [100], [-40]);
  assert.equal(says(slider), "Off");
  lift(slider, [-40]);

  // Home Assistant takes a brightness of 0 for off.
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 0 }]]);
});

test("a finger that scrolls the page changes nothing", () => {
  const slider = get(add(), "slider", "Brightness");

  drag(slider, [100], [105]);
  fire(slider, "pointercancel", { pointerId: 1 });

  assert.equal(says(slider), "62 %");
  fire(slider, "pointermove", { pointerId: 1, clientX: 5, clientY: 5 });
  assert.equal(says(slider), "62 %");
  assert.deepEqual(home.calls, []);
});

test("a second finger and the other buttons of a mouse do nothing", () => {
  const slider = get(add(), "slider", "Brightness");

  fire(slider, "pointerdown", { pointerId: 1, button: 2, clientX: 10, clientY: 0 });
  fire(slider, "pointerup", { pointerId: 1, button: 2, clientX: 10, clientY: 0 });
  assert.deepEqual(home.calls, []);

  drag(slider, [100], [80]);
  fire(slider, "pointerdown", { pointerId: 2, button: 0, clientX: 190, clientY: 0 });
  fire(slider, "pointermove", { pointerId: 2, clientX: 10, clientY: 0 });
  assert.equal(says(slider), "40 %");
});

test("the slider works with the keyboard", () => {
  const slider = get(add(), "slider", "Brightness");

  // A key that is held down repeats itself. The light changes when it is let go.
  for (let i = 0; i < 5; i += 1) assert.ok(fire(slider, "keydown", { key: "ArrowRight" }).prevented);
  assert.equal(says(slider), "67 %");
  assert.deepEqual(home.calls, []);
  fire(slider, "keyup", { key: "ArrowRight" });
  assert.deepEqual(home.calls.splice(0), [["light.turn_on", { entity_id: LIGHT, brightness_pct: 67 }]]);

  // If the focus goes elsewhere meanwhile, nobody hears that the key is let go.
  slider.focus();
  fire(slider, "keydown", { key: "ArrowRight" });
  get(page, "button", "Shelf").focus();
  assert.equal(home.calls.length, 1);
});

test("every key of a slider has its own step", async () => {
  const slider = get(add(), "slider", "Brightness");

  const steps = { ArrowUp: 63, ArrowDown: 61, ArrowLeft: 61, PageUp: 72, PageDown: 52, Home: 0, End: 100 };
  for (const [key, percent] of Object.entries(steps)) {
    press(slider, key);
    assert.deepEqual(home.calls.splice(0), [["light.turn_on", { entity_id: LIGHT, brightness_pct: percent }]], key);
    await settled();
  }

  for (const key of ["Tab", "a", "Escape"]) {
    assert.ok(!fire(slider, "keydown", { key }).prevented, key);
    fire(slider, "keyup", { key });
  }
  assert.ok(!fire(slider, "keydown", { key: "ArrowLeft", altKey: true }).prevented); // the browser goes back
  fire(slider, "keyup", { key: "ArrowLeft", altKey: true });
  assert.deepEqual(home.calls, []);
});

test("a slider stops at both ends", () => {
  const slider = get(add(), "slider", "Brightness");

  press(slider, "End", "ArrowRight");
  assert.deepEqual(values(slider), [0, 100, 100]);
  press(slider, "ArrowLeft", "PageUp");
  assert.deepEqual(values(slider), [0, 100, 100]);
  press(slider, "Home", "PageDown");
  assert.deepEqual(values(slider), [0, 0, 100]);
});

test("a slider still works if its card was moved while a finger was on it", () => {
  const card = add();
  const slider = get(card, "slider", "Brightness");
  drag(slider, [100], [80]);

  card.remove();
  card.disconnectedCallback();
  page.append(card);

  assert.equal(says(slider), "62 %");
  assert.deepEqual(home.calls, []);
  drag(slider, [40]);
  lift(slider, [40]);
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 20 }]]);
});

test("the slider waits for Home Assistant before it follows the light again", async () => {
  home.waits = true;
  const card = add();
  const slider = get(card, "slider", "Brightness");

  drag(slider, [100], [80]);
  change(card, LIGHT, "on", { brightness: 200 }); // somebody else, while the finger is down
  assert.equal(says(slider), "40 %");
  lift(slider, [80]);
  card.hass = home.hass();
  assert.equal(says(slider), "40 %"); // no jump back while the call is on its way

  change(card, LIGHT, "on", { brightness: 102 });
  home.open.pop().resolve();
  await settled();
  assert.equal(says(slider), "40 %");
  change(card, LIGHT, "on", { brightness: 255 });
  assert.equal(says(slider), "100 %");
});

test("the slider goes back if Home Assistant refuses", async () => {
  home.waits = true;
  const slider = get(add(), "slider", "Brightness");

  drag(slider, [100], [80]);
  lift(slider, [80]);
  home.open.pop().reject(new Error("no such luck"));
  await settled();

  assert.equal(says(slider), "62 %");
});

// --- the popup -----------------------------------------------------------------------------------

test("a tap on the tile opens the popup, and it can be closed again", () => {
  const card = add();
  const tile = get(card, "button", "Shelf");
  assert.equal(tile.getAttribute("aria-haspopup"), "dialog");
  assert.equal(look(card, "dialog", ""), undefined);

  const popup = opened(card);
  assert.match(read(popup), /Shelf\nOn · Aurora \(native\) · 4 s\/spot/);
  click(get(popup, "button", "Close"));
  assert.equal(look(card, "dialog", ""), undefined);

  opened(card);
  const [between, beside] = [100, 500].map((clientX) => ({ clientX, clientY: 100 }));
  for (const [down, up] of [[between, between], [between, beside], [beside, between]]) {
    fire(popup, "pointerdown", down); // a finger that goes from a control to beside the popup
    fire(popup, "click", up);
    assert.ok(look(card, "dialog", "Shelf"));
  }
  fire(popup, "pointerdown", beside);
  fire(popup, "click", beside);
  assert.equal(look(card, "dialog", ""), undefined);
});

test("a popup does not outlive its card", () => {
  const card = add();
  const popup = opened(card);
  drag(get(popup, "slider", "Color temperature"), [100], [80]);

  card.remove();
  card.disconnectedCallback();
  mock.timers.tick(5000);

  assert.equal(popup.open, false);
  assert.deepEqual(home.calls, []);
});

test("what happens in the popup is no business of the dashboard behind it", () => {
  const card = add();
  const popup = opened(card);

  // Home Assistant has shortcuts for single letters, and dashboards listen to fingers.
  for (const type of ["keydown", "keyup", "pointerdown", "touchstart", "wheel", "contextmenu"]) {
    assert.equal(fire(get(popup, "button", "Close"), type, { key: "e" }).passed, false, type);
  }
  assert.equal(click(get(popup, "switch", "Power")).passed, false);
});

test("the power switch", () => {
  const card = add();
  const popup = opened(card);
  const power = get(popup, "switch", "Power");

  assert.equal(power.getAttribute("aria-checked"), "true");
  click(power);
  change(card, LIGHT, "off");
  assert.equal(power.getAttribute("aria-checked"), "false");
  click(power);

  assert.deepEqual(home.calls, [
    ["light.turn_off", { entity_id: LIGHT }],
    ["light.turn_on", { entity_id: LIGHT }],
  ]);
});

test("a call that fails is not an error of the card", async () => {
  home.waits = true;
  const popup = opened(add());

  click(get(popup, "switch", "Power"));
  home.open.pop().reject(new Error("Home Assistant has already told the user"));

  await settled(); // an unhandled rejection would fail this test
});

test("the brightness is in the popup too", () => {
  const card = add();
  const popup = opened(card);
  const slider = get(popup, "slider", "Brightness");

  assert.equal(says(slider), "62 %");
  drag(slider, [100], [20]);
  lift(slider, [20]);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, brightness_pct: 10 }]]);
});

// --- the colour ----------------------------------------------------------------------------------

test("the wheel shows the colour of the strip", () => {
  const card = add();
  const wheel = get(opened(card), "slider", "Color");

  assert.equal(says(wheel), "Hue 38°, saturation 100 %"); // an effect without this colour keeps it
  change(card, LIGHT, "on", { color_mode: "rgb", rgb_color: [128, 128, 255], hs_color: [240, 49.8] });
  assert.equal(says(wheel), "Hue 240°, saturation 50 %");
  assert.deepEqual(values(wheel), [0, 240, 360]);
  assert.equal(wheel.style.getPropertyValue("--picked"), "rgb(128, 128, 255)");
});

test("a finger on the wheel sends two colours a second at most, and the last one in any case", () => {
  const popup = opened(add());
  const wheel = get(popup, "slider", "Color").parentNode; // 200 by 200 pixels
  const colors = () => home.calls.splice(0).map(([action, data]) => [action, data.hs_color]);

  drag(wheel, [100, 100], [200, 100], [150, 100]);
  assert.deepEqual(colors(), []);
  mock.timers.tick(499);
  assert.deepEqual(colors(), []);
  mock.timers.tick(1);
  assert.deepEqual(colors(), [["light.turn_on", [0, 50]]]); // the newest one
  mock.timers.tick(5000);
  assert.deepEqual(colors(), []); // a finger that rests sends nothing

  let sent = 0;
  for (let ms = 0; ms < 3000; ms += 50) {
    const [x, y] = [Math.cos(ms / 1000), Math.sin(ms / 1000)]; // round the edge
    fire(wheel, "pointermove", { pointerId: 1, clientX: 100 + 100 * x, clientY: 100 + 100 * y });
    mock.timers.tick(50);
    sent += colors().length;
  }
  assert.equal(sent, 6);

  fire(wheel, "pointermove", { pointerId: 1, clientX: 100, clientY: 200 });
  lift(wheel, [100, 200]);
  assert.deepEqual(colors(), [["light.turn_on", [90, 100]]]);
  mock.timers.tick(5000);
  assert.deepEqual(colors(), []);
});

test("a short touch of the wheel is one call", () => {
  const popup = opened(add());
  const wheel = get(popup, "slider", "Color").parentNode;

  drag(wheel, [100, 100], [60, 100], [0, 100]);
  mock.timers.tick(300);
  lift(wheel, [0, 100]);
  mock.timers.tick(5000);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, hs_color: [180, 100] }]]);
});

test("the wheel works with the keyboard", async () => {
  const card = add();
  change(card, LIGHT, "on", { hs_color: [2, 50], rgb_color: [255, 132, 128], color_mode: "rgb" });
  const wheel = get(opened(card), "slider", "Color");

  const steps = {
    ArrowRight: [7, 50],
    ArrowLeft: [357, 50],
    ArrowUp: [2, 55],
    ArrowDown: [2, 45],
    PageUp: [32, 50],
    PageDown: [332, 50],
    Home: [2, 0],
    End: [2, 100],
  };
  for (const [key, color] of Object.entries(steps)) {
    press(wheel, key);
    assert.deepEqual(home.calls.splice(0), [["light.turn_on", { entity_id: LIGHT, hs_color: color }]], key);
    await settled();
  }
});

test("the popup says when the effect does not use the colour", () => {
  const card = add();
  const popup = opened(card);
  const note = "Aurora (native) does not use this color";

  assert.ok(read(popup).includes(note));
  change(card, LIGHT, "on", { color_mode: "rgb", effect: "L-Aurora" });
  assert.ok(!read(popup).includes("does not use this color"));
  change(card, LIGHT, "off", { color_mode: null, effect: null });
  assert.ok(!read(popup).includes("does not use this color"));
});

test("lights without colours have no wheel, and lights without whites no temperature", () => {
  const card = add();
  const popup = opened(card);

  change(card, LIGHT, "on", { supported_color_modes: ["color_temp"] });
  assert.equal(look(popup, "slider", "Color wheel"), undefined);
  assert.ok(look(popup, "slider", "Color temperature"));
  for (const modes of [["rgb"], ["hs"], ["xy"], ["rgbw"], ["rgbww"]]) {
    change(card, LIGHT, "on", { supported_color_modes: modes });
    assert.ok(look(popup, "slider", "Color wheel"), modes[0]);
    assert.equal(look(popup, "slider", "Color temperature"), undefined);
  }
  change(card, LIGHT, "on", { supported_color_modes: ["brightness"] });
  assert.equal(look(popup, "slider", "Color"), undefined);
});

// --- the colour temperature ----------------------------------------------------------------------

test("the temperature goes from the warmest to the coolest white of the lights", () => {
  const card = add();
  const slider = get(opened(card), "slider", "Color temperature");

  assert.equal(says(slider), "Not in use"); // the strip shows an effect
  change(card, LIGHT, "on", { color_mode: "color_temp", color_temp_kelvin: 2700, effect: "Solid" });

  assert.deepEqual(values(slider), [1801, 2700, 6535]);
  assert.equal(says(slider), "2700 K");
  assert.match(slider.style.getPropertyValue("--track"), /^linear-gradient\(to right, rgb\(255, 126, 0\) 0%/);
});

test("a finger on the temperature sends kelvins, at the pace of the wheel", () => {
  const slider = get(opened(add()), "slider", "Color temperature");

  drag(slider, [0], [100]);
  mock.timers.tick(500);
  assert.deepEqual(home.calls.splice(0), [["light.turn_on", { entity_id: LIGHT, color_temp_kelvin: 4168 }]]);
  lift(slider, [200]);
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, color_temp_kelvin: 6535 }]]);
});

test("the temperature works with the keyboard", () => {
  const card = add();
  change(card, LIGHT, "on", { color_mode: "color_temp", color_temp_kelvin: 2700 });
  const slider = get(opened(card), "slider", "Color temperature");

  press(slider, "ArrowRight");
  press(slider, "PageUp");
  press(slider, "Home");

  const kelvins = home.calls.map(([, data]) => data.color_temp_kelvin);
  assert.deepEqual(kelvins, [2750, 3250, 1801]);
});

// --- effects -------------------------------------------------------------------------------------

test("the list of effects is there when one asks for it", () => {
  const popup = opened(add());
  const button = get(popup, "button", "Effect");

  assert.equal(button.getAttribute("aria-expanded"), "false");
  assert.match(read(button), /Effect\nAurora \(native\)/);
  assert.equal(look(popup, "listbox", "Effect"), undefined);

  const effects = list(popup, "Effect");
  assert.equal(button.getAttribute("aria-expanded"), "true");
  assert.equal(button.getAttribute("aria-controls"), effects.getAttribute("id"));
  assert.deepEqual(
    options(effects).map((one) => read(one).split("\n")[0]),
    ["Solid", "Aurora (native)", "Duet", "Runner", "Swell", "Tide", "L-Aurora", "L-Rainbow"],
  );
  assert.deepEqual(chosen(effects), ["Aurora (native)"]);
  assert.equal(document.focused, option(effects, "Aurora (native)")); // so it is in view

  click(button);
  assert.equal(look(popup, "listbox", "Effect"), undefined);
});

test("only one list is open at a time", () => {
  const popup = opened(add());

  list(popup, "Effect");
  list(popup, "Palette");

  assert.equal(look(popup, "listbox", "Effect"), undefined);
  assert.equal(get(popup, "button", "Effect").getAttribute("aria-expanded"), "false");
});

test("a tap on an effect starts it", () => {
  const card = add();
  const effects = list(opened(card), "Effect");

  click(option(effects, "L-Rainbow"));
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, effect: "L-Rainbow" }]]);

  change(card, LIGHT, "on", { effect: "L-Rainbow" });
  assert.deepEqual(chosen(effects), ["L-Rainbow"]); // the list stays open, to try another one
  change(card, LIGHT, "off", { effect: null });
  assert.deepEqual(chosen(effects), []);
});

test("an effect that does not suit the lights is dimmed, says why and does nothing", () => {
  const effects = list(opened(add()), "Effect");
  const duet = option(effects, "Duet");

  assert.equal(duet.getAttribute("aria-disabled"), "true");
  assert.equal(read(duet), "Duet\nDuet is for at most 8 lights, and this strip has 9");
  assert.equal(duet.getAttribute("title"), "Duet is for at most 8 lights, and this strip has 9");
  assert.equal(option(effects, "Runner").getAttribute("title"), null);
  assert.equal(option(effects, "Runner").getAttribute("aria-disabled"), null);
  click(duet);
  press(duet, "Enter");
  assert.deepEqual(home.calls, []);
});

test("the list follows the strip", () => {
  const card = add();
  const effects = list(opened(card), "Effect");

  change(card, LIGHT, "on", { effect_list: ["Solid", "Duet", "Nova"], unsuitable_effects: [] });

  assert.deepEqual(options(effects).map(read), ["Solid", "Duet", "Nova"]);
  assert.equal(option(effects, "Duet").getAttribute("aria-disabled"), null);
});

test("a list works with the keyboard", () => {
  const popup = opened(add());
  const effects = list(popup, "Effect");
  const at = () => read(document.focused).split("\n")[0];
  const key = (name) => (press(document.focused, name), at());

  assert.equal(key("ArrowDown"), "Duet"); // also one that cannot be chosen, to hear why
  assert.equal(key("ArrowDown"), "Runner");
  assert.equal(key("ArrowUp"), "Duet");
  assert.equal(key("End"), "L-Rainbow");
  assert.equal(key("ArrowDown"), "L-Rainbow");
  assert.equal(key("Home"), "Solid");
  assert.equal(key("ArrowUp"), "Solid");
  assert.equal(document.focused.getAttribute("tabindex"), "0"); // the only one that Tab goes to
  assert.equal(options(effects).filter((one) => one.getAttribute("tabindex") === "0").length, 1);

  assert.deepEqual(home.calls, []); // the focus alone changes nothing
  key("ArrowDown");
  key("Enter");
  key("End");
  key(" ");
  assert.deepEqual(home.calls.map(([, data]) => data.effect), ["Aurora (native)", "L-Rainbow"]);
});

test("letters go to the effect that begins with them", () => {
  const effects = list(opened(add()), "Effect");
  const type = (letters) => (press(document.focused, ...letters), read(document.focused).split("\n")[0]);

  assert.equal(type("s"), "Solid");
  assert.equal(type("w"), "Swell"); // "sw", since both came at once
  mock.timers.tick(1000);
  assert.equal(type("r"), "Runner");
  mock.timers.tick(1000);
  assert.equal(type("ra"), "L-Rainbow"); // nobody types the prefix
  mock.timers.tick(1000);
  assert.equal(type("l-a"), "L-Aurora");
  mock.timers.tick(1000);
  assert.equal(type("xyz"), "L-Aurora");
  assert.equal(options(effects).length, 8);
});

test("a key that means nothing to a control still does what it always does", () => {
  const popup = opened(add());
  const controls = ["Brightness", "Color wheel", "Color temperature"].map((name) => get(popup, "slider", name));
  controls.push(chosenOption(list(popup, "Effect")));

  for (const control of controls) {
    for (const key of ["Tab", "Escape", "F5"]) {
      const event = fire(control, "keydown", { key });
      assert.equal(event.prevented, false, `${key} on ${control.getAttribute("aria-label")}`);
    }
  }
  assert.deepEqual(home.calls, []);
});

test("lights without effects have no list of them", () => {
  const card = add();
  const popup = opened(card);

  change(card, LIGHT, "on", { effect_list: null, effect: null });

  assert.equal(look(popup, "button", "Effect"), undefined);
});

// --- palettes ------------------------------------------------------------------------------------

/** Returns the gradients that can be seen somewhere. */
function strips(root) {
  return [root, ...root.childNodes.flatMap(function below(node) {
    return [node, ...node.childNodes.flatMap(below)];
  })].filter((node) => String(node.style.background ?? "").startsWith("linear-gradient") && !node.hidden);
}

test("every palette shows its colours", () => {
  const card = add();
  const popup = opened(card);
  const palettes = list(popup, "Palette");

  assert.deepEqual(
    options(palettes).map((one) => read(one).split("\n")[0]),
    ["Default", "* Random Cycle", "* Color 1", "* Colors 1&2", "* Color Gradient", "* Colors Only", "Party", "Sunset"],
  );
  const [sunset] = strips(option(palettes, "Sunset"));
  assert.match(sunset.style.background, /rgb\(181, 0, 0\) 0%, rgb\(218, 85, 0\) 8\.6%/);
  assert.deepEqual(strips(option(palettes, "Default")), []);
  assert.equal(read(option(palettes, "Default")), "Default\nEvery effect has its own");
  assert.equal(read(option(palettes, "* Random Cycle")), "* Random Cycle\nRandom colors that keep changing");
});

test("a palette of the strip's own colours changes with them", () => {
  const card = add();
  const palettes = list(opened(card), "Palette");
  const shows = () => strips(option(palettes, "* Color 1"))[0].style.background;

  assert.match(shows(), /rgb\(255, 160, 0\) 0%/);
  change(card, LIGHT, "on", { colors: [[1, 2, 3], [0, 0, 0], [0, 0, 0]] });
  assert.match(shows(), /rgb\(1, 2, 3\) 0%/);
});

test("the palette that is on is shown large", () => {
  const card = add();
  const popup = opened(card);
  const button = get(popup, "button", "Palette");
  assert.match(read(button), /Palette\nDefault/);
  assert.deepEqual(strips(button), []);

  change(card, PALETTE, "Sunset");

  assert.match(read(button), /Palette\nSunset/);
  assert.match(strips(button)[0].style.background, /rgb\(181, 0, 0\) 0%/);
  assert.deepEqual(chosen(list(popup, "Palette")), ["Sunset"]);
});

test("a tap on a palette gives it to the strip", () => {
  const palettes = list(opened(add()), "Palette");

  click(option(palettes, "Party"));

  assert.deepEqual(home.calls, [["select.select_option", { entity_id: PALETTE, option: "Party" }]]);
});

test("the popup says when the effect does not use the palette", () => {
  const card = add();
  const popup = opened(card);
  assert.ok(!read(popup).includes("does not use the palette"));

  change(card, LIGHT, "on", { effect: "Solid", controls: { color1: "Fx" } });
  assert.ok(read(popup).includes("Solid does not use the palette"));
  change(card, LIGHT, "on", { controls: undefined }); // then nobody knows
  assert.ok(!read(popup).includes("does not use the palette"));
});

test("the palettes can be those of an entity with another name", () => {
  home.states["select.colours"] = home.states[PALETTE];
  delete home.states[PALETTE];
  assert.equal(look(opened(add()), "button", "Palette"), undefined);

  const palettes = list(opened(add({ palette_entity: "select.colours" })), "Palette");
  click(option(palettes, "Party"));

  assert.deepEqual(home.calls, [["select.select_option", { entity_id: "select.colours", option: "Party" }]]);
});

// --- the direction -------------------------------------------------------------------------------

test("the direction is there if the effect has one", () => {
  const card = add();
  const popup = opened(card);
  assert.match(read(get(popup, "button", "Direction")), /Direction\nForward/);

  const directions = list(popup, "Direction");
  assert.deepEqual(chosen(directions), ["Forward"]);
  click(option(directions, "From the center outward"));
  assert.deepEqual(home.calls, [["select.select_option", { entity_id: DIRECTION, option: "center_out" }]]);

  change(card, LIGHT, "on", { controls: { palette: "Its colors" } });
  assert.equal(look(popup, "button", "Direction"), undefined);
  change(card, LIGHT, "on", { controls: undefined }); // then nobody knows
  assert.ok(look(popup, "button", "Direction"));
  change(card, DIRECTION, "unavailable");
  assert.equal(look(popup, "button", "Direction"), undefined);
});

test("the direction can be that of an entity with another name", () => {
  home.states["select.way"] = home.states[DIRECTION];
  delete home.states[DIRECTION];

  const directions = list(opened(add({ direction_entity: "select.way" })), "Direction");
  click(option(directions, "From the center outward"));

  assert.deepEqual(home.calls, [["select.select_option", { entity_id: "select.way", option: "center_out" }]]);
});

// --- what Home Assistant asks of a card ----------------------------------------------------------

test("the card is known to Home Assistant, once", async () => {
  assert.equal(customElements.get("fauxled-card"), FauxledCard);
  const [card, ...others] = globalThis.customCards;
  assert.deepEqual(others, []);
  assert.deepEqual([card.type, card.name, card.preview], ["fauxled-card", "FauxLed", true]);
  assert.match(card.documentationURL, /guide\.md#the-fauxled-card$/);

  // The same file under another address, such as one that somebody has added by hand.
  await import("../../custom_components/fauxled/www/fauxled-card.js?again");
  assert.equal(customElements.get("fauxled-card"), FauxledCard);
  assert.equal(globalThis.customCards.length, 1);
});

test("a Home Assistant that starts after the card still finds it", async () => {
  // Up to 2026.10, a page loads this file and its own script at the same time. The script then puts
  // another registry in the place of the browser's, and defines its own elements in both.
  const { customElements: before } = globalThis;
  const [browser, other] = [new Registry(), new Registry()];
  globalThis.customElements = browser;
  await import("../../custom_components/fauxled/www/fauxled-card.js?early");
  const card = browser.get("fauxled-card");
  assert.equal(card.name, "FauxledCard");

  globalThis.customElements = other;
  await settled();
  assert.equal(other.get("fauxled-card"), undefined);
  other.define("home-assistant", class {});
  browser.define("home-assistant", class {});
  await settled();

  assert.equal(other.get("fauxled-card"), card);
  globalThis.customElements = before;
});

test("the card takes the place of a tile with a slider", () => {
  const card = add();

  assert.equal(card.getCardSize(), 2);
  assert.deepEqual(card.getGridOptions(), { columns: 6, rows: 2, min_columns: 6, min_rows: 2 });
});

test("the card picker shows the first strip there is", () => {
  const lamp = { "light.desk": { state: "on", attributes: { friendly_name: "Desk" } } };

  assert.deepEqual(FauxledCard.getStubConfig({ states: { ...lamp, ...home.states } }), { entity: LIGHT });
  assert.deepEqual(FauxledCard.getStubConfig({ states: lamp }), { entity: "" });
});

test("the examples in the guide work, and it describes every option", () => {
  const guide = readFileSync(new URL("../../docs/guide.md", import.meta.url), "utf8");
  const section = guide.split("\n## ").find((part) => part.startsWith("The FauxLed card\n"));
  const examples = [...section.matchAll(/```yaml\n(type: custom:fauxled-card\n[^`]*)```/g)];
  const described = [...section.matchAll(/^\| `(\w+)` \|/gm)].map(([, option]) => option);

  assert.ok(examples.length);
  for (const [, example] of examples) {
    const config = Object.fromEntries(example.trim().split("\n").map((line) => line.split(": ")));
    assert.match(read(add(config)), new RegExp(config.name ?? "Shelf"));
    for (const option of Object.keys(config)) assert.ok(option === "type" || described.includes(option), option);
  }
  for (const { name } of FauxledCard.getConfigForm().schema) assert.ok(described.includes(name), name);
});

test("everything that can be configured is in the visual editor", () => {
  const { schema, computeLabel } = FauxledCard.getConfigForm();

  assert.deepEqual(schema.map((field) => field.name), ["entity", "name", "icon", "palette_entity", "direction_entity"]);
  assert.deepEqual(schema[0], { name: "entity", required: true, selector: { entity: { domain: "light", integration: "fauxled" } } });
  assert.deepEqual(schema[2].selector.select.options.map((icon) => icon.value), ["bulb", "spot", "strip"]);
  assert.equal(computeLabel({ name: "palette_entity" }), "Palette, if it is not found by itself");
  assert.equal(computeLabel({ name: "entity" }), undefined); // Home Assistant has a label for it
});
