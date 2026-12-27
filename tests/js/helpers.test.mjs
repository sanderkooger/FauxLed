// What the card works out, without a page around it. Run with: node --test tests/js/*.test.mjs

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  abilitiesOf,
  colorsOf,
  companion,
  controlOf,
  effectsOf,
  entityOf,
  EVEN,
  fractionOf,
  gradientCss,
  hsAt,
  hsToRgb,
  kelvinToRgb,
  LOGARITHMIC,
  membersOf,
  numberAt,
  paceOf,
  palettesOf,
  partOf,
  percentOf,
  placeOf,
  PRESETS,
  presetsOf,
  rgbToHs,
  statusOf,
  temperatureCss,
  valueAt,
  wheelPixels,
} from "../../custom_components/fauxled/www/fauxled-card.js";

const STRIP = JSON.parse(readFileSync(new URL("strip.json", import.meta.url), "utf8"));
const LIGHT = STRIP["light.shelf"];
const PALETTE = STRIP["select.shelf_palette"];
const ORANGE = [255, 160, 0];
const BLACK = [0, 0, 0];

const light = (attributes, state = "on") => ({ state, attributes: { ...LIGHT.attributes, ...attributes } });

// --- the entities of a strip ---------------------------------------------------------------------

test("the bulbs of a strip are those that Home Assistant has, in the order of the strip", () => {
  const [on, off] = [light({}), light({}, "off")];
  const members = [{ entity_id: "light.b", name: "Left" }, { entity_id: "light.gone", name: "Gone" }, { entity_id: "light.a" }];

  assert.deepEqual(membersOf(light({ members }), { "light.a": on, "light.b": off }), [
    { id: "light.b", name: "Left", state: off },
    { id: "light.a", name: "light.a", state: on },
  ]);
  for (const none of [undefined, light({ members: undefined }), light({ members: null })]) {
    assert.deepEqual(membersOf(none, {}), []);
  }
});

test("the other entities of a strip are found by its name", () => {
  assert.equal(companion("light.living_spots", "palette"), "select.living_spots_palette");
  assert.equal(companion("light.living_spots", "direction"), "select.living_spots_direction");
});

// A strip that was put into a room after its first entities were there. Home Assistant 2026.12 puts the
// name of the room in front of the ID of every entity that comes later, and leaves the others as they are.
const MIXED = {
  palette: "select.living_spots_palette",
  direction: "select.living_room_living_spots_direction",
  seconds_per_spot: "number.living_room_living_spots_seconds_per_spot",
  speed: "number.living_spots_effect_speed",
};

/** Returns a home with these entities, and with a registry if they are given by their devices. */
function homeOf(ids, devices) {
  const entities = Object.entries(devices ?? {}).flatMap(([device_id, of]) => of.map((id) => [id, { device_id }]));
  return {
    states: Object.fromEntries(ids.map((id) => [id, { state: "on", attributes: {} }])),
    entities: devices && Object.fromEntries(entities),
  };
}

const found = (hass, light) =>
  Object.fromEntries(Object.keys(MIXED).map((control) => [control, entityOf(hass, light, control)]));
const NONE = { palette: undefined, direction: undefined, seconds_per_spot: undefined, speed: undefined };

test("an entity that has the name of the strip is the one, whatever else there is", () => {
  const usual = {
    palette: "select.shelf_palette",
    direction: "select.shelf_direction",
    seconds_per_spot: "number.shelf_seconds_per_spot",
    speed: "number.shelf_effect_speed",
  };
  const others = Object.values(usual).map((id) => id.replace("shelf", "attic_shelf"));
  const ids = [...others, "light.shelf", ...Object.values(usual)];

  assert.deepEqual(found(homeOf(ids), "light.shelf"), usual);
  assert.deepEqual(found(homeOf(ids, { strip: ids }), "light.shelf"), usual);
});

test("an entity with the name of the room in its ID is found by the device of the strip", () => {
  const strip = ["light.living_spots", ...Object.values(MIXED)];
  const other = ["light.spots", "number.kitchen_spots_effect_speed", "number.kitchen_spots_master_speed"];

  // In whatever order Home Assistant lists them.
  for (const ids of [[...strip, ...other], [...other, ...strip].reverse()]) {
    const hass = homeOf(ids, { strip, other });
    assert.deepEqual(found(hass, "light.living_spots"), MIXED);
    assert.deepEqual(found(hass, "light.spots"), { ...NONE, speed: "number.kitchen_spots_effect_speed" });
  }
});

