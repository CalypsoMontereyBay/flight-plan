"""
settings.py is a leaf: it defines every mission setting once, and turns a mission file and
the command line into one set of checked values (Step F-1, WP-1). It knows nothing of the
planner; the entry point hands what it resolves to the planner.

One schema, SETTINGS, defines each setting: its JSON key, the CLI flag derived from that
key, its unit, its default and its range. Values from a mission file and from the command
line go through the same check for their kind, so the same text gives the same value
either way, and a plan made from either writes identical files.

Precedence: the defaults, then the mission file, then the command line.

The checks are syntax only. Whether a site name exists is profiles.py's job, and whether a
local time exists on its date is sun.py's. Every bad value is collected, and one refusal
lists them all.
"""

import datetime
import difflib
import json
import math
import re
import zoneinfo
from dataclasses import dataclass
from functools import cache

import constants as CONST
from objects import PlanRefused, Reason


"""
THE SCHEMA
"""


class _Required:
    """
    The default of a setting that has none, so it must be given.
    """

    def __repr__(self):
        return "REQUIRED"


REQUIRED = _Required()


class Follows:
    """
    The default of a setting that takes another setting's resolved value, as land takes
    launch's.
    """

    def __init__(self, key):
        self._key = key

    def __repr__(self):
        return f"Follows({self._key!r})"

    @property
    def key(self):
        return self._key


KINDS = frozenset(
    {"number", "text", "date", "time", "timezone", "place", "reference", "path", "path_list"}
)


@dataclass(frozen=True, kw_only=True)
class Setting:
    """
    One mission setting, defined once. `key` is its JSON key, and its CLI flag comes from
    the key. `default` is a value of the setting's kind, REQUIRED, or a Follows. `minimum`
    and `maximum` bound a number, inclusive, and are None for every other kind.
    """

    key: str
    kind: str
    unit: str
    default: object
    minimum: float | None = None
    maximum: float | None = None
    help: str

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"Unknown setting kind {self.kind!r} for {self.key}.")

    @property
    def flag(self):
        return "--" + self.key.replace("_", "-")


_DEFAULT_DATE = (
    f"{CONST.V1_DEFAULT_MISSION_YEAR:04d}-{CONST.V1_DEFAULT_MISSION_MONTH:02d}-"
    f"{CONST.V1_DEFAULT_MISSION_DAY_OF_MONTH:02d}"
)

_DEFAULT_TIME = f"{CONST.V2_DEFAULT_MISSION_LOCAL_HOUR:02d}:{CONST.V2_DEFAULT_MISSION_LOCAL_MINUTE:02d}"

_PLACE_UNIT = "a site name, or lat,lon,elevation_m (degrees, degrees, metres above sea level)"

