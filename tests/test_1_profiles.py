"""
Tier 1 -- sites and aircraft profiles (Step F-1, WP-2).

profiles.py loads the places a plan can name and the aircraft it can be made for, the
engine's built-ins and the user's own files. These tests pin the agreed built-ins as
literals, never read back from the code, and the rules for a user's files: every bad entry
is refused together, a name is never defined twice, nothing is searched for, and a
profile's fingerprint changes with its values and nothing else.
"""

import hashlib
import json

import pytest

import constants as CONST
import objects as OBJ
import profiles as PR
import settings as S


def _write_sites(path, *entries):
    path.write_text(json.dumps({"sites": list(entries)}))
    return path


def _site(name, lat=36.80, lon=-122.05, elevation_m=2.0, **extra):
    return {"name": name, "lat": lat, "lon": lon, "elevation_m": elevation_m, **extra}


def _refusal(call, *args):
    with pytest.raises(OBJ.PlanRefused) as refused:
        call(*args)
    return refused.value


def test_built_in_sites_hold_the_agreed_places(tmp_path, monkeypatch):

    # The built-in file is the repo's own, whatever the working directory, so they load
    # from an unrelated folder.
    monkeypatch.chdir(tmp_path)

    # Terrace Point and M1, as agreed on 2026-11-06, written out here.
    sites = PR.load_sites()
    assert list(sites) == ["terrace_point", "m1"]

    terrace = sites["terrace_point"]
    assert (terrace.name, terrace.latitude, terrace.longitude, terrace.elevation_m) == (
        "terrace_point", 36.94840, -122.06538, 16
    )
    assert terrace.label

    m1 = sites["m1"]
    assert (m1.name, m1.latitude, m1.longitude, m1.elevation_m) == ("m1", 36.750, -122.020, 0)
    assert m1.label

    assert PR.BUILT_IN_SITES_PATH.is_file()
    assert PR.BUILT_IN_SITES_PATH.parent.name == "profiles"


def test_a_users_site_file_adds_its_sites(tmp_path, monkeypatch):

    boats = _write_sites(tmp_path / "boats.json", _site("boat_one", label="R/V one"), _site("boat_two", lat=36.70))

    sites = PR.load_sites((str(boats),))
    assert list(sites) == ["terrace_point", "m1", "boat_one", "boat_two"]
    assert sites["boat_one"].label == "R/V one"
    assert sites["boat_two"].latitude == 36.70

    # A relative path is taken from the working directory, and nothing else is searched.
    monkeypatch.chdir(tmp_path)
    assert "boat_one" in PR.load_sites(("boats.json",))
    refusal = _refusal(PR.load_sites, ("elsewhere/boats.json",))
    assert [reason.setting for reason in refusal.reasons] == ["sites"]


def test_a_name_is_never_defined_twice(tmp_path):

    # Against a built-in, inside one file, and across two files: each is refused, never shadowed.
    shadow = _write_sites(tmp_path / "shadow.json", _site("terrace_point"))
    twice = _write_sites(tmp_path / "twice.json", _site("boat"), _site("boat"))
    first = _write_sites(tmp_path / "first.json", _site("dock"))
    second = _write_sites(tmp_path / "second.json", _site("dock"))

    for paths in ((shadow,), (twice,), (first, second)):
        (reason,) = _refusal(PR.load_sites, tuple(str(path) for path in paths)).reasons
        assert reason.rule == "invalid_input" and reason.setting == "sites"
        assert "defined twice" in reason.message

    # Across two files, the reason says where each definition is.
    (reason,) = _refusal(PR.load_sites, (str(first), str(second))).reasons
    assert str(first) in reason.message and str(second) in reason.message

    # A repeat is still found when the first definition has a problem of its own, so one
    # refusal names both.
    flawed = _write_sites(tmp_path / "flawed.json", _site("pier", lat=91), _site("pier"))
    messages = [reason.message for reason in _refusal(PR.load_sites, (str(flawed),)).reasons]
    assert len(messages) == 2
    assert "lat" in messages[0] and "defined twice" in messages[1]