test("the registry knows an entity by its kind, even if its ID says nothing", () => {
  const hass = homeOf(["light.shelf", "number.a", "number.b", "select.c", "sensor.d"], {
    strip: ["light.shelf", "number.a", "number.b", "select.c", "sensor.d"],
  });
  assert.deepEqual(found(hass, "light.shelf"), NONE);

  hass.entities["number.a"].translation_key = "speed";
  hass.entities["number.b"].translation_key = "seconds_per_spot";
  hass.entities["select.c"].translation_key = "palette";
  hass.entities["sensor.d"].translation_key = "direction"; // which has to be a list
  const renamed = { ...NONE, palette: "select.c", seconds_per_spot: "number.b", speed: "number.a" };
  assert.deepEqual(found(hass, "light.shelf"), renamed);

  // Somebody may even have given another one an ID that would fit.
  hass.entities["number.a_effect_speed"] = { device_id: "strip", translation_key: "intensity" };
  hass.entities["number.0_effect_speed"] = { device_id: "strip", translation_key: "master_speed" };
  assert.deepEqual(found(hass, "light.shelf"), renamed);
});

test("an entity of another device is not the one, however well its name fits", () => {
  // The room of one strip and its name make the name of the other one.
  const spots = ["light.spots", "number.living_spots_effect_speed"];
  const living = ["light.living_spots", "number.living_spots_effect_speed_2"];
  const hass = homeOf([...spots, ...living], { spots, living });

  assert.equal(entityOf(hass, "light.spots", "speed"), "number.living_spots_effect_speed");
  assert.equal(entityOf(hass, "light.living_spots", "speed"), undefined);
  hass.entities["number.living_spots_effect_speed_2"].translation_key = "speed";
  assert.equal(entityOf(hass, "light.living_spots", "speed"), "number.living_spots_effect_speed_2");
});

test("without a registry, an entity is found by the name of the strip in its ID", () => {
  const ids = ["light.living_spots", "light.spots", ...Object.values(MIXED)];

  for (const order of [ids, [...ids].reverse()]) {
    for (const hass of [homeOf(order), { ...homeOf(order), entities: {} }]) {
      assert.deepEqual(found(hass, "light.living_spots"), MIXED);
      // Those also end like "spots". But they fit the name of the other strip better.
      assert.deepEqual(found(hass, "light.spots"), NONE);
    }
  }
  // If there are two of them, it is always the same one.
  const two = ["number.b_shelf_effect_speed", "number.a_shelf_effect_speed"];
  for (const order of [two, [...two].reverse()]) {
    assert.equal(entityOf(homeOf(order), "light.shelf", "speed"), "number.a_shelf_effect_speed");
  }
  assert.equal(entityOf(homeOf(["number.bookshelf_effect_speed"]), "light.shelf", "speed"), undefined);
});

test("a strip without other entities is no error", () => {
  assert.deepEqual(found({ states: {} }, "light.shelf"), NONE);
  assert.deepEqual(found(homeOf(["light.shelf"], { strip: ["light.shelf"] }), "light.shelf"), NONE);
});

test("the brightness is a percentage, and never 0 while the strip is on", () => {
  assert.equal(percentOf(light({ brightness: 255 })), 100);
  assert.equal(percentOf(light({ brightness: 158 })), 62);
  assert.equal(percentOf(light({ brightness: 1 })), 1);
  assert.equal(percentOf(light({ brightness: 255 }, "off")), 0);
  assert.equal(percentOf({ state: "on", attributes: {} }), 100); // a light that cannot be dimmed
  assert.equal(percentOf(undefined), 0);
});