# F-1's eleven settings, in the order --list-settings shows them and a refusal lists their
# problems. F-3, F-4 and F-6 add theirs.
SETTINGS = (
    Setting(
        key="name",
        kind="text",
        unit="text",
        default="V2 Plan",
        help="The plan's name, which starts every output file's name.",
    ),
    Setting(
        key="out_dir",
        kind="path",
        unit="a folder path",
        default=CONST.OUTPUT_DIRECTORY,
        help="Where the plan's files are written. A relative path is taken from the working directory.",
    ),
    Setting(
        key="date",
        kind="date",
        unit="YYYY-MM-DD",
        default=_DEFAULT_DATE,
        help="The local date of takeoff, in the timezone setting's zone.",
    ),
    Setting(
        key="time",
        kind="time",
        unit="HH:MM, 24 h",
        default=_DEFAULT_TIME,
        help="The local time of takeoff, in the timezone setting's zone. It takes no offset.",
    ),
    Setting(
        key="timezone",
        kind="timezone",
        unit="an IANA time zone name",
        default=CONST.V2_MISSION_INPUT_TIMEZONE,
        help="The zone that date and time are given in. UTC is always shown beside it.",
    ),
    # The built-in names are profiles.py's (WP-2). Keep this hint in step with them.
    Setting(
        key="aircraft",
        kind="reference",
        unit="a built-in name (blackswift_s3, px4_hexacopter_provisional, px4_vtol_provisional) or a path to your aircraft profile file",
        default=REQUIRED,
        help="The aircraft profile the plan is made for.",
    ),
    Setting(
        key="sites",
        kind="path_list",
        unit="file paths",
        default=(),
        help="Your site-library files. launch, land and centre can then use their site names.",
    ),
    Setting(
        key="launch",
        kind="place",
        unit=_PLACE_UNIT,
        default="terrace_point",
        help="Where the aircraft takes off.",
    ),
    Setting(
        key="land",
        kind="place",
        unit=_PLACE_UNIT,
        default=Follows("launch"),
        help="Where the aircraft lands. Unless given, it lands where it launched.",
    ),
    Setting(
        key="centre",
        kind="place",
        unit=_PLACE_UNIT,
        default="m1",
        help="The centre of the grid.",
    ),
    Setting(
        key="design_wind_ms",
        kind="number",
        unit="m/s at flight altitude",
        default=float(CONST.DEFAULT_DESIGN_WIND_ALOFT_ms),
        minimum=0.0,
        help="The wind the turns are sized for, at flight altitude. It is not the 10 m forecast, and the forecast never changes it.",
    ),
)

_SETTINGS_BY_KEY = {setting.key: setting for setting in SETTINGS}

# Taken on the command line only. A mission file that sets one is refused.
CLI_ONLY_KEYS = ("mission", "json", "list_settings")

# The one reserved key of a mission file. A run's resolved-settings file records there what
# the plan was made from: the engine version, what was given, the places and the profiles.
RESOLVED_KEY = "resolved"


"""
THE CHECKS, ONE PER KIND
"""


class _Invalid(Exception):
    """
    A value failed its setting's check. The message is one sentence for the user.
    """


_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

_TIME_PATTERN = re.compile(r"([0-9]{2}):([0-9]{2})")


@cache
def _iana_zone_names():
    # Matched exactly, so a zone's spelling is judged the same on every platform: ZoneInfo
    # itself accepts "america/los_angeles" on a case-insensitive filesystem such as macOS's.
    return frozenset(zoneinfo.available_timezones())


def _json_type_name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true or false"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, (list, tuple)):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__


def _check_number(setting, raw, from_cli):
    if from_cli:
        try:
            value = float(raw)
        except ValueError:
            raise _Invalid(f"{setting.key} must be a number, in {setting.unit}, not {raw!r}.") from None
    elif isinstance(raw, bool) or not isinstance(raw, (int, float)):
        # JSON true is a bool, and a bool is an int in Python, so it is ruled out first.
        raise _Invalid(f"{setting.key} must be a number, in {setting.unit}, not {_json_type_name(raw)}.")
    else:
        try:
            value = float(raw)
        except OverflowError:
            value = math.inf

    # A mission file's NaN and Infinity load as floats, and the CLI's "nan" and "inf" parse.
    if not math.isfinite(value):
        raise _Invalid(f"{setting.key} must be a finite number, not {raw!r}.")
    if setting.minimum is not None and value < setting.minimum:
        raise _Invalid(f"{setting.key} must be at least {setting.minimum:g} {setting.unit}, not {value:g}.")
    if setting.maximum is not None and value > setting.maximum:
        raise _Invalid(f"{setting.key} must be at most {setting.maximum:g} {setting.unit}, not {value:g}.")
    return value


def _check_path_list(setting, raw):
    if not isinstance(raw, (list, tuple)):
        raise _Invalid(f"{setting.key} must be a list of {setting.unit}, not {_json_type_name(raw)}.")
    if not all(isinstance(path, str) and path.strip() for path in raw):
        raise _Invalid(f"Every entry in {setting.key} must be a path, not {list(raw)!r}.")
    return tuple(raw)


