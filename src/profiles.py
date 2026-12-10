"""
profiles.py is a leaf: it loads the places and the aircraft a plan is made from, the
engine's built-ins and the user's own (Step F-1, WP-2). It knows nothing of the planner.

Sites are JSON. The built-ins live in the repo's profiles/sites.json, and a user's site
file has the same shape: {"sites": [{"name", "label", "lat", "lon", "elevation_m"}]}.
Nothing is searched for and no folder is assumed: a user's file is a path the user gives,
and a relative path is taken from the working directory.

Aircraft are JSON too since F-2: one aircraft per file, a flat object. The built-ins live in
the repo's profiles/aircraft/, and a user's profile is a path the user gives. Each profile is
fingerprinted (sha256 of its canonical JSON), so a re-run can tell when a profile changed
since the plan was made.
"""

import hashlib
import json
import math
from pathlib import Path
from typing import NamedTuple

import constants as CONST
from objects import (
    MULTIROTOR_TYPES, VALID_FIRMWARE_TYPES, VALID_VEHICLE_TYPES, VTOL_TYPES, PlanRefused, Reason, Site, Vehicle,
)


"""
SITES
"""


# The engine's own sites, in the same format as a user's file. It sits in the repo, beside
# src/, so it never depends on the working directory.
BUILT_IN_SITES_PATH = Path(__file__).resolve().parent.parent / "profiles" / "sites.json"

_SITE_KEYS = frozenset({"name", "label", "lat", "lon", "elevation_m"})


class _RepeatedKeys(Exception):
    """
    A JSON object in a profile file names a key more than once.
    """


def _refuse_repeated_keys(pairs):
    # json keeps the last of a repeated key and drops the rest without a word.
    keys = [key for key, _ in pairs]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise _RepeatedKeys(repeated)
    return dict(pairs)


def _sites_reason(message, path):
    return Reason("invalid_input", message, setting="sites", detail={"path": str(path)})


class _UnusableFile(Exception):
    """
    A site file that can't be read as {"sites": [...]}. It carries the Reason.
    """


def _read_site_file(path):
    """
    The list of entries in one site file. A file that is unreadable, not JSON, sets a key
    twice, or isn't {"sites": [...]} raises _UnusableFile.
    """

    try:
        with open(path, encoding="utf-8") as file:
            document = json.load(file, object_pairs_hook=_refuse_repeated_keys)
    except OSError as error:
        raise _UnusableFile(_sites_reason(
            f"The site file {path} can't be read: {error.strerror or error}.", path
        )) from None
    except UnicodeDecodeError:
        raise _UnusableFile(_sites_reason(f"The site file {path} isn't UTF-8 text.", path)) from None
    except json.JSONDecodeError as error:
        raise _UnusableFile(_sites_reason(
            f"The site file {path} isn't valid JSON: {error.msg} at line {error.lineno}, "
            f"column {error.colno}.",
            path,
        )) from None
    except _RepeatedKeys as error:
        raise _UnusableFile(_sites_reason(
            f"The site file {path} sets {', '.join(error.args[0])} more than once.", path
        )) from None

    if not isinstance(document, dict) or set(document) != {"sites"} or not isinstance(document["sites"], list):
        raise _UnusableFile(_sites_reason(
            f'The site file {path} must hold one object, {{"sites": [...]}}, and nothing else.', path
        ))
    return document["sites"]


def _is_number(value):
    # JSON true is a bool, and a bool is an int in Python, so it is ruled out first.
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _is_within(value, bound):
    return _is_number(value) and -bound <= value <= bound


def _canonical(number):
    # One form for every site number, however it was written: a whole number as an int, else
    # a float. A site file's 16, coordinate text's "16" and a re-read 16.0 are then all 16, so
    # a re-run writes the same bytes as the run it repeats (F-1, found by WP-7's audit and WP-9).
    number = float(number)
    return int(number) if number.is_integer() else number


