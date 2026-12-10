"""
flight_plan_maker.py is the terminal based entry point for the flight planning engine in V2.

The file follows the engine design paradigm of "dumb unidirectionality", meaning that flight_plan_maker is only
as knowledgeable of the files in src/ as it needs to be. It also only serves one role, ask the planner for a plan, then
hand-off to outputs.py. This is the user-friendly entry point that allows for the manual production of output
from the engine.

Since Step F-1 (WP-8) every setting comes from settings.py, as a flag or from a mission file
(--mission), and the run ends in one of three exit codes: 0 when the plan's files are
written, 1 when the plan is refused and nothing is written, and 2 on an engine error. With
--json, standard output carries one JSON object and nothing else, for agents.
"""

import argparse
import difflib
import json
import os
import sys
import traceback
from zoneinfo import ZoneInfo

# src/ must be on the path BEFORE the engine modules below are imported.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import constants as CONST
import outputs
import planner
import settings
from objects import PlanRefused, Reason


"""
THE COMMAND LINE
"""


class _RefusingParser(argparse.ArgumentParser):
    """
    An argparse parser that refuses a bad command line instead of exiting. argparse's own
    exit code for a bad flag is 2, which here means an engine error, so a bad flag is a
    refusal like any other bad input (exit 1, with its reason).
    """

    def error(self, message):
        # Only an unrecognized flag gets a suggestion; "--name: expected one argument" names a known one.
        unknown = []
        if message.startswith("unrecognized arguments"):
            unknown = [word.split("=")[0] for word in message.split() if word.startswith("--")]
        known = [flag for action in self._actions for flag in action.option_strings]
        suggestions = {word: difflib.get_close_matches(word, known, n=1) for word in unknown}
        hints = [f"did you mean {close[0]}?" for close in suggestions.values() if close]
        text = message[0].upper() + message[1:].rstrip(".")
        raise PlanRefused(Reason(
            "invalid_input",
            f"{text}." + (f" {' '.join(hints)}" if hints else ""),
            detail={"argparse": message, "suggestions": {word: (close[0] if close else None) for word, close in suggestions.items()}},
        ))


def _build_parser():
    """
    One flag per setting (settings.add_flags), plus the three that only the command line
    takes. allow_abbrev is off: argparse would otherwise accept the retired --design-wind as
    short for --design-wind-ms.
    """

    parser = _RefusingParser(description="Generate a Calypso V2 flight plan.", allow_abbrev=False)
    parser.add_argument("--mission", default=None, metavar="FILE",
                        help="A mission file: a JSON object of settings. A flag overrides the file.")
    parser.add_argument("--json", action="store_true",
                        help="Print the result, or the refusal's reasons, as one JSON object.")
    parser.add_argument("--list-settings", action="store_true",
                        help="List every setting with its flag, unit, default and range, then exit.")
    settings.add_flags(parser)
    return parser


"""
THE HUMAN SUMMARY
"""


def _forecast_wind_text(weather):
    """
    The forecast wind as NWS gives it, at its own height. It is never converted to flight
    altitude: over M1 the morning wind aloft is ~1.15x the 10 m wind, not the 1/7 law's 1.79x.
    """

    if not weather.wind_is_measured:
        return "none for this date and time (reported only, never applied)"

    return (
        f"{round(weather.wind_speed, 1)} m/s from {round(weather.wind_direction)} deg at "
        f"{CONST.NWS_WIND_HEIGHT_m} m ({weather.source}; reported only, never applied)"
    )


def _climb_orbit_text(plan):
    """
    Where the aircraft climbs and between which heights: from its transition height above
    home, or from the pad for a vehicle that never transitions.
    """

    climb_wp = plan.climb_waypoint
    if climb_wp is None:
        # A multirotor climbs straight up over the pad (F-2).
        return f"none: it climbs vertically over the pad to {plan.mission_request.altitude} m"
    if plan.transition_height_agl_m is None:
        climb_from = "the pad"
    else:
        climb_from = f"its {plan.transition_height_agl_m:g} m transition above home"

    return (
        f"{plan.climb_orbit_radius_m:g} m radius around {climb_wp.latitude:.5f}, "
        f"{climb_wp.longitude:.5f}, from {climb_from} to {plan.mission_request.altitude} m"
    )


def _aircraft_text(plan):
    # The profile's name and MAVLink class, marked when it is a provisional stand-in (F-2).
    aircraft = plan.aircraft
    name = plan.profiles["aircraft"]["name"] if plan.profiles else "BlackSwift S3"
    marker = " -- PROVISIONAL" if plan.aircraft_provisional and "PROVISIONAL" not in name.upper() else ""
    return f"{name} ({aircraft.vehicle_type_name}, MAVLink {aircraft.vehicle_type}){marker}"