def _check_text(setting, raw):
    if not raw.strip():
        raise _Invalid(f"{setting.key} can't be blank.")
    # F-1's only text is the plan's name, which starts every output file's name: a separator
    # would put the files outside out_dir, or in a folder that doesn't exist.
    if "/" in raw or "\\" in raw:
        raise _Invalid(f"{setting.key} becomes part of a file name, so it can't contain / or \\, not {raw!r}.")
    return raw


def _check_not_blank(setting, raw):
    # A reference or a path is kept exactly as written; profiles.py and the writers use it.
    if not raw.strip():
        raise _Invalid(f"{setting.key} can't be blank: give {setting.unit}.")
    return raw


def _check_date(setting, raw):
    if _DATE_PATTERN.fullmatch(raw):
        try:
            datetime.date.fromisoformat(raw)
        except ValueError:
            pass
        else:
            return raw
    raise _Invalid(f"{setting.key} must be a real date written YYYY-MM-DD, not {raw!r}.")


def _check_time(setting, raw):
    match = _TIME_PATTERN.fullmatch(raw)
    if match and int(match.group(1)) < 24 and int(match.group(2)) < 60:
        return raw
    raise _Invalid(
        f"{setting.key} must be HH:MM on a 24 h clock with no offset (timezone sets the zone), "
        f"not {raw!r}."
    )


def _check_timezone(setting, raw):
    if raw in _iana_zone_names():
        return raw
    raise _Invalid(
        f"{setting.key} must be an IANA time zone name, such as America/Los_Angeles or UTC, "
        f"not {raw!r}."
    )


def _check_place(setting, raw):
    # A site name never holds a comma, so a comma means coordinates.
    if "," not in raw:
        if raw.strip():
            return raw
        raise _Invalid(f"{setting.key} can't be blank: give {setting.unit}.")

    parts = [part.strip() for part in raw.split(",")]
    if len(parts) == 3:
        try:
            latitude, longitude, elevation_m = [float(part) for part in parts]
        except ValueError:
            pass
        else:
            if (
                all(math.isfinite(number) for number in (latitude, longitude, elevation_m))
                and -90 <= latitude <= 90
                and -180 <= longitude <= 180
            ):
                # Spaces around the numbers are dropped, so one place is one value.
                return ",".join(parts)
    raise _Invalid(
        f"{setting.key} must be a site name, or lat,lon,elevation_m with the latitude within "
        f"±90 and the longitude within ±180, not {raw!r}."
    )


_STRING_CHECKS = {
    "text": _check_text,
    "date": _check_date,
    "time": _check_time,
    "timezone": _check_timezone,
    "place": _check_place,
    "reference": _check_not_blank,
    "path": _check_not_blank,
}


def _check(setting, raw, from_cli):
    """
    The setting's canonical value for `raw`, or _Invalid. A mission file's value must have
    the setting's JSON type. The command line's is text, or a list of text for a path list,
    and the same check turns either into the same value.
    """

    if setting.kind == "number":
        return _check_number(setting, raw, from_cli)
    if setting.kind == "path_list":
        return _check_path_list(setting, raw)
    if not isinstance(raw, str):
        raise _Invalid(f"{setting.key} must be a string ({setting.unit}), not {_json_type_name(raw)}.")
    return _STRING_CHECKS[setting.kind](setting, raw)


"""
THE MISSION FILE AND THE COMMAND LINE
"""


class _RepeatedKeys(Exception):
    """
    A JSON object in a mission file names a key more than once.
    """


def _refuse_repeated_keys(pairs):
    # json keeps the last of a repeated key and drops the rest without a word.
    keys = [key for key, _ in pairs]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise _RepeatedKeys(repeated)
    return dict(pairs)


def _file_refusal(path, message):
    return PlanRefused(Reason("invalid_input", message, detail={"path": str(path)}))


