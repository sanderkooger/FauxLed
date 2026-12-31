// What a user sees of the card and does with it, on the page that dom.mjs makes up.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, mock, test } from "node:test";

import { measure, rulesOf } from "./css.mjs";
import { click, drag, enter, every, FakeElement, fire, get, lift, look, press, read, Registry } from "./dom.mjs";
import { FauxledCard, presetsOf } from "../../custom_components/fauxled/www/fauxled-card.js";

const STRIP = readFileSync(new URL("strip.json", import.meta.url), "utf8");
const LIGHT = "light.shelf";
const PALETTE = "select.shelf_palette";
const DIRECTION = "select.shelf_direction";
const SECONDS = "number.shelf_seconds_per_spot";
const DIRECTIONS = { forward: "Forward", center_out: "From the center outward" };

let page; // where the cards are: inside of Home Assistant's own element
let home;

/** Home Assistant as a card knows it: states, and services that can be called. */
class Home {
  constructor() {
    this.states = JSON.parse(STRIP);
    this.calls = [];
    this.open = []; // the calls that Home Assistant has not answered yet
    this.waits = false;
    this.asked = []; // the entities whose own dialogs the card has asked for
    this.entities = undefined; // the registry
  }

  hass() {
    return {
      states: { ...this.states },
      entities: this.entities,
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

/** Taps one of the dots in the popup, and returns the control that it shows. */
function turn(popup, name) {
  click(get(popup, "button", name));
  return get(popup, "slider", name);
}

/** Returns how large the letters of a text are, and how high a line of it. */
function text(css, selector) {
  const [size] = measure(css)(selector, "font-size");
  return [size, Number((size * rulesOf(css)[selector]["line-height"]).toFixed(1))];
}

/** Returns what is below the title of the popup, which one can scroll. */
const body = (popup) => popup.childNodes.find((one) => one.getAttribute("class") === "body");

/** Lets promises that are fulfilled have their effect. */
const settled = () => new Promise((resolve) => setImmediate(resolve));

const values = (slider) => ["aria-valuemin", "aria-valuenow", "aria-valuemax"].map((name) => Number(slider.getAttribute(name)));
const says = (slider) => slider.getAttribute("aria-valuetext");
const labels = (elements) => elements.map((element) => element.getAttribute("aria-label"));
const pressed = (group) => labels(every(group, "button").filter((one) => one.getAttribute("aria-pressed") === "true"));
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
  globalThis.window = new FakeElement("window");
  const [body, app] = ["body", "home-assistant"].map((name) => new FakeElement(name));
  body.append(app);
  page = app.attachShadow();
  document.focused = null;
  home = new Home();
  // It listens to this on its own element and nowhere else, so an event has to come as far as that.
  app.addEventListener("hass-more-info", ({ detail }) => home.asked.push(detail.entityId));
  mock.timers.enable({ apis: ["setTimeout"] });
});

afterEach(() => mock.timers.reset());

// --- the page itself -----------------------------------------------------------------------------

test("a test that compares two elements and fails says so briefly", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");

  // Node prints both with all that is in them. With all around them too, that would take minutes.
  assert.throws(() => assert.equal(icon, new FakeElement("button")), ({ message }) => message.length < 10_000);

  // Nor may the popup have the picture of its wheel. Those 230,400 numbers would fill the memory.
  const [canvas] = turn(opened(card), "Color").parentNode.childNodes;
  assert.deepEqual([canvas.localName, Object.keys(canvas)], ["canvas", Object.keys(new FakeElement())]);
});

// --- the configuration ---------------------------------------------------------------------------

test("a card without a light says what is missing", () => {
  const card = new FauxledCard();

  for (const config of [undefined, {}, { entity: "switch.shelf" }, { entity: 3 }]) {
    assert.throws(() => card.setConfig(config), /entity: light\.my_strip/);
  }
  assert.throws(() => card.setConfig({ entity: LIGHT, icon: "mdi:lightbulb" }), /icon.*bulb, spot, strip/);
  assert.throws(() => card.setConfig({ entity: LIGHT, palette_entity: "light.x" }), /palette_entity.*select/);
  assert.throws(() => card.setConfig({ entity: LIGHT, direction_entity: 7 }), /direction_entity.*select/);
  assert.throws(() => card.setConfig({ entity: LIGHT, seconds_entity: "select.x" }), /seconds_entity.*number/);
});

test("a card that still names an entity for the speed goes on without it", () => {
  const popup = opened(add({ speed_entity: "number.shelf_effect_speed" }));

  assert.match(read(popup), /Effect\nAurora \(native\)\nSeconds per spot\n4 s\nPalette\n/);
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
  const { [LIGHT]: light } = home.states;
  for (const states of [home.states, { [LIGHT]: light }]) { // also if the strip has no other entities
    home.states = states;
    const card = add();
    const hass = home.hass();
    card.hass = hass;
    card.style.setProperty("--tint", "as it was");

    card.hass = { ...hass, states: { ...hass.states, "sun.sun": { state: "above_horizon", attributes: {} } } };
    assert.equal(card.style.getPropertyValue("--tint"), "as it was");

    card.hass = { ...hass, formatEntityState: () => "Aan" }; // the user has chosen another language
    assert.match(read(card), /Aan/);
    assert.equal(card.style.getPropertyValue("--tint"), "");
  }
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
  const icon = get(card, "switch", "light.shelf");
  assert.equal(icon.getAttribute("aria-disabled"), "true");
  click(icon);
  assert.deepEqual(home.calls, []);

  drag(icon, [20, 20]);
  mock.timers.tick(500); // a long press opens the popup all the same, as a tap on the tile does
  lift(icon, [20, 20]);
  const popup = get(card, "dialog", "light.shelf");
  for (const power of [get(popup, "switch", "Power"), get(popup, "button", "Toggle")]) {
    assert.equal(power.getAttribute("aria-disabled"), "true");
    click(power);
  }
  assert.deepEqual(home.calls, []);
  assert.deepEqual(labels(every(popup, "slider")), ["Brightness"]);
  assert.equal(get(popup, "slider", "Brightness").getAttribute("aria-disabled"), "true");
  for (const name of ["Color", "Color temperature", "Effect", "Palette", "Direction"]) {
    assert.equal(look(popup, "button", name), undefined, name);
  }
  assert.equal(look(popup, "group", "Preset colors"), undefined);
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

test("the tile has the measures of Home Assistant's own, whatever border the theme gives it", () => {
  const css = add().shadowRoot.childNodes[0].textContent;

  // Some themes write 0 and not 0px, and then a sum with it is an error.
  for (const border of ["1px", "0px", "0", "3px"]) {
    const size = measure(css, { "--ha-card-border-width": border });
    const outside = size(".content", "margin").map((margin) => margin + size(".tile", "border-width")[0]);
    assert.deepEqual(outside, [0, 0, 0, 0], border); // so all of these begin at the rim of the card
    assert.deepEqual(size(".row", "padding"), [0, 10, 0, 10], border);
    assert.deepEqual(size(".tile .slider", "margin"), [0, 12, 12, 12], border);
  }

  // The numbers are in docs/adr/0022.
  const size = (...what) => measure(css)(...what)[0];
  const rules = rulesOf(css);
  assert.deepEqual([size(".icon", "width"), size("svg", "width"), size(".row", "gap")], [36, 24, 10]);
  assert.equal(size(".icon::after", "inset"), -6); // where a finger still hits it
  assert.deepEqual([text(css, ".row .state"), rules[".row .state"].color], [[12, 14.4], undefined]);
  assert.deepEqual([size(":host", "font-size"), rules[".row .name"]["line-height"]], [14, "1.6"]);
  assert.equal(size(".row", "min-height") + size(".slider", "height") + 12, 110); // and so high is the card
  assert.deepEqual([size(".slider", "height"), size(".slider", "border-radius")], [42, 12]);
  for (const faint of [".icon::before", ".slider::before"]) {
    assert.deepEqual([rules[faint].background, rules[faint].opacity], ["currentColor", "0.2"]);
  }
  // The bar has a white handle at its end, and room for it even if it is as short as can be.
  const handle = rules[".bar::after"];
  assert.deepEqual([handle.inset, handle.background], ["var(--above) var(--beside) var(--above) auto", "#fff"]);
  const [high, beside] = [42 - 2 * size(".slider", "--above", 42), size(".slider", "--beside")];
  assert.deepEqual([size(".bar::after", "width"), high, beside], [4, 21, 5]);
  assert.equal(size(".bar", "border-radius"), 8);
  const long = (at) => measure(css, { "--at": at })(".bar", "width", 366)[0];
  assert.deepEqual([long("0"), long("1")], [11, 366]);
});

test("the popup has the measures of Home Assistant's dialog, with the slider on its side", () => {
  const css = add().shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);
  const size = (...what) => measure(css)(...what)[0];
  const [above, , below] = measure(css)("header", "padding");

  // The numbers are in docs/adr/0022.
  assert.equal(above + size(".round", "height") + below, 68);
  assert.deepEqual(text(css, "h2"), [20, 24]);
  assert.deepEqual([rules[".large"].width, size(".large", "height"), size(".large", "border-radius")], ["100%", 48, 24]);
  assert.deepEqual([size(".large", "--handle"), 48 - 2 * size(".large", "--above")], [10, 32]);
  assert.deepEqual([size(".wheel", "width"), size(".wheel", "height")], [240, 240]);
  assert.deepEqual([size(".dot", "width"), size(".dots", "border-radius"), size(".disc", "width")], [48, 28, 28]);
  const chosen = '.dot[aria-pressed="true"]';
  assert.deepEqual([size(`${chosen} svg`, "width"), 28 - 2 * size(`${chosen} .disc::after`, "inset")], [40, 40]);
  assert.equal(rules[".presets"]["grid-template-columns"], "repeat(4, 40px)");
  assert.deepEqual([size(".preset", "height"), size(".presets", "gap")], [40, 16]);
  assert.deepEqual([size(".choose", "min-height"), size(".choice", "border-radius")], [48, 12]);
});

// --- its icon, which is the power button ---------------------------------------------------------

test("a short press of the icon switches the strip on or off, once", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");
  assert.equal(icon.getAttribute("aria-checked"), "true");

  drag(icon, [20, 20]);
  mock.timers.tick(499);
  lift(icon, [20, 20]);
  mock.timers.tick(5000);

  assert.deepEqual(home.calls, [["light.toggle", { entity_id: LIGHT }]]);
  assert.equal(look(card, "dialog", ""), undefined);
  change(card, LIGHT, "off");
  assert.equal(icon.getAttribute("aria-checked"), "false");
});

