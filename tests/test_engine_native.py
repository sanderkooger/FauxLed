"""A strip with native effects: it hands them to the planner, and changes between both families."""

import json
from dataclasses import replace
from math import inf
from typing import Any

import pytest

from fauxled.color import RGB, ColorTemperature
from fauxled.effect import Settings
from fauxled.effects import EFFECTS
from fauxled.engine import Plan, Strip
from fauxled.native import Motion, UnfitError
from fauxled.natives import NATIVES
from fauxled.palette import Meta
from fauxled.planner import Lamp
from fauxled.playlist import Entry, Playlist

RED, BLUE = RGB(255, 0, 0), RGB(0, 0, 255)
RUNNER, HANDOVER, SPREAD = "FAUXLED_RUNNER", "FAUXLED_HANDOVER", "FAUXLED_SPREAD"
DUET = "FAUXLED_DUET"  # all its lights change at the same moment, once in every spot
TIDE = "FAUXLED_TIDE"
SOLID, RAINBOW = "FX_MODE_STATIC", "FX_MODE_RAINBOW_CYCLE"
LAMPS = [Lamp()] * 5


def strip(effect: str = RUNNER, *, length: int = 5, **options: Any) -> Strip:
    made = Strip([f"light.{i}" for i in range(length)], **options)
    made.select(effect)
    return made


def play(on: Strip, seconds: float, lamps: list[Lamp | None] | None = None) -> list[Plan]:
    """Let a strip run with lamps that answer at once; return the plans that had something."""
    plans, left = [], seconds
    while True:
        plan = on.plan(lamps or LAMPS)
        if any(plan.fades):
            plans.append(plan)
        if plan.wake > left:
            on.let_pass(left * 1000)
            return plans
        on.let_pass(plan.wake * 1000)
        left -= plan.wake


def seconds(plan: Plan) -> list[float | None]:
    return [fade and round(fade.seconds, 6) for fade in plan.fades]


# --- what is on -----------------------------------------------------------------------------------


def test_native_effects_are_chosen_like_all_others() -> None:
    on = strip(RAINBOW)
    assert not on.native
    before = on.settings

    on.select(RUNNER)

    assert (on.effect, on.native, on.motion) == (RUNNER, True, Motion(4, "forward"))
    assert on.settings == before  # it has no presets of its own
    on.select(SOLID)
    assert not on.native


def test_only_a_native_effect_can_be_asked_for_fades() -> None:
    with pytest.raises(ValueError, match="Rainbow is made of frames"):
        strip(RAINBOW).plan(LAMPS)


def test_a_strip_leads_its_lights_from_knot_to_knot() -> None:
    first, second, third, fourth = play(strip(DUET), 11)

    assert seconds(first) == [0.75] * 5  # they come to the path,
    assert seconds(second) == [3.25] * 5  # go on to the next knot,
    assert seconds(third) == seconds(fourth) == [4] * 5  # and then from knot to knot
    assert (fourth.course.seconds_per_spot, fourth.course.spots, fourth.wake) == (4, 1, 4)
    # Each light now goes to the colour that the one before it had until now.
    colors = [[fade.target for fade in plan.fades if fade] for plan in (third, fourth)]
    assert colors[1][1:] == colors[0][:-1]


def test_frames_show_the_path() -> None:
    # The previews are drawn like this.
    slow, fast = strip(), strip()

    for step in range(12):
        there = slow.advance(1000 if step else 0)
        for _ in range(8):
            here = fast.advance(125 if step else 0)
        assert here.colors == there.colors
    assert len({*there.colors}) == 5


# --- time -----------------------------------------------------------------------------------------


def test_another_pace_moves_nothing_from_its_place() -> None:
    on = strip(DUET)
    play(on, 9)
    before = on.advance(0).colors

    on.motion = replace(on.motion, seconds_per_spot=2)

    assert on.advance(0).colors == before
    plan = on.plan(LAMPS)
    assert plan.course.seconds_per_spot == 2
    assert seconds(plan) == [1.5] * 5  # three quarters of a spot are left


