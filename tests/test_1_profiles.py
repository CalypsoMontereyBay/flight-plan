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


# ---- Aircraft (F-2): one JSON profile per file, the built-ins and the user's alike ------

_PAYLOAD = {
    "sensor_name": "test camera", "cross_track_fov_deg": 48, "along_track_fov_deg": 36.8,
    "mounting": "along_track", "off_nadir_deg": 30,
}


def _vtol_profile(**changes):
    # A complete, valid VTOL profile with every number distinct, so each value can be traced
    # to its own field.
    profile = {
        "name": "test VTOL", "vehicle_type": 22, "firmware_type": 12, "endurance_min": 61,
        "cruise_speed_ms": 17, "wind_rating_ms": 13, "climb_rate_ms": 2.5,
        "descent_rate_ms": 1.25, "turn_radius_m": 44.5, "turn_penalty_s": 4,
        "stall_speed_ms": 11, "hover_speed_ms": 3, "transition_height_agl_m": 14,
        "takeoff_transition_distance_m": 250, "climb_orbit_radius_m": 90,
        "waypoint_lookahead_s": 2.5, "operator_handoffs": 1, "payload": dict(_PAYLOAD),
    }
    profile.update(changes)
    return profile


def _hexa_profile(**changes):
    profile = {
        "name": "test hexa", "vehicle_type": 13, "firmware_type": 12, "endurance_min": 25,
        "cruise_speed_ms": 9, "wind_rating_ms": 8, "climb_rate_ms": 2, "descent_rate_ms": 1,
        "hover_speed_ms": 7, "horizontal_acceleration_ms2": 2.5, "operator_handoffs": 0,
        "payload": dict(_PAYLOAD),
    }
    profile.update(changes)
    return profile


def _write_profile(path, profile):
    path.write_text(json.dumps(profile, indent=4))
    return path


def _vehicle_numbers(vehicle):
    return (
        vehicle.vehicle_type, vehicle.firmware_type, vehicle.vehicle_endurance,
        vehicle.vehicle_cruise_speed, vehicle.vehicle_wind_rating, vehicle.vehicle_climb_rate,
        vehicle.vehicle_descent_rate, vehicle.vehicle_turn_radius, vehicle.vehicle_turn_penalty,
        vehicle.vehicle_stall_speed, vehicle.hover_speed_ms, vehicle.transition_height_agl_m,
        vehicle.takeoff_transition_distance_m, vehicle.climb_orbit_radius_m,
        vehicle.waypoint_lookahead_s, vehicle.operator_handoffs, vehicle.horizontal_acceleration_ms2,
    )


def test_the_built_in_aircraft_are_the_three_agreed():

    # The built-ins are files beside src/, whatever the working directory: the S3, the
    # regression anchor, and the two PROVISIONAL PX4 stand-ins (F-2, Q1).
    assert sorted(PR.BUILT_IN_AIRCRAFT) == ["blackswift_s3", "px4_hexacopter_provisional", "px4_vtol_provisional"]
    assert PR.BUILT_IN_AIRCRAFT_DIR.is_dir()
    assert PR.BUILT_IN_AIRCRAFT_DIR.parent.name == "profiles"

    assert PR.load_aircraft("blackswift_s3").provisional is False
    assert PR.load_aircraft("px4_vtol_provisional").provisional is True
    assert PR.load_aircraft("px4_hexacopter_provisional").provisional is True


