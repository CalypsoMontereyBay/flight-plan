"""
Tier 1 -- the mission settings (Step F-1, WP-1).

settings.py defines every setting once, and turns a mission file and the command line into
one set of checked values. These tests drive the command line through a real argparse
parser built by settings.add_flags, as the entry point will, and pin the rules F-1 agreed:
the same text gives the same value from either source, the command line overrides the
file, which overrides the defaults, and every bad value is collected into one refusal.
"""

import argparse
import json
import math

import pytest

import objects as OBJ
import settings as S


# F-1's eleven settings, as agreed on 2026-11-06, in their listing order. Written out, never
# read back from settings, so a dropped or renamed key fails here.
F1_KEYS = (
    "name", "out_dir", "date", "time", "timezone", "aircraft", "sites", "launch", "land",
    "centre", "design_wind_ms",
)

# Two valid values for every setting, as a mission file holds them. Neither is a default.
# Each kind's awkward case is here: an int that must come out a float, a path list of two,
# coordinates and site names.
SAMPLES = {
    "name": ("Survey A", "Dawn pass"),
    "out_dir": ("plans/a", "../plans b"),
    "date": ("2026-06-21", "2026-12-15"),
    "time": ("13:00", "07:45"),
    "timezone": ("UTC", "America/New_York"),
    "aircraft": ("blackswift_s3", "profiles/test_vtol.json"),
    "sites": (["my_sites.json"], ["a.json", "b c.json"]),
    "launch": ("36.95,-122.10,0", "boat_one"),
    "land": ("terrace_point", "36.9484,-122.06538,16"),
    "centre": ("36.70,-122.00,0", "m1_south"),
    "design_wind_ms": (4.5, 12),
}


def _flag(key):
    # The agreed rule, written out: -- plus the key with _ turned to -.
    return "--" + key.replace("_", "-")


def _cli(argv):
    # A parser built the way the entry point builds one.
    parser = argparse.ArgumentParser()
    S.add_flags(parser)
    return S.cli_values(parser.parse_args(argv))


def _argv(key, value):
    # A mission file's value as a person types it on the command line.
    if isinstance(value, list):
        return [_flag(key), *value]
    return [_flag(key), str(value)]


def _resolve(file_values=None, argv=()):
    # aircraft is required, so it is filled in unless the test gives it.
    file_values = dict(file_values or {})
    if "aircraft" not in file_values and "--aircraft" not in argv:
        file_values["aircraft"] = "blackswift_s3"
    return S.resolve(file_values, _cli(list(argv)))


def _refusal(file_values=None, argv=()):
    with pytest.raises(S.SettingsRefused) as refused:
        _resolve(file_values, argv)
    return refused.value


def _detail(reason):
    detail = reason.detail
    assert detail is not None
    return detail


def _what_resolved(refusal):
    settings = refusal.settings
    assert settings is not None
    return settings


def test_the_eleven_settings_and_their_flags():

    assert tuple(setting.key for setting in S.SETTINGS) == F1_KEYS
    assert set(SAMPLES) == set(F1_KEYS)

    for setting in S.SETTINGS:
        assert setting.flag == _flag(setting.key)

    # Engine bugs, not bad input, so they raise rather than refuse: a kind with no check,
    # and a command-line key that add_flags never made.
    with pytest.raises(ValueError):
        S.Setting(key="colour", kind="colour", unit="a colour", default="red", help="A colour.")
    with pytest.raises(ValueError):
        S.resolve({}, {"design_wind": "4"})


def test_cli_and_file_give_the_same_value():

    for key, samples in SAMPLES.items():
        for sample in samples:
            from_file = _resolve({key: sample})
            from_cli = _resolve(argv=_argv(key, sample))
            # Compared as JSON text, so 12 against 12.0, or a list against a tuple, differs.
            assert json.dumps(from_file.as_json()) == json.dumps(from_cli.as_json()), key
            assert from_file.source(key) == from_cli.source(key) == "given"


def test_precedence_setting_by_setting():

    listed = {entry["key"]: entry for entry in S.describe()}
    nothing_given = _resolve()

    for key, (first, second) in SAMPLES.items():
        if key != "aircraft":
            # Nothing given: the default, marked as one, in --json too.
            assert nothing_given.source(key) == "default"
            assert nothing_given.as_json()[key]["source"] == "default"
            if listed[key]["follows"] is None:
                assert nothing_given.as_json()[key]["value"] == listed[key]["default"]

        from_file = _resolve({key: first})
        from_cli = _resolve(argv=_argv(key, second))
        both = _resolve({key: first}, _argv(key, second))
        assert from_file.value(key) != from_cli.value(key)

        # The file overrides the default, and the command line overrides the file.
        assert from_file.source(key) == "given"
        assert both.value(key) == from_cli.value(key)
        assert both.source(key) == "given"


