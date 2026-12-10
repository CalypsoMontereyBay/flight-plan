"""
Tier 5 -- the entry point (Step F-1, WP-9).

flight_plan_maker.main is how a person or an agent makes a plan. These tests run it the way
they do, through main(argv), and pin F-1's four requirements at the top of the cake:

  1. An unflyable plan is never written: every refusal exits 1, writes nothing, and says
     why, one test per kind of refusal F-1 can make.
  2. The CLI and a mission file are interchangeable: the same settings either way write the
     same files, byte for byte.
  3. An agent can make plans: --json prints one object and nothing else, and
     --list-settings lists every setting.
  4. A run's resolved settings re-make the plan, and a changed aircraft is refused.

The weather leaf is stubbed in every test, so nothing touches the network.
"""

import json
from pathlib import Path

import pytest

import constants as CONST
import flight_plan_maker as FPM
import geo as G
import outputs
import planner as P
import profiles
import settings as S
import weather


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    # No forecast, ever: the planner's clear-sky stub stands in, as it does for a past date.
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: None)


def _run(argv, capsys):
    # main's exit code and its output, the JSON parsed when --json was given.
    code = FPM.main(argv)
    captured = capsys.readouterr()
    out = json.loads(captured.out) if "--json" in argv else captured.out
    return code, out, captured.err


def _files_in(folder):
    return sorted(path.name for path in Path(folder).iterdir()) if Path(folder).exists() else []


def _written_files(out_dir):
    # A run's five files, by extension.
    by_extension = {}
    for path in Path(out_dir).iterdir():
        extension = path.name.split(".", 1)[1]
        by_extension[extension] = path
    return by_extension


# A plan a person might make: given settings, not all defaults, in the past (no forecast).
GIVEN = {
    "name": "dawn pass",
    "date": "2026-02-15",
    "time": "08:30",
    "aircraft": "blackswift_s3",
    "launch": "terrace_point",
    "design_wind_ms": 7.5,
}


def _flags(values):
    argv = []
    for key, value in values.items():
        argv.append("--" + key.replace("_", "-"))
        argv.extend(value if isinstance(value, list) else [str(value)])
    return argv


"""
REQUIREMENT 2: THE CLI AND A MISSION FILE ARE INTERCHANGEABLE
"""


def test_the_same_settings_from_flags_and_a_file_write_the_same_files(tmp_path, monkeypatch, capsys):
    # Each run works in its own folder with the same relative out_dir, so the settings file,
    # which records out_dir as written, can be compared byte for byte. Only the stamped
    # names may differ.
    by_flags = tmp_path / "flags"
    by_file = tmp_path / "file"
    by_flags.mkdir()
    by_file.mkdir()

    monkeypatch.chdir(by_flags)
    code, out, _ = _run(_flags({**GIVEN, "out_dir": "out"}) + ["--json"], capsys)
    assert code == 0 and out["status"] == "written"

    monkeypatch.chdir(by_file)
    (by_file / "mission.json").write_text(json.dumps({**GIVEN, "out_dir": "out"}))
    code, out_file, _ = _run(["--mission", "mission.json", "--json"], capsys)
    assert code == 0 and out_file["status"] == "written"

    # The same settings, marked the same way: given or default, never file or CLI.
    assert out_file["settings"] == out["settings"]

    flag_files = _written_files(by_flags / "out")
    file_files = _written_files(by_file / "out")
    assert sorted(flag_files) == sorted(file_files) == ["kml", "kmz", "plan", "png", "settings.json"]
    for extension in flag_files:
        assert flag_files[extension].read_bytes() == file_files[extension].read_bytes(), extension


def test_a_flag_overrides_the_file_setting_by_setting(tmp_path, monkeypatch, capsys):
    # defaults < file < CLI: a flag wins where it is given, and the file still sets the rest.
    monkeypatch.chdir(tmp_path)
    Path("mission.json").write_text(json.dumps({**GIVEN, "out_dir": "out"}))
    code, out, _ = _run(["--mission", "mission.json", "--name", "override", "--design-wind-ms", "3", "--json"], capsys)
    assert code == 0

    settings = out["settings"]
    assert settings["name"] == {"value": "override", "source": "given"}
    assert settings["design_wind_ms"] == {"value": 3.0, "source": "given"}
    assert settings["date"] == {"value": "2026-02-15", "source": "given"}
    assert settings["timezone"]["source"] == "default"
    assert out["plan"]["design_wind_ms"] == 3.0
    assert Path(out["files"]["plan"]).name.startswith("override_")