test("the state says what is on, and how fast a native effect is", () => {
  const status = (state) => statusOf({}, state).join(" · ");

  assert.equal(status(LIGHT), "On · Aurora (native) · 4 s/spot");
  assert.equal(status(light({ seconds_per_spot: 0.7 })), "On · Aurora (native) · 0.7 s/spot");
  // Spread stands still, and WLED's effects have a speed instead.
  assert.equal(status(light({ effect: "Spread", controls: { palette: "Its colors" } })), "On · Spread");
  assert.equal(status(light({ effect: "L-Rainbow", controls: { speed: "Speed" } })), "On · L-Rainbow");
  assert.equal(status(light({ effect: "Solid", controls: { color1: "Fx" } })), "On");
  assert.equal(status(light({ effect: null }, "off")), "Off");
  assert.equal(status({ state: "unavailable", attributes: {} }), "Unavailable");
  assert.equal(status({ state: "on", attributes: {} }), "On");
  assert.equal(status(undefined), "Not found");
});

test("the state is in the language and the numbers of the user", () => {
  const hass = {
    formatEntityState: (state) => ({ on: "Aan" })[state.state],
    formatEntityAttributeValue: ({ attributes }, name) => String(attributes[name]).replace(".", ","),
  };

  assert.deepEqual(statusOf(hass, light({ seconds_per_spot: 0.7 })), ["Aan", "Aurora (native)", "0,7 s/spot"]);
});

// --- what its lights can show --------------------------------------------------------------------

test("a light has colours, whites, both or neither", () => {
  const can = (...modes) => abilitiesOf(light({ supported_color_modes: modes }));

  assert.deepEqual(can("color_temp", "xy"), { color: true, white: true });
  for (const mode of ["hs", "rgb", "rgbw", "rgbww", "xy"]) assert.deepEqual(can(mode), { color: true, white: false }, mode);
  assert.deepEqual(can("color_temp"), { color: false, white: true });
  for (const mode of ["brightness", "onoff", "white"]) assert.deepEqual(can(mode), { color: false, white: false }, mode);
  assert.deepEqual(abilitiesOf({ state: "unavailable", attributes: {} }), { color: false, white: false });
  assert.deepEqual(abilitiesOf(undefined), { color: false, white: false });
});

test("the control that comes first is the one for what the light shows", () => {
  for (const mode of ["hs", "rgb", "rgbw", "rgbww", "xy"]) assert.equal(controlOf(light({ color_mode: mode })), "color", mode);
  assert.equal(controlOf(light({ color_mode: "color_temp" })), "white");
  for (const mode of ["brightness", "onoff", null, undefined]) assert.equal(controlOf(light({ color_mode: mode })), "level", mode);
  assert.equal(controlOf(undefined), "level");
});

// --- the presets ---------------------------------------------------------------------------------

test("the whites among the presets are spread evenly over what the light has", () => {
  const kelvins = (low, high) =>
    presetsOf(light({ supported_color_modes: ["color_temp"], min_color_temp_kelvin: low, max_color_temp_kelvin: high }))
      .map((preset) => preset.data.color_temp_kelvin);

  assert.deepEqual(kelvins(1801, 6535), [1801, 3379, 4957, 6535]);
  assert.deepEqual(kelvins(2700, 2700), [2700, 2700, 2700, 2700]); // a lamp with only one white
  assert.deepEqual(kelvins(undefined, undefined), [2000, 3500, 5000, 6500]); // one that does not say
});

test("a light without whites gets them as colours, and one without colours gets no others", () => {
  const presets = (...modes) => presetsOf(light({ supported_color_modes: modes })).map((preset) => preset.data);
  const colors = PRESETS.map((preset) => ({ rgb_color: preset.color }));

  assert.deepEqual(presets("rgb"), colors);
  assert.deepEqual(presets("color_temp", "rgb").slice(4), colors.slice(4));
  assert.ok(presets("color_temp").every((data) => "color_temp_kelvin" in data));
  assert.deepEqual(presets("brightness"), []);
  assert.deepEqual(presetsOf(undefined), []);
});

test("a preset is marked while the light shows it, however its bulbs have rounded it", () => {
  const marked = (attributes, state) => presetsOf(light(attributes, state)).filter((preset) => preset.chosen).map((preset) => preset.name);

  for (const { name, part, color } of PRESETS.slice(4)) {
    const [hue, saturation] = rgbToHs(color);
    assert.equal(part, undefined);
    for (const [turn, purity] of [[0, 0], [3, 0], [-3, 0], [0, 3], [0, -3]]) {
      assert.deepEqual(marked({ color_mode: "hs", hs_color: [hue + turn, saturation + purity] }), [name]);
    }
  }
  for (const [kelvin, names] of [[3379, ["Warm white"]], [3403, ["Warm white"]], [3425, []], [2590, []]]) {
    assert.deepEqual(marked({ color_mode: "color_temp", color_temp_kelvin: kelvin }), names, `${kelvin} K`);
  }
  assert.deepEqual(marked({ color_mode: "color_temp", color_temp_kelvin: null }), []);
  assert.deepEqual(marked({ color_mode: "hs", hs_color: rgbToHs(PRESETS[4].color) }, "off"), []);
});