def _timezone_name(plan):
    # The zone the takeoff time was given in: the plan's own setting, or the V2 default.
    if plan.settings is None:
        return CONST.V2_MISSION_INPUT_TIMEZONE
    return plan.settings.value("timezone")


def _print_summary(plan, kml_path, png_path, json_path, mission_datetime, settings_path=None, kmz_path=None):
    """
    User-friendly terminal recap of what was produced, without force-opening files.
    Extended in V2 to echo the selected mission datetime (local + UTC), and since the
    camera rollout fix to show the design wind, the geometry it produced, and the
    forecast wind beside them. The forecast is reported only: it never shapes the plan.
    Since K-6 it also shows the climb orbit and the takeoff and landing phases, and ends
    with every pilot note the planner attached to the plan. Since F-1 (WP-8) it opens with
    the settings, marking each default, and names the time zone.
    """

    # mission_datetime is a UTC-aware datetime; show the wall clock in the zone the time was
    # given in, named, and the UTC instant the engine actually computed with.
    zone_name = _timezone_name(plan)
    local_dt = mission_datetime.astimezone(ZoneInfo(zone_name))

    if plan.settings is not None:
        print("Settings (* = default):")
        for key, entry in plan.settings.as_json().items():
            marker = " *" if entry["source"] == "default" else ""
            print(f"  {key:<15} {json.dumps(entry['value'])}{marker}")

    print(f"Mission : {plan.name}")
    print(f"Aircraft: {_aircraft_text(plan)}")
    print(f"When    : {local_dt:%Y-%m-%d %H:%M} {zone_name}  ({mission_datetime:%Y-%m-%d %H:%M} UTC)")
    print(f"Lines   : {plan.total_lines}  |  Glint Score: {plan.score}")
    print(f"Total Flight Duration: {round(plan.duration, 1)} min")
    print(f"Transit Flight: {round(plan.transit_duration_min, 2)} min, {round(plan.transit_distance_m, 2)} meters")
    print(f"Grid Flight: {round(plan.grid_duration_min, 2)} min, {round(plan.total_grid_distance_m, 2)} meters")
    print(
        f"Phases: climb {plan.climb_duration_min:.2f} min | descent overrun "
        f"{plan.descent_overrun_min:.2f} min | hand-offs {plan.handoff_reserve_min:.2f} min "
        f"(all inside Transit Flight's time)"
    )
    print(f"Margin: {round(plan.margin, 1)} min")
    print(f"Departure Bearing: {round(plan.departure_bearing_deg, 2)} deg | Approach Bearing: {round(plan.approach_bearing_deg, 2)} deg")
    print(f"Climb Orbit: {_climb_orbit_text(plan)}")
    print(f"Design Wind: {plan.mission_request.design_wind_aloft_ms:.1f} m/s at flight altitude (planning input) | Collection Inset: {round(plan.collection_inset_m, 2)} m")
    print(f"Line 1 Lead-in: {round(plan.entry_pushback_m, 2)} m, for a {round(plan.entry_arrival_angle_deg, 2)} deg turn in from the transit")
    print(f"Forecast Wind: {_forecast_wind_text(plan.weather)}")
    print(f"KML -> {kml_path}")
    print(f"PNG -> {png_path}")
    print(f"PLAN -> {json_path}")
    if settings_path is not None:
        print(f"SETTINGS -> {settings_path}")
    if kmz_path is not None:
        print(f"KMZ -> {kmz_path}")
    for note in plan.pilot_notes:
        print(f"RPIC NOTE: {note}")


def _print_listing():
    """
    Every setting, for a person: its flag, unit, default and range, and what it does.
    """

    for entry in settings.describe():
        if entry["required"]:
            default = "required"
        elif entry["follows"] is not None:
            default = f"the {entry['follows']}"
        else:
            default = json.dumps(entry["default"])
        bounds = ""
        if entry["minimum"] is not None and entry["maximum"] is not None:
            bounds = f", range {entry['minimum']} to {entry['maximum']}"
        elif entry["minimum"] is not None:
            bounds = f", range {entry['minimum']} and up"
        elif entry["maximum"] is not None:
            bounds = f", range up to {entry['maximum']}"
        print(f"{entry['flag']}  ({entry['key']}; {entry['unit']}; default {default}{bounds})")
        print(f"    {entry['help']}")


"""
THE JSON RESULT
"""


def _reason_json(reason):
    return {"rule": reason.rule, "setting": reason.setting, "message": reason.message, "detail": reason.detail}