"""
REQUIREMENT 3: AGENTS CAN MAKE PLANS
"""


def test_json_is_one_object_with_the_plan_and_its_files(tmp_path, monkeypatch, capsys):
    # Every call to run_stamp gives a new second, so a writer not handed main's stamp shows.
    ticks = iter(range(10))
    monkeypatch.setattr(outputs, "run_stamp", lambda: f"20260101-0000{next(ticks):02d}")
    code, out, err = _run(_flags({**GIVEN, "out_dir": str(tmp_path)}) + ["--json"], capsys)
    assert code == 0 and err == ""

    assert out["status"] == "written"
    assert out["engine_version"] == CONST.ENGINE_VERSION
    assert set(out) == {"status", "engine_version", "settings", "plan", "files", "pilot_notes"}

    # Every setting with its source, in the listing's order.
    assert list(out["settings"]) == [setting.key for setting in S.SETTINGS]
    assert out["settings"]["aircraft"] == {"value": "blackswift_s3", "source": "given"}
    assert out["settings"]["land"] == {"value": "terrace_point", "source": "default"}

    # The five files exist under one stamp, and the plan's figures match the files' plan.
    assert {Path(path).name for path in out["files"].values()} == {
        f"dawn pass_20260101-000000.{extension}" for extension in ("kml", "png", "plan", "settings.json", "kmz")
    }
    assert all(Path(path).is_file() for path in out["files"].values())
    plan_document = json.loads(Path(out["files"]["plan"]).read_text())
    figures = out["plan"]
    # One camera pair per line (MAV_CMD 206), and the S3's F-2 phases: VTOL takeoff (84),
    # loiter-to-altitude (31) and, at the end, VTOL land (85).
    commands = [item["command"] for item in plan_document["mission"]["items"]]
    assert commands.count(206) == 2 * figures["lines"]
    assert commands[:2] == [84, 31] and commands[-1] == 85
    assert figures["aircraft"] == {"name": "BlackSwift S3", "vehicle_type": 21, "provisional": False}
    assert figures["when"] == {"local": "2026-02-15 08:30", "timezone": "America/Los_Angeles", "utc": "2026-02-15T16:30:00Z"}
    assert figures["duration_min"] == pytest.approx(figures["grid"]["duration_min"] + figures["transit"]["duration_min"])
    assert figures["forecast_wind"] is None
    assert out["pilot_notes"][-1] == CONST.RPIC_NOTE_FINAL_FRAME

    # Each figure is the plan's own: the same settings, planned directly.
    plan = P.plan_mission(S.resolve({**GIVEN, "out_dir": str(tmp_path)}, {setting.key: None for setting in S.SETTINGS}))
    assert figures["margin_min"] == plan.margin and figures["lines"] == plan.total_lines
    assert figures["transit"] == {"duration_min": plan.transit_duration_min, "distance_m": plan.transit_distance_m}
    assert figures["grid"] == {"duration_min": plan.grid_duration_min, "distance_m": plan.total_grid_distance_m}
    assert (figures["departure_bearing_deg"], figures["approach_bearing_deg"]) == (plan.departure_bearing_deg, plan.approach_bearing_deg)
    assert figures["collection_inset_m"] == plan.collection_inset_m
    climb = plan.climb_waypoint
    assert climb is not None
    assert (figures["climb_orbit"]["latitude"], figures["climb_orbit"]["longitude"]) == (climb.latitude, climb.longitude)
    assert out["pilot_notes"] == list(plan.pilot_notes)