def test_every_bad_entry_is_refused_together(tmp_path):

    bad = _write_sites(
        tmp_path / "bad.json",
        _site("swapped", lat=-122.06, lon=36.94),         # latitude and longitude swapped
        _site("dock, north"),                              # a comma means coordinates
        {**_site("no_height"), "elevation_m": None},
        _site("extra", heading_deg=90),                    # a key a site doesn't take
        _site("fine"),
        _site("flagged", lat=True),                        # JSON true is not a number
        _site("both", lat=91, lon=181),                    # two problems, two reasons
        _site("far_east", lon=180.5),
        {**_site("blank"), "name": "  "},
        {"lat": 36.8, "lon": -122.05, "elevation_m": 2},   # no name at all
        _site("labelled", label=7),
        _site("sunk", elevation_m=float("nan")),           # json writes NaN, and reads it back
        "terrace_point",                                   # not an object
    )
    refusal = _refusal(PR.load_sites, (str(bad),))
    messages = [reason.message for reason in refusal.reasons]

    expected_words = [
        "lat", "comma", "elevation_m", "heading_deg", "lat", "lat", "lon", "lon",
        "needs a name", "needs a name", "label", "elevation_m", "must be an object",
    ]
    assert len(messages) == len(expected_words)
    for message, word in zip(messages, expected_words):
        assert word in message

    # Each reason points to the file it came from, for an agent to read back.
    assert all(reason.detail == {"path": str(bad)} for reason in refusal.reasons)
    assert {reason.setting for reason in refusal.reasons} == {"sites"}


def test_an_unusable_site_file_is_refused(tmp_path):

    path = tmp_path / "sites.json"
    for text in ('{"sites": [}', '["terrace_point"]', '{"sites": {}}', '{"sites": [], "notes": "x"}',
                 '{"sites": [], "sites": []}', "null", "5"):
        path.write_text(text)
        (reason,) = _refusal(PR.load_sites, (str(path),)).reasons
        assert reason.setting == "sites"
        assert str(path) in reason.message

    # Bytes that aren't UTF-8 are refused, not a crash.
    path.write_bytes(b'{"sites": [{"name": "caf\xe9"}]}')
    (reason,) = _refusal(PR.load_sites, (str(path),)).reasons
    assert "UTF-8" in reason.message

    # Two unusable files are two reasons in one refusal.
    refusal = _refusal(PR.load_sites, (str(tmp_path / "a.json"), str(tmp_path / "b.json")))
    assert len(refusal.reasons) == 2


def test_a_place_resolves_to_a_site_or_is_refused():

    sites = PR.load_sites()
    assert PR.resolve_place("terrace_point", sites, "launch") is sites["terrace_point"]

    # Coordinates become a site with no name.
    boat = PR.resolve_place("36.80,-122.05,2", sites, "launch")
    assert (boat.name, boat.latitude, boat.longitude, boat.elevation_m) == (None, 36.80, -122.05, 2)

    # An unknown name is refused under the setting that gave it, listing the names known.
    (reason,) = _refusal(PR.resolve_place, "santa_cruz_wharf", sites, "centre").reasons
    assert (reason.rule, reason.setting) == ("invalid_input", "centre")
    assert "terrace_point" in reason.message and "m1" in reason.message
    assert reason.detail == {"given": "santa_cruz_wharf", "known": ["m1", "terrace_point"]}


def test_the_built_in_s3_is_the_s3():

    vehicle, record = PR.load_aircraft("blackswift_s3")

    # Field by field against the S3's constants (Step K), so the regression plans it anchors
    # are made for the same aircraft.
    assert vehicle.vehicle_endurance == CONST.BLACKSWIFT_S3_ENDURANCE_min
    assert vehicle.vehicle_wind_rating == CONST.BLACKSWIFT_S3_WIND_RATING_ms
    assert vehicle.vehicle_climb_rate == CONST.BLACKSWIFT_S3_CLIMB_RATE_ms
    assert vehicle.vehicle_descent_rate == CONST.BLACKSWIFT_S3_DESCENT_RATE_ms
    assert vehicle.vehicle_turn_radius == CONST.BLACKSWIFT_S3_TURN_RADIUS_m
    assert vehicle.vehicle_turn_penalty == CONST.BLACKSWIFT_S3_TURN_PENALTY_s
    assert vehicle.vehicle_stall_speed == CONST.BLACKSWIFT_S3_MIN_GROUND_SPEED_ms
    assert vehicle.vehicle_cruise_speed == CONST.BLACKSWIFT_S3_CRUISE_SPEED_ms
    assert vehicle.vehicle_type == CONST.BLACKSWIFT_S3_VEHICLE_TYPE
    assert vehicle.firmware_type == CONST.BLACKSWIFT_S3_FIRMWARE_TYPE
    assert vehicle.hover_speed_ms == CONST.BLACKSWIFT_S3_MAX_HOVER_SPEED_ms
    assert vehicle.transition_height_agl_m == CONST.TRANSITION_REL_m
    assert vehicle.waypoint_lookahead_s == CONST.BLACKSWIFT_FMS_LOOKAHEAD_s
    assert vehicle.is_VTOL

    # The record is what a resolved-settings file keeps: a reference and a hash, no numbers.
    assert record == {
        "ref": "blackswift_s3",
        "name": "BlackSwift S3",
        "sha256": PR.fingerprint(PR.BUILT_IN_AIRCRAFT["blackswift_s3"]),
    }

    # Each load builds its own Vehicle, so no caller can change another's aircraft.
    assert PR.load_aircraft("blackswift_s3")[0] is not vehicle