def test_the_master_speed_changes_the_pace_too() -> None:
    on = strip(DUET)
    play(on, 9)
    before = on.advance(0).colors

    on.master_speed = 0.5

    assert on.advance(0).colors == before
    plan = on.plan(LAMPS)
    assert (plan.course.seconds_per_spot, seconds(plan)) == (8, [6] * 5)
    phase = on.snapshot()["native"]["phase"]
    on.let_pass(8000)
    assert on.snapshot()["native"]["phase"] == pytest.approx(phase + 1)


def test_wleds_effects_do_not_notice_the_controls_of_the_native_ones() -> None:
    # Sunrise goes by the time since the last change of the look.
    sunrise = strip("FX_MODE_SUNRISE")
    calm = strip("FX_MODE_SUNRISE")
    sunrise.advance(3000), calm.advance(3000)

    sunrise.motion = Motion(1, "backward")

    assert sunrise.motion == Motion(1, "backward")
    assert [sunrise.advance(1000) for _ in range(5)] == [calm.advance(1000) for _ in range(5)]


def test_an_effect_begins_at_its_beginning_and_can_begin_again() -> None:
    on = strip(HANDOVER)
    first = on.advance(0).colors
    on.let_pass(9000)
    assert on.advance(0).colors != first

    on.restart()

    assert on.advance(0).colors != first  # it fades over
    assert on.snapshot()["native"]["phase"] == 0


# --- changes --------------------------------------------------------------------------------------


def test_the_lights_fade_over_from_frames_to_the_path() -> None:
    on = strip(RAINBOW, crossfade_ms=1500)
    on.advance(0)
    on.select(DUET)

    plan = on.plan(LAMPS)

    assert seconds(plan) == [1.5] * 5
    assert all(fade and fade.anew for fade in plan.fades)


def test_the_lights_fade_over_from_the_path_to_frames() -> None:
    on = strip(crossfade_ms=1000)
    play(on, 10)
    path = on.advance(0).colors
    on.plan(LAMPS)
    on.let_pass(0)

    on.select(SOLID)

    half = on.advance(500)
    # Nobody knows how far a light has come, so all of them are told where to go.
    assert all(target.changed for target in half.targets)
    assert {*half.colors}.isdisjoint({RGB(255, 160, 0), *path})
    assert {*on.advance(500).colors} == {RGB(255, 160, 0)}


def test_frames_go_on_from_what_the_lights_show_by_now() -> None:
    on, still = strip(SOLID, crossfade_ms=1000), strip(SPREAD)
    on.advance(0)
    on.select(SPREAD)
    play(on, 100)  # and nobody has drawn a frame for all this time

    on.select(SOLID)

    pairs = zip(on.advance(1).colors, still.advance(0).colors, strict=True)
    assert all(abs(a - b) <= 3 for one, other in pairs for a, b in zip(one, other, strict=True))


def test_the_first_frame_after_fades_is_news_for_every_light() -> None:
    on = strip(SOLID, crossfade_ms=0)
    on.advance(0)
    on.select(RUNNER)
    play(on, 10)

    on.select(SOLID)

    targets = on.advance(0).targets
    assert {target.color for target in targets} == {RGB(255, 160, 0)}  # as in the last frame,
    assert all(target.changed for target in targets)  # but the lights have been elsewhere since


def test_a_strip_that_has_shown_nothing_yet_does_not_fade_over() -> None:
    on = strip()
    on.select(SOLID)

    assert {*on.advance(0).colors} == {RGB(255, 160, 0)}


def test_a_change_without_a_fade_is_a_jump() -> None:
    on = strip(RAINBOW)
    on.advance(0)
    on.crossfade_ms = 0

    on.select(RUNNER)

    assert seconds(on.plan(LAMPS)) == [0] * 5