def _site_problems(entry, where):
    """
    Every problem with one site entry, as sentences. An empty list means it is a site.
    """

    if not isinstance(entry, dict):
        return [f"{where} must be an object of name, label, lat, lon and elevation_m."]

    problems = []
    unknown = sorted(set(entry) - _SITE_KEYS)
    if unknown:
        problems.append(f"{where} has keys a site doesn't take: {', '.join(unknown)}.")

    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        problems.append(f"{where} needs a name.")
    elif "," in name:
        # A place with a comma is read as coordinates, so this site could never be named.
        problems.append(f"{where}'s name {name!r} can't contain a comma.")

    label = entry.get("label")
    if label is not None and not isinstance(label, str):
        problems.append(f"{where}'s label must be text.")

    latitude = entry.get("lat")
    longitude = entry.get("lon")
    elevation_m = entry.get("elevation_m")
    if not _is_within(latitude, 90):
        problems.append(f"{where}'s lat must be a number within ±90, not {latitude!r}.")
    if not _is_within(longitude, 180):
        problems.append(f"{where}'s lon must be a number within ±180, not {longitude!r}.")
    if not _is_number(elevation_m):
        problems.append(f"{where}'s elevation_m must be a number, in metres above sea level, not {elevation_m!r}.")
    return problems


def load_sites(paths=()):
    """
    The sites a plan can name, by name: the built-ins, then every site in each file of
    `paths`, in order. Every entry is checked and every problem collected before one
    PlanRefused lists them all. A name defined twice is refused, never shadowed, whether
    the second is in the same file, another file, or a built-in's name.
    """

    sites = {}
    origins = {}
    reasons = []

    for path in (BUILT_IN_SITES_PATH, *paths):
        try:
            entries = _read_site_file(path)
        except _UnusableFile as unusable:
            reasons.append(unusable.args[0])
            continue

        for index, entry in enumerate(entries):
            where = f"Site {index + 1} in {path}"
            problems = _site_problems(entry, where)
            reasons.extend(_sites_reason(problem, path) for problem in problems)

            # A name is checked for a repeat even when its entry has other problems, so the
            # user hears about both in one refusal.
            name = entry.get("name") if isinstance(entry, dict) else None
            if isinstance(name, str) and name.strip():
                if name in origins:
                    reasons.append(_sites_reason(
                        f"The site {name!r} is defined twice: {origins[name]}, and {where}.", path
                    ))
                    continue
                origins[name] = where

            if not problems:
                sites[name] = Site(
                    name, _canonical(entry["lat"]), _canonical(entry["lon"]), _canonical(entry["elevation_m"]),
                    label=entry.get("label"),
                )

    if reasons:
        raise PlanRefused(*reasons)
    return sites


def resolve_place(place, sites, setting):
    """
    The Site a place names. `place` is a checked value of the setting `setting` (launch,
    land or centre): a site name, looked up in `sites`, or "lat,lon,elevation_m", which
    becomes a Site with no name. An unknown name is refused, listing the names known.
    """

    if "," in place:
        latitude, longitude, elevation_m = (_canonical(part) for part in place.split(","))
        return Site(None, latitude, longitude, elevation_m)

    if place in sites:
        return sites[place]

    known = sorted(sites)
    raise PlanRefused(Reason(
        "invalid_input",
        f"{setting} names no known site: {place!r}. The sites known are {', '.join(known)}.",
        setting=setting,
        detail={"given": place, "known": known},
    ))


"""
AIRCRAFT
"""


# The engine's own aircraft, one JSON file each, in the same format as a user's profile
# (F-2). Like the sites, they sit in the repo beside src/.
BUILT_IN_AIRCRAFT_DIR = Path(__file__).resolve().parent.parent / "profiles" / "aircraft"


