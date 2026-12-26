# ADR 0012: the frame rate slider goes up to sixty

Date: 25 December 2026 · Status: accepted · Scope: Phase 4, the integration and
`tools/bench_lights.py`

## Decision

1. **The slider Frame rate goes from 1 to 60 frames a second** (it went from 1 to 10). A frame is
   one command to every light of the strip, so the top is 60 commands a second to each light.
2. **A strip still starts at ten** ([ADR 0008](0008-frame-rate-and-load.md)). The part above ten is
   for tests, at Sander's request: to let the lights be asked more often than they answer, and to
   measure what the strip does then.
3. **The bench sets the slider to its highest for its test**, as before. It therefore asks up to 60
   frames a second now. In Readback a light that answers slowly is still skipped, so the framerate
   that the bench reports stays the lights' own; the work of drawing follows the frame rate.
4. Decision 2 of [ADR 0008](0008-frame-rate-and-load.md) (the slider from 1 to 10) is amended here.
   Its default of ten, its budget and the rest stand.

## Why

Sander, 25 December 2026: "For testing make the FPS slider go up to 60. FPS === commands per
second." The first real bulbs answer 531 ms per command ([Benchmarks.md](../../Benchmarks.md)).
To find out whether a light can take more, and what waiting costs, the strip has to be able to ask
for more than ten. With the delivery modes of [ADR 0011](0011-readback-or-send-only.md), a test at
a higher frame rate is also the way to see whether commands pile up at a slow light.

## What it costs, and what is not known

The work grows with the number of frames. Eight lights at ten frames a second took 4.8 % of a
core with all of Home Assistant ([ADR 0008](0008-frame-rate-and-load.md)). At sixty that would be
about six times as much; it has not been measured, and no light is known to answer sixty commands
a second.
