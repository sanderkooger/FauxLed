"""The effects that had another name once, and what they are called now.

People have the old names in automations, scripts and scenes, and strips have saved the old codes.
So each of them stays valid for ever, and leads to the same effect (docs/adr/0024). Never take one
out of this table. The effects that are gone are not in it: their names lead nowhere.
"""

# The code and the name from before, and those of today.
RENAMED = [
    ("FAUXLED_DARK_RUNNER", "Dark Runner", "FAUXLED_RUNNER_DARK", "Runner Dark"),
    ("FAUXLED_RUNNER", "Runner", "FAUXLED_RUNNER_WAVE", "Runner Wave"),
]
