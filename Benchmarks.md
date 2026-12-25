# Benchmarks

How many frames a second FauxLed reaches on real bulbs, measured by the people who own them.
`tools/bench_lights.py` writes the table; do not edit it by hand.
[The guide](docs/guide.md#try-a-change-on-your-own-lights) says how to add your bulbs.

<!-- tools/bench_lights.py writes the table from here -->

| Bulb type | Connected by | Bulbs | Framerate | Slowest bulb | Latency | Tick rate | Effect | Duration | FauxLed | Home Assistant | Date |
|---|---|---|---|---|---|---|---|---|---|---|---|
| IKEA of Sweden KAJPLATS GU10 CWS 470lm | matter | 5 | 1.6 fps | 1.4 fps | 531 ms | 10.0 fps | Rainbow | 60 s | 0.0.1+90ccfb8 | 2026.12.3 | 2026-12-25 |

<!-- to here -->

## What the framerate is

**The framerate is how many commands a bulb answers in a second, as the mean of all bulbs of the
strip.** It is a number for each bulb, not for the strip: five bulbs at 2 fps answer ten commands a
second together.

```text
framerate = commands that all bulbs answered ÷ seconds ÷ number of bulbs
```

- **What is counted.** A command tells one bulb the colour and the brightness of one frame. It
  counts once Home Assistant says that it was carried out. If Home Assistant only hands commands
  over, it counts once the bulb reports its new state, and not at all if that takes longer than a
  second.
- **What is not counted.** Frames that were dropped because the bulb was still busy with the one
  before, frames in which nothing changed, and commands that failed.
- **Over what time.** The strip shows Rainbow for 60 seconds, with the settings that come with the
  effect. The clock runs until the last bulb has answered its last command, which takes a moment
  longer. FauxLed counts this itself, in its [self-test](docs/guide.md#self-test).
- **Why Rainbow.** Every bulb needs another colour in every frame, so it gets its next command as
  soon as it is free. In a calmer effect a bulb gets fewer frames because it needs fewer.
- **The most there can be** is 10 fps, since a strip draws ten frames a second. The script sets the
  slider **Frame rate** to that for the test, and back afterwards.

It says how fast the bulbs take commands, not how smooth the light looks. A bulb that can fade does
so from one frame to the next, so 2 fps are no steps. And an answer only says that a bulb has the
command, not when its light has changed.

## The columns

| Column | Meaning |
|---|---|
| Bulb type | Maker and model, as Home Assistant has them. If there are several, the number of each is in brackets. |
| Connected by | The integration that Home Assistant reaches the bulbs with. The same bulb can be much faster with another one. |
| Bulbs | How many bulbs the strip has. They share a network, so more of them can be slower. |
| Framerate | See above |
| Slowest bulb | The framerate of the slowest one |
| Latency | How long a bulb usually takes to answer: the median of its last 50 commands, and of these the median of all bulbs |
| Tick rate | How many frames a second the strip has drawn. Well below 10, the computer was too slow, and not the bulbs. |
| Effect, Duration | What the strip showed, and for how long |
| FauxLed | The version, and after the plus sign a fingerprint of its code. `uv run python tools/bench_lights.py --version` shows that of a checkout. |
| Home Assistant | Its version |
| Date | The day of the measurement |

There is one row for each combination of bulb type, connection and number of bulbs. A new run
replaces it, so the table shows the latest result and not the best one.

A row is only written if every effect of the self-test passed, every command of the benchmark was
carried out, and Home Assistant hears back from the bulbs. If it only assumes what they show, nobody
knows how many frames arrived.