def test_the_human_summary_marks_defaults_and_names_the_zone(tmp_path, capsys):
    code, out, _ = _run(_flags({**GIVEN, "out_dir": str(tmp_path), "timezone": "Asia/Tokyo"}), capsys)
    assert code == 0

    assert "Settings (* = default):" in out
    assert '  aircraft        "blackswift_s3"\n' in out
    assert '  land            "terrace_point" *\n' in out
    assert "When    : 2026-02-15 08:30 Asia/Tokyo  (2026-02-14 23:30 UTC)" in out
    assert "SETTINGS -> " in out and f"RPIC NOTE: {CONST.RPIC_NOTE_FINAL_FRAME}" in out
    assert "KMZ -> " in out

    code, out, _ = _run(_flags({**GIVEN, "out_dir": str(tmp_path), "timezone": "Asia/Tokyo"}) + ["--json"], capsys)
    assert out["plan"]["when"] == {"local": "2026-02-15 08:30", "timezone": "Asia/Tokyo", "utc": "2026-02-14T23:30:00Z"}


def test_list_settings_lists_every_setting(capsys):
    code, out, _ = _run(["--list-settings", "--json"], capsys)
    assert code == 0 and out["status"] == "settings"
    listed = {entry["key"]: entry for entry in out["settings"]}
    assert list(listed) == [setting.key for setting in S.SETTINGS]
    assert all(entry["unit"] and "default" in entry and "minimum" in entry for entry in listed.values())
    assert listed["design_wind_ms"]["minimum"] == 0
    assert listed["aircraft"]["required"] is True

    # And for a person: every flag, with its unit and default.
    code, text, _ = _run(["--list-settings"], capsys)
    assert code == 0
    for setting in S.SETTINGS:
        assert setting.flag in text and setting.unit in text
    assert "default required" in text and "default the launch" in text
    lines = {line.split()[0]: line for line in text.splitlines() if line.startswith("--")}
    for entry in S.describe():
        if entry["default"] is not None:
            assert f"default {json.dumps(entry['default'])}" in lines[entry["flag"]]
        if entry["minimum"] is not None:
            assert f"range {entry['minimum']}" in lines[entry["flag"]]


"""
REQUIREMENT 4: A RUN'S SETTINGS RE-MAKE ITS PLAN
"""


def test_a_settings_file_remakes_the_plan_and_refuses_a_changed_aircraft(tmp_path, capsys):
    first = tmp_path / "first"
    code, out, _ = _run(_flags({**GIVEN, "out_dir": str(first)}) + ["--json"], capsys)
    assert code == 0
    settings_file = Path(out["files"]["settings"])

    # Re-run into a fresh folder: the same .plan.
    again = tmp_path / "again"
    code, out_again, _ = _run(["--mission", str(settings_file), "--out-dir", str(again), "--json"], capsys)
    assert code == 0
    assert Path(out_again["files"]["plan"]).read_bytes() == Path(out["files"]["plan"]).read_bytes()

    # Settings written by another engine version still plan, with a note saying so.
    older = json.loads(settings_file.read_text())
    older["resolved"]["engine_version"] = "2.F-0"
    (tmp_path / "older.json").write_text(json.dumps(older))
    code, out_older, _ = _run(["--mission", str(tmp_path / "older.json"), "--out-dir", str(tmp_path / "older"), "--json"], capsys)
    assert code == 0 and CONST.PILOT_NOTE_ENGINE_VERSION_CHANGED.format(
        settings_version="2.F-0", engine_version=CONST.ENGINE_VERSION) in out_older["pilot_notes"]

    # The aircraft profile changed since: its recorded fingerprint no longer matches, so the
    # re-run is refused and nothing more is written.
    document = json.loads(settings_file.read_text())
    document["resolved"]["profiles"]["aircraft"]["sha256"] = "0" * 64
    edited = tmp_path / "edited.json"
    edited.write_text(json.dumps(document))
    refused_dir = tmp_path / "refused"
    code, out, _ = _run(["--mission", str(edited), "--out-dir", str(refused_dir), "--json"], capsys)
    assert code == 1 and out["status"] == "refused"
    assert [reason["setting"] for reason in out["reasons"]] == ["aircraft"]
    assert _files_in(refused_dir) == []


"""
REQUIREMENT 1: AN UNFLYABLE PLAN IS NEVER WRITTEN
"""


