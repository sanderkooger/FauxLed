# ADR 0011: waiting for the lights, or not

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the integration and
`tools/bench_lights.py`

*Amended on 28 December 2026:* To compare both modes, the self-test now plays Solid, which fades
from colour to colour in it. Rainbow is removed ([ADR 0024](0024-the-legacy-family-is-removed.md)).
While a native effect is on, nobody waits for the lights any more, in either mode. A light gets its
next command as long as it has answered one of its last three
([ADR 0027](0027-the-pace-you-set.md#when-the-lights-cannot-keep-up)). That is much like the mode
that this record [leaves open](#left-open) at its end.

*Amended on 31 December 2026:* In both modes, a light that is off is switched on first, and FauxLed
compares what a light reports with what it was told
([ADR 0003](0003-driving-real-lights.md#bulbs-that-go-their-own-way)). A light that can fade gets no
frames any more, except for a fade of more than ten seconds. So the mode makes a difference for the
other lights, for such long fades and for the self-test. What a light has yet to hear of a change is
replaced by something newer then, and not dropped.

## Decision

1. **Every strip has a delivery mode**, which says when a light gets its next command. In
   **Readback**, that is once it has answered the last one, as before. This stays the default.
2. **In Send only, it is once Home Assistant's call has returned.** Nobody waits for the light.
3. **In both, a light gets one command at a time** (S6). What it has no time for is dropped.
4. **The mode is a list on the page of the strip**, a `select`. It can be changed at any time except
   during a self-test, and outlives a restart.
5. **Nothing is called an answer that nobody waited for.** There are two counters: what Home
   Assistant `accepted`, and what the light `answered`.

*Added on 26 December 2026:* native effects always wait, because the answer of a light tells them
when to go on. While one is on, the list is unavailable ([ADR 0013](0013-fades-next-to-frames.md)).
*(Since 28 December 2026, they never wait. The list is still unavailable, because it would make no
difference.)*

Codes such as S6 refer to [requirements.md](../requirements.md).

## The question

The first real bulbs took 531 ms to answer, and so they got 1.6 frames a second
([Benchmarks.md](../../Benchmarks.md)). Is it the bulbs that are slow, or only their answers? To
find out, one has to be able to leave out the waiting. So Send only is a measuring instrument first.
It is also for lights that show a command long before they report it.

## What Home Assistant waits for

FauxLed calls `light.turn_on` and waits until that returns, in both modes. **So Send only is faster
only if Home Assistant itself does not wait.** That depends on the integration of the light. We read
it in the source code of Home Assistant 2026.12.3 and the libraries that it uses:

| Integration | The call returns… | Send only |
|---|---|---|
| ESPHome | at once: the command is handed over | is faster, if the light reports late |
| MQTT, and so Zigbee2MQTT | once the message is sent, or the broker has confirmed it | is faster, if the light reports late |
| Matter | once the bulb has answered, twice in most frames | is the same |
| Hue | once the bridge has answered | is the same |
| ZHA, Z-Wave JS, WiZ | once the light has answered | is the same |

**For the bulbs in the question, the mode should make no difference.** They are connected by Matter.
For a frame with a colour, Home Assistant's Matter integration sends two commands: first the colour,
and once the bulb has answered that, its level or "on". It then waits for the second answer as well.
So the 531 ms are probably two rounds of about a quarter of a second each. FauxLed cannot leave out
either of them. That is what the code says; it has not been measured.

This is how the two modes compare at ten frames a second, with the fake lights of our tests:

| A light that… | Readback | Send only |
|---|---|---|
| answers after 531 ms, before the call returns | a command every 0.6 s | the same |
| reports 250 ms after the call has returned | every 0.3 s | every 0.1 s |
| never reports | every second | every 0.1 s |

## When a light is free

| After a command, | Readback | Send only |
|---|---|---|
| the call has not returned | busy | busy |
| the call returns after 10 ms or more | free; that was the answer | free |
| the call returns sooner | busy until the light reports a state, or for a second | free |
| the call ends in an error | free, after a pause that grows from none to 30 s | the same |
| the call takes ten seconds | called off, and counted as failed | the same |
| the light joins in | busy until it has its colour and has faded to its brightness | the same |
| the light has to come on first *(since 31 December 2026)* | busy until it says that it is on | the same, but for a second at most |

"Free" means that the next frame can send, which is up to 0.1 s later. A frame that finds the light
busy is dropped, never kept (S6). So Send only sends at most one command for each light and frame.
[ADR 0008](0008-frame-rate-and-load.md) has measured what that costs, with lights that were free at
every frame.

## Which entity

We were asked for a button. In Home Assistant, a `button` has no state, so nobody could see which
mode is on.

| | `switch` | `select` |
|---|---|---|
| On the page of the strip | "Send only", on or off | "Delivery mode", Readback or Send only |
| In the history, and in automations | `on`, of something that has to be explained | the name of the mode |
| Another mode later | needs an entity of another kind | is one more entry in the list |

So it is a `select`, like the palette. It is a setting of the strip and not a part of its look, so
it stands under "Configuration", next to the frame rate. Like that, it is stored in the options of
the config entry. The strip's light and the sensor "Highest latency" have the mode as an attribute.

## What the numbers mean

[The guide](../guide.md#what-the-numbers-mean) has them all. The reasons:

- **`accepted` and `answered` mean the same in both modes.** In Send only, `accepted` goes on and
  `answered` stands still. A self-test in Send only reports `answered: null`. A 0 would say that the
  light is dead, and the number of `accepted` that it had answered.
- **The latency is how long a command takes**: until the answer, or until the call returns. Those
  are two different things. So a change of the mode throws the old values away, and the sensor says
  so at once.
- **The self-test judges by what the mode waits for.** In Send only, a light passes that takes
  commands and does nothing. That is the price of not asking.

## Changing the mode on the way

- **A command that is under way ends as it began.** One from Readback still has to be answered, and
  its time is not measured any more.
- **Late reports could be taken for answers.** A light that was told ten things in the last second
  reports ten states in the next one. The first of them would count as the answer to the first
  command of Readback. So a light gets nothing until a second after its last command from Send only.
- **Then it joins in again**: it is told everything, because nobody knows what became of the
  commands before. It gets its colour at once and fades to its brightness in 0.75 seconds. *(Amended
  on 30 December 2026: up to 0.10.0, that was one fade, which
  [not every light can do](0003-driving-real-lights.md#a-colour-and-a-brightness-at-once). Amended
  on 31 December 2026: this is so if plain light is on. A light that is off, or in a native effect,
  is told everything anyway when plain light comes on.)*
- **A frame can be on its way through the worker thread** when the mode changes. If the light is not
  free any more, that frame is dropped.
- **A self-test keeps its mode**, because its report is about one. Whoever tries to change it is
  told that a test is running.

## The benchmark

`tools/bench_lights.py` measures in Readback, whatever the strip is set to, unless it is told
`--delivery-mode send_only`. Then the framerate counts the commands that Home Assistant accepted.
Afterwards the strip gets its own mode back. The table has a column for the mode, and the same bulbs
can have a row for each, so both stand side by side.

Bulbs whose state Home Assistant only assumes cannot be measured in Readback. In Send only they can,
since that asks for less.

We ran it in both modes against a Home Assistant 2026.12.3 of our own, with simulated lamps and in
real time. Rainbow for a minute gave:

| Lamps that… | Readback | Send only |
|---|---|---|
| answer after 530 ms, before the call returns | 1.7 fps, 532 ms | 1.7 fps, 532 ms |
| take a command at once, and report 350 ms later | 2.5 fps, 352 ms | 10.0 fps, 1 ms |

**That uncovered a mistake in the self-test.** At first, the second kind of lamp got 5.3 fps and
153 ms in Readback. The benchmark follows right after another test, whose last report was still to
come. It counted as the answer to the first command of the benchmark, that one's report for the
second, and so on to the end. Now a self-test first waits until a second has passed since the last
command. The first row of Benchmarks.md is not affected: with Matter, the call itself is the answer.

## Limits

- **A light can fall behind, and nobody sees it.** FauxLed has no queue, but there may be one behind
  Home Assistant: in the integration, the network or the light. We tried a fake light that takes
  every command at once and needs 250 ms to carry it out. After twelve seconds of Rainbow in Send
  only, no frame was dropped, the latency was 0 ms and nothing had failed. Then we switched the
  strip off, and the light went on for another 17 seconds. In Readback, it was off after 0.4.
- **Send only makes no light faster.** It only stops asking.
- **Readback has limits too**, and had them before. A light that reports later than a second is
  given up on, and its report counts for the next command. If a call takes 10 ms, it counts as an
  answer, even if only an MQTT broker was that slow.

## Left open

- **Real bulbs.** The two modes were not compared on real ones. That Matter is as slow in both is
  what its code says.
- **A mode that does not even wait for Home Assistant.** Only that could give a Matter bulb more
  commands than it answers. But then nothing limits how many calls are under way. A slow bulb would
  collect them until each is called off, which is the queue that S6 excludes, and errors would come
  long after their frame. It would need a limit of its own, such as two calls at a time. The list
  has room for a third mode.
