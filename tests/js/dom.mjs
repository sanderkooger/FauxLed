// As much of a browser as the card needs, so that its tests need no package: elements in a tree,
// events that bubble, and what a user finds on a page. Import this before the card.

class Style {
  setProperty(name, value) {
    this[name] = String(value);
  }

  getPropertyValue(name) {
    return this[name] ?? "";
  }
}

export class FakeElement {
  constructor(tag = "") {
    this.localName = tag;
    // Hidden from whoever prints an element. Otherwise a test that compares two of them would print
    // the whole page when it fails, many times over, and seem to hang.
    Object.defineProperty(this, "parentNode", { value: null, writable: true });
    this.childNodes = [];
    this.attributes = new Map();
    this.listeners = new Map();
    this.style = new Style();
    this.hidden = false;
    this.open = false; // for a dialog
    this.rect = { left: 0, top: 0, width: 200, height: 200 };
  }

  // --- the tree ---

  append(...nodes) {
    for (const node of nodes) {
      const child = typeof node === "string" ? Object.assign(new FakeElement("#text"), { data: node }) : node;
      child.remove();
      child.parentNode = this;
      this.childNodes.push(child);
    }
  }

  remove() {
    const siblings = this.parentNode?.childNodes;
    siblings?.splice(siblings.indexOf(this), 1);
    this.parentNode = null;
  }

  replaceChildren(...nodes) {
    for (const child of [...this.childNodes]) child.remove();
    this.append(...nodes);
  }

  get textContent() {
    return this.data ?? this.childNodes.map((child) => child.textContent).join("");
  }

  set textContent(text) {
    this.replaceChildren(String(text));
  }

  attachShadow() {
    this.shadowRoot = new FakeElement("#shadow-root");
    this.shadowRoot.parentNode = this;
    return this.shadowRoot;
  }

  // --- attributes ---

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  // --- events ---

  addEventListener(type, listener, { once, signal } = {}) {
    const stop = () => this.listeners.set(type, this.listeners.get(type).filter((one) => one !== heard));
    const heard = (event) => {
      if (once) stop();
      listener(event);
    };
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), heard]);
    signal?.addEventListener("abort", stop);
  }

  /** What `fire()` makes goes up to the window, and an event of the card as far as in a browser. */
  dispatchEvent(event) {
    const { bubbles = true, composed = true } = event;
    const set = (name, value) => Object.defineProperty(event, name, { value, configurable: true });
    let stopped = false;
    set("target", this);
    set("stopPropagation", () => {
      stopped = true;
    });
    for (let node = this; node && !stopped; node = bubbles && above(node, composed)) {
      set("currentTarget", node);
      for (const listener of node.listeners.get(event.type) ?? []) listener(event);
    }
    return !stopped;
  }

  focus() {
    const before = globalThis.document.focused;
    globalThis.document.focused = this;
    before?.dispatchEvent({ type: "focusout" });
    this.dispatchEvent({ type: "focusin" });
  }

  // --- what only some elements have ---

  getBoundingClientRect() {
    return this.rect;
  }

  setPointerCapture() {}

  scrollIntoView() {}

  /** Like a browser, it refuses what is open already, and what is not on the page. */
  showModal() {
    let top = this;
    while (top.parentNode) top = top.parentNode;
    if (this.open || top.localName !== "body") throw new Error("InvalidStateError");
    this.open = true;
  }

  close() {
    if (!this.open) return;
    this.open = false;
    this.dispatchEvent({ type: "close", bubbles: false });
  }

  getContext() {
    return {
      createImageData: (width, height) => ({ width, height, data: new Uint8ClampedArray(4 * width * height) }),
      putImageData: () => {}, // it keeps no picture, because a test that fails would print all of it
    };
  }
}

/** Returns what an event comes to next. Only one that is `composed` leaves a shadow root. */
function above(node, composed) {
  if (node.localName === "body") return globalThis.window;
  return node.localName === "#shadow-root" && !composed ? null : node.parentNode;
}

/** What a browser knows about custom elements. */
export class Registry {
  #elements = new Map();
  #waiting = [];