@pytest.mark.parametrize("apart", [True, False])
def test_lights_with_a_mode_for_white_jump_from_it_to_a_colour(apart: bool) -> None:
    on = strip(SOLID, white_apart=apart)
    on.settings = replace(on.settings, color1=ColorTemperature(3000))
    assert on.advance(0).white is not None

    on.select(DUET)

    assert seconds(on.plan(LAMPS)) == [0 if apart else 0.75] * 5
    on.let_pass(5000)
    on.select(HANDOVER)
    assert seconds(on.plan(LAMPS)) == [0.75] * 5  # there is no white any more
    on.let_pass(5000)
    # And back to white at once, or over a fade.
    on.select(SOLID)
    assert (on.advance(100).white is not None) == apart


@pytest.mark.parametrize("apart", [True, False])
def test_a_tide_has_only_white_so_lights_jump_from_a_colour_to_it(apart: bool) -> None:
    on = strip(DUET, white_apart=apart)
    on.plan(LAMPS)

    on.select(TIDE)

    plan = on.plan(LAMPS)
    assert seconds(plan) == [0 if apart else 0.75] * 5
    assert all(fade and isinstance(fade.target, ColorTemperature) for fade in plan.fades)
    on.let_pass(5000)
    # From white to white, any light can fade. Frames in white go on from there too.
    on.settings = replace(on.settings, color1=ColorTemperature(3000))
    on.plan(LAMPS)
    on.select(SOLID)
    whites = [on.advance(step).white for step in (0, 375, 375)]
    assert [white is not None for white in whites] == [True, True, True]
    kelvins = [white.kelvin for white in whites if white]
    assert kelvins[0] > 3500 > kelvins[1] > kelvins[2] == pytest.approx(3000)
    on.let_pass(5000)
    on.select(TIDE)
    assert seconds(on.plan(LAMPS)) == [0.75] * 5
    # And to a colour, some lights have to jump again.
    on.select(DUET)
    assert seconds(on.plan(LAMPS)) == [0 if apart else 0.75] * 5


def test_another_colour_shows_with_the_next_knot() -> None:
    on = strip(HANDOVER)
    play(on, 9)

    on.settings = replace(on.settings, color1=BLUE)

    fades = on.plan(LAMPS).fades
    # The light goes from lamp 2 to lamp 3, and the glow of the others gets the new hue.
    assert fades[3] is not None
    assert (fades[3].target, fades[3].seconds) == (BLUE, 3)


def test_a_still_effect_fades_over_to_another_palette() -> None:
    on = strip(SPREAD)
    assert [len(plan.fades) for plan in play(on, 100)] == [5]

    on.settings = replace(on.settings, palette=Meta.COLOR_1, color1=BLUE)

    assert seconds(on.plan(LAMPS)) == [0.75] * 5
    assert on.plan(LAMPS).wake == pytest.approx(0.75)
    on.let_pass(750)
    assert on.plan(LAMPS).wake == inf


@pytest.mark.parametrize(("asked", "takes"), [(0, 0.6), (300, 0.6), (5000, 5), (60_000, 60)])
def test_a_still_effect_takes_as_long_for_a_change_as_it_was_asked_to(
    asked: float, takes: float
) -> None:
    on = strip(SPREAD)
    play(on, 100)

    on.crossfade_ms = asked
    on.settings = replace(on.settings, palette=Meta.COLOR_1, color1=BLUE)

    assert seconds(on.plan(LAMPS)) == [takes] * 5  # a light needs a moment to answer, though


def test_a_still_effect_fades_from_one_entry_of_a_playlist_to_the_next() -> None:
    entries = [Entry(SPREAD, 30_000, {"palette": Meta.COLOR_1, "color1": c}) for c in (RED, BLUE)]
    on = strip(SOLID)
    on.advance(0)
    on.play(Playlist(tuple(entries), crossfade_ms=20_000))
    assert seconds(on.plan(LAMPS)) == [0.75] * 5  # this is not from one entry to another

    on.let_pass(30_000)
    plan = on.plan(LAMPS)

    assert seconds(plan) == [20] * 5
    assert {fade.target for fade in plan.fades if fade} == {BLUE}