test("no two presets are alike", () => {
  const places = PRESETS.map((preset) => placeOf(rgbToHs(preset.color)));

  places.forEach((one, i) => places.slice(i + 1).forEach((other) => {
    // A light that is as near as this to one of them is further from the others.
    assert.ok(Math.hypot(one.x - other.x, one.y - other.y) > 0.1, `${PRESETS[i].name} looks like another one`);
  }));
});

// --- effects -------------------------------------------------------------------------------------

test("the effects are those of the strip, in its order, with the one that is on", () => {
  const effects = effectsOf(LIGHT);

  assert.deepEqual(effects.map((effect) => effect.name), LIGHT.attributes.effect_list);
  assert.deepEqual(effects.filter((effect) => effect.chosen).map((effect) => effect.name), ["Aurora (native)"]);
});

test("an effect that does not suit the strip says why", () => {
  const refused = (state) => effectsOf(state).filter((effect) => effect.refused).map(({ name, refused }) => [name, refused]);

  assert.deepEqual(refused(LIGHT), [["Duet", "Duet is for at most 8 lights, and this strip has 9"]]);
  // An older FauxLed names the effect, but gives no reason.
  assert.deepEqual(refused(light({ unsuitable_reasons: undefined })), [["Duet", "Does not suit the lights of this strip"]]);
  assert.deepEqual(refused(light({ unsuitable_effects: undefined })), []);
});

test("a strip that says nothing has no effects", () => {
  assert.deepEqual(effectsOf({ state: "unavailable", attributes: {} }), []);
  assert.deepEqual(effectsOf(undefined), []);
});

// --- the pace ------------------------------------------------------------------------------------

test("a native effect has seconds per spot, and one of WLED's has a speed", () => {
  const pace = (attributes, state) => paceOf(light(attributes, state));

  assert.equal(paceOf(LIGHT), "seconds_per_spot");
  assert.equal(pace({ effect: "L-Rainbow", controls: { speed: "Speed", palette: "Color palette" } }), "speed");
  // Some have neither.
  assert.equal(pace({ effect: "Spread", controls: { palette: "What lies along the strip" } }), undefined);
  assert.equal(pace({ effect: "L-Fireworks", controls: { intensity: "Frequency" } }), undefined);
  assert.equal(pace({ effect: "Solid", controls: { color1: "Fx" } }), undefined);
  // A strip that is off has no effect, but it still says what the one needs that it goes on with.
  assert.equal(pace({ effect: null, controls: { speed: "Speed" } }, "off"), "speed");
  assert.equal(paceOf({ state: "unavailable", attributes: {} }), undefined);
  assert.equal(paceOf(undefined), undefined);
});

test("if a light does not say what an effect needs, the name of the effect decides", () => {
  const pace = (effect) => paceOf(light({ effect, controls: undefined }));

  assert.deepEqual(["Runner", "Aurora (native)"].map(pace), ["seconds_per_spot", "seconds_per_spot"]);
  assert.deepEqual(["L-Rainbow", "L-Aurora"].map(pace), ["speed", "speed"]);
  assert.deepEqual(["Solid", null, undefined].map(pace), [undefined, undefined, undefined]);
});

const SECONDS = STRIP["number.shelf_seconds_per_spot"].attributes;
const SPEED = STRIP["number.shelf_effect_speed"].attributes;