  get(name) {
    return this.#elements.get(name);
  }

  define(name, element) {
    if (this.#elements.has(name)) throw new Error(`${name} is already defined`);
    this.#elements.set(name, element);
    for (const [wanted, resolve] of this.#waiting) if (wanted === name) resolve(element);
  }

  whenDefined(name) {
    if (this.#elements.has(name)) return Promise.resolve(this.get(name));
    return new Promise((resolve) => this.#waiting.push([name, resolve]));
  }
}

globalThis.customElements = new Registry();
globalThis.HTMLElement = FakeElement;
globalThis.window = new FakeElement("window");
globalThis.document = {
  focused: null,
  createElement: (tag) => new FakeElement(tag),
  createElementNS: (_, tag) => new FakeElement(tag),
};

// --- what a user does ----------------------------------------------------------------------------

/** Lets something happen to an element, and returns the event. */
export function fire(element, type, details = {}) {
  const event = { type, prevented: false, ...details };
  event.preventDefault = () => {
    event.prevented = true;
  };
  event.passed = element.dispatchEvent(event); // whether Home Assistant hears of it
  return event;
}

export const click = (element) => fire(element, "click", { clientX: 1, clientY: 1 });

/** Presses keys one after another, and lets go of each. */
export function press(element, ...keys) {
  for (const key of keys) {
    fire(element, "keydown", { key });
    fire(element, "keyup", { key });
  }
}

/** Presses Enter or the space bar. A browser makes a click of it, on a button that can be seen. */
export function enter(element, key = "Enter") {
  const { prevented } = fire(element, "keydown", { key });
  fire(element, "keyup", { key });
  if (element.localName === "button" && shown(element) && !prevented) fire(element, "click", { detail: 0 });
}

/** Puts a finger on an element and moves it to other places, without lifting it. */
export function drag(element, ...places) {
  const [first, ...others] = places.map(([clientX, clientY = 100]) => ({ clientX, clientY, pointerId: 1, button: 0 }));
  fire(element, "pointerdown", first);
  for (const place of others) fire(element, "pointermove", place);
}

export function lift(element, [clientX, clientY = 100]) {
  fire(element, "pointerup", { clientX, clientY, pointerId: 1, button: 0 });
  fire(element, "click", { clientX, clientY });
}

// --- what a user finds ---------------------------------------------------------------------------

const ROLES = { button: "button", dialog: "dialog", h2: "heading" };

function* below(node) {
  yield node;
  if (node.shadowRoot) yield* below(node.shadowRoot);
  for (const child of node.childNodes) yield* below(child);
}

function shown(node) {
  for (let one = node; one; one = one.parentNode) {
    if (one.hidden || (one.localName === "dialog" && !one.open)) return false;
  }
  return true;
}

function nameOf(node, root) {
  const labels = node.getAttribute("aria-labelledby")?.split(" ") ?? [];
  const texts = [...below(root)].filter((one) => labels.includes(one.getAttribute("id")));
  return node.getAttribute("aria-label") ?? (texts.map((one) => one.textContent).join(" ") || node.textContent);
}

/** Returns everything with a role that can be seen, in the order of the page. */
export function every(root, role) {
  return [...below(root)].filter(
    (node) => (node.getAttribute("role") ?? ROLES[node.localName]) === role && shown(node),
  );
}

/** Returns what has this role and a name that begins like this, or undefined. */
export function look(root, role, name) {
  return every(root, role).find((node) => nameOf(node, root).startsWith(name));
}

/** The same for something that has to be there. */
export function get(root, role, name) {
  const found = look(root, role, name);
  const others = every(root, role).map((node) => nameOf(node, root));
  if (!found) throw new Error(`there is no ${role} called ${name}, only: ${others.join(", ")}`);
  return found;
}

/** Returns all text that can be seen, as if it was read from top to bottom. */
export function read(root) {
  const texts = [...below(root)].filter((node) => node.data !== undefined && shown(node));
  return texts
    .filter((node) => node.parentNode.localName !== "style")
    .map((node) => node.data)
    .join("\n");
}