def test_every_profile_value_reaches_its_own_vehicle_field():

    # In the S3 some values happen to be equal (cruise speed and vehicle type are both 21),
    # so a profile with every value different shows each one lands in its own field, and
    # comes from the profile, never a constant.
    profile = {
        "name": "distinct", "vehicle_type": 22, "firmware_type": 12, "endurance_min": 61,
        "wind_rating_ms": 13, "climb_rate_ms": 2.5, "descent_rate_ms": 1.5,
        "turn_radius_m": 44.0, "turn_penalty_s": 4, "stall_speed_ms": 11,
        "cruise_speed_ms": 17, "hover_speed_ms": 3, "transition_height_agl_m": 14,
        "waypoint_lookahead_s": 2.0,
    }
    vehicle = PR._vehicle_from_profile(profile)
    assert (
        vehicle.vehicle_type, vehicle.firmware_type, vehicle.vehicle_endurance,
        vehicle.vehicle_wind_rating, vehicle.vehicle_climb_rate, vehicle.vehicle_descent_rate,
        vehicle.vehicle_turn_radius, vehicle.vehicle_turn_penalty, vehicle.vehicle_stall_speed,
        vehicle.vehicle_cruise_speed, vehicle.hover_speed_ms, vehicle.transition_height_agl_m,
        vehicle.waypoint_lookahead_s,
    ) == (22, 12, 61, 13, 2.5, 1.5, 44.0, 4, 11, 17, 3, 14, 2.0)


def test_aircraft_refusals():

    # Until F-2 only a built-in name loads. A path is refused as not yet possible, and an
    # unknown name is refused listing the built-ins; both under the aircraft setting.
    for ref, phrase in (("profiles/test_vtol.json", "F-2"), ("my_vtol.json", "F-2"),
                        ("MY_VTOL.JSON", "F-2"), ("C:\\vtol", "F-2"),
                        ("blackswift_s4", "no built-in aircraft")):
        (reason,) = _refusal(PR.load_aircraft, ref).reasons
        assert (reason.rule, reason.setting) == ("invalid_input", "aircraft")
        assert phrase in reason.message and "blackswift_s3" in reason.message
        assert reason.detail == {"given": ref, "known": ["blackswift_s3"]}


def test_the_fingerprint_follows_values_only():

    # The exact form is the contract, because the hash is written into resolved-settings
    # files: sha256 of the JSON with keys sorted and no spaces.
    assert PR.fingerprint({"vehicle_type": 21, "name": "test", "cruise_speed_ms": 21}) == hashlib.sha256(
        b'{"cruise_speed_ms":21,"name":"test","vehicle_type":21}'
    ).hexdigest()

    # JSON has no NaN, so a profile holding one has no canonical form.
    with pytest.raises(ValueError):
        PR.fingerprint({"cruise_speed_ms": float("nan")})

    profile = {"name": "test", "cruise_speed_ms": 21, "vehicle_type": 21}
    original = PR.fingerprint(profile)

    # Reordered keys, or the same JSON reformatted and read back, give the same hash.
    reordered = {"vehicle_type": 21, "cruise_speed_ms": 21, "name": "test"}
    reformatted = json.loads(json.dumps(profile, indent=4))
    assert PR.fingerprint(reordered) == PR.fingerprint(reformatted) == original

    # Any changed value, or an added key, changes it.
    for changed in ({**profile, "cruise_speed_ms": 22}, {**profile, "name": "Test"},
                    {**profile, "cruise_speed_ms": 21.5}, {**profile, "extra": None}):
        assert PR.fingerprint(changed) != original


def test_settings_names_every_built_in_aircraft():

    # settings.py's hint for a missing aircraft names the built-ins, so the two must agree.
    (aircraft,) = [setting for setting in S.SETTINGS if setting.key == "aircraft"]
    for name in PR.BUILT_IN_AIRCRAFT:
        assert name in aircraft.unit