test("seconds per spot are on a logarithmic scale, from one end of the entity to the other", () => {
  const at = (part) => numberAt(part, SECONDS, LOGARITHMIC);

  assert.deepEqual([at(0), at(1)], [SECONDS.min, SECONDS.max]);
  assert.deepEqual([at(-0.2), at(7)], [0.1, 60]); // a finger beyond the ends
  assert.deepEqual([partOf(0.1, SECONDS, LOGARITHMIC), partOf(60, SECONDS, LOGARITHMIC)], [0, 1]);
  assert.deepEqual([0.25, 0.5, 0.75].map(at), [0.5, 2.4, 12.1]);
  // So the same way along the slider always makes them the same number of times larger.
  const part = (seconds) => partOf(seconds, SECONDS, LOGARITHMIC);
  for (const seconds of [0.1, 0.4, 3, 20]) {
    assert.ok(Math.abs(part(3 * seconds) - part(seconds) - Math.log(3) / Math.log(600)) < 1e-9);
  }
});

test("every number of seconds has its own place on the slider, and comes back from it", () => {
  let before = -1;
  for (let tenths = 1; tenths <= 600; tenths += 1) {
    const part = partOf(tenths / 10, SECONDS, LOGARITHMIC);
    assert.ok(part > before);
    assert.equal(numberAt(part, SECONDS, LOGARITHMIC), tenths / 10); // and not 0.30000000000000004
    before = part;
  }
  // The other way round, a finger gets the nearest number that the entity takes.
  for (let part = 0; part <= 1; part += 0.001) {
    const exact = 0.1 * 600 ** part;
    assert.ok(Math.abs(numberAt(part, SECONDS, LOGARITHMIC) - exact) <= 0.05 + 1e-9, `${part}`);
  }
});

test("a speed goes evenly from 0 to 255", () => {
  assert.deepEqual([-1, 0, 0.2, 0.5, 1, 2].map((part) => numberAt(part, SPEED, EVEN)), [0, 0, 51, 128, 255, 255]);
  for (let speed = 0; speed <= 255; speed += 1) {
    assert.equal(numberAt(partOf(speed, SPEED, EVEN), SPEED, EVEN), speed);
  }
});

test("a number is one that its entity takes, whatever its limits are", () => {
  const limits = { min: 0.3, max: 3.2, step: 0.5 }; // its steps begin at 0.3, and the last one is cut off
  assert.deepEqual([0, 0.5, 0.9, 1].map((part) => numberAt(part, limits, EVEN)), [0.3, 1.8, 2.8, 3.2]);
  // Nothing is so many times larger than 0, so a scale from there can only be an even one.
  const fromZero = { min: 0, max: 60, step: 0.1 };
  assert.equal(numberAt(0.5, fromZero, LOGARITHMIC), 30);
  assert.equal(partOf(30, fromZero, LOGARITHMIC), 0.5);
  assert.equal(numberAt(0.7, { min: 4, max: 4, step: 1 }, LOGARITHMIC), 4);
  assert.equal(partOf(4, { min: 4, max: 4, step: 1 }, LOGARITHMIC), 0);
  assert.equal(partOf(undefined, SECONDS, LOGARITHMIC), 0);
});

test("the table of the logarithmic scale is right", () => {
  const file = new URL("../../docs/adr/0022-a-card-like-home-assistants-own.md", import.meta.url);
  const [, section] = readFileSync(file, "utf8").split("### A logarithmic scale\n");
  const cells = section.split("\n#")[0].matchAll(/^\| ([\d.]+) \| (\d+) % \| (\d+) % \|$/gm);
  const rows = [...cells].map(([, ...row]) => row.map(Number));

  assert.ok(rows.length >= 5);
  assert.deepEqual([rows.at(0), rows.at(-1)], [[0.1, 0, 0], [60, 100, 100]]);
  for (const [seconds, ...percents] of rows) {
    const places = [LOGARITHMIC, EVEN].map((scale) => Math.round(100 * partOf(seconds, SECONDS, scale)));
    assert.deepEqual(places, percents, `${seconds}`);
  }
});

// --- palettes ------------------------------------------------------------------------------------

test("a gradient has every stop at its place", () => {
  assert.equal(
    gradientCss([[0, 255, 0, 0], [51, 0, 255, 0], [51, 1, 2, 3], [255, 0, 0, 255]], []),
    "linear-gradient(to right, rgb(255, 0, 0) 0%, rgb(0, 255, 0) 20%, rgb(1, 2, 3) 20%, rgb(0, 0, 255) 100%)",
  );
});

