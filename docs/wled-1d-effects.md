# WLED's 1D effects — descriptions

The look of every WLED 1D effect as the legacy family (`L-…`) of FauxLed rendered it (v0.6.0, before the legacy family was removed). Each entry: the catalogue index, the code a strip saved, the name it was shown under, and what the effect was. This is the reference the native approximations are written against.

Count: 135 (Solid plus WLED's 134 one-dimensional effects).

## 0. Solid (`FX_MODE_STATIC`)

the whole strip in the first colour.

## 2. L-Blink (`FX_MODE_BLINK`)

Blink: the strip switches between the palette and the second colour, without fading.

"Duty cycle" is the part of the time in which the palette shows: never at 0, half at 128.

## 3. L-Breathe (`FX_MODE_BREATH`)

Breathe: the palette swells out of the second colour, sinks back into it and rests.

The palette never disappears completely, so the strip does not go dark between two breaths.

## 4. L-Wipe (`FX_MODE_COLOR_WIPE`)

Wipe: the palette replaces the second colour pixel by pixel, then the other way round.

Both passes run from the start to the end. The intensity is how soft the moving edge is: sharp at 0, one pixel wide at 128 and two at 255.

## 5. L-Wipe Random (`FX_MODE_COLOR_WIPE_RANDOM`)

Wipe Random: like Wipe, but every pass brings a new random colour from the palette.

## 6. L-Random Colors (`FX_MODE_RANDOM_COLOR`)

Random Colors: the whole strip fades to a new random colour of the palette now and then.

"Fade time" is the part of the time that it takes: a fifth at 128, and twice as much for every 64 steps.

## 7. L-Sweep (`FX_MODE_COLOR_SWEEP`)

Sweep: like Wipe, but every second pass goes back from the end to the start.

## 8. L-Dynamic (`FX_MODE_DYNAMIC`)

Dynamic: every pixel has a random colour of the palette, and at each step some get another one.

The intensity is how many pixels change at a step: one at 0, half of them at 128, as in WLED's preview, and all at 255. WLED's old wiki has only two cases: one pixel below 128, and all of them from there on. With "Smooth" they fade over instead of changing at once.

## 9. L-Colorloop (`FX_MODE_RAINBOW`)

Colorloop: the whole strip goes through the colours of the rainbow, or of a palette.

"Saturation" makes them paler: white at 0, and the full colours from 128 on, as in WLED's preview.

## 10. L-Rainbow (`FX_MODE_RAINBOW_CYCLE`)

Rainbow: the whole palette spread along the strip and moving.

"Size" is the number of rainbows on the strip: a quarter of one at 0, one at 128 and four at 255.

## 11. L-Scan (`FX_MODE_SCAN`)

Scan: a block of light wanders from the start of the strip to its end and back.

"# of dots" is the length of the block: one pixel at 0, a quarter of the strip more at 128 and half of it more at 255. The second colour lies around the block. "Overlay" leaves it out: WLED then shows the segment below, and as a strip here has none, it stays dark. WLED also offers a third colour, but nothing shows what for, so here it does nothing.

## 12. L-Scan Dual (`FX_MODE_DUAL_SCAN`)

Scan Dual: like Scan, but a second block comes from the other end, and they pass each other.

The second block is in the third colour. If that is black, which it is until somebody chooses one, or if a palette is chosen, both blocks look alike. Where they meet, the first one is on top.

## 13. L-Fade (`FX_MODE_FADE`)

Fade: the whole strip fades from the second colour to the palette and back, without a rest.

## 14. L-Theater (`FX_MODE_THEATER_CHASE`)

Theater: single lights with dark pixels between them move along like those of a cinema sign.

"Gap size" is the number of pixels between two lights: 2 at 0, as WLED describes it, 10 at 128 as in its preview, and 17 at 255. On a strip that is shorter than that, no pixel is lit now and then.

## 15. L-Theater Rainbow (`FX_MODE_THEATER_CHASE_RAINBOW`)

Theater Rainbow: like Theater, but all lights have the same colour, which slowly changes.

## 16. L-Running (`FX_MODE_RUNNING_LIGHTS`)

Running: smooth waves of the palette run over the second colour, to the end of the strip.

"Wave width" is the distance from one wave to the next: 2 pixels at 0, 8 at 128 and 32 at 255. WLED does not document whether narrow waves also follow each other faster. Here they do not.

## 17. L-Saw (`FX_MODE_SAW`)

Saw: like Running, but the waves rise fast and fall slowly, like the teeth of a saw.

"Width" is the distance from one wave to the next, as in Running.

## 18. L-Twinkle (`FX_MODE_TWINKLE`)

Twinkle: random pixels light up one after another and stay lit, until it starts over.

The intensity is how many pixels light up: one at 0, half of the strip at 128 and all of them at 255. Then it starts over. WLED's preview ends too early to show when it does.

## 19. L-Dissolve (`FX_MODE_DISSOLVE`)

Dissolve: pixel after pixel in random order takes on the first colour, then the second one again.

"Repeat speed" is how often such a pass begins, and "Dissolve speed" how fast the pixels follow each other in it. If a pass takes longer than the time until the next one, some pixels are left out. With "Complete" the next pass waits for them. "Random" gives every pixel a random colour each time: of the palette, or any hue while that is "Default". WLED names both checkboxes, but does not say what they do.

## 20. L-Dissolve Rnd (`FX_MODE_DISSOLVE_RANDOM`)

Dissolve Rnd: like Dissolve, but every pixel lights up in a random colour, a new one each time.

## 21. L-Sparkle Dark (`FX_MODE_FLASH_SPARKLE`)

Sparkle Dark: a strip that shows the palette, on which random pixels go dark for a moment.

It flashes in the second colour, which is black until somebody chooses one. WLED does not document the intensity. Here it is how often a pixel flashes: never at 0, every 2.6 seconds at 128, as in WLED's preview, and every 1.3 seconds at 255. "Overlay" leaves out the palette. WLED then shows the segment below, and as a strip here has none, the other pixels stay dark.

## 22. L-Sparkle+ (`FX_MODE_HYPER_SPARKLE`)

Sparkle+: like Sparkle Dark, but many random pixels flash together.

They are 27 of 100 pixels on average, as in WLED's preview, and at least one.

## 23. L-Strobe (`FX_MODE_STROBE`)

Strobe: the palette flashes up for a moment, on the whole strip in the second colour.

The speed is how often it flashes. A flash takes a little longer than a frame of 100 ms, so that none falls between two frames, unless the master speed is turned up. In WLED it is much shorter.

## 24. L-Strobe Rainbow (`FX_MODE_STROBE_RAINBOW`)

Strobe Rainbow: like Strobe, but every flash has the next colour of the rainbow.

## 25. L-Strobe Mega (`FX_MODE_MULTI_STROBE`)

Strobe Mega: several flashes in a row in the first colour, then a pause.

The second colour or a palette lies behind them. WLED does not document the sliders, and its flashes are too short for its preview to show them all. Here the intensity is the number of flashes in a row: 1 at 0, 5 at 128 and 8 at 255. The speed shortens the pause and not the time between two flashes, so that more speed does not make it flash faster.

## 26. L-Blink Rainbow (`FX_MODE_BLINK_RAINBOW`)

Blink Rainbow: like Blink, but the colour goes round the rainbow, one for the whole strip.

"Frequency" is how fast it does both, and "Blink duration" the part of the time in which it is on.

## 27. L-Android (`FX_MODE_ANDROID`)

Android: a section of the strip in the first colour runs in circles and grows and shrinks.

First its front runs ahead, then its back catches up. The second colour or a palette lies behind it. "Width" is how long it gets: one pixel at 0, half of the strip at 128 and nearly all of it at 255.

## 28. L-Chase (`FX_MODE_CHASE_COLOR`)

Chase: a block of the first colour, with one of the third behind it, runs in circles.

The second colour or a palette lies behind them. "Width" is the length of each block: one pixel at 0, and one more than a quarter of the strip at 255. On a short strip the blocks are shorter, because they leave one pixel to the background.

## 29. L-Chase Random (`FX_MODE_CHASE_RANDOM`)

Chase Random: like Chase, but the blocks leave a trail in a new random colour on every lap.

As in Chase, the blocks fill a strip of one or two bulbs, so there the trail cannot be seen.

## 30. L-Chase Rainbow (`FX_MODE_CHASE_RAINBOW`)

Chase Rainbow: like Chase, but over a background that goes through the rainbow.

The whole background has the same colour at a time. As in WLED's preview, the second colour leads here and the first one follows.

## 31. L-Chase Flash (`FX_MODE_CHASE_FLASH`)

Chase Flash: two pixels flash in the second colour, and with every flash they move on by one.

The rest of the strip shows the palette. In WLED's preview they move about four times a second. Here the steps are longer, so that a strip does not flash more than three times a second at the default speed.

## 32. L-Chase Flash Rnd (`FX_MODE_CHASE_FLASH_RANDOM`)

Chase Flash Rnd: like Chase Flash, but the pair leaves a new random colour behind on every lap.

It flashes in the first colour, and the second one lies ahead of it. WLED's preview looks like that on the first lap, and it shows no other. WLED's effect list says that the pair flashes in random colours.

## 33. L-Rainbow Runner (`FX_MODE_CHASE_RAINBOW_WHITE`)

Rainbow Runner: a block that changes colour runs in circles over a strip in the first colour.

"Size" is the width of the block, from one pixel at 0 to one more than half the strip at 255.

## 34. L-Colorful (`FX_MODE_COLORFUL`)

Colorful: red, amber, green and blue pixels take turns, and the pattern moves to the start.

"Saturation" makes the colours paler, as in Colorloop. A palette gives the pattern four colours of its own, from places at equal distances. WLED also offers three colours, but its previews do not show them, so here they do nothing.

## 35. L-Traffic Light (`FX_MODE_TRAFFIC_LIGHT`)

Traffic Light: red, yellow and green lamps along the strip go through the signals of a crossing.

Red is followed by red with yellow, by green, and by yellow. "US style" leaves out red with yellow: the higher it is, the shorter that lasts, and at 255 it is gone. Lamps that are off show the second colour or a palette. A strip of one or two bulbs lacks some of the lamps, so there every bulb shows a lamp that is on.

WLED's preview is too short for a whole round. It shows red with yellow for 2.4 seconds, and green for the other 11. Here red is as long as green, and yellow as long as red with yellow at 128.

## 36. L-Sweep Random (`FX_MODE_COLOR_SWEEP_RANDOM`)

Sweep Random: like Sweep, but every pass brings a new random colour, there and back.

## 37. L-Chase 2 (`FX_MODE_RUNNING_COLOR`)

Chase 2: blocks of the palette and blocks of the second colour, equally long, move to the end.

"Width" is the length of a block in pixels: 1 at 0, 9 at 128 and 16 at 255.

## 38. L-Aurora (`FX_MODE_AURORA`)

Aurora: soft waves of light swell, drift along the strip and fade away, like northern lights.

Each wave has its own colour, width, speed and direction, and where waves meet, their light adds up. The intensity is how many there are at a time: one at 0, nine at 128 and 16 at 255. With the palette "Default", they take their colours from the palette Aurora, as WLED presets it.

## 39. L-Color Clouds (`FX_MODE_COLORCLOUDS`)

Color Clouds: soft clouds of light that slowly change shape and colour, with dark sky between.

- Speed: how fast the clouds change shape. - Intensity: how fast they change colour. - "Clouds": how many there are, from one that fills the strip to one for every pixel. - "Colors": how much their colours differ, from not at all to the whole palette and more. - "Distance": how much sky there is between them. - "Cozy": the sky stays dimly lit.

## 40. L-Stream (`FX_MODE_RUNNING_RANDOM`)

Stream: bands of random colours flow along the strip, to its end.

"Zone size" makes the bands narrower, as WLED's old wiki says: they are 32 pixels wide at 0, 8 at 128 and 2 at 255.

## 41. L-Scanner (`FX_MODE_LARSON_SCANNER`)

Scanner: a dot moves to the end of the strip and back, and leaves a trail that fades away.

"Trail" is how long a pixel glows after the dot has gone by: 4.7 seconds at 128, as in WLED's preview, and twice as long for every 64 steps. "Dual" adds a second dot that starts at the other end. It has the third colour, or looks like the first one while that is black, as it is until somebody chooses one.

WLED names "Delay" and "Bi-delay", but does not say what they do. Here the dot rests at the start before it sets out again: as long as it needs for the strip at 128, and twice as long at 255. With "Bi-delay" it does so at both ends.

## 42. L-Rain (`FX_MODE_RAIN`)

Rain: drops in random colours light up here and there, fall to the start of the strip and fade.

"Spawning rate" is how often a pixel gets a new drop: every 16 seconds at 128, and twice as often for every 64 steps, as in Fireworks. In WLED's old preview the drops go to the end. WLED turned them round later, because on a strip that hangs from its end they fell upwards.

## 43. L-Pride 2015 (`FX_MODE_PRIDE_2015`)

Pride 2015: a rainbow moves to the start of the strip, and fine waves of brightness with it.

It slowly gets wider and narrower: at first, the strip shows all of it, or several on a long strip, and a minute later only one colour at a time. The waves change their width and depth, too. In WLED they pass a pixel about five times a second. Here they are slower, so that nothing flashes.

## 44. L-Colorwaves (`FX_MODE_COLORWAVES`)

Colorwaves: like Pride 2015, but with a palette, there and back through its first half.

That WLED never shows the other half can be seen in its previews, with two different palettes. "Hue" is how much the colours change along the strip: twice as much for every 64 steps.

## 45. L-Fireworks (`FX_MODE_FIREWORKS`)

Fireworks: sparks in random colours light up here and there, glow on their neighbours and fade.

"Frequency" is how often a pixel has a spark: every 8 seconds at WLED's default of 192, and twice or half as often for every 64 steps up or down. WLED's preview has far fewer sparks per pixel; at that rate a strip of a few bulbs would be dark most of the time. WLED shows no speed slider here.

## 46. L-Tetrix (`FX_MODE_TETRIX`)

Tetrix: bricks of light fall to the start of the strip and pile up, until it is full.

Then all of them fade out, and it starts over. Each brick has another colour of the palette; with "One color", all bricks of a pile have the same. "Width" is that of a brick: 1 pixel at 0, 4 at 128 and 16 at 255. WLED presets a speed and a width of 0; its preview has other values, and nothing says whether 0 has a special meaning. In WLED they fall more than twice as fast, which a few bulbs could not show.

## 47. L-Fire Flicker (`FX_MODE_FIRE_FLICKER`)

Fire Flicker: every pixel flickers a little on its own, like embers.

The intensity is how dark a pixel can get: a tenth at 128, and a fifth at 255.

## 48. L-Gradient (`FX_MODE_GRADIENT`)

Gradient: a soft spot of the first colour goes round over the second colour or a palette.

"Spread" is how far the spot reaches on each side, until nothing is left of it: 0.18 of the strip at WLED's default of 16, 0.6 at 128, and twice as far for every 64 steps. A slider that is almost at its lowest by default suggests that WLED uses another scale, but it does not document one.

## 49. L-Loading (`FX_MODE_LOADING`)

Loading: like Gradient, but the first colour has a sharp front and fades away behind it.

"Fade" is the length of the tail: 0.4 of the strip at WLED's default of 16, 1.25 at 128, and twice as long for every 64 steps. A tail that is longer than the strip ends where the front comes round.

## 50. L-Fairy (`FX_MODE_FAIRY`)

Fairy: every pixel has a random colour of the palette, and some of them keep going out shortly.

"# of flashers" is how many go out: every eighth pixel at 0, every fifth at 128, as in WLED's preview, and every second at 255. The second colour shows while they are out.

## 51. L-Two Dots (`FX_MODE_TWO_DOTS`)

Two Dots: a dot in the first and one in the second colour run in circles, half a strip apart.

"Dot size" is the length of each: one pixel at 0, a quarter of the strip at 128 and half of it at 255. The third colour lies between them. "Overlay" leaves it out: WLED then shows the segment below, and as a strip here has none, it stays dark. WLED also offers a palette, but its preview does not show it, so here it does nothing.

## 52. L-Fairytwinkle (`FX_MODE_FAIRYTWINKLE`)

Fairytwinkle: every pixel has a random colour, and now and then one dies away and comes back.

The intensity is how often: never at 0, every 7 seconds at 128 and twice as often at 255. The second colour shows while a pixel is out.

## 53. L-Running Dual (`FX_MODE_RUNNING_DUAL`)

Running Dual: waves run in both directions and pass through each other.

WLED calls the first colour "L" and the third one "R". Here these are the waves that run to the left, which is the start of the strip, and to the right. A palette colours both. "Wave width" is the distance between two waves that run the same way: 4 pixels at 0, 16 at 128 and 63 at 255.

## 55. L-Chase 3 (`FX_MODE_TRICOLOR_CHASE`)

Chase 3: blocks of the three colours, equally long, move to the end of the strip.

A pixel sees the first colour, then the second and then the third. A palette takes the place of the second one. "Size" is the length of a block in pixels: 1 at 0, 9 at 128 and 16 at 255.

## 56. L-Tri Wipe (`FX_MODE_TRICOLOR_WIPE`)

Tri Wipe: like Wipe, but with three colours, each of which is wiped over the one before.

A palette takes the place of the third colour, which is black until somebody chooses one.

## 57. L-Tri Fade (`FX_MODE_TRICOLOR_FADE`)

Tri Fade: the whole strip fades from the first colour to the second, to the third and back.

A palette takes the place of the third colour, which is black until somebody chooses one.

## 58. L-Lightning (`FX_MODE_LIGHTNING`)

Lightning: now and then a random stretch of the strip flickers in the palette and is dark again.

The intensity is how many flashes a strike has: one at 0, up to three at 128 and up to five at 255. WLED does not document the speed. Here it is how often lightning strikes. In between, the second colour shows. "Overlay" leaves it out: WLED then shows the segment below, and as a strip here has none, it stays dark.

## 59. L-ICU (`FX_MODE_ICU`)

ICU: two eyes look around: they run to a random place, rest there, blink and run on.

They are single pixels in the colours that the palette has at their places. The intensity is how close together they are: at the two ends of the strip at 0, half a strip apart at 128 and side by side at 255, with a pixel between them. "Overlay" leaves out the second colour behind them: WLED then shows the segment below, and as a strip here has none, it stays dark.

## 60. L-Scanner Dual (`FX_MODE_DUAL_LARSON_SCANNER`)

Scanner Dual: like Scanner with "Dual", so two dots start at both ends and pass each other.

The second dot has the third colour, also if a palette is chosen. Where they meet, the first one is on top. WLED offers the checkbox "Dual" here too, but it has nothing left to add.

## 61. L-Stream 2 (`FX_MODE_RANDOM_CHASE`)

Stream 2: random colours of every kind, also pale and dark ones, flow to the end of the strip.

From one band of colour to the next, usually only one of red, green and blue changes.

## 62. L-Oscillate (`FX_MODE_OSCILLATE`)

Oscillate: three areas in the three colours swing between the ends of the strip.

Each covers a quarter of the strip and turns round when its middle is at an end. The one in the second colour moves twice as fast as the others. Where they touch, their colours are mixed evenly. An area without a colour, which is black, is left out. WLED also offers an intensity and a palette, but its previews show neither, so here they do nothing.

## 63. L-Juggle (`FX_MODE_JUGGLE`)

Juggle: eight dots in different colours swing from end to end, each at a pace of its own.

"Trail" is how long a pixel glows after a dot has left it: twice as long for every 64 steps. Where dots meet, the fastest hides the others. In WLED's preview their colours add up, sometimes to white.

## 64. L-Palette (`FX_MODE_PALETTE`)

Palette: the palette lies along the strip, and can be shifted, stretched and turned round.

- "Shift": how far it is moved, up to once along the strip. With "Animate Shift", how fast it moves. - "Size": how often it fits on the strip: once at WLED's default of 112, twice for 64 steps more. - "Rotation": its angle to the strip, up to 180 degrees, where it runs backwards. Half-way the whole   strip has one colour. With "Animate Rotation", how fast it turns. - "Anamorphic" is about the shape of a matrix, so here it does nothing.

## 65. L-Bpm (`FX_MODE_BPM`)

Bpm: pulses swing to and fro over a palette that moves to the start of the strip.

There are 64 beats per minute at WLED's default speed of 64, and 128 at 128. In each beat the pulses go there and back once. They are like the teeth of a saw: each gets lighter for up to 25 pixels and then ends quickly. Two bulbs pass the light to each other.

## 66. L-Fill Noise (`FX_MODE_FILLNOISE8`)

Fill Noise: every pixel wanders softly through the palette, on a way of its own.

In WLED it takes two thirds of the time. With palettes that have many light and dark parts, such as Ocean, its default, that would flash too often.

## 67. L-Noise 1 (`FX_MODE_NOISE16_1`)

Noise 1: large, soft shapes in the colours of the palette change quickly and sway.

The strip shows two or three of them side by side. In WLED they change nearly twice as fast, which would flash too often here.

## 68. L-Noise 2 (`FX_MODE_NOISE16_2`)

Noise 2: small, soft shapes in the colours of the palette run to the start of the strip.

Eight of them lie side by side, or fewer on a strip with fewer pixels. They change so slowly that each can be followed on its way. In WLED they are nearly twice as fast, which would flash too often here.

## 69. L-Noise 3 (`FX_MODE_NOISE16_3`)

Noise 3: small, soft shapes in the colours of the palette change quickly, but do not move.

The strip shows about six of them side by side. With the palette Fire, which WLED presets, they look like embers. In WLED they change more than twice as fast, which bulbs could hardly show.

## 70. L-Noise 4 (`FX_MODE_NOISE16_4`)

Noise 4: every pixel wanders through the palette on a way of its own, faster than in Fill Noise.

In WLED it is three times as fast, which would flash too often here.

## 71. L-Colortwinkles (`FX_MODE_COLORTWINKLE`)

Colortwinkles: pixels light up here and there in random colours of the palette and fade away.

- "Fade speed": how fast. At 128, a twinkle swells for 0.3 seconds and fades for two more. - "Spawn speed": how often a pixel lights up: every 24 seconds at 0, every three seconds at 128 and   every 2.4 seconds at 255.

In WLED, both take about half the time. That could flash too often here. On a strip of six to nine pixels, each of them waits a little longer, because only one lights up at a time.

## 72. L-Lake (`FX_MODE_LAKE`)

Lake: calm waves of light swing to and fro, and the whole lake slowly rises and falls.

Two waves lie over each other, 11 and 17 pixels long. The higher the water is at a pixel, the more light it gives and the further along the palette its colour lies. The deepest places are dark.

## 73. L-Meteor (`FX_MODE_METEOR`)

Meteor: a bright head runs to the end of the strip again and again, and its trail crumbles away.

- "Trail": how long it is: a third of the strip at 128, and twice as long for every 64 steps. - "# of Meteors": one at 0, and one more for every 32 steps, at even distances. Each has a part of   the strip for its head and its trail, of two pixels at least. From five on, they get slower, so   that less flashes. - "Gradient": the trail goes through the palette, from its end to its start, instead of going dark. - "Slow": they run ten times as slow. WLED does not say how much slower they are. - "Smooth": the trail fades evenly and lasts longer than a lap, which takes nearly twice as long.

## 74. L-Railway (`FX_MODE_RAILWAY`)

Railway: every other pixel has one colour and those between them another, and they swap them.

The two colours are the ends of the palette. WLED presets "* Colors 1&2", so these are the first and the second one. On its way from one to the other, a pixel goes through the whole palette, so half-way all pixels look alike. "Smoothness" is how much of the time they are on their way: they swap at once at 0, take half of the time at 128 and never rest at 255.

## 75. L-Ripple (`FX_MODE_RIPPLE`)

Ripple: as if drops fell into water, waves run both ways from random places, and fade.

- "Wave #": how many there are. At 128, every 16 pixels have one or two at a time. - "Blur": how wide they are: three pixels at 0, and one more for every 32 steps.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark. In WLED the waves run ten times as fast, which bulbs could not show.

## 76. L-Twinklefox (`FX_MODE_TWINKLEFOX`)

Twinklefox: every pixel swells and dies away in a rhythm of its own, each time in another colour.

- "Twinkle rate": in how many of its turns a pixel lights up, from none at 0 to nearly all at 255. - "Cool": WLED does not document it. Here a twinkle is redder the darker it is, like a light bulb.

The background is a dim glow of the second colour, as in WLED's preview.

## 77. L-Twinklecat (`FX_MODE_TWINKLECAT`)

Twinklecat: like Twinklefox, but a twinkle lights up at once and then dies away slowly.

With "Reverse" it swells slowly and goes out at once. "Twinkle rate" is how often a pixel lights up: never at 0, every five seconds at 128 and every 2.4 seconds at 255. On a strip of six to nine pixels, each of them waits a little longer, as in Colortwinkles, so that less flashes.

## 78. L-Halloween Eyes (`FX_MODE_HALLOWEEN_EYES`)

Halloween Eyes: two eyes appear in a random place, blink now and then and are gone.

They are single pixels in one random colour of the palette. There are three pixels between them, and fewer on a strip of less than 16.

- "Eye on time": how long they stay: five seconds at 128, and twice as long for every 64 steps. - "Eye off time": how long they are gone: one to two seconds at 128, and twice as long likewise. - "Overlay": leaves out the second colour behind them. WLED then shows the segment below, and as a   strip here has none, it stays dark.

## 79. L-Solid Pattern (`FX_MODE_STATIC_PATTERN`)

Solid Pattern: a pattern that stands still, with some pixels in one colour and some in another.

"Fg size" and "Bg size" are how many pixels in a row have the first and the second colour: one at 0, and one more for each step of the slider. Both start at 128, so on fewer than 130 pixels only the first colour can be seen until "Fg size" is turned down. A palette takes its place.

## 80. L-Solid Pattern Tri (`FX_MODE_TRI_STATIC_PATTERN`)

Solid Pattern Tri: a pattern that stands still, with the same number of pixels in three colours.

"Size" is this number: 1 at 0, 5 at 128 and 8 at 255.

## 81. L-Spots (`FX_MODE_SPOTS`)

Spots: soft spots of light at even distances, which do not move.

- "Spread": how far apart they are: 4 pixels at 0, 16 at 128 and 64 at 255. There is at least one. - "Width": how far a spot reaches: only its middle is lit at 0, half of the way to the next spot at   128, and all of it at 255. - "Overlay": leaves out the second colour between them. WLED then shows the segment below, and as a   strip here has none, it stays dark.

## 82. L-Spots Fade (`FX_MODE_SPOTS_FADE`)

Spots Fade: like Spots, but the spots get bigger and smaller all the time.

They are 8 pixels apart. The middle of a spot is always lit. "Width" is how far its light reaches when it is at its biggest: half of the way to the next spot at 128, and all of it at 255. WLED calls the other slider "Spread", as in Spots. That label is wrong: it is the speed.

## 83. L-Lighthouse (`FX_MODE_COMET`)

Lighthouse: a dot runs to the end of the strip again and again, and its trail fades slowly.

At a "Fade rate" of 128, half of the light is left when the dot comes round again. For every 64 steps more, the trail fades twice as fast.

## 84. L-Fire 2012 (`FX_MODE_FIRE_2012`)

Fire 2012: a fire burns at the start of the strip, and its flames rise and cool on their way.

- "Cooling": how fast they cool. The higher it is, the lower the flames are. - "Spark rate" and "Boost": how hot the fire is. WLED does not document the second one.

WLED also has a "2D Blur", which is for a matrix only, so here it does nothing. A pixel shows how hot the fire was when the flame that reaches it set out. In WLED it flickers more than twice as fast. With many palettes, Lava among them, that would flash too often here.

## 85. L-Fireworks 1D (`FX_MODE_EXPLODING_FIREWORKS`)

Fireworks 1D: a white rocket climbs along the strip and bursts into sparks in many colours.

It gets slower on its way and bursts at 40 to 90 % of the strip. The sparks fly both ways and are white at first. The second colour lies behind everything.

- "Gravity": how far the sparks fall back to the end from which the rocket came: not at all at 0. - "Firing side": this end. It is always the start of the strip at 0, always the end at 255, and one   of the two by chance in between.

## 86. L-Sparkle (`FX_MODE_SPARKLE`)

Sparkle: one random pixel after another lights up in the first colour for a moment.

The second colour or a palette lies behind them. "Overlay" leaves out the background. WLED then shows the segment below, and as a strip here has none, the other pixels stay dark.

## 87. L-Glitter (`FX_MODE_GLITTER`)

Glitter: a rainbow or another palette moves to the end, and random pixels sparkle white over it.

The intensity is how often it sparkles: never at 0, 1.25 times a second at 128 and twice as often at 255. On a long strip, several pixels do so at once, one for every 20. The sparkles have the third colour, but are white while that is black, which it is until somebody chooses one. "Overlay" leaves out the palette. WLED then shows the segment below, and as a strip here has none, it stays dark.

## 88. L-Solid Glitter (`FX_MODE_SOLID_GLITTER`)

Solid Glitter: like Glitter, but on a strip in the first colour.

## 89. L-Multi Comet (`FX_MODE_MULTI_COMET`)

Multi Comet: comets run to the end of the strip one after another, with trails that fade slowly.

They are all equally fast, but follow each other at random times: after half a second at least, and after 2.7 seconds at most. The higher "Fade" is, the faster their trails fade, as in Lighthouse. In WLED a comet needs two thirds of the time for a pixel, which bulbs would hardly show.

## 90. L-Rolling Balls (`FX_MODE_ROLLINGBALLS`)

Rolling Balls: balls roll from one end of the strip to the other and back, each at its own pace.

- "# of balls": one at 0, and up to eight at 255, but at most one for every two pixels. - "Collide": balls that meet bounce off each other, so that none gets past another. Here all have   the same weight, so they swap their speeds. - "Trails": a pixel glows for a while after a ball has left it.

The balls take turns in the first and the third colour, or all have the first one while the third is black, as it is until somebody chooses one. A palette gives each ball a colour of its own. "Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark. WLED has no preview of this effect.

## 91. L-Fireworks Starburst (`FX_MODE_STARBURST`)

Fireworks Starburst: stars burst at random places and break into fragments that fade away.

A star is white at first. It grows for half a second and takes on a random colour of the palette. Then it gets gaps, until only its fragments are left.

- "Chance": how often a star bursts: on every 16 pixels, once in seven seconds at 0, and once in two   seconds at 255. - "Fragments": into how many pieces it breaks: from two at 0 up to ten at 255.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark.

## 92. L-Dancing Shadows (`FX_MODE_DANCING_SHADOWS`)

Dancing Shadows: spotlights wander over the dark strip, both ways, each at a pace of its own.

They have random colours of the palette and random widths, up to a quarter of the strip or ten pixels. Some are dotted, so that only every second pixel in them is lit. "# of shadows" is how many spotlights there are: one at 0, and one more for every six pixels at 128, or two for every six at 255. A short strip has at least two and four more.

## 93. L-Candle (`FX_MODE_CANDLE`)

Candle: the whole strip flickers together, like the light of one flame.

The intensity is how much. At 0 the flame burns calmly, and at 255 it goes more than half of the way to the second colour, now and then.

## 94. L-Bouncing Balls (`FX_MODE_BOUNCINGBALLS`)

Bouncing Balls: balls jump up from the start of the strip and bounce, lower and lower.

The first jump goes to the other end. Each bounce is two thirds as high as the one before. After the fourth, a ball lies still for a moment and jumps up again.

- "Gravity": how fast they fall, and so how fast everything goes. - "# of balls": from one to three, but at most one for every two pixels. A palette gives each ball a   colour of its own. WLED has more balls, which would flash too often here.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark. WLED also offers a third colour, but nothing shows what for, so here it does nothing.

## 95. L-Popcorn (`FX_MODE_POPCORN`)

Popcorn: kernels pop up from the start of the strip at uneven times, and fall back.

They fly to 60 to 100 % of the strip, and each has a random colour of the palette. The intensity is how many there are: one every six seconds at 0, and one every second and a half at 255. In WLED four times as many are in the air, which would flash too often here.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark. WLED also offers a third colour, but nothing shows what for, so here it does nothing.

## 96. L-Drip (`FX_MODE_DRIP`)

Drip: drops swell at the end of the strip, fall to its start faster and faster, and splash.

A faint drop always hangs at the end. Where one lands, the first pixel stays lit for a moment, and a dim spark hops up and falls back.

- "Gravity": how fast they fall, and how fast everything else goes with it. - "# of drips": how many drops take turns: one at 0, three at 128 and four at 255. A palette gives   each of them a colour of its own. WLED offers the palette too, but does not use it yet. Its   issue 4334 calls that a bug.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has none, it stays dark.

## 97. L-Sinelon (`FX_MODE_SINELON`)

Sinelon: a dot swings from end to end like a pendulum, and leaves a trail that fades away.

"Trail" is how long a pixel glows after the dot has gone by: 2.9 seconds at 128, as in WLED's preview, and twice as long for every 64 steps. WLED also offers a third colour, but nothing shows what for, so here it does nothing.

## 98. L-Sinelon Dual (`FX_MODE_SINELON_DUAL`)

Sinelon Dual: like Sinelon, but a second dot swings the other way, and they pass in the middle.

The second dot has the third colour, also if a palette is chosen. It looks like the first one while that is black, as it is until somebody chooses one. Where they meet, the first one is on top, and a pixel keeps the trail of the dot that went by last.

## 99. L-Sinelon Rainbow (`FX_MODE_SINELON_RAINBOW`)

Sinelon Rainbow: like Sinelon, but the dot goes through the whole palette again and again.

Its trail keeps the colours that it had on its way, and fades into the third colour. In WLED it passes the whole palette on every eight pixels. Here that takes two seconds, so that it does not flash in all colours on a few bulbs.

## 100. L-Plasma (`FX_MODE_PLASMA`)

Plasma: soft bubbles of light sway to and fro, melt together and part again.

They come from two waves that lie over each other, 18 and 12 pixels long. The higher these are at a pixel, the more light it gives and the further along the palette its colour lies. It is dark between the bubbles.

- "Phase": how short the waves are, and so how many bubbles there are: twice as many for every 64   steps. - The intensity is how bright the bubbles are: twice as bright for every 64 steps, up to the full   light of the lamps.

In WLED's previews, the waves are twice as long. That would be too much for a few bulbs.

## 101. L-Percent (`FX_MODE_PERCENT`)

Percent: lights a part of the strip, like a bar that shows how full something is.

- "% of fill": up to 100, this part of the strip is lit, from its start. After that the strip goes   dark again from its start, so at 150 the second half is lit, and at 200 nothing is. WLED does not   say what the values above do. Here nothing is lit there either. - The speed is how fast the light gets to a new value: in one second from end to end at 128. It goes   on from what the strip shows at that moment. - "One color": lights it in the first colour instead of the palette.

## 102. L-Ripple Rainbow (`FX_MODE_RIPPLE_RAINBOW`)

Ripple Rainbow: waves run both ways from random places, over a dim light in one colour.

This light goes through the palette all the time, once in 5.4 seconds. Each pair of waves has a random colour of its own. "Wave #" is how many there are: at 128, every 16 pixels have one or two at a time. In WLED they run almost six times as fast, which bulbs could not show.

## 103. L-Heartbeat (`FX_MODE_HEARTBEAT`)

Heartbeat: two beats, a pause and again, in the palette over the second colour.

WLED does not document what the intensity does. Here it is how long a beat glows: twice as long for every 64 steps. In WLED's preview both beats are equally strong, and so they are here.

## 104. L-Pacifica (`FX_MODE_PACIFICA`)

Pacifica: gentle ocean waves in blue and green, which run through each other both ways.

The light of all of them swells and sinks a little, every five seconds. Where the waves meet, they have white crests. WLED calls the second slider "Angle", and its old wiki "Intensity of waves". Here it is how high they are: at 0 the sea is calm, and only its colours move.

WLED presets the palette Atlantica, and so does the palette "Default" here.

## 105. L-Candle Multi (`FX_MODE_CANDLE_MULTI`)

Candle Multi: like Candle, but every pixel is a candle of its own.

## 106. L-Sunrise (`FX_MODE_SUNRISE`)

Sunrise: the sun slowly rises or sets in the middle of the strip.

The palette is the sky, from the night at its start to full daylight at its end. "Time" is not a speed, but says what the sun does:

- 0: it stands still, in full daylight. - 1 to 60: it rises in so many minutes, and stays. - 61 to 120: it sets, in 1 to 60 minutes, and stays away. - 121 to 255: it goes up and down all the time, every 26 seconds at 121 and every 6 at 255.

"Width" is how far full daylight reaches: only the middle at 0, half of the strip at 255.

## 107. L-Phased (`FX_MODE_PHASED`)

Phased: every light swells at a pace of its own, and every three seconds they are in step again.

Of five neighbours, the first swells once in that time, the next one twice, and so on. So soft waves of 16 pixels break up into single lights and come together again, while the colours of the palette drift to the start of the strip. The intensity is how long each light is on: a fifth of the time at 0, half of it at 128 and four fifths at 255. Below 128, the waves are less bright as well.

## 108. L-Twinkleup (`FX_MODE_TWINKLEUP`)

Twinkleup: lights swell up here and there and sink again, all at one pace but not in step.

The intensity is how many of them do: none at 0, half at 128 and all at 255. In WLED's preview it is always the same pixels, and the others stay dark. Here it changes from one turn to the next, so that none of a few bulbs is left out. The colour of each light slowly wanders through the palette.

## 109. L-Noise Pal (`FX_MODE_NOISEPAL`)

Noise Pal: small, soft shapes in the colours of a palette that slowly changes itself.

The shapes drift to the start of the strip while they change. "Scale" is how fine they are: about three pixels wide at 128, and half as wide for every 64 steps. The palette "Default" is a part of the colour circle that goes round once in a minute and gets wider and narrower on its way. WLED does not say how fast its own changes. A palette that the user chooses stays as it is.

## 110. L-Sine (`FX_MODE_SINEWAVE`)

Sine: smooth waves of light run to the start of the strip, over pixels of different colours.

"Scale" is how many waves there are: one for every 8 pixels at 128, and twice as many for every 64 steps. Neighbours are nearly half of the palette apart, so that twelve of them show all of it. In WLED's preview, a pale yellow lies between the waves that none of its controls explains. Here it is dark there.

## 111. L-Phased Noise (`FX_MODE_PHASEDNOISE`)

Phased Noise: like Phased, but the lights that swell faster and faster form irregular groups.

Each group has one to five lights, by chance. In WLED's preview there are up to eleven, and the fastest of them would flash too often here.

## 112. L-Flow (`FX_MODE_FLOW`)

Flow: the colours of the palette run out of some places on the strip and meet at others.

"Zones" is how many parts the strip has. Each shows the whole palette, and the colours of two neighbours run in opposite directions. There is one zone at 0, one for every 12 pixels at 128 and one for every 6 at 255. A short strip has up to four zones, but none of a single pixel.

## 113. L-Chunchun (`FX_MODE_CHUNCHUN`)

Chunchun: birds fly to the end of the strip and back, one behind the other, and turn softly.

"Gap size" is the time between two birds: 0.9 seconds at 0, hardly more at 128, and as much as spreads them evenly over the whole way there and back at 255. With a palette, each bird has a colour of its own. On 100 pixels, WLED's preview has 13 birds that are much closer together. Here there are three, or two on a short strip, because more of them would flash too often when they fly by.

## 114. L-Washing Machine (`FX_MODE_WASHING_MACHINE`)

Washing Machine: the palette spins to the end of the strip, slows down, rests and spins back.

It lies there and back again, so that it goes on without a seam. The intensity is how wide that is: 8 pixels at 0, 16 at 128 and 32 at 255.

## 115. L-Blends (`FX_MODE_BLENDS`)

Blends: every pixel runs through the palette, and neighbours are apart in waves.

"Shift speed" is how fast they run. "Blend speed" is how soon a pixel takes on a new colour: the lower it is, the more a pixel blends what it has shown before, for half a second at 128 and twice as long for every 64 steps less.

## 116. L-TV Simulator (`FX_MODE_TV_SIMULATOR`)

TV Simulator: the light that a television throws into a dark room, in one colour everywhere.

A picture stays for a quarter of a second up to two and a half. One in three comes with a hard cut, and the others fade in. WLED takes its colours from films. Here they are random ones, about as pale and as dark as in its preview. WLED also offers an intensity, but does not say what for, and a palette, but its preview does not show it, so both do nothing here.

## 117. L-Dynamic Smooth (`FX_MODE_DYNAMIC_SMOOTH`)

Dynamic Smooth: like Dynamic, but the pixels fade over to their new colours.

It is what Dynamic does with its option "Smooth". The intensity is how many pixels change at a time.

## 118. L-PacMan (`FX_MODE_PACMAN`)

PacMan: he runs to a power dot with ghosts behind him, turns round and chases them away.

While he does, the ghosts are blue, and blink when they get near the start of the strip. From there he sets out for the next power dot. After the last one, at the end of the strip, it starts over.

- "# of PowerDots": from one to one for every four pixels, evenly spread. They blink. - "Blink distance": how near to the start the ghosts blink, from nowhere to everywhere. - "# of Ghosts": from one to eight. - "Dots": white dots lie on every second pixel until he eats them. With "Compact", they lie on each. - "Smear": all of them leave their colours behind. - "Blur": how much of its light a pixel shares with its neighbours.

A palette gives the ghosts its colours; WLED does not say what one is for. In WLED's preview he runs five times as fast, and what blinks does so three times a second, which would flash too often here.

## 119. L-Slow Transition (`FX_MODE_SLOW_TRANSITION`)

Slow Transition: whatever the strip shows turns into the palette, in up to 255 minutes.

"Time" is how many minutes that takes. At 0, which is WLED's default, it is over at once. Another colour or palette starts a new transition from what the strip shows at that moment. With "Sweep", the pixels change one after the other instead of all together.

WLED can also call another preset at the end, by a slider that it hides. That is left out here.

## 120. L-Xmas Twinkle (`FX_MODE_XMASTWINKLE`)

Xmas Twinkle: old bulbs for a Christmas tree go on and off, each in an irregular rhythm.

- Speed: how often they do, on average. - "Density": how many pixels have a bulb, from a single one to all of them. The others stay dark. - "Duty Cycle": how much of the time a bulb is on. - "Pattern": how far neighbours are apart in the palette, so that their colours repeat: 128 gives   two colours in turn, and 64 four of them. At 255, which is WLED's default, they are random. - "Random": a bulb has another colour each time it goes on. - "Glow": a bulb lights up and dies away softly, like a filament. It takes longer to die away.

## 137. L-Perlin Move (`FX_MODE_PERLINMOVE`)

Perlin Move: dots drift over the strip, as softly and as unforeseeably as smooth noise.

- "# of pixels" is how many there are: one at 0, and one more for every 11 pixels of the strip at   128, or for every 5 or 6 at 255. - "Fade rate" is how soon their trail is gone: a quarter of a second at 128, twice as fast for every   32 steps up, and half as fast for every 32 steps down.

In WLED's preview they are three times as slow. On a few bulbs, hardly anything would move then.

## 145. L-Flow Stripe (`FX_MODE_FLOWSTRIPE`)

Flow Stripe: the palette lies on the strip like a rubber band, and its colours go round.

"Hue speed" is how fast the colours go round. "Effect speed" is how often the band is stretched out of the middle, until the strip shows only one colour, and let go again, when it shows the whole palette. WLED's preview is of no help with this: it was recorded while a bug gave all pixels the same colour.

## 146. L-Wavesins (`FX_MODE_WAVESINS`)

Wavesins: every light swells once a second, and its colour swings within a part of the palette.

- "Brightness variation" is how far neighbours are out of step: not at all at 0, by half a turn at   128, so that they swell alternately, and by a whole one at 255. - "Starting color" and "Range of colors" choose the part of the palette: where it begins, and how   much it has, up to all of it. - "Color variation" is how far the colours of neighbours are out of step, from not at all to an   eighth of a turn.

## 148. L-Shimmer (`FX_MODE_SHIMMER`)

Shimmer: now and then a soft light crosses the strip and shows the palette on its way.

- Speed: how fast it is. At 0 it stands still in the middle. - "Interval": how long the strip rests before the next one, up to a minute. With "Sporadic" that is   the longest rest, and each has a random length. - "Size": how wide the light is, from one pixel up to twice the strip. - "Reverse": it goes to the start. The palette stays as it is. - "Granular": the light has grains, the finer the higher the value, and none at 0. "Zebra" makes   regular stripes of them, and "Flow" is how fast they move.

WLED also offers a third colour, but does not say what for, so here it does nothing.

## 149. L-Morse Code (`FX_MODE_MORSECODE`)

Morse Code: WLED's message "I Love WLED!" runs through the strip in dots and dashes.

A dash is as long as three dots. After each of them comes a gap as long as a dot, after a letter one of three dots, and after a word one of seven.

- "Color": how fast the colour changes from sign to sign. At 0, each word has a colour of its own. - "Flash": the whole strip flashes the message instead. - "Punctuation": the exclamation mark is a part of it. - "EndOfMessage": at the end comes the sign that says so.

WLED shows the name of the segment, and this message if it has none. A strip here has no place for a text, so it is always this one.

## 204. L-PS DripDrop (`FX_MODE_PSDRIP`)

PS DripDrop: drops fall from the end of the strip to its start faster and faster, and splash.

Every drop has a colour of its own, and so has its splash.

- "Intensity": how often a drop falls, from every three seconds to twice a second. - "Splash": how high it splashes, and with how many droplets. They are too faint to be a flash. - "Blur": how long the tail is that everything leaves behind. - "Gravity": how much faster the drops get. At 0 they fall at an even speed. - "Rain": the drops begin anywhere on the strip and do not splash. Their colours change on the way. - "PushSplash": the droplets of a splash push each other apart. - "Smooth": everything is two pixels wide instead of one.

## 205. L-PS Pinball (`FX_MODE_PSPINBALL`)

PS Pinball: balls are shot in from the start of the strip, roll back and bounce.

A ball that is fast enough leaves at the end. One that comes back bounces at the start until it has hardly any speed left, and drops out there.

- "Bounce": how much speed a ball keeps when it bounces. - "Size": from one pixel to an eighth of the strip more, and up to nine. - "Blur": how long the tail of a ball is. - "Gravity": how strongly the balls are pulled back. At 0 all of them get to the end. - "Collide": the balls bounce off each other. - "Rolling": nothing pulls at the balls. They roll to and fro between the ends and never stop. - "Position Color": the colour depends on the place on the strip. Otherwise every ball has its own.

## 206. L-PS Dancing Shadows (`FX_MODE_PSDANCINGSHADOWS`)

PS Dancing Shadows: spotlights rush across the strip, both ways, each at a speed of its own.

Some of them are bands of up to seven pixels, others a few lines with a dark pixel between them. On a short strip they are narrower.

- "# of shadows": how many of them there are at the same time. - "Blur": how long the tail is that they leave behind. - "Color Cycle": how fast their colours change. - "Smear": the longest tail there is, whatever "Blur" says. - "Position Color": the colour depends on the place on the strip. Otherwise each has its own. - "Smooth": every line is two pixels wide instead of one.

## 207. L-PS Fireworks 1D (`FX_MODE_PSFIREWORKS1D`)

PS Fireworks 1D: a rocket climbs along the strip, bursts into sparks, and they fade as they fall.

- "Gravity": how soon the rocket has lost its speed, and how strongly the sparks are pulled back. - "Explosion": how many sparks there are, and how far they fly. - "Firing side": how likely the rocket is to come from the end of the strip. At 0 it always comes   from the start. - "Blur": how long the tails are. - "Color": up to 15, how much colour the sparks have, from none to almost all; from 16, all of it;   from 24, the colour depends on their speed; and at 31 on their age, or with "Colorful" on their   place on the strip. - "Colorful": every spark has a colour of its own. Otherwise all those of a rocket have the same. - "Trail": the rocket leaves glowing dust behind. - "Smooth": everything is two pixels wide instead of one.

## 208. L-PS Sparkler (`FX_MODE_PSSPARKLER`)

PS Sparkler: sparklers run along the strip and leave sparks behind that flare up and die down.

Only the sparks can be seen. A sparkler that is fast enough seems to throw them anywhere.

- "Move": how fast the sparklers run. At 0 they stay where they are. - "Intensity": how soon a spark has faded, from three seconds to a fifth of one. - "Saturation": how much of the colour of the palette a spark has. At 0 they are white. - "Blur": how long the tail of a spark is that slides. - "Sparklers": how many there are. The more there are, the more sparks fly. - "Slide": the sparks slide to one side or the other until they have lost their speed. - "Bounce": the sparklers turn round at the ends of the strip, and so do the sparks. Otherwise the   sparklers begin again at the other end. - "Large": the sparks are wider: two pixels, and up to five on a long strip.

A short strip flashes as a whole when a spark does. So there are fewer of them the shorter it is.

## 209. L-PS Hourglass (`FX_MODE_PSHOURGLASS`)

PS Hourglass: grains of sand fall one by one from the end of the strip and pile up at its start.

When all of them have fallen, they rest for a moment, and then go back to where they were.

- "Interval": the time from one grain to the next, in tenths of a second. - "Density": how many grains there are. At 0, there is one for each pixel. They fall from beyond the   end until the strip is full. - "Color": where the colours come from. From 0, all grains have the one that the slider picks from   the palette; from 32, one that changes with every turn; from 64, there are two, and from 96 three;   from 128 they are a part of the palette, and from 160 all of it; from 192 the palette also moves;   and from 224 the colour depends on the place on the strip. - "Blur": how long the tail of a falling grain is. - "Gravity": how fast the grains fall. - "Colorflip": a grain takes the opposite colour of the palette while it falls. - "Start": without it, no more grains fall. - "Fast Reset": all grains go back at once. Otherwise they do so one by one.

## 210. L-PS Spray 1D (`FX_MODE_PS1DSPRAY`)

PS Spray 1D: a nozzle on the strip sprays drops, which fly along it and fade within 3 seconds.

- "Speed(+/-)": how fast they come out. In the middle they hardly do, below it they fly towards the   start of the strip, and above it towards the end. - "Intensity": how many there are, from one in eight seconds to two in a second. - "Position": where the nozzle is. - "Blur": how long the tail of a drop is. - "Gravity(+/-)": what pulls at the drops. In the middle nothing does, below it they are pulled to   the end of the strip, and above it to the start. - "AgeColor": the colour of a drop changes while it flies. Otherwise each has its own. - "Bounce": they bounce at the ends of the strip. - "Position Color": the colour depends on the place on the strip.

## 211. L-PS 1D Balance (`FX_MODE_PSBALANCE`)

PS 1D Balance: the strip tilts like a seesaw, and balls roll to and fro on it.

At the end that is down they come to rest side by side.

- "Speed": how fast it tilts, and how fast everything else goes with it. - "Intensity": how many balls there are, from one to two for every three pixels. - "Hardness": how much speed the balls keep when they bounce off each other and off the ends. - "Blur": how long the tail of a ball is. - "Tilt": how steep it gets, and so how fast the balls roll. - "Position Color": the colour depends on the place on the strip. Otherwise every ball has its own. - "Wrap": a ball that rolls off one end comes back at the other. - "Random": the strip does not tilt evenly, but as it likes.

## 212. L-PS Chase (`FX_MODE_PSCHASE`)

PS Chase: lights run along the strip one after another, at even distances.

- "Speed": how fast they run. - "Density": how close together they are, from one at a time to one pixel between two of them. - "Size": how many pixels a light covers. - "Hue": how much the colours of two neighbours differ. At 255 they are random. - "Blur": how long the tail of a light is. - "Playful": all of this slowly changes. - "Position Color": the colour depends on the place on the strip. Otherwise every light keeps its   own.

## 213. L-PS Starburst (`FX_MODE_PSSTARBURST`)

PS Starburst: stars burst anywhere on the strip and send out glowing fragments.

These are white at first, soon take on a colour, stop after a moment and fade.

- "Chance": how often a star bursts, from every six seconds to more than twice a second. - "Fragments": how many there are, from two to five on a short strip, or fourteen on a long one. - "Size": how many pixels a fragment covers. - "Blur": how long its tail is. - "Cooling": how long the fragments glow, from half a second to three seconds. - "Gravity": they fall towards the start of the strip. - "Colorful": every fragment has a colour of its own. Otherwise all those of a star have the same. - "Push": the fragments bounce off each other.

## 215. L-PS Fire 1D (`FX_MODE_PSFIRE1D`)

PS Fire 1D: flames rise from the embers at the start of the strip and cool down on their way.

What is hot has the colours at the end of the palette, and what is cool those at its beginning. Between the flames there are small ones. These are so faint that they do not count as flashes.

- "Speed": how fast the flames rise. - "Intensity": how hot the fire is: how high the flames get, and how many there are. - "Cooling": how soon they cool down. The higher it is, the lower they stay. - "Blur": how long the tail of a flame is.

