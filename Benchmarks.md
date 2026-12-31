# Benchmarks

How many frames a second FauxLed reaches on real bulbs, measured by the people who own them.
`tools/bench_lights.py` writes the table; do not edit it by hand.
[The guide](docs/guide.md#try-a-change-on-your-own-lights) says how to add your bulbs.

<!-- tools/bench_lights.py writes the table from here -->

| Bulb type | Connected by | Bulbs | Delivery mode | Framerate | Slowest bulb | Latency | Tick rate | Effect | Duration | FauxLed | Home Assistant | Date |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| IKEA of Sweden KAJPLATS GU10 CWS 470lm | matter | 5 | Readback | 1.5 fps | 1.5 fps | 602 ms | 58.9 fps | Rainbow | 60 s | 0.3.0+20269b0 | 2026.12.3 | 2026-12-26 |
| IKEA of Sweden KAJPLATS GU10 CWS 470lm | matter | 5 | Send only | 1.4 fps | 1.1 fps | 620 ms | 59.2 fps | Rainbow | 60 s | 0.3.0+20269b0 | 2026.12.3 | 2026-12-26 |

<!-- to here -->

## What the framerate is

**The framerate is how many commands a bulb answers in a second, as the mean of all bulbs of the
strip.** It is a number for each bulb, not for the strip: five bulbs at 2 fps answer ten commands a
second together. In the delivery mode Send only, it is [something else](#what-it-is-in-send-only).

```text
framerate = commands that all bulbs answered ÷ seconds ÷ number of bulbs
```

- **What is counted.** A command tells one bulb the colour and the brightness of one frame. It
  counts once Home Assistant says that it was carried out. If Home Assistant only hands commands
  over, it counts once the bulb reports its new state, and not at all if that takes longer than a
  second.
- **What is not counted.** Frames that were dropped because the bulb was still busy with the one
  before, frames in which nothing changed, and commands that failed.
- **Over what time.** The strip shows Solid for 60 seconds, and goes from red to green to blue all
  that time. The clock runs until the last bulb has answered its last command, which takes a moment
  longer. FauxLed counts this itself, in its [self-test](docs/guide.md#self-test).
- **Why Solid.** It is the only effect that is made of frames. While it goes from one colour to the
  next, every bulb needs another colour in every frame, so it gets its next command as soon as it is
  free. In everyday use, a bulb that can fade [needs no frames any
  more](docs/adr/0003-driving-real-lights.md#plain-light-needs-no-frames). In the test it still gets
  them, because they show how much it can take. The rows from before December 28 were measured with
  WLED's effect Rainbow, which FauxLed [does not have any
  more](docs/adr/0024-the-legacy-family-is-removed.md). That gave every bulb another colour in every
  frame too, so the numbers can be compared.
- **The most there can be** is 60 fps, the highest the slider Frame rate goes (see
  [ADR 0012](docs/adr/0012-frame-rate-slider-up-to-sixty.md)). The script sets the slider to that for
  the test, and back afterwards.

It says how fast the bulbs take commands, not how smooth the light looks. A bulb that can fade does
so from one frame to the next, so 2 fps are no steps. And an answer only says that a bulb has the
command, not when its light has changed.

**A [native effect](docs/guide.md#native-effects) has no frames**, and needs far fewer commands. It
does not wait for answers either, so the latency does not slow it down. What counts for it is how
many commands all bulbs take together, which is the framerate times their number. The five bulbs
above have taken 7.5 a second, and at 0.5 seconds per spot, they get up to ten.
[The guide](docs/guide.md#seconds-per-spot) says what happens if that is too much for them.

## What it is in Send only

A strip has two [delivery modes](docs/guide.md#delivery-mode), and each row says which one was on.
In **Readback**, a bulb gets its next command once it has answered the last one, and everything is
as described above. In **Send only**, nobody waits for that. If you run the script with
`--delivery-mode send_only`, a command counts as soon as Home Assistant has accepted it. Then three
columns mean something else:

| Column | In Readback | In Send only |
|---|---|---|
| Framerate, Slowest bulb | commands that a bulb answered in a second | commands for a bulb that Home Assistant accepted in a second |
| Latency | how long a bulb took to answer | how long Home Assistant took to accept a command |

- **A row in Send only does not say how fast the bulbs are.** They may carry out a command later, or
  never, and no number here shows that. So 60 fps in Send only are not better than 2 fps in
  Readback.
- **Two rows for the same bulbs say where the time goes.** If Send only has more frames, Home
  Assistant only hands the commands over, and Readback waits for what the bulbs report. If both are
  equally slow, Home Assistant itself waits for an answer to each command, and Send only cannot
  change that. [ADR 0011](docs/adr/0011-readback-or-send-only.md#what-home-assistant-waits-for) says
  which integrations do so. Matter, Hue and ZHA are among them.

## The columns

| Column | Meaning |
|---|---|
| Bulb type | Maker and model, as Home Assistant has them. If there are several, the number of each is in brackets. |
| Connected by | The integration that Home Assistant reaches the bulbs with. The same bulb can be much faster with another one. |
| Bulbs | How many bulbs the strip has. They share a network, so more of them can be slower. |
| Delivery mode | What the strip waited for, and so [what the next three columns count](#what-it-is-in-send-only) |
| Framerate | See above |
| Slowest bulb | The framerate of the slowest one |
| Latency | How long a bulb usually takes to answer: the median of its last 50 commands, and of these the median of all bulbs. In Send only, how long Home Assistant takes. |
| Tick rate | How many frames a second the strip has drawn. Well below 10, the computer was too slow, and not the bulbs. |
| Effect, Duration | What the strip showed, and for how long. Rainbow was one of WLED's effects. |
| FauxLed | The version, and after the plus sign a fingerprint of its code. `uv run python tools/bench_lights.py --version` shows that of a checkout. |
| Home Assistant | Its version |
| Date | The day of the measurement |

There is one row for each combination of bulb type, connection, number of bulbs and delivery mode. A
new run replaces it, so the table shows the latest result and not the best one.

A row is only written if every effect of the self-test passed and Home Assistant refused no command
of the benchmark. In Readback, it also has to hear back from the bulbs. If it only assumes what they
show, nobody knows how many frames arrived.
