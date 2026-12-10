"""
profiles.py is a leaf: it loads the places and the aircraft a plan is made from, the
engine's built-ins and the user's own (Step F-1, WP-2). It knows nothing of the planner.

Sites are JSON. The built-ins live in the repo's profiles/sites.json, and a user's site
file has the same shape: {"sites": [{"name", "label", "lat", "lon", "elevation_m"}]}.
Nothing is searched for and no folder is assumed: a user's file is a path the user gives,
and a relative path is taken from the working directory.

Aircraft are built-ins until F-2 designs the aircraft file. Each profile is fingerprinted
(sha256 of its canonical JSON), so a re-run can tell when a profile changed since the plan
was made.
"""

import hashlib
import json
import math
from pathlib import Path

import constants as CONST
from objects import PlanRefused, Reason, Site, Vehicle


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


def fingerprint(profile):
    """
    The sha256 of a profile's canonical JSON: keys sorted, no spaces. Whitespace and key
    order leave it alone; changing any value changes it, and so does writing 21 as 21.0,
    which JSON keeps apart. NaN or infinity, which JSON has no form for, raises ValueError.
    """

    canonical = json.dumps(profile, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# The S3 as a profile, from the constants Step K set. F-2 designs the aircraft file, and its
# keys may change then; until then this is the only aircraft and the only source of its numbers.
_BLACKSWIFT_S3_PROFILE = {
    "name": "BlackSwift S3",
    "vehicle_type": CONST.BLACKSWIFT_S3_VEHICLE_TYPE,
    "firmware_type": CONST.BLACKSWIFT_S3_FIRMWARE_TYPE,
    "endurance_min": CONST.BLACKSWIFT_S3_ENDURANCE_min,
    "wind_rating_ms": CONST.BLACKSWIFT_S3_WIND_RATING_ms,
    "climb_rate_ms": CONST.BLACKSWIFT_S3_CLIMB_RATE_ms,
    "descent_rate_ms": CONST.BLACKSWIFT_S3_DESCENT_RATE_ms,
    "turn_radius_m": CONST.BLACKSWIFT_S3_TURN_RADIUS_m,
    "turn_penalty_s": CONST.BLACKSWIFT_S3_TURN_PENALTY_s,
    "stall_speed_ms": CONST.BLACKSWIFT_S3_MIN_GROUND_SPEED_ms,
    "cruise_speed_ms": CONST.BLACKSWIFT_S3_CRUISE_SPEED_ms,
    "hover_speed_ms": CONST.BLACKSWIFT_S3_MAX_HOVER_SPEED_ms,
    "transition_height_agl_m": CONST.TRANSITION_REL_m,
    "waypoint_lookahead_s": CONST.BLACKSWIFT_FMS_LOOKAHEAD_s,
}

# The aircraft a plan can name until F-2. settings.py's hint for aircraft names them too.
BUILT_IN_AIRCRAFT = {"blackswift_s3": _BLACKSWIFT_S3_PROFILE}


def _vehicle_from_profile(profile):
    return Vehicle(
        profile["endurance_min"],
        profile["wind_rating_ms"],
        profile["climb_rate_ms"],
        profile["descent_rate_ms"],
        profile["turn_radius_m"],
        profile["turn_penalty_s"],
        profile["stall_speed_ms"],
        profile["cruise_speed_ms"],
        profile["vehicle_type"],
        profile["firmware_type"],
        hover_speed_ms=profile["hover_speed_ms"],
        transition_height_agl_m=profile["transition_height_agl_m"],
        waypoint_lookahead_s=profile["waypoint_lookahead_s"],
    )


def _looks_like_path(ref):
    return "/" in ref or "\\" in ref or ref.lower().endswith(".json")


def load_aircraft(ref):
    """
    The aircraft `ref` names, as (Vehicle, record). The record is {"ref", "name",
    "sha256"}: what a resolved-settings file keeps, so a private profile's numbers never
    leave the user's machine. Until F-2 only built-in names load: a path is refused, and
    so is an unknown name, listing the built-ins.
    """

    if ref in BUILT_IN_AIRCRAFT:
        profile = BUILT_IN_AIRCRAFT[ref]
        record = {"ref": ref, "name": profile["name"], "sha256": fingerprint(profile)}
        return _vehicle_from_profile(profile), record

    built_ins = sorted(BUILT_IN_AIRCRAFT)
    if _looks_like_path(ref):
        message = (
            f"Aircraft profile files arrive in F-2, so aircraft can't be a path yet ({ref!r}). "
            f"The built-in aircraft are {', '.join(built_ins)}."
        )
    else:
        message = f"aircraft names no built-in aircraft: {ref!r}. The built-ins are {', '.join(built_ins)}."
    raise PlanRefused(Reason(
        "invalid_input", message, setting="aircraft", detail={"given": ref, "known": built_ins}
    ))