test("a long press of the icon opens the popup, and switches nothing", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");

  drag(icon, [20, 20]);
  mock.timers.tick(499);
  assert.equal(look(card, "dialog", ""), undefined);
  mock.timers.tick(1);
  assert.ok(look(card, "dialog", "Shelf")); // the finger is still down
  lift(icon, [20, 20]);
  mock.timers.tick(5000);
  assert.deepEqual(home.calls, []);

  click(get(card, "button", "Close"));
  drag(icon, [20, 20]);
  lift(icon, [20, 20]); // the next one is a short one again
  assert.deepEqual(home.calls, [["light.toggle", { entity_id: LIGHT }]]);
  assert.equal(look(card, "dialog", ""), undefined);
});

test("a press that goes astray is neither a long one nor a short one", () => {
  const events = {
    "the finger leaves the icon": (icon) => fire(icon, "pointerleave", { pointerId: 1 }),
    "the page scrolls": (icon) => fire(icon, "pointercancel", { pointerId: 1 }),
    "the finger slides away": (icon) => fire(icon, "pointermove", { pointerId: 1, clientX: 31, clientY: 20 }),
    "the card goes away": (_, card) => {
      card.remove();
      card.disconnectedCallback();
    },
  };
  for (const [name, happens] of Object.entries(events)) {
    const card = add();
    const icon = get(card, "switch", "Shelf");
    drag(icon, [20, 20]);
    mock.timers.tick(300);
    happens(icon, card);
    mock.timers.tick(5000);
    lift(icon, [20, 20]); // it may have come back, and then a browser makes a click of it

    assert.equal(look(card, "dialog", ""), undefined, name);
    assert.deepEqual(home.calls, [], name);
    drag(icon, [20, 20]);
    lift(icon, [20, 20]);
    assert.deepEqual(home.calls.splice(0), [["light.toggle", { entity_id: LIGHT }]], name); // the next one counts
  }

  const card = add();
  drag(get(card, "switch", "Shelf"), [20, 20], [25, 17], [16, 22]); // a finger is never quite still
  mock.timers.tick(500);
  assert.ok(look(card, "dialog", "Shelf"));
});

test("a finger that lifts leaves the icon too, and that is a short press all the same", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");

  // This is what a touch screen says, in this order. A mouse stays where it is.
  for (const type of ["pointerdown", "pointerup", "pointerleave"]) {
    fire(icon, type, { pointerId: 1, button: 0, clientX: 20, clientY: 20 });
  }
  mock.timers.tick(5000);
  assert.equal(look(card, "dialog", ""), undefined); // it never becomes a long one any more
  assert.deepEqual(home.calls, []);

  fire(icon, "click", { detail: 1, clientX: 20, clientY: 20 });
  assert.deepEqual(home.calls, [["light.toggle", { entity_id: LIGHT }]]);
  assert.equal(look(card, "dialog", ""), undefined);
});

test("the other buttons of a mouse do nothing on the icon", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");

  fire(icon, "pointerdown", { pointerId: 1, button: 2, clientX: 20, clientY: 20 });
  assert.ok(fire(icon, "contextmenu", { button: 2 }).prevented); // there is no menu on Home Assistant's own either
  mock.timers.tick(5000);

  assert.equal(look(card, "dialog", ""), undefined);
  assert.deepEqual(home.calls, []);
});

test("the menu that a touch screen has for a long press does not get in the way", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");

  drag(icon, [20, 20]);
  mock.timers.tick(400);
  assert.ok(fire(icon, "contextmenu", { button: 0 }).prevented);
  assert.equal(look(card, "dialog", ""), undefined);
  mock.timers.tick(100);
  assert.ok(look(card, "dialog", "Shelf"));
  assert.ok(fire(icon, "contextmenu", { button: 0 }).prevented); // some phones are slower than that
  lift(icon, [20, 20]);
  assert.deepEqual(home.calls, []);

  click(get(card, "button", "Close"));
  drag(icon, [20, 20], [31, 20]); // for that menu, a finger may have moved a little further
  assert.ok(fire(icon, "contextmenu", { button: 0 }).prevented);
  lift(icon, [31, 20]);
  assert.equal(look(card, "dialog", ""), undefined);
  assert.deepEqual(home.calls, []);
});

test("the icon works with the keyboard", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");
  const isOpen = () => {
    const popup = look(card, "dialog", "Shelf");
    if (popup) click(get(popup, "button", "Close"));
    return Boolean(popup);
  };

  // A browser makes a click of Enter and of the space bar, and of Enter as often as it repeats itself.
  assert.ok(!fire(icon, "keydown", { key: "Enter" }).prevented);
  fire(icon, "click", { detail: 0 });
  assert.ok(fire(icon, "keydown", { key: "Enter", repeat: true }).prevented);
  assert.ok(!fire(icon, "keydown", { key: "Tab", repeat: true }).prevented);
  assert.deepEqual(home.calls.splice(0), [["light.toggle", { entity_id: LIGHT }]]);
  assert.ok(!isOpen());

  assert.equal(icon.getAttribute("aria-keyshortcuts"), "Shift+Enter");
  assert.ok(fire(icon, "keydown", { key: "Enter", shiftKey: true }).prevented); // so it is no click
  assert.ok(fire(icon, "keydown", { key: "Enter", shiftKey: true, repeat: true }).prevented);
  assert.ok(isOpen());
  assert.ok(fire(icon, "contextmenu", { button: 0 }).prevented); // the menu key, or Shift+F10
  assert.ok(isOpen());
  assert.deepEqual(home.calls, []);
});

test("after a long press, a key still counts", () => {
  const card = add();
  const icon = get(card, "switch", "Shelf");
  drag(icon, [20, 20]);
  mock.timers.tick(500);
  click(get(card, "button", "Close")); // not every browser tells the icon that the finger has lifted

  fire(icon, "click", { detail: 0 });
  assert.deepEqual(home.calls.splice(0), [["light.toggle", { entity_id: LIGHT }]]);

  drag(icon, [20, 20]);
  mock.timers.tick(500);
  click(get(card, "button", "Close"));
  fire(icon, "keydown", { key: "ContextMenu" });
  fire(icon, "contextmenu", { button: 0 });
  assert.ok(look(card, "dialog", "Shelf"));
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

  opened(card); // by a long press, for example, whose click may still come when the finger lifts
  fire(popup, "click", beside);
  assert.ok(look(card, "dialog", "Shelf"));
});

test("a popup does not outlive its card", () => {
  const card = add();
  const popup = opened(card);
  drag(turn(popup, "Color temperature"), [100], [80]);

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

// --- the dots, which choose what one changes ------------------------------------------------------

test("one control is there at a time, and the dots choose which", () => {
  const popup = opened(add());
  const dots = get(popup, "group", "What to change");
  const controls = () => labels(every(popup, "slider")).filter((name) => name !== "Seconds per spot");

  assert.deepEqual(labels(every(dots, "button")), ["Toggle", "Brightness", "Color", "Color temperature"]);
  assert.deepEqual([controls(), pressed(dots)], [["Brightness"], ["Brightness"]]);
  const turns = { Color: "Color wheel", "Color temperature": "Color temperature", Brightness: "Brightness" };
  for (const [dot, control] of Object.entries(turns)) {
    click(get(dots, "button", dot));
    assert.deepEqual([controls(), pressed(dots)], [[control], [dot]]);
  }
  assert.deepEqual(home.calls, []); // to look at something changes nothing
});

test("the popup begins with what the strip shows, every time", () => {
  const card = add();
  const popup = opened(card);
  const dots = get(popup, "group", "What to change");
  const begins = (state, attributes) => {
    click(get(popup, "button", "Close"));
    change(card, LIGHT, state, attributes);
    opened(card);
    return pressed(dots)[0];
  };

  for (const mode of ["hs", "rgb", "rgbw", "rgbww", "xy"]) assert.equal(begins("on", { color_mode: mode }), "Color", mode);
  assert.equal(begins("on", { color_mode: "color_temp" }), "Color temperature");
  assert.equal(begins("on", { color_mode: "brightness" }), "Brightness");
  click(get(dots, "button", "Color"));
  assert.equal(begins("off", { color_mode: null }), "Brightness");
});

test("the popup begins at its top, however far it was scrolled before", () => {
  const card = add();
  const popup = opened(card);
  body(popup).scrollTop = 300;
  click(get(popup, "button", "Close")); // a browser remembers that

  opened(card);
  assert.equal(body(popup).scrollTop, 0);
});

test("the dot that one has chosen stays, whatever the strip does", () => {
  const card = add();
  const popup = opened(card);
  const dots = get(popup, "group", "What to change");
  click(get(dots, "button", "Color"));

  change(card, LIGHT, "on", { color_mode: "color_temp", color_temp_kelvin: 2700 });
  change(card, PALETTE, "Party");
  change(card, LIGHT, "off", { color_mode: null });
  assert.deepEqual(pressed(dots), ["Color"]);

  change(card, LIGHT, "unavailable"); // there is no wheel for a moment
  assert.deepEqual(pressed(dots), ["Brightness"]);
  change(card, LIGHT, "on");
  assert.deepEqual(pressed(dots), ["Color"]);
  assert.ok(look(popup, "slider", "Color wheel"));
});

test("a control still works if one went to another with a finger on it", () => {
  const popup = opened(add());
  drag(turn(popup, "Color").parentNode, [100, 100], [200, 100]);

  turn(popup, "Brightness");
  mock.timers.tick(5000);
  assert.deepEqual(home.calls, []);

  const wheel = turn(popup, "Color").parentNode;
  drag(wheel, [100, 100], [0, 100]);
  lift(wheel, [0, 100]);
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, hs_color: [180, 100] }]]);
});

test("the first dot switches the strip on or off", () => {
  const popup = opened(add());

  click(get(popup, "button", "Toggle"));

  assert.deepEqual(home.calls, [["light.toggle", { entity_id: LIGHT }]]);
  assert.deepEqual(pressed(get(popup, "group", "What to change")), ["Brightness"]); // it is no control
});

test("the line above a control follows the finger", () => {
  const card = add();
  const popup = opened(card);
  const slider = get(popup, "slider", "Brightness");
  const line = () => read(slider.parentNode);

  assert.equal(line(), "Brightness · 62 %");
  drag(slider, [100], [80]);
  assert.equal(line(), "Brightness · 40 %");
  fire(slider, "pointercancel", { pointerId: 1 });
  assert.equal(line(), "Brightness · 62 %");
  change(card, LIGHT, "off", { brightness: null });
  assert.equal(line(), "Brightness · Off");

  const white = turn(popup, "Color temperature");
  assert.equal(read(white.parentNode), "Color temperature · Not in use");
  drag(white, [0], [100]);
  assert.equal(read(white.parentNode), "Color temperature · 4168 K");
});