def _plan_json(plan):
    """
    Every figure the summary prints, as numbers an agent can read.
    """

    mission_datetime = plan.mission_request.valid_time
    zone_name = _timezone_name(plan)
    weather = plan.weather
    climb_wp = plan.climb_waypoint
    climb_orbit = None
    if climb_wp is not None:
        climb_orbit = {
            "radius_m": plan.climb_orbit_radius_m, "latitude": climb_wp.latitude,
            "longitude": climb_wp.longitude, "transition_height_agl_m": plan.transition_height_agl_m,
            "to_altitude_m": plan.mission_request.altitude,
        }
    forecast = None
    if weather.wind_is_measured:
        forecast = {
            "wind_speed_ms": weather.wind_speed, "wind_direction_deg": weather.wind_direction,
            "height_m": CONST.NWS_WIND_HEIGHT_m, "source": weather.source,
        }

    return {
        "name": plan.name,
        "when": {
            "local": mission_datetime.astimezone(ZoneInfo(zone_name)).strftime("%Y-%m-%d %H:%M"),
            "timezone": zone_name,
            "utc": mission_datetime.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "lines": plan.total_lines,
        "glint_score_deg": plan.score,
        "duration_min": plan.duration,
        "margin_min": plan.margin,
        "transit": {"duration_min": plan.transit_duration_min, "distance_m": plan.transit_distance_m},
        "grid": {"duration_min": plan.grid_duration_min, "distance_m": plan.total_grid_distance_m},
        "phases": {
            "climb_min": plan.climb_duration_min, "descent_overrun_min": plan.descent_overrun_min,
            "handoffs_min": plan.handoff_reserve_min,
        },
        "departure_bearing_deg": plan.departure_bearing_deg,
        "approach_bearing_deg": plan.approach_bearing_deg,
        "aircraft": {
            "name": plan.profiles["aircraft"]["name"], "vehicle_type": plan.aircraft.vehicle_type,
            "provisional": plan.aircraft_provisional,
        },
        "climb_orbit": climb_orbit,
        "design_wind_ms": plan.mission_request.design_wind_aloft_ms,
        "collection_inset_m": plan.collection_inset_m,
        "line_one_lead_in": {"pushback_m": plan.entry_pushback_m, "arrival_angle_deg": plan.entry_arrival_angle_deg},
        "forecast_wind": forecast,
    }


def _emit_json(document):
    # One object on standard output, and nothing else. JSON has no NaN, so one is refused.
    print(json.dumps(document, indent=2, allow_nan=False))


"""
THE RUN
"""


def main(argv=None):
    """
    Make one plan from the command line (argv, or sys.argv's) and write its files: the KML,
    the PNG, the QGC .plan, the resolved settings and the DJI WPML .kmz, all under one stamp.
    Returns the exit code: 0 written, 1 refused with nothing written, 2 engine error
    (traceback on stderr).
    """

    words = sys.argv[1:] if argv is None else list(argv)
    as_json = "--json" in words
    resolved = None

    try:
        args = _build_parser().parse_args(words)

        if args.list_settings:
            if as_json:
                _emit_json({"status": "settings", "engine_version": CONST.ENGINE_VERSION, "settings": settings.describe()})
            else:
                _print_listing()
            return 0

        file_values = settings.read_mission_file(args.mission) if args.mission else {}
        resolved = settings.resolve(file_values, settings.cli_values(args))
        plan = planner.plan_mission(resolved)

        stamp = outputs.run_stamp()
        out_dir = resolved.value("out_dir")
        writers = {
            "kml": outputs.write_kml, "png": outputs.write_png,
            "plan": outputs.write_qgc_plan, "settings": outputs.write_resolved_settings,
            "kmz": outputs.write_kmz,
        }
        files = {}
        try:
            for kind, writer in writers.items():
                files[kind] = writer(plan, out_dir, stamp)
        except Exception:
            # A run writes all five files or none: an engine error mid-write takes back the rest.
            for path in files.values():
                os.remove(path)
            raise

    except PlanRefused as refused:
        what_resolved = resolved if resolved is not None else getattr(refused, "settings", None)
        if as_json:
            _emit_json({
                "status": "refused",
                "engine_version": CONST.ENGINE_VERSION,
                "reasons": [_reason_json(reason) for reason in refused.reasons],
                "settings": what_resolved.as_json() if what_resolved is not None else {},
            })
        else:
            print("Refused: no plan was written.")
            for reason in refused.reasons:
                print(f"  - {reason.message}")
        return 1

    except Exception as error:
        traceback.print_exc(file=sys.stderr)
        if as_json:
            _emit_json({
                "status": "error",
                "engine_version": CONST.ENGINE_VERSION,
                "message": f"{type(error).__name__}: {error}",
            })
        else:
            print(f"Engine error: {type(error).__name__}: {error}")
        return 2

    if as_json:
        _emit_json({
            "status": "written",
            "engine_version": CONST.ENGINE_VERSION,
            "settings": resolved.as_json(),
            "plan": _plan_json(plan),
            "files": files,
            "pilot_notes": list(plan.pilot_notes),
        })
    else:
        _print_summary(
            plan, files["kml"], files["png"], files["plan"], plan.mission_request.valid_time,
            settings_path=files["settings"], kmz_path=files["kmz"],
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