test("a stop can be one of the colours of the strip", () => {
  const colors = [ORANGE, [0, 0, 255], [9, 9, 9]];

  assert.equal(
    gradientCss([[0, 3], [128, 2], [255, 1]], colors, "to right in oklab"),
    "linear-gradient(to right in oklab, rgb(9, 9, 9) 0%, rgb(0, 0, 255) 50.2%, rgb(255, 160, 0) 100%)",
  );
  // A gradient of one stop is no CSS, so a single colour goes from one end to the other.
  assert.equal(gradientCss([[0, 1]], colors), "linear-gradient(to right, rgb(255, 160, 0) 0%, rgb(255, 160, 0) 100%)");
});

test("the colours of the strip come from whatever the light says of them", () => {
  assert.deepEqual(colorsOf(light({ colors: [[1, 2, 3], [4, 5, 6], [7, 8, 9]] })), [[1, 2, 3], [4, 5, 6], [7, 8, 9]]);
  assert.deepEqual(colorsOf(light({ colors: undefined, rgb_color: [1, 2, 3] })), [[1, 2, 3], BLACK, BLACK]);
  assert.deepEqual(colorsOf(light({ colors: undefined, hs_color: [240, 100] })), [[0, 0, 255], BLACK, BLACK]);
  assert.deepEqual(colorsOf(light({ colors: undefined })), [[255, 255, 255], BLACK, BLACK]);
  assert.deepEqual(colorsOf(undefined), [[255, 255, 255], BLACK, BLACK]);
});