// --- the colour ----------------------------------------------------------------------------------

test("the wheel shows the colour of the strip", () => {
  const card = add();
  const wheel = turn(opened(card), "Color");

  assert.equal(says(wheel), "Hue 30°, saturation 91 %"); // an effect without this colour keeps it
  change(card, LIGHT, "on", { color_mode: "rgb", rgb_color: [128, 128, 255], hs_color: [240, 49.8] });
  assert.equal(says(wheel), "Hue 240°, saturation 50 %");
  assert.deepEqual(values(wheel), [0, 240, 360]);
  assert.equal(wheel.style.getPropertyValue("--picked"), "rgb(128, 128, 255)");
});

test("a finger on the wheel sends two colours a second at most, and the last one in any case", () => {
  const popup = opened(add());
  const wheel = turn(popup, "Color").parentNode; // 200 by 200 pixels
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
  const wheel = turn(popup, "Color").parentNode;

  drag(wheel, [100, 100], [60, 100], [0, 100]);
  mock.timers.tick(300);
  lift(wheel, [0, 100]);
  mock.timers.tick(5000);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, hs_color: [180, 100] }]]);
});

test("the wheel works with the keyboard", async () => {
  const card = add();
  change(card, LIGHT, "on", { hs_color: [2, 50], rgb_color: [255, 132, 128], color_mode: "rgb" });
  const wheel = turn(opened(card), "Color");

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

  assert.ok(!read(popup).includes(note)); // that matters to nobody who changes the brightness
  turn(popup, "Color");
  assert.ok(read(popup).includes(note));
  change(card, LIGHT, "on", { color_mode: "rgb", effect: "Solid" });
  assert.ok(!read(popup).includes("does not use this color"));
  change(card, LIGHT, "off", { color_mode: null, effect: null });
  assert.ok(!read(popup).includes("does not use this color"));
});

test("lights without colours have no wheel, and lights without whites no temperature", () => {
  const card = add();
  const dots = get(opened(card), "group", "What to change");
  const with_ = (...modes) => {
    change(card, LIGHT, "on", { supported_color_modes: modes });
    return labels(every(dots, "button")).slice(2);
  };

  assert.deepEqual(with_("color_temp"), ["Color temperature"]);
  for (const mode of ["rgb", "hs", "xy", "rgbw", "rgbww"]) assert.deepEqual(with_(mode), ["Color"], mode);
  assert.deepEqual(with_("brightness"), []);
});

// --- the presets ---------------------------------------------------------------------------------

const WHITES = ["Warmest white", "Warm white", "Cool white", "Coolest white"];
const MIXED = ["Warm white", "Neutral white", "Cool white", "Coolest white"];
const COLORS = ["Light blue", "Lavender", "Pink", "Coral"];
const RGB = [[127, 172, 255], [215, 150, 255], [255, 158, 243], [255, 110, 84]];
const presets = (popup) => every(get(popup, "group", "Preset colors"), "button");

test("the presets are those of Home Assistant's own dialog: four whites and four colours", () => {
  const popup = opened(add());

  assert.deepEqual(labels(presets(popup)), [...WHITES, ...COLORS]);
  presets(popup).forEach(click);

  assert.deepEqual(home.calls, [
    // From the warmest to the coolest white of these lights. Warm white is always the same one.
    ...[1801, 2000, 4957, 6535].map((kelvin) => ["light.turn_on", { entity_id: LIGHT, color_temp_kelvin: kelvin }]),
    ...RGB.map((color) => ["light.turn_on", { entity_id: LIGHT, rgb_color: color }]),
  ]);
  const drawn = presets(popup).map((one) => one.style.getPropertyValue("--preset"));
  assert.deepEqual([drawn[0], drawn[4]], ["rgb(255, 126, 0)", "rgb(127, 172, 255)"]);
  assert.equal(new Set(drawn).size, 8);
});

test("a preset turns the dots to what it changes", () => {
  const popup = opened(add());
  const dots = get(popup, "group", "What to change");

  click(get(popup, "button", "Pink"));
  assert.deepEqual(pressed(dots), ["Color"]);
  assert.ok(read(popup).includes("Aurora (native) does not use this color"));
  click(get(popup, "button", "Warm white"));
  assert.deepEqual(pressed(dots), ["Color temperature"]);
});

test("the preset that the strip shows is marked", () => {
  const card = add();
  const group = get(opened(card), "group", "Preset colors");
  const marked = (attributes, state = "on") => {
    change(card, LIGHT, state, { color_temp_kelvin: null, hs_color: null, rgb_color: null, ...attributes });
    return pressed(group);
  };

  assert.deepEqual(marked({ color_mode: "rgb", hs_color: [218.9, 50.2] }), ["Light blue"]);
  assert.deepEqual(marked({ color_mode: "xy", hs_color: [220.5, 48] }), ["Light blue"]); // as a bulb rounds it
  assert.deepEqual(marked({ color_mode: "rgb", hs_color: [240, 50] }), []);
  assert.deepEqual(marked({ color_mode: "color_temp", color_temp_kelvin: 1996 }), ["Warm white"]); // 501 mireds
  assert.deepEqual(marked({ color_mode: "color_temp", color_temp_kelvin: 3500 }), []);
  // Home Assistant also says which colour a white looks like.
  assert.deepEqual(marked({ color_mode: "color_temp", color_temp_kelvin: 3500, hs_color: [218.9, 50.2] }), []);
  // The effect does not use the colour, but the strip has kept it, and the wheel shows it too.
  assert.deepEqual(marked({ color_mode: "brightness", colors: [[255, 110, 84], [0, 0, 0], [0, 0, 0]] }), ["Coral"]);
  assert.deepEqual(marked({ color_mode: null }, "off"), []);
});

test("lights get the presets that they can show", () => {
  const card = add();
  const popup = opened(card);

  change(card, LIGHT, "on", { supported_color_modes: ["rgb"], color_mode: "rgb", hs_color: [30.6, 94.5] });
  assert.deepEqual(labels(presets(popup)), [...MIXED, ...COLORS]);
  assert.deepEqual(pressed(popup).slice(-1), ["Warm white"]);
  click(get(popup, "button", "Warm white")); // mixed of red, green and blue, for want of anything better
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, rgb_color: [255, 137, 14] }]]);
  assert.deepEqual(pressed(get(popup, "group", "What to change")), ["Color"]);

  change(card, LIGHT, "on", { supported_color_modes: ["color_temp"] });
  assert.deepEqual(labels(presets(popup)), WHITES);
  change(card, LIGHT, "on", { supported_color_modes: ["brightness"] });
  assert.equal(look(popup, "group", "Preset colors"), undefined);
});

// --- the colour temperature ----------------------------------------------------------------------

test("the temperature goes from the warmest to the coolest white of the lights", () => {
  const card = add();
  const slider = turn(opened(card), "Color temperature");

  assert.equal(says(slider), "Not in use"); // the strip shows an effect
  change(card, LIGHT, "on", { color_mode: "color_temp", color_temp_kelvin: 2700, effect: "Solid" });

  assert.deepEqual(values(slider), [1801, 2700, 6535]);
  assert.equal(says(slider), "2700 K");
  assert.match(slider.style.getPropertyValue("--track"), /^linear-gradient\(to right, rgb\(255, 126, 0\) 0%/);
});

test("a finger on the temperature sends kelvins, at the pace of the wheel", () => {
  const slider = turn(opened(add()), "Color temperature");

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
    ["Solid", "Aurora (native)", "Aurora 2 (native)", "Candle", "Runner Dark", "Runner Random", "Runner Wave"],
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

test("an open list stays open while the strip changes, and the popup begins with closed ones", () => {
  const card = add();
  const popup = opened(card);
  const effects = list(popup, "Effect");

  change(card, LIGHT, "on", { effect: "Runner Wave", brightness: 20 });
  change(card, PALETTE, "Party");
  assert.equal(get(popup, "listbox", "Effect"), effects);

  click(get(popup, "button", "Close"));
  opened(card);
  assert.equal(look(popup, "listbox", "Effect"), undefined);
});

test("a tap on an effect starts it", () => {
  const card = add();
  const effects = list(opened(card), "Effect");

  click(option(effects, "Runner Wave"));
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: LIGHT, effect: "Runner Wave" }]]);

  change(card, LIGHT, "on", { effect: "Runner Wave" });
  assert.deepEqual(chosen(effects), ["Runner Wave"]); // the list stays open, to try another one
  change(card, LIGHT, "off", { effect: null });
  assert.deepEqual(chosen(effects), []);
});

test("the list follows the strip", () => {
  const card = add();
  const effects = list(opened(card), "Effect");

  change(card, LIGHT, "on", { effect_list: ["Solid", "Runner Wave", "Nova"] });

  assert.deepEqual(options(effects).map(read), ["Solid", "Runner Wave", "Nova"]);
});

test("a list works with the keyboard", () => {
  const popup = opened(add());
  const effects = list(popup, "Effect");
  const at = () => read(document.focused).split("\n")[0];
  const key = (name) => (press(document.focused, name), at());

  assert.equal(key("ArrowDown"), "Aurora 2 (native)");
  assert.equal(key("ArrowDown"), "Candle");
  assert.equal(key("ArrowUp"), "Aurora 2 (native)");
  assert.equal(key("End"), "Runner Wave");
  assert.equal(key("ArrowDown"), "Runner Wave");
  assert.equal(key("Home"), "Solid");
  assert.equal(key("ArrowUp"), "Solid");
  assert.equal(document.focused.getAttribute("tabindex"), "0"); // the only one that Tab goes to
  assert.equal(options(effects).filter((one) => one.getAttribute("tabindex") === "0").length, 1);

  assert.deepEqual(home.calls, []); // the focus alone changes nothing
  key("ArrowDown");
  key("Enter");
  key("End");
  key(" ");
  assert.deepEqual(home.calls.map(([, data]) => data.effect), ["Aurora (native)", "Runner Wave"]);
});