def test_all_lights_can_be_given_a_new_aim() -> None:
    on = strip()
    play(on, 8.5)
    assert on.plan(LAMPS).fades == (None,) * 5

    on.aim_again(1)
    assert seconds(on.plan(LAMPS)) == [1] * 5

    solid = strip(SOLID)
    solid.aim_again(1)  # frames need no aim
    assert not solid.native


def test_the_knots_move_apart_if_the_lights_are_slow() -> None:
    on = strip(DUET)
    on.motion = Motion(1)
    assert on.plan(LAMPS).course.spots == 1

    plan = on.plan(LAMPS, times=[1.9] * 20)

    assert (plan.course.spots, plan.course.fade) == (3, 3)
    # Another palette is no reason to forget how slow they are.
    on.settings = replace(on.settings, palette=Meta.COLORS_ONLY)
    assert on.plan(LAMPS, times=[1.9] * 20).course.spots == 3


# --- effects that do not suit every strip ---------------------------------------------------------


@pytest.mark.parametrize(
    ("effect", "options", "why"),
    [
        (DUET, {"length": 1}, "Duet needs at least 2 lamps"),
        (DUET, {"length": 9}, "Duet is for 8 lamps at most"),
        (TIDE, {"whites": None}, "Tide needs lamps with an adjustable white"),
    ],
)
def test_an_effect_that_does_not_suit_the_lights_is_refused(
    effect: str, options: dict[str, Any], why: str
) -> None:
    on = strip(HANDOVER, **options)
    on.let_pass(2000)
    before = on.snapshot()

    for refused in (
        lambda: on.check(effect),
        lambda: on.select(effect),
        lambda: on.play(Playlist((Entry(RAINBOW, 5000), Entry(effect, 5000)))),
        lambda: on.restore({**before, "effect": effect}),
        lambda: on.restore({**before, "playlist": Playlist((Entry(effect, 5000),)).saved}),
    ):
        with pytest.raises(UnfitError, match=why):
            refused()
        assert on.snapshot() == before

    assert on.check(HANDOVER) is NATIVES[HANDOVER]
    assert on.check(RAINBOW) is EFFECTS[RAINBOW]


def test_a_tide_goes_as_far_as_the_whites_of_all_lights() -> None:
    on = strip(TIDE, whites=(2200, 4000))
    on.motion = Motion(1, depth=100)

    def range_of_whites() -> set[int]:
        plans = play(on, 20)[2:]
        return {round(fade.target.kelvin) for plan in plans for fade in plan.fades if fade}

    assert range_of_whites() == {2200, 4000}
    # Another light has come back, which cannot do all of that.
    on.whites = 2700, 4000
    assert range_of_whites() == {2700, 4000}
    # Whoever chooses it now is told that it does not suit the strip. But it does not break off.
    on.whites = None
    assert range_of_whites() == {2700, 4000}
    with pytest.raises(UnfitError):
        on.select(TIDE)


def test_other_effects_do_not_notice_which_whites_there_are() -> None:
    on = strip(DUET)
    play(on, 9)

    on.whites = 3000, 4000

    assert on.plan(LAMPS).fades == (None,) * 5
    assert on.whites == (3000, 4000)


# --- playlists ------------------------------------------------------------------------------------