def test_land_follows_launch():

    boat = "36.80,-122.05,0"
    settings = _resolve({"launch": boat})
    assert settings.value("land") == settings.value("launch") == boat
    assert settings.source("land") == "default"

    settings = _resolve({"launch": boat, "land": "terrace_point"})
    assert settings.value("land") == "terrace_point"
    assert settings.source("land") == "given"

    # A launch that fails its check leaves land unresolved, with one reason, not two.
    refusal = _refusal({"launch": "36.80,-122.05"})
    assert [reason.setting for reason in refusal.reasons] == ["launch"]
    assert "land" not in _what_resolved(refusal)


def test_bad_values_are_refused_together():

    # Two bad values in the file and one on the command line: one refusal with three
    # reasons, in the settings' listing order, whichever source each came from.
    refusal = _refusal({"date": "2026/01/01", "design_wind_ms": -1}, ["--time", "10:00Z"])

    assert [reason.setting for reason in refusal.reasons] == ["date", "time", "design_wind_ms"]
    assert {reason.rule for reason in refusal.reasons} == {"invalid_input"}
    # Each names what was given, for an agent to read back.
    assert [_detail(reason)["given"] for reason in refusal.reasons] == ["2026/01/01", "10:00Z", -1]

    # What did resolve comes back too, for --json to report beside the reasons.
    resolved = _what_resolved(refusal)
    assert resolved.source("name") == "default"
    assert "date" not in resolved


def test_unknown_key_names_the_closest():

    (reason,) = _refusal({"design_wind": 4}).reasons
    assert reason.setting is None
    assert _detail(reason) == {"key": "design_wind", "suggestion": "design_wind_ms"}
    assert "design_wind_ms" in reason.message

    (reason,) = _refusal({"center": "m1"}).reasons
    assert _detail(reason)["suggestion"] == "centre"

    # Nothing close: still refused, pointing to the listing.
    (reason,) = _refusal({"zzz": 1}).reasons
    assert _detail(reason)["suggestion"] is None
    assert "--list-settings" in reason.message

    # A command-line option is not a setting a file can hold.
    (reason,) = _refusal({"json": True}).reasons
    assert "--json" in reason.message


def test_missing_aircraft_is_refused():

    with pytest.raises(S.SettingsRefused) as refused:
        S.resolve({}, _cli([]))

    (reason,) = refused.value.reasons
    assert reason.setting == "aircraft"
    assert "required" in reason.message
    # The only built-in until F-2, named so the user knows what to give.
    assert "blackswift_s3" in reason.message


def test_design_wind_must_be_finite_and_not_negative():

    # Given with =, because argparse reads a lone -inf as a flag.
    for text in ("nan", "inf", "-inf", "-1", "nine", ""):
        (reason,) = _refusal(argv=[f"--design-wind-ms={text}"]).reasons
        assert reason.setting == "design_wind_ms"

    # A mission file's NaN and Infinity load as floats, so the same check must catch them,
    # and the detail must still be valid JSON. A string or true is not a JSON number.
    for value in (math.nan, math.inf, -1, "9", True, None):
        (reason,) = _refusal({"design_wind_ms": value}).reasons
        assert reason.setting == "design_wind_ms"
        json.dumps(_detail(reason), allow_nan=False)

    # Still air is a real design wind.
    assert _resolve(argv=["--design-wind-ms", "0"]).value("design_wind_ms") == 0


def test_date_and_time_are_strict():

    for date in ("2026/01/01", "2026-1-1", "20260101", "2026-02-30", "2026-01-01T10:00", " 2026-01-01"):
        (reason,) = _refusal({"date": date}).reasons
        assert reason.setting == "date"

    # A mission file's date is a JSON string, never a number.
    (reason,) = _refusal({"date": 20260101}).reasons
    assert reason.setting == "date"

    # The zone is timezone's, so an offset is refused, as is anything but HH:MM.
    for time in ("10:00Z", "10:00+08:00", "9:00", "24:00", "10:60", "10:00:00", "10h00"):
        (reason,) = _refusal({"time": time}).reasons
        assert reason.setting == "time"

    for time in ("00:00", "23:59"):
        assert _resolve({"time": time}).value("time") == time

    # An exact IANA name, judged the same on every platform.
    for zone in ("Pacific Time", "america/los_angeles", "Mars/Olympus_Mons", ""):
        (reason,) = _refusal({"timezone": zone}).reasons
        assert reason.setting == "timezone"

    assert _resolve({"timezone": "Pacific/Honolulu"}).value("timezone") == "Pacific/Honolulu"