test("letters go to the name that begins with them", () => {
  const popup = opened(add());
  const type = (letters) => (press(document.focused, ...letters), read(document.focused).split("\n")[0]);

  list(popup, "Effect");
  assert.equal(type("s"), "Solid");
  mock.timers.tick(1000);
  assert.equal(type("a"), "Aurora (native)");
  assert.equal(type("urora 2"), "Aurora 2 (native)"); // "aurora 2", since it all came at once
  mock.timers.tick(1000);
  assert.equal(type("r"), "Runner Dark"); // the first one of three
  assert.equal(type("unner w"), "Runner Wave");
  mock.timers.tick(1000);
  assert.equal(type("xyz"), "Runner Wave");
  assert.deepEqual(home.calls, []); // a space chooses nothing in the middle of a name

  mock.timers.tick(1000);
  list(popup, "Palette");
  assert.equal(type("colors"), "* Colors 1&2"); // nobody types the star
  mock.timers.tick(1000);
  assert.equal(type("* r"), "* Random Cycle");
});

test("a key that means nothing to a control still does what it always does", () => {
  const popup = opened(add());
  const controls = ["Brightness", "Color", "Color temperature"].map((name) => turn(popup, name));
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

// --- the pace ------------------------------------------------------------------------------------

// What a strip says of these effects. Its number for the pace is there all the time.
const RUNNER_WAVE = { effect: "Runner Wave", controls: { palette: "Colors", seconds_per_spot: "How long", direction: "Where" } };
const SOLID = { effect: "Solid", controls: { color1: "Color 1" } };

/** Returns what the slider for the pace says, or undefined if the popup has none. */
function pace(popup) {
  const slider = look(popup, "slider", "Seconds per spot");
  return slider && says(slider);
}

test("the pace of an effect is right below it, in seconds per spot", () => {
  const popup = opened(add());
  const slider = get(popup, "slider", "Seconds per spot");

  assert.deepEqual(values(slider), [0.1, 4, 60]);
  assert.equal(says(slider), "4 s");
  assert.equal(slider.getAttribute("tabindex"), "0");
  assert.match(read(popup), /Effect\nAurora \(native\)\nSeconds per spot\n4 s\nPalette\nDefault\nDirection\nForward$/);
  assert.equal(slider.style.getPropertyValue("--at").slice(0, 5), "0.576"); // and not 0.065, as on an even scale
});

test("the row for the pace comes and goes with the effect, while the popup is open", () => {
  const card = add();
  const popup = opened(card);
  home.change(SECONDS, "7.5");
  const shows = (light, state = "on") => (change(card, LIGHT, state, light), pace(popup));

  assert.equal(shows(RUNNER_WAVE), "7.5 s");
  assert.equal(shows(SOLID), undefined);
  assert.equal(shows({ ...RUNNER_WAVE, controls: undefined }), "7.5 s"); // then the name decides
  assert.equal(shows({ ...SOLID, controls: undefined }), undefined);
  // A strip that is off goes on with the same look, and its pace can be changed before that.
  assert.equal(shows({ ...RUNNER_WAVE, effect: null }, "off"), "7.5 s");
  assert.equal(shows({ ...SOLID, effect: null }, "off"), undefined);
  assert.deepEqual(home.calls, []);
});

test("there is no row without the number that it changes", () => {
  const card = add();
  const popup = opened(card);
  const usual = home.states[SECONDS];

  for (const state of ["unavailable", "unknown"]) {
    change(card, SECONDS, state);
    assert.equal(pace(popup), undefined, state);
  }
  delete home.states[SECONDS];
  card.hass = home.hass();
  assert.equal(pace(popup), undefined);
  home.states[SECONDS] = usual;
  card.hass = home.hass();
  assert.equal(pace(popup), "4 s");
  change(card, LIGHT, "unavailable", { controls: undefined, effect: undefined });
  assert.equal(pace(popup), undefined); // its number is still there
});

test("a finger on the pace is one call, when it lifts", () => {
  const popup = opened(add());
  const slider = get(popup, "slider", "Seconds per spot"); // 200 pixels wide

  drag(slider, [115], [100], [20], [150]);
  mock.timers.tick(5000);
  assert.equal(says(slider), "12.1 s");
  assert.equal(read(slider.parentNode), "Seconds per spot\n12.1 s");
  assert.deepEqual(home.calls, []);

  lift(slider, [150]);
  mock.timers.tick(5000);
  assert.deepEqual(home.calls, [["number.set_value", { entity_id: SECONDS, value: 12.1 }]]);
});

test("both ends of the pace can be reached", async () => {
  const slider = get(opened(add()), "slider", "Seconds per spot");

  for (const x of [-30, 230]) {
    drag(slider, [100], [x]);
    lift(slider, [x]);
    await settled();
  }

  assert.deepEqual(home.calls, [
    ["number.set_value", { entity_id: SECONDS, value: 0.1 }],
    ["number.set_value", { entity_id: SECONDS, value: 60 }],
  ]);
});

test("the shortest pace still has its handle", () => {
  const card = add();
  const popup = opened(card);
  change(card, SECONDS, "0.1");
  const slider = get(popup, "slider", "Seconds per spot");

  assert.equal(says(slider), "0.1 s"); // it is a pace like the others, and does not mean off
  assert.equal(slider.getAttribute("data-empty"), null);
  assert.equal(slider.style.getPropertyValue("--at"), "0");
  change(card, LIGHT, "off");
  assert.equal(get(popup, "slider", "Brightness").getAttribute("data-empty"), ""); // as this does
});

test("a number that does not say its limits goes from 0 to 100, as in Home Assistant", () => {
  const card = add();
  const slider = get(opened(card), "slider", "Seconds per spot");
  change(card, SECONDS, "40", { min: undefined, max: undefined, step: undefined, unit_of_measurement: undefined });

  assert.deepEqual(values(slider), [0, 40, 100]);
  drag(slider, [80], [105]);
  assert.equal(says(slider), "53"); // 52.5 of 100, in whole numbers
  lift(slider, [105]);
  assert.deepEqual(home.calls, [["number.set_value", { entity_id: SECONDS, value: 53 }]]);
});

test("the pace works with the keyboard, in the steps of its number", async () => {
  const slider = get(opened(add()), "slider", "Seconds per spot");

  const tenths = { ArrowRight: 4.1, ArrowUp: 4.1, ArrowLeft: 3.9, ArrowDown: 3.9, PageUp: 5, PageDown: 3 };
  for (const [key, value] of Object.entries({ ...tenths, Home: 0.1, End: 60 })) {
    press(slider, key);
    assert.deepEqual(home.calls.splice(0), [["number.set_value", { entity_id: SECONDS, value }]], key);
    await settled();
  }
  assert.ok(!fire(slider, "keydown", { key: "Tab" }).prevented);
});

test("a key that is held down is one call, when it is let go", () => {
  const card = add();
  change(card, SECONDS, "0.1");
  const slider = get(opened(card), "slider", "Seconds per spot");

  // Each number is what a person would write, and not what a computer makes of adding up tenths.
  const seen = [];
  for (let i = 0; i < 9; i += 1) {
    assert.ok(fire(slider, "keydown", { key: "ArrowRight" }).prevented);
    seen.push(says(slider));
  }
  assert.deepEqual(seen, ["0.2 s", "0.3 s", "0.4 s", "0.5 s", "0.6 s", "0.7 s", "0.8 s", "0.9 s", "1 s"]);
  assert.deepEqual(home.calls, []);
  fire(slider, "keyup", { key: "ArrowRight" });
  assert.deepEqual(home.calls, [["number.set_value", { entity_id: SECONDS, value: 1 }]]);
});

test("the pace stays where it was put until Home Assistant has answered", async () => {
  home.waits = true;
  const card = add();
  const slider = get(opened(card), "slider", "Seconds per spot");

  drag(slider, [100]);
  lift(slider, [100]);
  card.hass = home.hass();
  assert.equal(says(slider), "2.4 s");
  change(card, SECONDS, "2.4");
  home.open.pop().resolve();
  await settled();
  assert.equal(says(slider), "2.4 s");

  drag(slider, [200]);
  lift(slider, [200]);
  home.open.pop().reject(new Error("no such luck"));
  await settled();
  assert.equal(says(slider), "2.4 s");
});

test("a finger on a row that goes away changes nothing", () => {
  const card = add();
  const popup = opened(card);
  const slider = get(popup, "slider", "Seconds per spot");

  drag(slider, [100], [150]);
  change(card, LIGHT, "on", SOLID); // the next entry of a playlist, for example
  lift(slider, [150]);
  assert.equal(pace(popup), undefined);
  change(card, LIGHT, "on", RUNNER_WAVE);
  assert.equal(pace(popup), "4 s");

  drag(slider, [100], [150]);
  click(get(popup, "button", "Close"));
  lift(slider, [150]);
  opened(card);
  assert.equal(says(slider), "4 s");
  assert.deepEqual(home.calls, []);
});

test("a finger on the pace does not mind what happens above it", () => {
  const popup = opened(add());
  const slider = get(popup, "slider", "Seconds per spot");

  drag(slider, [100], [150]);
  click(get(popup, "button", "Color temperature")); // with another finger
  assert.equal(says(slider), "12.1 s");
  lift(slider, [150]);
  assert.deepEqual(home.calls, [["number.set_value", { entity_id: SECONDS, value: 12.1 }]]);
});

test("the pace is in the numbers of the user, and in the unit of its entity", () => {
  const card = add();
  const formatEntityAttributeValue = ({ attributes }, name, value = attributes[name]) => {
    assert.ok(name === "seconds_per_spot" && "controls" in attributes, name);
    return String(value).replace(".", ",");
  };
  const slider = get(opened(card), "slider", "Seconds per spot");
  card.hass = { ...home.hass(), formatEntityAttributeValue };

  drag(slider, [100], [150]);
  assert.equal(says(slider), "12,1 s");
  fire(slider, "pointercancel", { pointerId: 1 });
  home.change(SECONDS, "7.5", { unit_of_measurement: undefined });
  card.hass = { ...home.hass(), formatEntityAttributeValue };
  assert.equal(says(slider), "7,5");
});

test("the pace can be that of an entity with another name", () => {
  home.states["number.pace"] = home.states[SECONDS];
  delete home.states[SECONDS];
  assert.equal(pace(opened(add())), undefined);

  const popup = opened(add({ seconds_entity: "number.pace" }));
  press(get(popup, "slider", "Seconds per spot"), "End");

  assert.deepEqual(home.calls, [["number.set_value", { entity_id: "number.pace", value: 60 }]]);
});

test("a strip in a room has everything in its popup, whichever of its entities have the room in their IDs", () => {
  const ids = {
    [LIGHT]: "light.living_spots",
    [PALETTE]: "select.living_spots_palette",
    [DIRECTION]: "select.living_room_living_spots_direction",
    [SECONDS]: "number.living_room_living_spots_seconds_per_spot",
  };
  home.states = Object.fromEntries(Object.entries(ids).map(([usual, id]) => [id, home.states[usual]]));
  home.entities = Object.fromEntries(Object.values(ids).map((id) => [id, { device_id: "a strip" }]));
  const popup = opened(add({ entity: ids[LIGHT] }));

  assert.match(read(popup), /\nEffect\n.*\nSeconds per spot\n4 s\nPalette\nDefault\nDirection\nForward$/);
  press(get(popup, "slider", "Seconds per spot"), "End");
  click(option(list(popup, "Direction"), "From the center outward"));
  assert.deepEqual(home.calls, [
    ["number.set_value", { entity_id: ids[SECONDS], value: 60 }],
    ["select.select_option", { entity_id: ids[DIRECTION], option: "center_out" }],
  ]);
});

test("the card looks again when one of its entities changes, or the registry", () => {
  const card = add();
  const popup = opened(card);
  const hass = home.hass(); // and nothing else in it changes, or the card would look again for that
  const { [SECONDS]: seconds, ...others } = hass.states;
  const shows = (states, entities) => {
    card.hass = { ...hass, states, entities };
    return pace(popup);
  };

  assert.equal(shows(hass.states), "4 s");
  assert.equal(shows({ ...others, [SECONDS]: { ...seconds, state: "7.5" } }), "7.5 s");
  assert.equal(shows(others), undefined);
  assert.equal(shows(hass.states), "4 s"); // it has come back

  const renamed = { ...others, "number.pace": seconds };
  const strip = { device_id: "a strip" };
  assert.equal(shows(renamed), undefined);
  const entities = { [LIGHT]: strip, "number.pace": { ...strip, translation_key: "seconds_per_spot" } };
  assert.equal(shows(renamed, entities), "4 s");
});

test("the pace has the measures of Home Assistant's own thin slider", () => {
  const css = add().shadowRoot.childNodes[0].textContent;
  const size = (...what) => measure(css)(...what);
  const rules = rulesOf(css);

  // The numbers are in docs/adr/0022.
  const high = size(".thin", "height")[0];
  for (const line of [".thin::before", ".thin .bar"]) {
    const [above, , below] = size(line, "inset");
    assert.deepEqual([high - above - below, size(line, "border-radius")[0]], [4, 2], line);
  }
  // In a thin line, a fifth of a yellow light could not be seen on white. So the empty part is grey.
  assert.equal(rules[".thin::before"].background, "var(--text)");
  const handle = rules[".thin .bar::after"];
  assert.deepEqual([size(".thin .bar::after", "width")[0], size(".thin .bar::after", "height")[0]], [16, 16]);
  assert.deepEqual([handle["border-radius"], handle.background], ["50%", "currentColor"]);
  assert.match(rules[".thin:focus-visible .bar::after"].outline, /solid/); // and not round 40 pixels of nothing
  // Its middle is at the end of the line, so that it is where the finger is.
  assert.equal(handle.inset, "-6px -8px auto auto");
  for (const [at, wide] of [["0", 0], ["0.5", 150], ["1", 300]]) {
    assert.equal(measure(css, { "--at": at })(".thin .bar", "width", 300)[0], wide);
  }
  // At both ends, it is as far from the rim of the box as the texts are, and nothing cuts it off.
  assert.deepEqual([size(".thin", "margin")[1], size(".thin", "margin")[3]], [8, 8]);
  assert.equal(rules[".thin"].overflow, "visible");
  assert.equal(size(".pace", "padding")[1], size(".choose", "padding")[1]);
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
    [
      "Default", "* Random Cycle", "* Color 1", "* Colors 1&2", "* Color Gradient", "* Colors Only", "Party", "Sunset",
      "Christmas", // which is FauxLed's own, and there like any other
    ],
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

  assert.match(shows(), /rgb\(255, 139, 22\) 0%/);
  change(card, LIGHT, "on", { colors: [[1, 2, 3], [0, 0, 0], [0, 0, 0]] });
  assert.match(shows(), /rgb\(1, 2, 3\) 0%/);
});

test("the closed box names the palette that is on, and shows its colours", () => {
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

  change(card, LIGHT, "on", SOLID);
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

// --- the bulbs -----------------------------------------------------------------------------------

/** Gives the strip these bulbs: a name, a state and a brightness for each. */
function lamps(...all) {
  const members = all.map(([name], i) => ({ entity_id: `light.spot_${i + 1}`, name }));
  home.change(LIGHT, "on", { members });
  all.forEach(([, state, brightness], i) => home.change(members[i].entity_id, state, { brightness }));
}

/** Returns the names and the values of the sliders for the bulbs, if there are any. */
function bulbs(popup) {
  const group = look(popup, "group", "Bulbs");
  return group && every(group, "slider").map((slider) => [slider.getAttribute("aria-label"), says(slider)]);
}

const spot = (popup, name) => get(get(popup, "group", "Bulbs"), "slider", name);

test("every bulb has a row below the palette, with its name and its own brightness", () => {
  lamps(["Spot 1", "on", 255], ["Window", "on", 51], ["Spot 3", "off", null]);
  const popup = opened(add());

  assert.deepEqual(bulbs(popup), [["Spot 1", "100 %"], ["Window", "20 %"], ["Spot 3", "Off"]]);
  assert.match(read(popup), /Palette\nDefault\nBulbs\nSpot 1\nWindow\nSpot 3\nDirection\nForward$/);
  assert.deepEqual(values(spot(popup, "Window")), [0, 20, 100]);
  assert.equal(spot(popup, "Window").getAttribute("tabindex"), "0");
});

test("a row begins with the icon of the bulb, then comes its name, and then its slider", () => {
  const [, popup] = plain();
  const [icon, button, name, slider, ...others] = spot(popup, "Spot 1").parentNode.childNodes;

  // The Tab key goes through them in the same order as the eye.
  assert.deepEqual([icon, button, slider], [lamp(popup, "Spot 1"), row(popup, "Spot 1"), spot(popup, "Spot 1")]);
  assert.deepEqual([read(name), others], ["Spot 1", []]);
  assert.equal(drawing(icon), drawing(add({ icon: "bulb" }))); // it is the one of the tile
  assert.equal(drawing(lamp(opened(add({ icon: "strip" })), "Spot 1")), drawing(icon)); // and always a bulb
});

test("the icon of a bulb shows and says whether it is on, off or without a connection", () => {
  const [card, popup] = plain();
  const css = card.shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);
  const looks = () => {
    const icon = lamp(popup, "Spot 1");
    const { parentNode: whole } = icon;
    // For a screen reader, it is a switch that is on or off, like the icon on the tile.
    const [checked, disabled] = ["aria-checked", "aria-disabled"].map((name) => icon.getAttribute(name));
    return [checked, disabled, whole.getAttribute("data-on") !== null, whole.style.getPropertyValue("--own")];
  };

  change(card, "light.spot_1", "on", { rgb_color: [0, 40, 128] });
  assert.deepEqual(looks(), ["true", null, true, "rgb(0, 80, 255)"]);
  change(card, "light.spot_1", "on", { rgb_color: [255, 246, 237] });
  assert.deepEqual(looks(), ["true", null, true, ""]); // that of the theme for a light
  change(card, "light.spot_1", "off", { rgb_color: null });
  assert.deepEqual(looks(), ["false", null, false, ""]);
  for (const lost of ["unavailable", "unknown"]) {
    change(card, "light.spot_1", lost);
    assert.deepEqual(looks(), ["false", "true", false, ""], lost);
  }
  // In this effect, the bulbs go on and off all the time. The icon goes on showing that, and is not pale.
  change(card, LIGHT, "on", { effect: "Runner Dark" });
  change(card, "light.spot_1", "on", { rgb_color: [255, 0, 0] });
  assert.deepEqual(looks(), ["true", null, true, "rgb(255, 0, 0)"]);
  change(card, "light.spot_1", "off", { rgb_color: null });
  assert.deepEqual(looks(), ["false", null, false, ""]);

  // It has the colour of the row, and is as pale as the icon on the tile of a strip that is gone.
  assert.equal(rules[".icon"].color, "var(--color)");
  assert.deepEqual([rules[".bulb"]["--color"], rules[".bulb[data-on]"]["--color"]], ["var(--off)", "var(--own, var(--lit))"]);
  assert.equal(rules['[aria-disabled="true"]'].opacity, "0.5");
  const others = Object.keys(rules).filter((selector) => /\.icon$/.test(selector) && "opacity" in rules[selector]);
  assert.deepEqual(others, []); // so nothing else decides on that
});

test("a finger on the slider of a bulb tells that bulb alone, once", () => {
  lamps(["Spot 1", "on", 255], ["Spot 2", "on", 51]);
  const popup = opened(add());

  drag(spot(popup, "Spot 2"), [40], [100], [150]);
  mock.timers.tick(5000);
  assert.equal(says(spot(popup, "Spot 2")), "75 %");
  assert.deepEqual(home.calls, []);
  lift(spot(popup, "Spot 2"), [150]);

  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: "light.spot_2", brightness_pct: 75 }]]);
  assert.equal(says(spot(popup, "Spot 1")), "100 %");
});