def read_mission_file(path):
    """
    Read a mission file: one JSON object of settings, written by hand or by an earlier run
    as its resolved settings. A relative path is taken from the working directory. Only the
    file itself is checked here: it must be readable UTF-8 JSON holding one object that
    names no key twice. resolve() checks its keys and values together with the command
    line's, so every problem is refused at once.
    """

    try:
        with open(path, encoding="utf-8") as file:
            values = json.load(file, object_pairs_hook=_refuse_repeated_keys)
    except OSError as error:
        raise _file_refusal(path, f"The mission file {path} can't be read: {error.strerror or error}.") from None
    except UnicodeDecodeError:
        raise _file_refusal(path, f"The mission file {path} isn't UTF-8 text.") from None
    except json.JSONDecodeError as error:
        raise _file_refusal(
            path,
            f"The mission file {path} isn't valid JSON: {error.msg} at line {error.lineno}, "
            f"column {error.colno}.",
        ) from None
    except _RepeatedKeys as error:
        raise _file_refusal(
            path, f"The mission file {path} sets {', '.join(error.args[0])} more than once."
        ) from None

    if not isinstance(values, dict):
        raise _file_refusal(
            path,
            f"The mission file {path} must hold one JSON object of settings, not "
            f"{_json_type_name(values)}.",
        )
    return values


def _default_text(setting):
    if setting.default is REQUIRED:
        return "required"
    if isinstance(setting.default, Follows):
        return f"the {setting.default.key}"
    if setting.kind == "number":
        return f"{setting.default:g}"
    if setting.kind == "path_list":
        return ", ".join(setting.default) or "none"
    return str(setting.default)


def add_flags(parser):
    """
    Add one flag per setting to an argparse parser, named for its key. Every flag defaults
    to None, so a setting that wasn't given is visible, and takes its value as text:
    resolve() checks it, so a bad value is refused together with every other problem
    instead of stopping argparse.
    """

    for setting in SETTINGS:
        help_text = f"{setting.help} [{setting.unit}; default: {_default_text(setting)}]"
        parser.add_argument(
            setting.flag,
            dest=setting.key,
            default=None,
            nargs="+" if setting.kind == "path_list" else None,
            # argparse formats help with %, so a literal % has to be doubled.
            help=help_text.replace("%", "%%"),
        )


def cli_values(args):
    """
    The setting values in an argparse Namespace that add_flags built, by key. None means the
    flag wasn't given.
    """

    return {setting.key: getattr(args, setting.key) for setting in SETTINGS}


"""
RESOLVING
"""


def _to_json(value):
    # A path list is a tuple inside the engine and a list in JSON.
    if isinstance(value, tuple):
        return list(value)
    return value


def _json_safe(value):
    # A refusal's detail goes out as JSON, which has no NaN or infinity.
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    return value


class MissionSettings:
    """
    Every resolved setting's value, and its source: "default", or "given" by the mission
    file or the command line. Which of those two gave it is deliberately not kept, so a plan
    made either way writes identical files. On a re-run it also holds the mission file's
    resolved block.
    """

    def __init__(self, values, sources, resolved=None):
        self._values = dict(values)
        self._sources = dict(sources)
        self._resolved = resolved

    def __contains__(self, key):
        return key in self._values

    def value(self, key):
        return self._values[key]

    def source(self, key):
        return self._sources[key]

    @property
    def resolved(self):
        return self._resolved

    def as_json(self):
        """
        Each resolved setting as {"value": ..., "source": "default" | "given"}, in the
        schema's order, ready for --json.
        """

        return {
            setting.key: {"value": _to_json(self._values[setting.key]), "source": self._sources[setting.key]}
            for setting in SETTINGS
            if setting.key in self._values
        }


class SettingsRefused(PlanRefused):
    """
    A refusal of the settings themselves. As well as every reason, it carries the settings
    that did resolve, which --json reports beside the reasons.
    """

    def __init__(self, *reasons, settings=None):
        super().__init__(*reasons)
        self._settings = settings

    @property
    def settings(self):
        return self._settings