def test_the_built_in_s3_is_the_s3():

    loaded = PR.load_aircraft("blackswift_s3")
    vehicle, record = loaded.vehicle, loaded.record

    # Field by field against the agreed S3 (Step K; F-2 moved its numbers into its file),
    # written out here, so the regression plans it anchors are made for the same aircraft.
    assert _vehicle_numbers(vehicle) == (
        21, 0, 90, 21, 15, 3.35, 1.8, 77.6, 0, 12, 1, 10, 300, 500, 3, 2, None,
    )
    assert vehicle.is_VTOL and not vehicle.is_multirotor
    assert loaded.payload == {
        "sensor_name": "FLIR Boson -- PROVISIONAL", "cross_track_fov_deg": 48,
        "along_track_fov_deg": 36.8, "mounting": "along_track", "off_nadir_deg": 30,
    }

    # The record is what a resolved-settings file keeps: a reference and a hash, no numbers.
    assert record == {
        "ref": "blackswift_s3",
        "name": "BlackSwift S3",
        "sha256": PR.fingerprint(PR.BUILT_IN_AIRCRAFT["blackswift_s3"]),
    }

    # Each load builds its own Vehicle and payload, so no caller can change another's.
    again = PR.load_aircraft("blackswift_s3")
    assert again.vehicle is not vehicle
    assert again.payload is not loaded.payload


def test_the_provisional_profiles_hold_the_agreed_numbers():

    # The user's Q1 (2026-12-10). The VTOL flies the retired S2's PX4-flown numbers; the
    # hexacopter PX4's defaults where they exist. Written out, never read back.
    vtol = PR.load_aircraft("px4_vtol_provisional")
    assert _vehicle_numbers(vtol.vehicle) == (
        22, 12, 90, 18, 15, 3.35, 1.8, 57, 10, 12, 5, 10, 300, 80, None, 0, None,
    )
    assert vtol.vehicle.is_VTOL
    assert "PROVISIONAL" in vtol.record["name"]

    hexa = PR.load_aircraft("px4_hexacopter_provisional")
    # A multirotor has no turn radius, turn penalty or stall: they are 0, never a profile's.
    assert _vehicle_numbers(hexa.vehicle) == (
        13, 12, 30, 10, 10, 3, 1.5, 0, 0, 0, 10, None, None, None, None, 0, 3,
    )
    assert hexa.vehicle.is_multirotor and not hexa.vehicle.is_VTOL
    assert "PROVISIONAL" in hexa.record["name"]

    # Both carry the Calypso payload.
    for loaded in (vtol, hexa):
        assert (loaded.payload["cross_track_fov_deg"], loaded.payload["along_track_fov_deg"],
                loaded.payload["mounting"], loaded.payload["off_nadir_deg"]) == (48, 36.8, "along_track", 30)


def test_every_profile_value_reaches_its_own_vehicle_field(tmp_path):

    # Every value distinct, so each one is shown to land in its own field, from the file.
    path = _write_profile(tmp_path / "vtol.json", _vtol_profile())
    assert _vehicle_numbers(PR.load_aircraft(str(path)).vehicle) == (
        22, 12, 61, 17, 13, 2.5, 1.25, 44.5, 4, 11, 3, 14, 250, 90, 2.5, 1, None,
    )

    path = _write_profile(tmp_path / "hexa.json", _hexa_profile())
    assert _vehicle_numbers(PR.load_aircraft(str(path)).vehicle) == (
        13, 12, 25, 9, 8, 2, 1, 0, 0, 0, 7, None, None, None, None, 0, 2.5,
    )

    # The optional keys can be left out: no lookahead, not provisional.
    lean = _vtol_profile()
    del lean["waypoint_lookahead_s"]
    loaded = PR.load_aircraft(str(_write_profile(tmp_path / "lean.json", lean)))
    assert loaded.vehicle.waypoint_lookahead_s is None
    assert loaded.provisional is False