// What the first bulb is told: to come on, and how bright it has to be.
const ON = ["light.turn_on", { entity_id: "light.spot_1" }];
const dimmed = (brightness_pct) => ["light.turn_on", { entity_id: "light.spot_1", brightness_pct }];

/** Lets go of the slider of a bulb at a percentage of it. */
function choose(slider, percent) {
  drag(slider, [40], [2 * percent]);
  lift(slider, [2 * percent]);
}

test("a bulb that is off comes on by itself first, and then gets its brightness", async () => {
  lamps(["Spot 1", "off", null]);
  const card = add();
  const popup = opened(card);
  const slider = spot(popup, "Spot 1");

  choose(slider, 50);
  await settled();
  // Some bulbs lose a brightness that they get while they are off. This one has answered, and that is all.
  assert.deepEqual(home.calls, [ON]);
  assert.equal(says(slider), "50 %");
  change(card, "light.spot_1", "on", { brightness: 255 });
  await settled();
  assert.deepEqual(home.calls.splice(0), [ON, dimmed(50)]);
  change(card, "light.spot_1", "on", { brightness: 128 });
  assert.equal(says(slider), "50 %");

  // From then on, it gets what one chooses at once. For Home Assistant, a brightness of 0 means off. The
  // slider for the whole strip does the same.
  choose(slider, 75);
  await settled();
  choose(slider, 0);
  assert.deepEqual(home.calls, [dimmed(75), dimmed(0)]);
});