def _canonical_json(node):
    # Every whole number in one form, recursively: 21 and 21.0 are the same profile (F-2, Q2).
    if isinstance(node, dict):
        return {key: _canonical_json(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_canonical_json(value) for value in node]
    if isinstance(node, float) and math.isfinite(node) and node.is_integer():
        return int(node)
    return node


def fingerprint(profile):
    """
    The sha256 of a profile's canonical JSON: keys sorted, no spaces, and every whole
    number written as an integer. Whitespace, key order and writing 21 as 21.0 leave it
    alone (F-2); changing any value changes it. NaN or infinity, which JSON has no form
    for, raises ValueError.
    """

    canonical = json.dumps(_canonical_json(profile), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_built_in(path):
    # A built-in is the engine's own file: one that doesn't parse is an engine bug, not a
    # refusal, so it raises at import.
    with open(path, encoding="utf-8") as file:
        return json.load(file, object_pairs_hook=_refuse_repeated_keys)


# The aircraft a plan can name, by name: each file's stem. settings.py's hint for aircraft
# names them too.
BUILT_IN_AIRCRAFT = {
    path.stem: _read_built_in(path) for path in sorted(BUILT_IN_AIRCRAFT_DIR.glob("*.json"))
}


class LoadedAircraft(NamedTuple):
    """
    An aircraft profile, loaded and checked: the Vehicle the engine flies; the record a
    resolved-settings file keeps, {"ref", "name", "sha256"}, which holds no numbers; the
    payload, as the profile gives it; and whether the profile is a provisional stand-in.
    """

    vehicle: Vehicle
    record: dict
    payload: dict
    provisional: bool


# Which keys each class of vehicle takes (F-2, Q2). Every class takes the common keys; a
# key outside a class's set is refused, so a hexacopter's turn radius is a mistake, not
# a number silently ignored.
_COMMON_KEYS = frozenset({
    "name", "provisional", "notes", "vehicle_type", "firmware_type", "endurance_min",
    "cruise_speed_ms", "wind_rating_ms", "climb_rate_ms", "descent_rate_ms",
    "waypoint_lookahead_s", "operator_handoffs", "payload",
})
_OPTIONAL_KEYS = frozenset({"provisional", "notes", "waypoint_lookahead_s"})
_BANKING_KEYS = frozenset({"turn_radius_m", "turn_penalty_s", "stall_speed_ms", "climb_orbit_radius_m"})
_CLASS_KEYS = {
    "fixed wing": _BANKING_KEYS,
    "VTOL": _BANKING_KEYS | {"hover_speed_ms", "transition_height_agl_m", "takeoff_transition_distance_m"},
    "multirotor": frozenset({"hover_speed_ms", "horizontal_acceleration_ms2"}),
}
_PAYLOAD_KEYS = frozenset({"sensor_name", "cross_track_fov_deg", "along_track_fov_deg", "mounting", "off_nadir_deg"})

# Each number's rule: (smallest allowed, whether the smallest itself is allowed).
_NUMBER_RULES = {
    "endurance_min": (0, False), "cruise_speed_ms": (0, False), "wind_rating_ms": (0, False),
    "climb_rate_ms": (0, False), "descent_rate_ms": (0, False), "waypoint_lookahead_s": (0, False),
    "turn_radius_m": (0, False), "turn_penalty_s": (0, True), "stall_speed_ms": (0, True),
    "climb_orbit_radius_m": (0, False), "hover_speed_ms": (0, False),
    "transition_height_agl_m": (0, False), "takeoff_transition_distance_m": (0, True),
    "horizontal_acceleration_ms2": (0, False),
}


def _vehicle_class(vehicle_type):
    if vehicle_type in MULTIROTOR_TYPES:
        return "multirotor"
    if vehicle_type in VTOL_TYPES:
        return "VTOL"
    return "fixed wing"


def _whole(value):
    # The whole number value is, or None when it is anything else (true included).
    if _is_number(value) and float(value).is_integer():
        return int(value)
    return None


def _payload_problems(payload, where):
    if not isinstance(payload, dict):
        return [f"{where}'s payload must be an object of {', '.join(sorted(_PAYLOAD_KEYS))}."]

    problems = []
    unknown = sorted(set(payload) - _PAYLOAD_KEYS)
    missing = sorted(_PAYLOAD_KEYS - set(payload))
    if unknown:
        problems.append(f"{where}'s payload has keys a payload doesn't take: {', '.join(unknown)}.")
    if missing:
        problems.append(f"{where}'s payload is missing {', '.join(missing)}.")

    name = payload.get("sensor_name")
    if "sensor_name" in payload and (not isinstance(name, str) or not name.strip()):
        problems.append(f"{where}'s payload sensor_name must be text.")
    for key in ("cross_track_fov_deg", "along_track_fov_deg"):
        if key in payload and not (_is_number(payload[key]) and 0 < payload[key] < 180):
            problems.append(f"{where}'s payload {key} must be a number above 0 and below 180, not {payload[key]!r}.")
    if "off_nadir_deg" in payload and not (_is_number(payload["off_nadir_deg"]) and 0 <= payload["off_nadir_deg"] < 90):
        problems.append(f"{where}'s payload off_nadir_deg must be a number from 0 up to 90, not {payload['off_nadir_deg']!r}.")
    if "mounting" in payload and payload["mounting"] != CONST.SENSOR_MOUNT_ALONG_TRACK:
        # geo's FOV formulas are written for a camera pitched along the track (V2C-1).
        problems.append(
            f"{where}'s payload mounting must be {CONST.SENSOR_MOUNT_ALONG_TRACK!r}, the only "
            f"mount the engine's geometry is written for, not {payload['mounting']!r}."
        )
    return problems


def _aircraft_problems(profile, where):
    """
    Every problem with one aircraft profile, as sentences. An empty list means it can fly.
    """

    if not isinstance(profile, dict):
        return [f"{where} must be one JSON object."]

    problems = []
    vehicle_type = _whole(profile.get("vehicle_type"))
    if vehicle_type is None or vehicle_type not in VALID_VEHICLE_TYPES:
        problems.append(
            f"{where}'s vehicle_type must be one of the MAVLink types {sorted(VALID_VEHICLE_TYPES)}, "
            f"not {profile.get('vehicle_type')!r}."
        )
        allowed = None
    else:
        vehicle_class = _vehicle_class(vehicle_type)
        allowed = _COMMON_KEYS | _CLASS_KEYS[vehicle_class]
        unknown = sorted(set(profile) - allowed)
        missing = sorted(allowed - _OPTIONAL_KEYS - set(profile))
        if unknown:
            problems.append(f"{where} has keys a {vehicle_class} profile doesn't take: {', '.join(unknown)}.")
        if missing:
            problems.append(f"{where} is missing the {vehicle_class} keys {', '.join(missing)}.")

    name = profile.get("name")
    if not isinstance(name, str) or not name.strip():
        problems.append(f"{where} needs a name.")

    firmware_type = _whole(profile.get("firmware_type"))
    if firmware_type is None or firmware_type not in VALID_FIRMWARE_TYPES:
        problems.append(
            f"{where}'s firmware_type must be one of the MAVLink autopilots {sorted(VALID_FIRMWARE_TYPES)}, "
            f"not {profile.get('firmware_type')!r}."
        )

    if "provisional" in profile and not isinstance(profile["provisional"], bool):
        problems.append(f"{where}'s provisional must be true or false.")

    notes = profile.get("notes")
    if notes is not None and not (isinstance(notes, str) or (isinstance(notes, list) and all(isinstance(n, str) for n in notes))):
        problems.append(f"{where}'s notes must be text, or a list of text.")

    handoffs = _whole(profile.get("operator_handoffs"))
    if "operator_handoffs" in profile and (handoffs is None or handoffs < 0):
        problems.append(
            f"{where}'s operator_handoffs must be a whole number, 0 or more, not {profile['operator_handoffs']!r}."
        )

    for key, (smallest, inclusive) in _NUMBER_RULES.items():
        if key not in profile or (allowed is not None and key not in allowed):
            continue
        value = profile[key]
        if not _is_number(value) or value < smallest or (value == smallest and not inclusive):
            relation = "0 or more" if inclusive else "above 0"
            problems.append(f"{where}'s {key} must be a number {relation}, not {value!r}.")

    stall, cruise = profile.get("stall_speed_ms"), profile.get("cruise_speed_ms")
    if isinstance(stall, (int, float)) and isinstance(cruise, (int, float)) and _is_number(stall) and _is_number(cruise) and stall >= cruise:
        problems.append(f"{where}'s stall_speed_ms ({stall}) must be below its cruise_speed_ms ({cruise}).")

    if "payload" in profile:
        problems.extend(_payload_problems(profile["payload"], where))
    return problems


def _vehicle_from_profile(profile):
    vehicle_type = int(profile["vehicle_type"])
    is_multirotor = vehicle_type in MULTIROTOR_TYPES
    return Vehicle(
        profile["endurance_min"],
        profile["wind_rating_ms"],
        profile["climb_rate_ms"],
        profile["descent_rate_ms"],
        # A multirotor doesn't bank through its turns: no radius, no stall, and its corners
        # are costed from its acceleration (aircraft_math).
        0 if is_multirotor else profile["turn_radius_m"],
        0 if is_multirotor else profile["turn_penalty_s"],
        0 if is_multirotor else profile["stall_speed_ms"],
        profile["cruise_speed_ms"],
        vehicle_type,
        int(profile["firmware_type"]),
        hover_speed_ms=profile.get("hover_speed_ms", 0),
        transition_height_agl_m=profile.get("transition_height_agl_m"),
        waypoint_lookahead_s=profile.get("waypoint_lookahead_s"),
        takeoff_transition_distance_m=profile.get("takeoff_transition_distance_m"),
        climb_orbit_radius_m=profile.get("climb_orbit_radius_m"),
        horizontal_acceleration_ms2=profile.get("horizontal_acceleration_ms2"),
        operator_handoffs=int(profile["operator_handoffs"]),
    )


def _looks_like_path(ref):
    return "/" in ref or "\\" in ref or ref.lower().endswith(".json")


def _aircraft_reason(message, ref):
    return Reason("invalid_input", message, setting="aircraft", detail={"given": ref})


def _read_aircraft_file(ref):
    """
    The profile in the aircraft file at ref, a path taken from the working directory. A file
    that is unreadable, not JSON or sets a key twice is refused.
    """

    try:
        with open(ref, encoding="utf-8") as file:
            return json.load(file, object_pairs_hook=_refuse_repeated_keys)
    except OSError as error:
        message = f"The aircraft file {ref} can't be read: {error.strerror or error}."
    except UnicodeDecodeError:
        message = f"The aircraft file {ref} isn't UTF-8 text."
    except json.JSONDecodeError as error:
        message = f"The aircraft file {ref} isn't valid JSON: {error.msg} at line {error.lineno}, column {error.colno}."
    except _RepeatedKeys as error:
        message = f"The aircraft file {ref} sets {', '.join(error.args[0])} more than once."
    raise PlanRefused(_aircraft_reason(message, ref))


def load_aircraft(ref):
    """
    The aircraft `ref` names, as a LoadedAircraft (vehicle, record, payload, provisional).
    ref is a built-in's name or a path to the user's own profile file (F-2), taken from the
    working directory. The profile is checked and every problem in it refused at once. The
    record is {"ref", "name", "sha256"}: what a resolved-settings file keeps, so a private
    profile's numbers never leave the user's machine.
    """

    if ref in BUILT_IN_AIRCRAFT:
        profile = BUILT_IN_AIRCRAFT[ref]
        where = f"The built-in aircraft {ref}"
    elif _looks_like_path(ref):
        profile = _read_aircraft_file(ref)
        where = f"The aircraft file {ref}"
    else:
        built_ins = sorted(BUILT_IN_AIRCRAFT)
        raise PlanRefused(Reason(
            "invalid_input",
            f"aircraft names no built-in aircraft: {ref!r}. The built-ins are {', '.join(built_ins)}, "
            f"or give a path to your own profile file.",
            setting="aircraft",
            detail={"given": ref, "known": built_ins},
        ))

    problems = _aircraft_problems(profile, where)
    if problems:
        raise PlanRefused(*(_aircraft_reason(problem, ref) for problem in problems))

    record = {"ref": ref, "name": profile["name"], "sha256": fingerprint(profile)}
    return LoadedAircraft(
        _vehicle_from_profile(profile), record, dict(profile["payload"]), profile.get("provisional", False)
    )