def test_a_playlist_has_effects_of_both_families() -> None:
    entries = (
        Entry(RUNNER, 5000, {"seconds_per_spot": 2, "direction": "backward"}),
        Entry(RAINBOW, 3000),
        Entry(HANDOVER, 6000, {"color1": RED}),
    )
    on = strip(SOLID)
    on.advance(0)

    on.play(Playlist(entries))

    assert on.motion == Motion(2, "backward")
    plan = on.plan(LAMPS)
    assert plan.wake == pytest.approx(0.75)
    on.let_pass(4500)
    # The next entry comes before the next knot does.
    assert on.plan(LAMPS).wake == pytest.approx(0.5)
    on.let_pass(500)
    assert (on.effect, on.native) == (RAINBOW, False)
    on.advance(3500)
    assert (on.effect, on.motion, on.settings.color1) == (HANDOVER, Motion(), RED)
    assert on.snapshot()["native"]["phase"] == pytest.approx(0.5 / 4)


def test_an_entry_can_have_the_controls_of_both_families() -> None:
    entry = Entry(RUNNER, 5000, {"direction": "edges_in", "palette": 6})

    assert entry.motion == Motion(4, "edges_in")
    assert entry.settings == Settings(palette=6)
    saved = Playlist((entry,)).saved
    assert saved["entries"] == [
        {"effect": RUNNER, "ms": 5000, "direction": "edges_in", "palette": 6}
    ]
    assert Playlist.load(saved).entries == (entry,)
    swell = Entry("FAUXLED_SWELL", 5000, {"softness": 50, "depth": 60, "width": 3, "speed": 9})
    assert swell.motion == Motion(softness=50, depth=60, width=3)
    assert swell.settings == Settings(speed=9)
    with pytest.raises(ValueError, match="direction"):
        Entry(RUNNER, 5000, {"direction": "up"})


# --- saved state ----------------------------------------------------------------------------------


@pytest.mark.parametrize("effect", NATIVES)
def test_a_restored_strip_goes_on_where_it_was(effect: str) -> None:
    on = strip(effect, seed=5)
    motion = Motion(1.5, "back_and_forth", softness=60, depth=40, width=3)
    on.motion = motion
    on.settings = replace(on.settings, palette=Meta.RANDOM_CYCLE)
    on.master_speed = 2
    on.plan(LAMPS, times=[1.9] * 20)  # its knots are further apart than usual
    on.let_pass(47_300)
    state = json.loads(json.dumps(on.snapshot()))

    restored = strip(SOLID, crossfade_ms=0)
    restored.restore(state)

    assert restored.snapshot() == state
    assert restored.motion == motion
    for _ in range(20):
        assert restored.advance(700).colors == on.advance(700).colors


def test_a_state_from_before_there_were_native_effects_is_fine() -> None:
    state = strip(RAINBOW).snapshot()
    for name in ("seconds_per_spot", "direction", "softness", "depth", "width", "native"):
        del state[name]
    on = strip(RUNNER)
    on.motion = Motion(1)

    on.restore(state)

    assert (on.effect, on.native, on.motion) == (RAINBOW, False, Motion())
    on.restore({"effect": RUNNER})
    assert (on.effect, on.native) == (RUNNER, True)


@pytest.mark.parametrize(
    "damage",
    [
        {"seconds_per_spot": 0},
        {"direction": "up"},
        {"softness": 101},
        {"width": "wide"},
        {"native": 5},
        {"native": {"phase": -1, "shortest": 1}},
        {"native": {"phase": 1, "shortest": 0}},
        {"native": {"phase": float("nan"), "shortest": 1}},
        {"native": {"phase": 1}},
        {"native": {"phase": "1", "shortest": 1}},
    ],
)
def test_a_damaged_state_is_refused_and_changes_nothing(damage: dict[str, Any]) -> None:
    on = strip(HANDOVER)
    before = on.snapshot()

    with pytest.raises(ValueError, match="must"):
        on.restore({**strip(RUNNER).snapshot(), **damage})

    assert on.snapshot() == before


def test_wleds_effects_have_no_place_on_a_path() -> None:
    assert strip(RAINBOW).snapshot()["native"] is None
    assert {spec.code for spec in EFFECTS.values()}.isdisjoint(NATIVES)