def _refused(argv, tmp_path, capsys):
    # Write to out/ under the test's folder: the refusal exits 1, never makes the folder, and
    # gives its reasons as JSON with whatever settings resolved.
    out_dir = tmp_path / "out"
    code, out, _ = _run(argv + ["--out-dir", str(out_dir), "--json"], capsys)
    assert code == 1
    assert out["status"] == "refused" and out["engine_version"] == CONST.ENGINE_VERSION
    assert out["reasons"] and all(set(reason) == {"rule", "setting", "message", "detail"} for reason in out["reasons"])
    assert not out_dir.exists()
    return out


def test_bad_input_is_refused(tmp_path, monkeypatch, capsys):
    # invalid_input, one case for each way in.
    cases = [
        (["--aircraft", "blackswift_s3", "--date", "2026/01/01"], ["date"]),
        (["--aircraft", "blackswift_s3", "--date", "2026-03-08", "--time", "02:30"], ["time"]),
        (["--aircraft", "blackswift_s3", "--launch", "nowhere"], ["launch"]),
        ([], ["aircraft"]),
        (["--aircraft", "profiles/my_vtol.json"], ["aircraft"]),
    ]
    for argv, settings in cases:
        out = _refused(argv, tmp_path, capsys)
        assert [reason["setting"] for reason in out["reasons"]] == settings, argv
        assert {reason["rule"] for reason in out["reasons"]} == {"invalid_input"}

    # A bad date leaves the settings that did resolve, for the agent to read.
    out = _refused(["--aircraft", "blackswift_s3", "--date", "2026/01/01"], tmp_path, capsys)
    assert out["settings"]["aircraft"]["value"] == "blackswift_s3" and "date" not in out["settings"]

    # A refusal from the planner, not the settings, still reports them.
    out = _refused(["--aircraft", "blackswift_s3", "--launch", "nowhere"], tmp_path, capsys)
    assert out["settings"]["launch"] == {"value": "nowhere", "source": "given"}

    # An unknown key in a mission file names the closest setting.
    mission = tmp_path / "mission.json"
    mission.write_text(json.dumps({"aircraft": "blackswift_s3", "design_wind": 4}))
    out = _refused(["--mission", str(mission)], tmp_path, capsys)
    assert out["reasons"][0]["detail"]["suggestion"] == "design_wind_ms"

    # A mission file that isn't there.
    out = _refused(["--mission", str(tmp_path / "missing.json")], tmp_path, capsys)
    assert out["reasons"][0]["detail"]["path"].endswith("missing.json")

    # A site defined twice, here a user file redefining a built-in.
    sites = tmp_path / "sites.json"
    sites.write_text(json.dumps({"sites": [{"name": "terrace_point", "lat": 36.9, "lon": -122.0, "elevation_m": 5}]}))
    out = _refused(["--aircraft", "blackswift_s3", "--sites", str(sites)], tmp_path, capsys)
    assert [reason["setting"] for reason in out["reasons"]] == ["sites"]
    assert "defined twice" in out["reasons"][0]["message"]