def test_an_aircraft_loads_from_a_path(tmp_path, monkeypatch):

    # A path names the user's own file, taken from the working directory, and the record
    # keeps it exactly as given, so a re-run from the same folder finds the same file.
    folder = tmp_path / "mine"
    folder.mkdir()
    _write_profile(folder / "hexa.json", _hexa_profile())
    monkeypatch.chdir(tmp_path)

    loaded = PR.load_aircraft("mine/hexa.json")
    assert loaded.record == {"ref": "mine/hexa.json", "name": "test hexa", "sha256": PR.fingerprint(_hexa_profile())}
    assert loaded.payload == _PAYLOAD

    # A file holding exactly a built-in's profile fingerprints as that built-in, whatever
    # its formatting: the hash is the contents', not the name's.
    copy = folder / "s3_copy.json"
    copy.write_text(json.dumps(PR.BUILT_IN_AIRCRAFT["blackswift_s3"]))
    assert PR.load_aircraft("mine/s3_copy.json").record["sha256"] == PR.load_aircraft("blackswift_s3").record["sha256"]

    # An absolute path works too, from anywhere.
    monkeypatch.chdir(folder)
    assert PR.load_aircraft(str(folder / "hexa.json")).record["name"] == "test hexa"


def _reasons_for(tmp_path, profile, name="bad.json"):
    path = _write_profile(tmp_path / name, profile)
    reasons = _refusal(PR.load_aircraft, str(path)).reasons
    for reason in reasons:
        assert (reason.rule, reason.setting) == ("invalid_input", "aircraft")
        assert reason.detail == {"given": str(path)}
    return [reason.message for reason in reasons]


def _says(messages, *phrases):
    return any(all(phrase in message for phrase in phrases) for message in messages)


def test_every_problem_in_a_profile_is_refused_together(tmp_path):

    # One profile with many problems: each gets its own reason, in one refusal.
    profile = _vtol_profile(
        firmware_type=99, endurance_min=0, climb_rate_ms=-2, turn_penalty_s=-1,
        stall_speed_ms=17, operator_handoffs=1.5, provisional="yes", notes=["fine", 3],
        surprise=True,
    )
    del profile["climb_orbit_radius_m"]
    profile["payload"] = {**_PAYLOAD, "mounting": "cross_track", "cross_track_fov_deg": 0}
    del profile["payload"]["sensor_name"]

    messages = _reasons_for(tmp_path, profile)
    assert _says(messages, "doesn't take", "surprise")
    assert _says(messages, "missing", "climb_orbit_radius_m")
    assert _says(messages, "firmware_type", "99")
    assert _says(messages, "endurance_min", "above 0")
    assert _says(messages, "climb_rate_ms", "above 0")
    assert _says(messages, "turn_penalty_s", "0 or more")
    assert _says(messages, "stall_speed_ms", "below its cruise_speed_ms")
    assert _says(messages, "operator_handoffs", "1.5")
    assert _says(messages, "provisional", "true or false")
    assert _says(messages, "notes")
    assert _says(messages, "payload", "mounting", "cross_track")
    assert _says(messages, "payload", "cross_track_fov_deg")
    assert _says(messages, "payload is missing", "sensor_name")
    assert len(messages) == 13


def test_a_key_from_another_class_is_refused(tmp_path):

    # A hexacopter has no turn radius or orbit: a number that would be silently ignored is
    # a mistake in the file.
    messages = _reasons_for(tmp_path, _hexa_profile(turn_radius_m=40, climb_orbit_radius_m=80))
    assert _says(messages, "multirotor", "doesn't take", "climb_orbit_radius_m", "turn_radius_m")

    # A VTOL has no acceleration, and it needs its hover speed and transition keys.
    vtol = _vtol_profile(horizontal_acceleration_ms2=3)
    del vtol["hover_speed_ms"], vtol["takeoff_transition_distance_m"]
    messages = _reasons_for(tmp_path, vtol)
    assert _says(messages, "VTOL", "doesn't take", "horizontal_acceleration_ms2")
    assert _says(messages, "VTOL", "missing", "hover_speed_ms", "takeoff_transition_distance_m")

    # A hexacopter needs its acceleration.
    hexa = _hexa_profile()
    del hexa["horizontal_acceleration_ms2"]
    assert _says(_reasons_for(tmp_path, hexa), "missing", "horizontal_acceleration_ms2")