test("nobody waits for ever until a bulb says that it is on", async () => {
  lamps(["Spot 1", "off", null]);
  const popup = opened(add());

  press(spot(popup, "Spot 1"), "End");
  await settled();
  mock.timers.tick(999);
  await settled();
  assert.deepEqual(home.calls, [ON]);
  mock.timers.tick(1);
  await settled();
  assert.deepEqual(home.calls, [ON, dimmed(100)]);
});

test("while a bulb comes on, what is chosen last counts, and it is switched on once", async () => {
  lamps(["Spot 1", "off", null]);
  const card = add();
  const slider = spot(opened(card), "Spot 1");

  choose(slider, 50);
  await settled();
  choose(slider, 80);
  await settled();
  change(card, "light.spot_1", "on", { brightness: 255 });
  await settled();
  assert.deepEqual(home.calls.splice(0), [ON, dimmed(80)]);

  change(card, "light.spot_1", "off", { brightness: null });
  choose(slider, 50);
  await settled();
  choose(slider, 0); // off again
  change(card, "light.spot_1", "on", { brightness: 255 }); // which it says before it hears of that
  await settled();
  mock.timers.tick(5000);
  await settled();
  assert.deepEqual(home.calls, [ON, dimmed(0)]);
});

test("a bulb that cannot be switched on gets no brightness either", async () => {
  lamps(["Spot 1", "off", null]);
  const slider = spot(opened(add()), "Spot 1");
  home.waits = true;

  choose(slider, 50);
  home.open.splice(0).forEach(({ reject }) => reject(new Error("no route")));
  await settled();
  mock.timers.tick(5000);
  await settled();

  assert.deepEqual(home.calls, [ON]);
  assert.equal(says(slider), "Off");
});

test("the row of a bulb follows it, and another name and another list", () => {
  lamps(["Spot 1", "on", 255], ["Spot 2", "on", 51]);
  const card = add();
  const popup = opened(card);

  change(card, "light.spot_2", "on", { brightness: 128 });
  assert.deepEqual(bulbs(popup), [["Spot 1", "100 %"], ["Spot 2", "50 %"]]);
  change(card, "light.spot_2", "off", { brightness: null });
  assert.deepEqual(bulbs(popup), [["Spot 1", "100 %"], ["Spot 2", "Off"]]);

  change(card, "light.spot_2", "on", { brightness: 128 });
  change(card, LIGHT, "on", { members: [{ entity_id: "light.spot_2", name: "Window" }] });
  assert.deepEqual(bulbs(popup), [["Window", "50 %"]]);
  press(spot(popup, "Window"), "End");
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: "light.spot_2", brightness_pct: 100 }]]);
});

test("a bulb without a connection is there but does nothing, and one that is gone is not there", () => {
  lamps(["Spot 1", "unavailable", undefined], ["Spot 2", "on", 51]);
  const card = add();
  const popup = opened(card);
  const slider = spot(popup, "Spot 1");

  assert.equal(slider.getAttribute("aria-disabled"), "true");
  drag(slider, [20], [150]);
  lift(slider, [150]);
  press(slider, "ArrowRight");
  assert.deepEqual(home.calls, []);

  delete home.states["light.spot_1"];
  card.hass = home.hass();
  assert.deepEqual(bulbs(popup), [["Spot 2", "20 %"]]);
  delete home.states["light.spot_2"];
  card.hass = home.hass();
  assert.equal(bulbs(popup), undefined);
  change(card, "light.spot_2", "on", { brightness: 255 }); // it has come back
  assert.deepEqual(bulbs(popup), [["Spot 2", "100 %"]]);
});

test("a strip that does not list its bulbs has no rows for them", () => {
  lamps(["Spot 1", "on", 255]);
  const card = add();
  const popup = opened(card);

  for (const members of [undefined, null, []]) { // as in FauxLed 0.5
    change(card, LIGHT, "on", { members });
    assert.equal(bulbs(popup), undefined);
  }
});

test("a finger on a bulb changes nothing if the popup is closed or the bulb goes away", () => {
  lamps(["Spot 1", "on", 255], ["Spot 2", "on", 51]);
  const card = add();
  const popup = opened(card);
  const slider = spot(popup, "Spot 2");

  drag(slider, [40], [150]);
  click(get(popup, "button", "Close"));
  lift(slider, [150]);
  opened(card);
  assert.equal(says(slider), "20 %");

  drag(slider, [40], [150]);
  change(card, LIGHT, "on", { members: [{ entity_id: "light.spot_1", name: "Spot 1" }] });
  lift(slider, [150]);
  assert.deepEqual(home.calls, []);
});

test("the slider of a bulb is a thin one, with a handle also while the bulb is off", () => {
  lamps(["Spot 1", "off", null]);
  const card = add();
  const slider = spot(opened(card), "Spot 1");
  const css = card.shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);

  assert.equal(slider.getAttribute("class"), "slider thin");
  assert.equal(slider.style.getPropertyValue("--at"), "0");
  assert.equal(rules["[data-empty]:not(.thin) .bar"].display, "none");
  assert.equal(rules["[data-empty] .bar"], undefined);
  assert.deepEqual(measure(css)(".bulbs", "padding"), measure(css)(".pace", "padding"));
  // A bulb that is on has its own colour, or that of the theme for a light. The strip has `--on`.
  const colors = [".bulb", ".bulb[data-on]"].map((state) => rules[state]["--color"]);
  assert.deepEqual(colors, ["var(--off)", "var(--own, var(--lit))"]);
  assert.equal(rules[":host"]["--on"], "var(--tint, var(--lit))");
});

test("the row of a bulb has the colour of that bulb, as long as that is a colour", () => {
  lamps(["Spot 1", "on", 255], ["Spot 2", "on", 51]);
  home.change(LIGHT, "on", { rgb_color: [255, 165, 0] });
  const card = add();
  const popup = opened(card);
  const color = (name) => spot(popup, name).parentNode.style.getPropertyValue("--own");
  assert.deepEqual([color("Spot 1"), color("Spot 2")], ["", ""]); // which say nothing about theirs

  change(card, "light.spot_2", "on", { rgb_color: [0, 40, 128] });
  assert.deepEqual([color("Spot 1"), color("Spot 2")], ["", "rgb(0, 80, 255)"]);
  change(card, "light.spot_2", "on", { rgb_color: [255, 246, 237] }); // nobody could see that
  assert.equal(color("Spot 2"), "");
  change(card, "light.spot_2", "on", { rgb_color: [255, 0, 0] });
  change(card, "light.spot_2", "off", { rgb_color: null });
  assert.equal(color("Spot 2"), "");
});

// --- the own controls of a bulb ------------------------------------------------------------------

/** Returns the button that has the name of a bulb and the rest of its row, or undefined if there is none. */
const row = (popup, name) => look(get(popup, "group", "Bulbs"), "button", `${name}: `);

/** Returns its icon, which switches the bulb and says whether it is on. */
const lamp = (popup, name) => look(get(popup, "group", "Bulbs"), "switch", `${name}: `);

const BUTTONS = { "the name": row, "the icon": lamp };

/** Closes one of Home Assistant's own dialogs, which tells the whole page of it. */
const closed = (dialog = "ha-more-info-dialog") => fire(page, "dialog-closed", { detail: { dialog } });

/** Puts a card for plain light on the page, with two bulbs, and returns it with its popup open. */
function plain() {
  lamps(["Spot 1", "on", 255], ["Spot 2", "on", 51]);
  home.change(LIGHT, "on", SOLID);
  const card = add();
  return [card, opened(card)];
}

const toggled = (number) => ["light.toggle", { entity_id: `light.spot_${number}` }];

test("a tap on the icon of a bulb switches that bulb alone on or off, also while an effect plays", () => {
  const [card, popup] = plain();

  for (const [state, effect] of [["on", "Solid"], ["off", null], ["on", "Runner Wave"]]) {
    change(card, LIGHT, state, { effect });
    for (const [name, number] of [["Spot 1", 1], ["Spot 2", 2]]) {
      const icon = lamp(popup, name);
      for (const [before, after] of [["on", "off"], ["off", "on"]]) {
        change(card, `light.spot_${number}`, before);
        drag(icon, [20, 20], [27, 14]); // a finger is never quite still
        mock.timers.tick(499);
        lift(icon, [27, 14]);
        mock.timers.tick(5000);
        // Nothing else is said, so it comes on as it was. The strip is told nothing.
        assert.deepEqual(home.calls.splice(0), [toggled(number)], `${state}, ${name}, ${before}`);

        change(card, `light.spot_${number}`, after);
        assert.equal(icon.getAttribute("aria-checked"), String(after === "on"));
      }
    }
  }
  assert.deepEqual([home.asked, popup.open], [[], true]); // it opens nothing, and the popup stays for the next one
});

test("a tap on the name of a bulb opens Home Assistant's own dialog for it, also while an effect plays", () => {
  const [card, popup] = plain();

  const one = row(popup, "Spot 2");
  drag(one, [40, 20]);
  lift(one, [40, 20]);
  assert.deepEqual(home.asked.splice(0), ["light.spot_2"]);
  // Its own popup makes room. Up to some version, Home Assistant's dialog would be behind it.
  assert.equal(popup.open, false);

  change(card, LIGHT, "on", { effect: "Runner Wave" });
  opened(card);
  click(row(popup, "Spot 1"));
  assert.deepEqual(home.asked, ["light.spot_1"]);
  assert.deepEqual(home.calls, []); // to look at a bulb changes nothing, and switches nothing
});

test("what a tap does on a bulb does not depend on the effect when the finger lifts", () => {
  const [card, popup] = plain();

  for (const button of Object.values(BUTTONS)) {
    for (const effect of ["Runner Wave", "Solid", null]) {
      drag(button(popup, "Spot 1"), [20, 20]);
      change(card, LIGHT, effect ? "on" : "off", { effect });
      lift(button(popup, "Spot 1"), [20, 20]);
      closed();
      const [asked, calls] = button === lamp ? [[], [toggled(1)]] : [["light.spot_1"], []];
      assert.deepEqual([home.asked.splice(0), home.calls.splice(0)], [asked, calls], effect);
      opened(card);
    }
  }
});