def _unknown_key_reason(key):
    if key in CLI_ONLY_KEYS:
        flag = "--" + key.replace("_", "-")
        return Reason(
            "invalid_input",
            f"{key} is a command-line option ({flag}), not a setting a mission file can hold.",
            detail={"key": key, "suggestion": None},
        )

    closest = difflib.get_close_matches(key, list(_SETTINGS_BY_KEY), n=1)
    if closest:
        message = f"{key} is not a setting; did you mean {closest[0]}?"
    else:
        message = f"{key} is not a setting; --list-settings lists them all."
    return Reason(
        "invalid_input", message, detail={"key": key, "suggestion": closest[0] if closest else None}
    )


def resolve(file_values, cli_values):
    """
    Resolve every setting: its default, overridden by the mission file, overridden by the
    command line. `file_values` is read_mission_file's dict, or {} without one, and
    `cli_values` is cli_values(args), where None means the flag wasn't given. Every key and
    value is checked and every problem collected; then one SettingsRefused lists them all,
    unknown keys first and then the settings in the schema's order.
    """

    stray = [key for key in cli_values if key not in _SETTINGS_BY_KEY]
    if stray:
        # Only add_flags makes these keys, so a stray one is an engine bug, not bad input.
        raise ValueError(f"cli_values holds keys that are not settings: {stray}.")

    reasons = []
    resolved = file_values.get(RESOLVED_KEY)
    for key in file_values:
        if key == RESOLVED_KEY:
            if not isinstance(resolved, dict):
                reasons.append(Reason(
                    "invalid_input",
                    f"{RESOLVED_KEY} is kept for a run's record of its settings and must be a "
                    f"JSON object, not {_json_type_name(resolved)}.",
                    detail={"key": key, "suggestion": None},
                ))
        elif key not in _SETTINGS_BY_KEY:
            reasons.append(_unknown_key_reason(key))

    values = {}
    sources = {}
    followers = []
    for setting in SETTINGS:
        key = setting.key
        if cli_values.get(key) is not None:
            raw, from_cli = cli_values[key], True
        elif key in file_values:
            raw, from_cli = file_values[key], False
        elif setting.default is REQUIRED:
            reasons.append(Reason("invalid_input", f"{key} is required: give {setting.unit}.", setting=key))
            continue
        elif isinstance(setting.default, Follows):
            followers.append(setting)
            continue
        else:
            values[key] = setting.default
            sources[key] = "default"
            continue

        try:
            values[key] = _check(setting, raw, from_cli)
        except _Invalid as invalid:
            reasons.append(Reason("invalid_input", str(invalid), setting=key, detail={"given": _json_safe(raw)}))
        else:
            sources[key] = "given"

    for setting in followers:
        # A follower of a setting that failed its check stays unresolved: that setting's own
        # reason already covers it.
        if isinstance(setting.default, Follows) and setting.default.key in values:
            values[setting.key] = values[setting.default.key]
            sources[setting.key] = "default"

    settings = MissionSettings(values, sources, resolved if isinstance(resolved, dict) else None)
    if reasons:
        raise SettingsRefused(*reasons, settings=settings)
    return settings


def describe():
    """
    Every setting's key, flag, kind, unit, default, range and help, as JSON-ready dicts for
    --list-settings. A required setting has no default; a setting that follows another
    names it under "follows".
    """

    return [
        {
            "key": setting.key,
            "flag": setting.flag,
            "kind": setting.kind,
            "unit": setting.unit,
            "required": setting.default is REQUIRED,
            "default": (
                None
                if setting.default is REQUIRED or isinstance(setting.default, Follows)
                else _to_json(setting.default)
            ),
            "follows": setting.default.key if isinstance(setting.default, Follows) else None,
            "minimum": setting.minimum,
            "maximum": setting.maximum,
            "help": setting.help,
        }
        for setting in SETTINGS
    ]