def test_bad_identities_and_values_are_refused(tmp_path):

    # Not a MAVLink type the engine takes, or not a number at all.
    for bad_type in (99, "13", 13.5, True, None):
        assert _says(_reasons_for(tmp_path, _hexa_profile(vehicle_type=bad_type)), "vehicle_type")
    for bad_firmware in (99, "12", None):
        assert _says(_reasons_for(tmp_path, _hexa_profile(firmware_type=bad_firmware)), "firmware_type")

    # A number must be a finite number, not text or a bool; zero only where zero means
    # something (a turn penalty, a stall speed, a transition distance).
    for key, bad in (("cruise_speed_ms", 0), ("wind_rating_ms", "fast"), ("descent_rate_ms", True),
                     ("hover_speed_ms", 0), ("horizontal_acceleration_ms2", 0)):
        assert _says(_reasons_for(tmp_path, _hexa_profile(**{key: bad})), key)
    for key in ("turn_penalty_s", "stall_speed_ms", "takeoff_transition_distance_m"):
        assert PR.load_aircraft(str(_write_profile(tmp_path / "zero.json", _vtol_profile(**{key: 0}))))
    for key in ("turn_radius_m", "climb_orbit_radius_m", "transition_height_agl_m", "waypoint_lookahead_s"):
        assert _says(_reasons_for(tmp_path, _vtol_profile(**{key: 0})), key, "above 0")

    # The hand-offs are a whole count: 2.0 is two, but true and 1.5 aren't counts.
    assert PR.load_aircraft(str(_write_profile(tmp_path / "two.json", _vtol_profile(operator_handoffs=2.0)))).vehicle.operator_handoffs == 2
    for bad_count in (True, 1.5, -1):
        assert _says(_reasons_for(tmp_path, _vtol_profile(operator_handoffs=bad_count)), "operator_handoffs")

    # A stall speed at the cruise speed can't cruise.
    assert _says(_reasons_for(tmp_path, _vtol_profile(stall_speed_ms=17)), "stall_speed_ms")

    # The payload: an object with exactly its five keys, an along-track mount, FOVs inside
    # (0, 180) and an off-nadir angle in [0, 90).
    assert _says(_reasons_for(tmp_path, _hexa_profile(payload="camera")), "payload must be an object")
    for key, bad in (("along_track_fov_deg", 180), ("off_nadir_deg", 90), ("off_nadir_deg", -1),
                     ("sensor_name", ""), ("extra", 1)):
        assert _says(_reasons_for(tmp_path, _hexa_profile(payload={**_PAYLOAD, key: bad})), "payload", key)

    # notes are text or a list of text; a name is text.
    assert PR.load_aircraft(str(_write_profile(tmp_path / "note.json", _hexa_profile(notes="one line")))).record
    for bad_notes in (3, ["ok", None]):
        assert _says(_reasons_for(tmp_path, _hexa_profile(notes=bad_notes)), "notes")
    assert _says(_reasons_for(tmp_path, _hexa_profile(name="  ")), "needs a name")

    # A file that isn't one object.
    assert _says(_reasons_for(tmp_path, [_hexa_profile()]), "one JSON object")


def test_an_unusable_aircraft_file_is_refused(tmp_path):

    # Each unusable file is one reason, naming the file, under the aircraft setting.
    missing = tmp_path / "missing.json"
    not_json = tmp_path / "not.json"
    not_json.write_text('{"name": ')
    repeated = tmp_path / "repeated.json"
    repeated.write_text('{"name": "a", "name": "b"}')
    not_utf8 = tmp_path / "latin.json"
    not_utf8.write_bytes(b'{"name": "caf\xe9"}')

    for path, phrase in ((missing, "can't be read"), (not_json, "isn't valid JSON"),
                         (repeated, "sets name more than once"), (not_utf8, "isn't UTF-8")):
        (reason,) = _refusal(PR.load_aircraft, str(path)).reasons
        assert (reason.rule, reason.setting) == ("invalid_input", "aircraft")
        assert phrase in reason.message and str(path) in reason.message
        assert reason.detail == {"given": str(path)}