for (const [what, button] of Object.entries(BUTTONS)) {
  test(`a long press on ${what} of a bulb opens its dialog at any time, and once`, () => {
    for (const [state, effect] of [["on", "Runner Wave"], ["on", "Candle"], ["on", "Solid"], ["off", null]]) {
      const [card, popup] = plain();
      change(card, LIGHT, state, { effect });
      const one = button(popup, "Spot 1");

      drag(one, [20, 20], [27, 14]); // a finger is never quite still
      mock.timers.tick(499);
      assert.deepEqual([home.asked, popup.open], [[], true], effect);
      mock.timers.tick(1);
      assert.deepEqual(home.asked, ["light.spot_1"], effect);
      assert.equal(popup.open, false, effect); // the popup makes room for it
      lift(one, [27, 14]);
      mock.timers.tick(5000);
      assert.deepEqual(home.asked.splice(0), ["light.spot_1"], effect); // lifting it adds nothing
      assert.deepEqual(home.calls, [], effect); // and least of all, it switches the bulb
      closed();
      assert.equal(popup.open, true, effect);
      click(get(popup, "button", "Close"));
    }
  });

  test(`a finger that lifts leaves ${what} of a bulb too, and that is a tap all the same`, () => {
    const [, popup] = plain();
    const one = button(popup, "Spot 1");

    // As a touch screen says it.
    for (const type of ["pointerdown", "pointerup", "pointerleave"]) {
      fire(one, type, { pointerId: 1, button: 0, clientX: 20, clientY: 20 });
    }
    fire(one, "click", { detail: 1, clientX: 20, clientY: 20 });
    mock.timers.tick(5000);

    const [asked, calls] = button === lamp ? [[], [toggled(1)]] : [["light.spot_1"], []];
    assert.deepEqual([home.asked, home.calls], [asked, calls]);
  });

  test(`a press on ${what} of a bulb that goes astray is neither a long one nor a tap`, () => {
    const events = {
      "the finger leaves it": (one) => fire(one, "pointerleave", { pointerId: 1 }),
      "the popup scrolls": (one) => fire(one, "pointercancel", { pointerId: 1 }),
      "the finger slides away": (one) => fire(one, "pointermove", { pointerId: 1, clientX: 31, clientY: 20 }),
      "the popup is closed": (_, card) => click(get(card, "button", "Close")),
      "the bulb goes away": (_, card) => change(card, LIGHT, "on", { members: [{ entity_id: "light.spot_2", name: "Spot 2" }] }),
      "the card goes away": (_, card) => {
        card.remove();
        card.disconnectedCallback();
      },
    };
    for (const effect of ["Solid", "Runner Wave"]) {
      for (const [name, happens] of Object.entries(events)) {
        const [card, popup] = plain();
        change(card, LIGHT, "on", { effect });
        const one = button(popup, "Spot 1");
        drag(one, [20, 20]);
        mock.timers.tick(300);
        happens(one, card);
        mock.timers.tick(5000);
        lift(one, [20, 20]); // it may have come back

        assert.deepEqual([home.asked, home.calls], [[], []], `${effect}: ${name}`);
      }
    }
  });

  test(`the right button of a mouse does nothing on ${what} of a bulb`, () => {
    const [, popup] = plain();
    const one = button(popup, "Spot 1");

    fire(one, "pointerdown", { button: 2, clientX: 20, clientY: 20 });
    assert.ok(fire(one, "contextmenu", { button: 2 }).prevented);
    mock.timers.tick(5000);
    fire(one, "pointerup", { button: 2, clientX: 20, clientY: 20 });

    assert.deepEqual([home.asked, home.calls, popup.open], [[], [], true]);
  });

  test(`the menu that a touch screen has for a long press does not get in the way on ${what} of a bulb`, () => {
    const [, popup] = plain();
    const one = button(popup, "Spot 1");

    drag(one, [20, 20]);
    mock.timers.tick(400);
    assert.ok(fire(one, "contextmenu", { button: 0 }).prevented);
    assert.deepEqual([home.asked, home.calls], [[], []]);
    mock.timers.tick(100);
    assert.deepEqual(home.asked, ["light.spot_1"]);
    assert.ok(fire(one, "contextmenu", { button: 0 }).prevented); // some phones are slower than that
    lift(one, [20, 20]);
    assert.deepEqual([home.asked, home.calls], [["light.spot_1"], []]);
  });
}

test("after a long press on the icon of a bulb, the next tap switches the bulb again", () => {
  const [, popup] = plain();
  const icon = lamp(popup, "Spot 1");
  drag(icon, [20, 20]);
  mock.timers.tick(500); // not every browser tells the icon that this finger has lifted
  closed();
  assert.deepEqual(home.calls, []);

  drag(icon, [20, 20]);
  lift(icon, [20, 20]);
  assert.deepEqual([home.asked, home.calls], [["light.spot_1"], [toggled(1)]]);
});

test("while an effect is playing, the icon and the name of a bulb work as ever, and its slider too", () => {
  const [card, popup] = plain();
  const effects = home.states[LIGHT].attributes.effect_list.filter((effect) => effect !== "Solid");
  assert.ok(effects.length);
  const says = () => [lamp, row].map((button) => button(popup, "Spot 1").getAttribute("aria-label"));
  const plainly = ["Spot 1: switch on or off, hold for its own card", "Spot 1: all controls"];

  for (const effect of effects) {
    change(card, LIGHT, "on", { effect });
    assert.deepEqual(says(), plainly, effect);
    assert.equal(spot(popup, "Spot 1").parentNode.getAttribute("data-playing"), null, effect);
    const icon = lamp(popup, "Spot 1");
    drag(icon, [20, 20]);
    mock.timers.tick(499);
    lift(icon, [20, 20]);
    assert.deepEqual(home.calls.splice(0), [toggled(1)], effect);
  }
  assert.deepEqual(home.asked, []);

  click(row(popup, "Spot 1"));
  assert.deepEqual(home.asked, ["light.spot_1"]);
  closed();
  drag(spot(popup, "Spot 1"), [40], [150]);
  lift(spot(popup, "Spot 1"), [150]);
  assert.deepEqual(home.calls, [["light.turn_on", { entity_id: "light.spot_1", brightness_pct: 75 }]]);
});

test("the slider of a bulb never opens its dialog, and never does what the icon does", () => {
  const [, popup] = plain();
  const slider = spot(popup, "Spot 1");

  drag(slider, [40], [100], [150]);
  lift(slider, [150]);
  drag(slider, [20]); // a tap
  lift(slider, [20]);
  drag(slider, [40], [300, 500]); // to somewhere else on the page
  lift(slider, [300, 500]);
  press(slider, "ArrowLeft", "End", "Enter", " ");
  assert.equal(home.calls.length, 5); // all but the last two keys

  // A finger that goes over the name and the icon meanwhile, and rests there. The slider keeps it.
  drag(slider, [40], [2]);
  for (const one of [row(popup, "Spot 1"), lamp(popup, "Spot 1")]) {
    for (const type of ["pointerenter", "pointermove", "pointerleave"]) fire(one, type, { clientX: 2, clientY: 100 });
    mock.timers.tick(5000);
  }
  lift(slider, [2]);
  assert.equal(home.calls.length, 6);

  // A long press on the slider is a finger that has not decided yet.
  fire(slider, "pointerdown", { button: 0, clientX: 80, clientY: 100, pointerId: 1 });
  mock.timers.tick(5000);
  assert.equal(home.calls.length, 6);
  lift(slider, [80]);

  assert.deepEqual([home.asked, popup.open], [[], true]);
  assert.ok(home.calls.every(([service]) => service === "light.turn_on"));
});

test("the row of a bulb says what each of its buttons is", () => {
  const [card, popup] = plain();
  change(card, "light.spot_2", "off");
  const group = get(popup, "group", "Bulbs");
  const [icons, names] = [every(group, "switch"), every(group, "button")];
  const have = (buttons, attribute) => buttons.map((one) => one.getAttribute(attribute));

  // The icon says what a tap does, and that one can hold it. The name says that it opens a dialog.
  assert.deepEqual(labels(icons), [1, 2].map((number) => `Spot ${number}: switch on or off, hold for its own card`));
  assert.deepEqual(labels(names), ["Spot 1: all controls", "Spot 2: all controls"]);
  assert.deepEqual(have(icons, "aria-checked"), ["true", "false"]);
  assert.deepEqual(have(names, "aria-haspopup"), ["dialog", "dialog"]);
  assert.deepEqual(have(icons, "aria-haspopup"), [null, null]); // that would be what a tap does
  for (const buttons of [icons, names]) {
    assert.deepEqual(buttons.map((one) => one.localName), ["button", "button"]);
    assert.deepEqual(have(buttons, "type"), ["button", "button"]);
    assert.deepEqual(have(buttons, "aria-keyshortcuts"), ["Shift+Enter", "Shift+Enter"]);
  }
});

test("the row of a bulb works with the keyboard", () => {
  const [card, popup] = plain();

  for (const [what, button] of Object.entries(BUTTONS)) {
    const [asked, calls] = button === lamp ? [[], [toggled(2)]] : [["light.spot_2"], []];
    for (const key of ["Enter", " "]) {
      enter(button(popup, "Spot 2"), key);
      const did = [home.asked.splice(0), home.calls.splice(0)];
      assert.deepEqual(did, [asked, calls], `the key "${key}" on ${what}`);
      closed();
    }
    // A key that is held down repeats itself. The bulb is not switched again and again.
    assert.ok(fire(button(popup, "Spot 2"), "keydown", { key: "Enter", repeat: true }).prevented);

    // Enter and the space bar work with an effect too. Shift+Enter and the menu key open the dialog at any time.
    for (const effect of ["Runner Wave", "Solid"]) {
      change(card, LIGHT, "on", { effect });
      for (const key of ["Enter", " "]) {
        enter(button(popup, "Spot 2"), key);
        const did = [home.asked.splice(0), home.calls.splice(0)];
        assert.deepEqual(did, [asked, calls], `${what}, ${effect}, the key "${key}"`);
        closed();
      }
      // That is no click for the browser, so it switches nothing.
      assert.ok(fire(button(popup, "Spot 2"), "keydown", { key: "Enter", shiftKey: true }).prevented);
      assert.deepEqual(home.asked.splice(0), ["light.spot_2"], what);
      closed();
      assert.ok(fire(button(popup, "Spot 2"), "contextmenu", { button: 0 }).prevented);
      assert.deepEqual(home.asked.splice(0), ["light.spot_2"], what);
      closed();
    }
    assert.deepEqual(home.calls, [], what);
  }

  change(card, LIGHT, "on", { effect: "Solid", members: [{ entity_id: "light.spot_2", name: "Window" }] });
  home.asked.splice(0);
  enter(row(popup, "Window"));
  assert.deepEqual(home.asked, ["light.spot_2"]);
});

