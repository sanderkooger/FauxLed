# ADR 0018: the native catalogue

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/natives/`, `src/fauxled/native.py`,
and the controls in the integration

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed ten of
these thirteen effects. Aurora (native), Aurora 2 (native) and Runner are left, and each of them
suits every strip. So whites in effects, `unsuitable_effects` and `unsuitable_reasons` are gone.
[removed-effects.md](../removed-effects.md) describes the ten. [ADR 0025](0025-the-tick-model.md)
has rebuilt the three and added Candle, and ADR 0027 has added
[Runner Dark](0027-the-pace-you-set.md#runner-dark) and
[Runner Random](0027-the-pace-you-set.md#runner-random). So there are six native effects, and these
things are different from what is said below:

- **What they cost** at most only depends on the pace and on how many lights there are, and is
  [in ADR 0027](0027-the-pace-you-set.md#the-pace). The table below is about versions up to 0.6.0,
  and nothing checks it any more.
- **No light has a moment of its own.** All of them are told at the beginning of a tick.
- **There is a fourth control, the intensity**, and every native effect has it. Width also belongs
  to Candle now. A tick has the same length in all effects.
- **Candle has the name of an effect of WLED's.** That was not allowed as long as FauxLed had both.
- **Runner is called Runner Wave**, so that the name of every runner says what it does. Its old name
  [still leads to it](0024-the-legacy-family-is-removed.md#effects-with-another-name).

## Decision

1. **There are thirteen native effects.** Trail, Curtain, Swell, Tide, Weather, Embers, Horizon,
   Duet and two auroras have joined Spread, Runner and Handover.
2. **Each of them is one pure function and a declaration**: how many fades a light makes in a wave,
   which lights are in motion, and what the fades change. How long a fade lasts, how many commands
   there are and which knots a palette has follows from that, by the same rules for all.
3. **There are three more controls**: Softness, Depth and Width. Each belongs to the effects that
   can do something with it, and is unavailable while another one is on.
4. **Tide is made of whites and of nothing else.** Lights without an adjustable white cannot show
   it, so it is refused there. It is never shown in a colour instead.
5. **An effect that does not suit a strip cannot be chosen on it.** That is Tide without adjustable
   whites, and Duet on a single light or on more than eight.
6. **No native effect has the name of one of WLED's.** WLED has an effect called Aurora. So the two
   native ones are called "Aurora (native)" and "Aurora 2 (native)", and
   [that is for good](0020-the-legacy-prefix.md).

[ADR 0014](0014-knots-and-seconds-per-spot.md) explains knots, spots and the limits,
[ADR 0017](0017-the-palette-compiler.md) how a palette becomes knots, and
[ADR 0019](0019-aurora-as-fades.md) the auroras.

## The new effects

| | What one sees | What a light does |
|---|---|---|
| Trail | A light runs along the strip and leaves a tail, which shows where it came from. | It comes up in half a spot, and takes half the length of the strip to go down. |
| Curtain | A front runs along the strip, and leaves every light in a new colour. | It changes once for every front, and keeps the colour in between. |
| Swell | Light runs through the strip, and no colour changes. | It gets brighter and darker, in its own hue. |
| Tide | A wave of cooler white runs through warm white. | The same with its white. The brightness stays. |
| Weather | Every light wanders slowly through the palette, and mostly is not far from its neighbours. There is no wave and no direction. | One fade after another |
| Embers | Here and there a light begins to glow, and slowly goes out. | Once in eight spots, at a moment that is left to chance: one spot to light up, two to go out |
| Horizon | The sun comes up once, from one end of the strip to the other. | It goes through the palette in at most five long fades, and stays at the last colour. |
| Duet | Every other light has one of two colours, and then they swap. | It changes together with all others. |

**Chance is a pure function too.** Weather and Embers ask for the random number of a light and a
moment, and get the same one every time. So they go on after a restart where they would have been,
and the seed of a strip decides what they show.

**Each light has its own moment** in Weather, Embers and the auroras. The knots of the lights are
spread evenly over a fade, or a round of Embers. A network gets their commands one by one then,
instead of fifty at once.

## What they cost

These are the commands a second for the whole strip, and how long the shortest fade lasts, at four
seconds per spot. As long as nobody knows how quickly the lights answer, a fade takes a second or
more.

| | Five lights | Shortest fade | Fifty lights | Shortest fade |
|---|---|---|---|---|
| Aurora (native) | 1.25 | 4 s | 4.17 | 12 s |
| Aurora 2 (native) | 1.25 | 4 s | 4.17 | 12 s |
| Curtain | 0.25 | 4 s | 0.25 | 4 s |
| Duet | 1.25 | 4 s | - | - |
| Embers | 0.31 | 4 s | 3.12 | 4 s |
| Handover | 0.50 | 4 s | 0.50 | 4 s |
| Horizon | 0.13 | 14.8 s | 0.66 | 14.8 s |
| Runner | 1.50 | 1.2 s | 1.50 | 12.5 s |
| Spread | 0.00 | - | 0.00 | - |
| Swell | 0.50 | 10 s | 0.50 | 60 s |
| Tide | 0.50 | 10 s | 0.50 | 60 s |
| Trail | 0.50 | 2 s | 0.50 | 2 s |
| Weather | 0.62 | 8 s | 4.17 | 12 s |

- **Declared and sent are the same.** The tests count the commands for simulated bulbs. In Weather,
  Embers and the auroras, there can be a tenth fewer: chance or the sky sometimes brings the same
  colour twice, and that needs no command.
- **A light that runs along the strip costs the same on every strip**: two commands per spot, or one
  for Curtain. So does a wave that is as long as the strip.
- **What never rests costs a command for each light and fade.** On a long strip, the network decides
  how long that has to be: ten seconds for fifty lights and five commands a second. In whole spots
  that makes twelve. So Weather and the auroras are slower there.
- **Horizon** costs this as long as the sun is rising, and nothing after that. A light gets at most
  six commands: the first colour, and five fades. No fade takes longer than a minute.
- **Duet** has the most uneven load, because all lights change at the same moment: five commands at
  once, and then none for four seconds. One sees the swap only if one sees all lights together. Both
  are reasons to stop at eight.

**Paces below a second.** The control goes down to 0.1 seconds per spot. Where all lights are in
motion, the wave keeps that pace and gets longer, so that a fade has more spots to go. Where a light
runs along the strip, that would only set more lights in motion. So Curtain is never faster than 0.2
seconds per spot, and Trail and Handover 0.4, or half as fast from the centre and from the ends. At
no pace does an effect ask for more than five commands a second.

## The controls

| Control | What it means | Which effects have it |
|---|---|---|
| Softness, 0 to 100 % | For how much of the time between two crests a light changes. For the rest of it, it keeps what it shows. | Curtain, Swell, Tide, Duet, the auroras |
| Depth, 0 to 100 % | How much is missing between two crests: of the light, or in Tide of the way to the warmest white | Swell, Tide, Embers, the auroras |
| Width, 0 to 100 spots | How many lights a swell or a tail covers. 0 leaves it to the effect. | Trail, Swell, Tide, the auroras |

- **They start at 100 %, 80 % and 0.** So everything is as soft as it can be, and there is some
  light left between two crests. A tail is half as long as the strip, a swell is as wide as the
  wave, and the narrowest one of an aurora is five spots wide.
- **Limits come first.** A fade never gets shorter than the lights need, however little softness is
  asked for. So a steep swell is only as steep as they can follow.
- **They belong to the look**, like the pace and the direction. A saved state and the entries of a
  playlist have them, and the light has an attribute for each.
- **They come and go.** [ADR 0006](0006-wleds-controls-in-home-assistant.md#the-entities) is
  against that, because an automation can no longer set a control before the effect. For these
  three, we have decided otherwise. Most effects ignore them, all of WLED's among them, and a slider
  that does nothing explains nothing. An automation has to choose the effect first. A playlist can
  set everything at once.

## Tide, and whites

Until now, only Solid could be white ([ADR 0010](0010-colour-temperature.md)). Now a native effect
can say that it is made of whites. Its edges then go from one temperature to another, evenly in
mireds, and the lights are told them in their own mode for white.

- **It runs between whites that all lights have**: from the highest of their warmest whites to the
  lowest of their coolest ones. As long as none of them is known, that is 2700 to 6500 K.
- **Why it is refused without them.** White that is mixed from red, green and blue is
  [another white](0010-colour-temperature.md#what-was-missing), and a poor one. An effect that can
  be chosen everywhere, and looks wrong on half of the lights, is worse than a message.
- **Between white and colours, there is a cut** if the lights have a mode for each (S4). That now
  holds in both directions.

## What does not suit a strip

| When | What happens |
|---|---|
| Somebody chooses such an effect, a playlist with it, or a self-test of it | There is an error, which says why. For Tide, it names the lights that cannot do it. Nothing changes. |
| Somebody asks for the next effect or the one before, or for a self-test of all | It is left out. |
| Tide is on already, and a light turns up that has no adjustable white | That light is left out, and the log says so once. The others go on. |
| The strip had it before a restart, and its lights have been changed since | The strip goes on with Solid, and the log says why. |

The effect list is the same on every strip, so that an automation or a card can count on it. The
attribute `unsuitable_effects` names those that cannot be chosen.

**A light that is not there yet does not count.** What it can do is not known before it turns up. If
it did count, no strip could be set up for Tide before all of its lights are reachable.

## Names

Everything that chooses an effect does so by its name: automations, scenes, playlists and voice
assistants. So there must never be two effects with the same one, and `@native` refuses a name that
WLED has. " (native)" is an honest addition that nobody has to learn. Aurora 2 could do without it,
because in WLED that is only a palette. But the two belong together.

*Amended on 27 December 2026:* WLED's effects have got a prefix since, and WLED's Aurora is shown as
`L-Aurora`. This record wanted the native ones to have the plain names then. They do not get them:
"Aurora" stays an alias of WLED's effect for ever, so that no automation silently shows another one
([ADR 0020](0020-the-legacy-prefix.md)). So the native ones keep the addition. The codes,
`FAUXLED_AURORA` and `FAUXLED_AURORA_2`, do without it.

## Left open

- **No real bulb has shown any of these.** The looks were judged by the previews, which draw even
  fades.
- **How many commands a network carries.** Weather on fifty lights could be as quick as 6.7 seconds
  for a fade if it carried 7.5 a second. The [five bulbs](../../Benchmarks.md) have carried that,
  but nobody has tried fifty.
- **Tide on a mixed strip.** It could run through the lights with an adjustable white and leave the
  others as they are. Now it is refused, because nobody has said what the others should show.