def test_an_unknown_aircraft_name_is_refused():

    # A ref with no path in it names a built-in; an unknown one is refused, listing them.
    (reason,) = _refusal(PR.load_aircraft, "blackswift_s4").reasons
    assert (reason.rule, reason.setting) == ("invalid_input", "aircraft")
    assert "no built-in aircraft" in reason.message
    for name in ("blackswift_s3", "px4_hexacopter_provisional", "px4_vtol_provisional"):
        assert name in reason.message
    assert reason.detail == {
        "given": "blackswift_s4",
        "known": ["blackswift_s3", "px4_hexacopter_provisional", "px4_vtol_provisional"],
    }

    # Anything that looks like a path is read as one, and refused as a file when it isn't.
    for path_like in ("profiles/test_vtol.json", "my_vtol.json", "MY_VTOL.JSON", "C:\\vtol"):
        (reason,) = _refusal(PR.load_aircraft, path_like).reasons
        assert "can't be read" in reason.message
        assert reason.detail == {"given": path_like}


def test_the_fingerprint_follows_values_only():

    # The exact form is the contract, because the hash is written into resolved-settings
    # files: sha256 of the JSON with keys sorted and no spaces.
    assert PR.fingerprint({"vehicle_type": 21, "name": "test", "cruise_speed_ms": 21}) == hashlib.sha256(
        b'{"cruise_speed_ms":21,"name":"test","vehicle_type":21}'
    ).hexdigest()

    # JSON has no NaN, so a profile holding one has no canonical form.
    with pytest.raises(ValueError):
        PR.fingerprint({"cruise_speed_ms": float("nan")})

    profile = {"name": "test", "cruise_speed_ms": 21, "vehicle_type": 21, "payload": {"off_nadir_deg": 30}}
    original = PR.fingerprint(profile)

    # Reordered keys, the same JSON reformatted and read back, or a whole number written as
    # a float, at any depth, give the same hash (F-2, Q2).
    reordered = {"payload": {"off_nadir_deg": 30}, "vehicle_type": 21, "cruise_speed_ms": 21, "name": "test"}
    reformatted = json.loads(json.dumps(profile, indent=4))
    as_floats = {**profile, "cruise_speed_ms": 21.0, "vehicle_type": 21.0, "payload": {"off_nadir_deg": 30.0}}
    assert PR.fingerprint(reordered) == PR.fingerprint(reformatted) == PR.fingerprint(as_floats) == original
    assert PR.fingerprint(as_floats) == hashlib.sha256(
        b'{"cruise_speed_ms":21,"name":"test","payload":{"off_nadir_deg":30},"vehicle_type":21}'
    ).hexdigest()

    # Any changed value, or an added key, changes it, and a bool is never a number.
    for changed in ({**profile, "cruise_speed_ms": 22}, {**profile, "name": "Test"},
                    {**profile, "cruise_speed_ms": 21.5}, {**profile, "extra": None},
                    {**profile, "payload": {"off_nadir_deg": 31}}, {**profile, "vehicle_type": True}):
        assert PR.fingerprint(changed) != original

    # The fingerprint never changes the profile it hashes.
    floats = {"cruise_speed_ms": 21.0}
    PR.fingerprint(floats)
    assert isinstance(floats["cruise_speed_ms"], float)


def test_settings_names_every_built_in_aircraft():

    # settings.py's hint for a missing aircraft names the built-ins, so the two must agree.
    (aircraft,) = [setting for setting in S.SETTINGS if setting.key == "aircraft"]
    for name in PR.BUILT_IN_AIRCRAFT:
        assert name in aircraft.unit