test("every palette has a gradient, or says why there is none", () => {
  const palettes = palettesOf(PALETTE, light({ colors: [[1, 2, 3], [4, 5, 6], [7, 8, 9]] }));
  const { Party, ...others } = Object.fromEntries(palettes.map((palette) => [palette.name, palette]));

  assert.deepEqual(palettes.map((palette) => palette.name), PALETTE.attributes.options);
  assert.deepEqual(palettes.filter((palette) => palette.chosen).map((palette) => palette.name), ["Default"]);
  assert.match(Party.css, /^linear-gradient\(.*rgb\(155, 0, 213\) 0%, rgb\(189, 0, 184\) 6\.7%, /);
  assert.match(others["* Color 1"].css, /rgb\(1, 2, 3\) 0%/);
  assert.match(others["* Colors 1&2"].css, /rgb\(1, 2, 3\) 33\.3%, rgb\(4, 5, 6\) 66\.7%/);
  assert.match(others["* Color Gradient"].css, /rgb\(7, 8, 9\) 0%, rgb\(4, 5, 6\) 50\.2%, rgb\(1, 2, 3\) 100%/);
  assert.deepEqual([others.Default.css, others.Default.note], [undefined, "Every effect has its own"]);
  assert.deepEqual(
    [others["* Random Cycle"].css, others["* Random Cycle"].note],
    [undefined, "Random colors that keep changing"],
  );
});

test("the palettes of an older FauxLed have names, but no gradients", () => {
  const { gradients: _, ...attributes } = PALETTE.attributes;

  const palettes = palettesOf({ state: "Party", attributes }, LIGHT);

  assert.deepEqual(palettes.map((palette) => palette.name), PALETTE.attributes.options);
  assert.ok(palettes.every((palette) => palette.css === undefined && palette.note === undefined));
  assert.deepEqual(palettesOf(undefined, LIGHT), []);
  assert.deepEqual(palettesOf({ state: "unavailable", attributes: {} }, undefined), []);
});

// --- sliders -------------------------------------------------------------------------------------

test("a slider goes evenly from one end to the other", () => {
  assert.equal(valueAt(0, 1801, 6535), 1801);
  assert.equal(valueAt(0.5, 1801, 6535), 4168);
  assert.equal(valueAt(1, 1801, 6535), 6535);
  assert.equal(valueAt(-0.2, 1801, 6535), 1801); // a finger beyond the end
  assert.equal(valueAt(7, 0, 100), 100);
  for (const kelvin of [1801, 2700, 4000, 6535]) {
    assert.equal(valueAt(fractionOf(kelvin, 1801, 6535), 1801, 6535), kelvin);
  }
  assert.equal(fractionOf(9000, 1801, 6535), 1);
  assert.equal(fractionOf(undefined, 1801, 6535), 0);
  assert.equal(fractionOf(2700, 2700, 2700), 0); // a lamp with only one white
});

// --- colours -------------------------------------------------------------------------------------

test("hue and saturation become the brightest colour that has them", () => {
  assert.deepEqual(hsToRgb([0, 100]), [255, 0, 0]);
  assert.deepEqual(hsToRgb([60, 100]), [255, 255, 0]);
  assert.deepEqual(hsToRgb([240, 50]), [128, 128, 255]);
  assert.deepEqual(hsToRgb([123, 0]), [255, 255, 255]);
  assert.deepEqual(hsToRgb([360, 100]), [255, 0, 0]);
});

test("a colour has the same hue and saturation at any brightness", () => {
  assert.deepEqual(rgbToHs([255, 0, 0]), [0, 100]);
  assert.deepEqual(rgbToHs([0, 0, 40]), [240, 100]);
  assert.deepEqual(rgbToHs([255, 0, 255]), [300, 100]);
  assert.deepEqual(rgbToHs([80, 80, 80]), [0, 0]);
  assert.deepEqual(rgbToHs(BLACK), [0, 0]);
});

test("every hue and saturation comes back", () => {
  for (let hue = 0; hue < 360; hue += 7) {
    for (const saturation of [20, 55, 100]) {
      const [back, purity] = rgbToHs(hsToRgb([hue, saturation]));
      const away = Math.abs(back - hue) % 360;
      assert.ok(Math.min(away, 360 - away) < 1.5, `${hue} became ${back}`);
      assert.ok(Math.abs(purity - saturation) < 0.5, `${saturation} became ${purity}`);
    }
  }
});

test("a white has the colour that the core gives it", () => {
  // From temperature_to_rgb() in src/fauxled/color.py.
  const whites = [
    [1801, [255, 126, 0]],
    [2200, [255, 150, 47]],
    [2700, [255, 173, 88]],
    [4000, [255, 211, 165]],
    [5000, [255, 230, 208]],
    [6535, [255, 249, 255]],
    [9000, [214, 223, 255]],
  ];

  for (const [kelvin, expected] of whites) {
    const color = kelvinToRgb(kelvin);
    const off = color.map((channel, i) => Math.abs(channel - expected[i]));
    assert.ok(Math.max(...off) <= 1, `${kelvin} K is ${color} instead of ${expected}`);
  }
});

test("the temperatures of a slider are those of the light", () => {
  const css = temperatureCss(1801, 6535);

  assert.ok(css.startsWith(`linear-gradient(to right, rgb(${kelvinToRgb(1801).join(", ")}) 0%, `));
  assert.ok(css.endsWith(`, rgb(${kelvinToRgb(6535).join(", ")}) 100%)`));
});

// --- the colour wheel ----------------------------------------------------------------------------

test("the wheel has hues round about and white in the middle", () => {
  assert.deepEqual(hsAt(0, 0), [0, 0]);
  assert.deepEqual(hsAt(1, 0), [0, 100]);
  assert.deepEqual(hsAt(0, 1), [90, 100]);
  assert.deepEqual(hsAt(-0.5, 0), [180, 50]);
  assert.deepEqual(hsAt(0, -0.25), [270, 25]);
  assert.deepEqual(hsAt(3, 0), [0, 100]); // a finger outside picks the edge
  assert.deepEqual(hsAt(1, -0.0001), [0, 100]); // and never a hue of 360
});

test("the place of a colour on the wheel is where it is picked", () => {
  for (const color of [[0, 100], [45, 30], [200, 80], [359, 100], [0, 0]]) {
    const { x, y } = placeOf(color);
    assert.deepEqual(hsAt(x, y), color);
  }
});

test("the wheel shows at every place the colour that one picks there", () => {
  const size = 41;
  const pixels = wheelPixels(size);

  assert.equal(pixels.length, 4 * size * size);
  for (const [column, row] of [[20, 20], [40, 20], [20, 0], [30, 25], [3, 18]]) {
    const at = 4 * (row * size + column);
    const [x, y] = [column, row].map((place) => ((place + 0.5) / size) * 2 - 1);
    const picked = hsToRgb(hsAt(x, y));
    const drawn = [...pixels.slice(at, at + 3)];
    assert.ok(drawn.every((channel, i) => Math.abs(channel - picked[i]) <= 3), `${drawn} is not ${picked}`);
    assert.equal(pixels[at + 3], 255);
  }
});