test("a row is as high as one of Home Assistant's, and its icon and its name are as on the tile", () => {
  const css = add().shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);
  const size = (...what) => measure(css)(...what);
  const [icon] = size(".icon", "width");

  assert.equal(rules[".bulb"]["grid-template-columns"], "auto minmax(0, 3fr) minmax(0, 4fr)");
  const [beside, gap] = [size(".bulb .icon", "margin-inline-end")[0], size(".bulb", "gap")[0]];
  assert.deepEqual([icon, beside + gap], [36, size(".row", "gap")[0]]);
  // A finger hits it over the whole height of the row, and no higher: there is the next bulb.
  const [around] = size(".icon::after", "inset");
  assert.deepEqual([size(".bulb", "min-height")[0], icon - 2 * around], [48, 48]);
  assert.equal(rules[".bulb .icon::after"], undefined);
  // The other button begins where that ends. So the two never overlap, also if one reads from the
  // right to the left, and the icon is at the other end.
  assert.deepEqual(size(".bulb .open", "inset-inline").slice(0, 2), [icon - around, -8]);
  assert.equal(icon - around, icon + beside);
  assert.equal(rules[".bulb .open"].inset, undefined);
});

test("a long name has two lines, and they fit into the row", () => {
  const css = add().shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);
  const { "-webkit-line-clamp": lines, "white-space": wraps } = rules[".bulb .name"];

  // Bulbs of one kind have names that begin alike, and with one line nobody could tell them apart.
  assert.deepEqual([lines, wraps], ["2", "normal"]);
  const line = measure(css)(":host", "font-size")[0] * Number(rules[":host"]["line-height"]);
  assert.ok(lines * line <= measure(css)(".bulb", "min-height")[0]);
});

test("the button with the name goes on to the end of the row, below the slider", () => {
  const [card, popup] = plain();
  const css = card.shadowRoot.childNodes[0].textContent;
  const rules = rulesOf(css);
  const button = row(popup, "Spot 1");
  const parts = button.parentNode.childNodes;

  // Of two elements with a position, the one that comes later lies above the other.
  assert.ok(parts.indexOf(button) < parts.indexOf(spot(popup, "Spot 1")));
  const positions = [".bulb", ".open", ".slider"].map((part) => rules[part].position);
  assert.deepEqual(positions, ["relative", "absolute", "relative"]);
  for (const name of [".name", ".bulb .name"]) assert.equal(rules[name].position, undefined); // so it lies above that

  assert.equal(rules.button.cursor, "pointer");
  assert.equal(rules[".bulb[data-playing] .name"], undefined);
  assert.equal(rules[".bulb .name"].color, undefined); // so all others have the colour of a text
});

test("a bulb without a connection has nothing to switch and to set, but its dialog opens", () => {
  const [card, popup] = plain();

  for (const lost of ["unavailable", "unknown"]) {
    change(card, "light.spot_1", lost);
    const [icon, name] = [lamp(popup, "Spot 1"), row(popup, "Spot 1")];
    for (const one of [icon, spot(popup, "Spot 1")]) assert.equal(one.getAttribute("aria-disabled"), "true", lost);
    assert.equal(name.getAttribute("aria-disabled"), null, lost);
    assert.deepEqual(labels([icon, name]), ["Spot 1: hold for its own card", "Spot 1: all controls"], lost);

    drag(icon, [20, 20]);
    lift(icon, [20, 20]);
    for (const key of ["Enter", " "]) enter(icon, key);
    assert.deepEqual([home.asked, home.calls, popup.open], [[], [], true], lost);

    // As on Home Assistant's own cards, one can see there since when it has been gone.
    click(name);
    closed();
    drag(icon, [20, 20]);
    mock.timers.tick(500);
    lift(icon, [20, 20]);
    closed();
    assert.deepEqual([home.asked.splice(0), home.calls], [["light.spot_1", "light.spot_1"], []], lost);
  }

  change(card, "light.spot_1", "on");
  assert.equal(lamp(popup, "Spot 1").getAttribute("aria-disabled"), null);
  click(lamp(popup, "Spot 1")); // it has come back
  assert.deepEqual(home.calls, [toggled(1)]);
});

test("when one closes the dialog of a bulb, the popup is there again as it was, for the next bulb", () => {
  const [card, popup] = plain();
  turn(popup, "Color temperature");
  body(popup).scrollTop = 120;

  click(row(popup, "Spot 2"));
  change(card, "light.spot_2", "on", { brightness: 255 });
  closed("dialog-of-something-else"); // which was opened from there
  assert.equal(popup.open, false);
  closed();

  assert.equal(popup.open, true);
  assert.equal(document.focused, row(popup, "Spot 2"));
  drag(lamp(popup, "Spot 1"), [20, 20]);
  mock.timers.tick(500);
  closed();
  assert.equal(document.focused, lamp(popup, "Spot 1")); // the one that has opened it
  click(row(popup, "Spot 1"));
  closed();
  click(lamp(popup, "Spot 1")); // which opens nothing, so the focus stays where it is
  assert.equal(document.focused, row(popup, "Spot 1"));
  assert.equal(body(popup).scrollTop, 120);
  assert.deepEqual(pressed(get(popup, "group", "What to change")), ["Color temperature"]);
  assert.deepEqual(bulbs(popup), [["Spot 1", "100 %"], ["Spot 2", "100 %"]]);

  click(get(popup, "button", "Close"));
  closed(); // that of another light, some time later
  assert.equal(popup.open, false);
});

test("when the popup has come back and one closes it, the focus is on the tile again", () => {
  const [card, popup] = plain();
  click(row(popup, "Spot 2"));
  closed();
  document.focused = null; // a browser would give it back to Home Assistant's dialog, which is gone

  click(get(popup, "button", "Close"));
  assert.equal(document.focused, get(card, "button", "Shelf"));

  // Otherwise the browser does this by itself, and the popup may have come from the icon.
  opened(card);
  document.focused = null;
  click(get(popup, "button", "Close"));
  assert.equal(document.focused, null);
});

test("the popup does not come back to somebody who has gone on to something else", () => {
  const leave = {
    "the page is another one": (card) => {
      card.remove();
      card.disconnectedCallback();
    },
    "the card has another configuration": (card) => card.setConfig({ entity: "light.other" }),
    "another card has opened a dialog": () => fire(page, "hass-more-info", { detail: { entityId: "light.other" } }),
  };

  for (const [why, leaves] of Object.entries(leave)) {
    const [card, popup] = plain();
    click(row(popup, "Spot 1"));
    leaves(card);
    closed();
    assert.equal(popup.open, false, why);
  }
});

test("the popup can be opened again before Home Assistant says that its dialog is closed", () => {
  const [card, popup] = plain();
  click(row(popup, "Spot 1"));

  opened(card);
  closed();
  assert.equal(popup.open, true);
  click(get(popup, "button", "Close"));
  closed();
  assert.equal(popup.open, false);
});

test("the popup comes back with a bulb still there if an effect has started, or without it if it is gone", () => {
  {
    const [card, popup] = plain();
    click(row(popup, "Spot 1"));
    change(card, LIGHT, "on", { effect: "Candle" });
    closed();

    assert.equal(popup.open, true);
    assert.equal(row(popup, "Spot 1").getAttribute("aria-label"), "Spot 1: all controls");
    home.asked.splice(0);
    click(row(popup, "Spot 1"));
    assert.deepEqual(home.asked, ["light.spot_1"]); // it opens as ever
  }
  {
    const [card, popup] = plain();
    click(row(popup, "Spot 1"));
    change(card, LIGHT, "on", { members: [{ entity_id: "light.spot_2", name: "Spot 2" }] });
    closed();

    assert.equal(popup.open, true);
    assert.equal(row(popup, "Spot 1"), undefined);
  }
  {
    const [card, popup] = plain();
    drag(lamp(popup, "Spot 2"), [20, 20]);
    mock.timers.tick(500);
    change(card, LIGHT, "on", { members: [{ entity_id: "light.spot_2", name: "Spot 2" }] });
    closed();

    // Its row is a new one now, and nobody has pressed anything in there.
    assert.equal(document.focused, row(popup, "Spot 2"));
  }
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

test("the guide says what every preset does", () => {
  const guide = readFileSync(new URL("../../docs/guide.md", import.meta.url), "utf8");
  const cell = "(none|the same|`(?:color_temp_kelvin|rgb_color)` .+?)";
  const rows = [...guide.matchAll(new RegExp(`^\\| ([\\w ]+) \\| ${cell} \\| ${cell} \\|$`, "gm"))];
  const described = (column) =>
    rows.map(([, name, ...cells]) => [name, cells[column] === "the same" ? cells[0] : cells[column]])
      .filter(([, told]) => told !== "none")
      .map(([name, told]) => [name, ...told.match(/^`(\w+)` (.+)$/).slice(1)])
      .map(([name, key, value]) => [name, { [key]: JSON.parse(value) }]);

  const presets = (...modes) =>
    presetsOf({ state: "on", attributes: { ...home.states[LIGHT].attributes, supported_color_modes: modes } })
      .map(({ name, data }) => [name, data]);
  assert.deepEqual(described(0), presets("color_temp", "rgb"));
  assert.deepEqual(described(1), presets("rgb"));
});

test("everything that can be configured is in the visual editor", () => {
  const { schema, computeLabel } = FauxledCard.getConfigForm();

  const others = ["palette_entity", "direction_entity", "seconds_entity"];
  assert.deepEqual(schema.map((field) => field.name), ["entity", "name", "icon", ...others]);
  assert.deepEqual(schema[0], { name: "entity", required: true, selector: { entity: { domain: "light", integration: "fauxled" } } });
  assert.deepEqual(schema[2].selector.select.options.map((icon) => icon.value), ["bulb", "spot", "strip"]);
  const domains = schema.slice(3).map(({ selector: { entity } }) => `${entity.integration} ${entity.domain}`);
  assert.deepEqual(domains, ["fauxled select", "fauxled select", "fauxled number"]);
  assert.equal(computeLabel({ name: "palette_entity" }), "Palette, if it is not found by itself");
  assert.equal(computeLabel({ name: "seconds_entity" }), "Seconds per spot, if it is not found by itself");
  assert.equal(computeLabel({ name: "entity" }), undefined); // Home Assistant has a label for it
});