def test_a_bad_flag_is_a_refusal_not_an_engine_error(tmp_path, capsys):
    # argparse would exit 2, which here means an engine error. The retired --design-wind is
    # not taken as short for --design-wind-ms, and the refusal suggests the new flag.
    out = _refused(["--aircraft", "blackswift_s3", "--design-wind", "4"], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert reason["rule"] == "invalid_input"
    assert "--design-wind-ms" in reason["message"]
    assert reason["detail"]["suggestions"] == {"--design-wind": "--design-wind-ms"}

    # A negative design wind, and a flag missing its value, are refused the same way.
    out = _refused(["--aircraft", "blackswift_s3", "--design-wind-ms=-1"], tmp_path, capsys)
    assert [reason["setting"] for reason in out["reasons"]] == ["design_wind_ms"]
    out = _refused(["--aircraft", "blackswift_s3", "--name"], tmp_path, capsys)
    assert out["reasons"][0]["rule"] == "invalid_input"
    assert "did you mean" not in out["reasons"][0]["message"]


def test_geometry_the_aircraft_cant_fly_is_refused(tmp_path, monkeypatch, capsys):
    # A pad beside line 1's first turn would put the turn inside the climb orbit.
    boat = P.plan_mission(S.resolve({"aircraft": "blackswift_s3", "launch": "36.768,-122.02,16"},
                                    {setting.key: None for setting in S.SETTINGS}))
    assert boat.grid_waypoints is not None
    corner = boat.grid_waypoints[0]
    beside = G.destination_point(corner, 0, 800)
    out = _refused(["--aircraft", "blackswift_s3", f"--launch={beside.y},{beside.x},2"], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert (reason["rule"], reason["setting"]) == ("geometry", "launch")

    # An aircraft that captures its waypoints 420 m early would skip the 313 m legs between
    # lines. No built-in does, so one is lent to profiles for this run.
    s3 = profiles.BUILT_IN_AIRCRAFT["blackswift_s3"]
    monkeypatch.setitem(profiles.BUILT_IN_AIRCRAFT, "early_capture", {**s3, "waypoint_lookahead_s": 10})
    out = _refused(["--aircraft", "early_capture"], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert reason["rule"] == "geometry" and reason["detail"]["capture_distance_m"] == pytest.approx(420)


def test_a_launch_too_far_for_any_grid_is_refused(tmp_path, capsys):
    far = G.destination_point(P._BUILT_IN_SITES["m1"].point, 340, 60_000)
    out = _refused(["--aircraft", "blackswift_s3", f"--launch={far.y},{far.x},0"], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert reason["rule"] == "battery" and reason["detail"]["grid_budget_m"] <= 0


def test_the_human_refusal_says_why(tmp_path, capsys):
    code, out, _ = _run(["--aircraft", "blackswift_s4", "--out-dir", str(tmp_path / "out")], capsys)
    assert code == 1
    assert out.startswith("Refused: no plan was written.")
    assert "blackswift_s3" in out
    assert _files_in(tmp_path / "out") == []


"""
ENGINE ERRORS
"""


def test_an_engine_error_exits_2(tmp_path, monkeypatch, capsys):
    # Anything the engine didn't mean to raise is an engine error: exit 2, the traceback on
    # stderr, and in JSON a status of error with the message.
    def broken(settings):
        raise RuntimeError("the planner broke")

    monkeypatch.setattr(P, "plan_mission", broken)
    code, out, err = _run(["--aircraft", "blackswift_s3", "--out-dir", str(tmp_path / "out"), "--json"], capsys)
    assert code == 2
    assert out == {"status": "error", "engine_version": CONST.ENGINE_VERSION, "message": "RuntimeError: the planner broke"}
    assert "Traceback" in err and "the planner broke" in err
    assert _files_in(tmp_path / "out") == []

    code, text, _ = _run(["--aircraft", "blackswift_s3", "--out-dir", str(tmp_path / "out")], capsys)
    assert code == 2 and text == "Engine error: RuntimeError: the planner broke\n"


def test_an_engine_error_while_writing_leaves_no_files(tmp_path, monkeypatch, capsys):
    # The .plan writer meets an item keyword it doesn't know: an engine error, after the KML
    # and the PNG are already written.
    def unknown_keyword(item, is_vtol):
        raise ValueError("Unknown item keyword")

    monkeypatch.setattr(outputs, "_qgc_params", unknown_keyword)
    out_dir = tmp_path / "out"
    code, out, _ = _run(_flags({**GIVEN, "out_dir": str(out_dir)}) + ["--json"], capsys)
    assert code == 2 and out["status"] == "error"
    assert _files_in(out_dir) == []


"""
STEP F-2: AIRCRAFT PROFILES ON THE COMMAND LINE
"""


def test_an_aircraft_profile_file_plans_and_its_rerun_checks_it(tmp_path, monkeypatch, capsys):
    # A user's own profile is a path, taken from the working directory (F-2). The settings file
    # records it by reference and fingerprint only, re-makes the same .plan, and refuses once
    # the profile file changes, because the same settings would no longer make the same plan.
    monkeypatch.chdir(tmp_path)
    profile = json.loads((profiles.BUILT_IN_AIRCRAFT_DIR / "px4_hexacopter_provisional.json").read_text())
    profile.update({"name": "Our hexacopter", "provisional": False})
    Path("our_hexa.json").write_text(json.dumps(profile))

    code, out, _ = _run(["--aircraft", "our_hexa.json", "--launch", "36.768,-122.02,2",
                         "--out-dir", "first", "--json"], capsys)
    assert code == 0
    assert out["plan"]["aircraft"] == {"name": "Our hexacopter", "vehicle_type": 13, "provisional": False}
    assert out["plan"]["climb_orbit"] is None
    assert not any("PROVISIONAL" in note for note in out["pilot_notes"])

    written = json.loads(Path(out["files"]["settings"]).read_text())
    assert written["aircraft"] == "our_hexa.json"
    record = written["resolved"]["profiles"]["aircraft"]
    assert set(record) == {"ref", "name", "sha256"} and record["ref"] == "our_hexa.json"
    assert "cruise_speed_ms" not in json.dumps(written)

    code, again, _ = _run(["--mission", out["files"]["settings"], "--out-dir", "second", "--json"], capsys)
    assert code == 0
    assert Path(again["files"]["plan"]).read_bytes() == Path(out["files"]["plan"]).read_bytes()

    profile["cruise_speed_ms"] = 9
    Path("our_hexa.json").write_text(json.dumps(profile))
    out = _refused(["--mission", out["files"]["settings"]], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert (reason["rule"], reason["setting"]) == ("invalid_input", "aircraft")


def test_a_hexacopter_cannot_reach_m1_from_terrace_point(tmp_path, capsys):
    # 30 min at 10 m/s, less the reserve, is far short of the ~45 km round trip to M1: the
    # battery refusal, as CLAUDE.md records (a hexacopter's test plan needs a boat).
    out = _refused(["--aircraft", "px4_hexacopter_provisional"], tmp_path, capsys)
    (reason,) = out["reasons"]
    assert reason["rule"] == "battery"


def test_the_summary_names_a_provisional_aircraft(tmp_path, capsys):
    # The human summary says which aircraft the plan is for, and marks a stand-in; its first
    # RPIC note says the profile is provisional (F-2).
    code, text, _ = _run(["--aircraft", "px4_vtol_provisional", "--out-dir", str(tmp_path / "out")], capsys)
    assert code == 0
    assert "Aircraft: PX4 VTOL (PROVISIONAL) (FixedRotor VTOL, MAVLink 22)\n" in text
    notes = [line for line in text.splitlines() if line.startswith("RPIC NOTE: ")]
    assert "is PROVISIONAL" in notes[0] and any("TRIG_MODE=4" in note for note in notes)


def test_a_users_provisional_profile_is_marked_in_the_summary_and_json(tmp_path, monkeypatch, capsys):
    # F02, F04: a user's profile marked provisional, whose name doesn't say so, gets the
    # summary's marker; --json says provisional for a built-in stand-in.
    monkeypatch.chdir(tmp_path)
    profile = json.loads((profiles.BUILT_IN_AIRCRAFT_DIR / "px4_vtol_provisional.json").read_text())
    profile["name"] = "Our VTOL"
    Path("our_vtol.json").write_text(json.dumps(profile))
    code, text, _ = _run(["--aircraft", "our_vtol.json", "--out-dir", "human"], capsys)
    assert code == 0
    assert "Aircraft: Our VTOL (FixedRotor VTOL, MAVLink 22) -- PROVISIONAL\n" in text

    code, out, _ = _run(["--aircraft", "px4_vtol_provisional", "--out-dir", "json", "--json"], capsys)
    assert code == 0
    assert out["plan"]["aircraft"] == {"name": "PX4 VTOL (PROVISIONAL)", "vehicle_type": 22, "provisional": True}


def test_the_summary_says_a_multirotor_climbs_vertically(tmp_path, capsys):
    # F05: a multirotor has no climb orbit; the summary says how it climbs instead.
    code, text, _ = _run(["--aircraft", "px4_hexacopter_provisional", "--launch", "36.768,-122.02,2",
                          "--out-dir", str(tmp_path / "out")], capsys)
    assert code == 0
    assert "Climb Orbit: none: it climbs vertically over the pad to 609.6 m\n" in text