def test_places():

    # Spaces around the numbers are dropped, so the same place typed either way is one value.
    assert _resolve({"launch": " 36.95 , -122.10, 0 "}).value("launch") == "36.95,-122.10,0"

    bad_places = (
        "-122.06538,36.9484,16",  # latitude and longitude swapped
        "36.9,-122.0",
        "36.9,-122.0,16,2",
        "36.9,-122.0,nan",
        "north,west,0",
        ",,",
        "",
        "  ",
    )
    for place in bad_places:
        (reason,) = _refusal({"centre": place}).reasons
        assert reason.setting == "centre"

    # In a mission file a place is one string, never a list of numbers.
    (reason,) = _refusal({"launch": [36.95, -122.10, 0]}).reasons
    assert reason.setting == "launch"

    # The = form always works for a place that starts with a minus sign.
    assert _resolve(argv=["--launch=-33.86,151.21,0"]).value("launch") == "-33.86,151.21,0"


def test_name_and_paths():

    # The name starts every output file's name, so it can't hold a path separator.
    for name in ("", "  ", "plans/today", "a\\b"):
        (reason,) = _refusal({"name": name}).reasons
        assert reason.setting == "name"

    # Paths are kept exactly as written; the working directory resolves them later.
    assert _resolve({"out_dir": " odd dir/"}).value("out_dir") == " odd dir/"

    for sites in ("my_sites.json", [""], [1]):
        (reason,) = _refusal({"sites": sites}).reasons
        assert reason.setting == "sites"


def test_mission_file(tmp_path):

    path = tmp_path / "mission.json"
    path.write_text(json.dumps({"date": "2026-06-21", "resolved": {"engine_version": "2.F-1"}}))

    settings = _resolve(S.read_mission_file(path))
    assert settings.value("date") == "2026-06-21"
    assert settings.resolved == {"engine_version": "2.F-1"}
    assert "resolved" not in settings.as_json()

    # Not JSON, not one object, a key set twice (json would keep the last without a word).
    for text in ('{"date": "2026-06-21",}', '["date"]', '{"date": "2026-06-21", "date": "2026-06-22"}'):
        path.write_text(text)
        with pytest.raises(OBJ.PlanRefused) as refused:
            S.read_mission_file(path)
        assert [reason.rule for reason in refused.value.reasons] == ["invalid_input"]

    with pytest.raises(OBJ.PlanRefused):
        S.read_mission_file(tmp_path / "missing.json")

    # resolved is reserved for a run's own record, which is an object.
    (reason,) = _refusal({"resolved": "2.F-1"}).reasons
    assert "resolved" in reason.message


def test_describe_lists_every_setting():

    listing = S.describe()
    assert [entry["key"] for entry in listing] == list(F1_KEYS)
    # --list-settings prints it as JSON.
    json.dumps(listing, allow_nan=False)

    for entry in listing:
        assert entry["flag"] == _flag(entry["key"])
        assert entry["unit"] and entry["help"]
        assert "default" in entry and "minimum" in entry and "maximum" in entry

    # Only the aircraft has no default, and land's is the launch.
    assert [entry["key"] for entry in listing if entry["required"]] == ["aircraft"]
    assert [(entry["key"], entry["follows"]) for entry in listing if entry["follows"]] == [("land", "launch")]

    # A design wind can't be negative.
    (wind,) = [entry for entry in listing if entry["key"] == "design_wind_ms"]
    assert wind["minimum"] == 0


def test_defaults_pass_their_own_checks():

    # Every listed default, given back as a mission file's value, comes out unchanged.
    defaults = {entry["key"]: entry["default"] for entry in S.describe() if entry["default"] is not None}
    from_defaults = _resolve()
    given = _resolve(defaults)

    for key in defaults:
        assert given.source(key) == "given"
        assert given.value(key) == from_defaults.value(key)
