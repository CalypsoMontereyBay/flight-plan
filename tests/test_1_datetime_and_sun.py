"""
Tier 1 -- selectable date/time + sun-state wiring (V2 Step A).

Foundational date/time plumbing. Like the rest of Tier 1 these must NEVER fail:
if the local->UTC resolver or the sun-state's date metadata is wrong, EVERY
higher tier inherits a wrong sun azimuth. This file leans on zoneinfo (system
tzdata) and pysolar rather than pure arithmetic, but the same "trust the
foundation" contract applies, so it lives in the Tier 1 band.

Vectors use hard literals (a known winter/PST instant and a known summer/PDT
instant) so they pin the conversion itself, not whatever the defaults happen to
hold today. Since F-1 (WP-3) the resolver is strict: settings.py supplies the
defaults and checks the text, and a local time a daylight-saving change skips or
repeats is refused.
"""

import datetime
import zoneinfo

import pytest

import constants as CONST
import objects as OBJ
import sun as S


PACIFIC = "America/Los_Angeles"


def _utc(year, month, day, hour, minute=0):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=datetime.timezone.utc)


# ---- resolve_mission_datetime: local -> UTC ------------------------------------


def test_resolver_winter_is_pst():
    # Jan 1 is PST (UTC-8): 10:00 local -> 18:00 UTC (the exact V1 fixed instant).
    assert S.resolve_mission_datetime("2026-01-01", "10:00", PACIFIC) == _utc(2026, 1, 1, 18)


def test_resolver_summer_is_pdt():
    # Jul 15 is PDT (UTC-7): 10:00 local -> 17:00 UTC. Pins DST handling.
    assert S.resolve_mission_datetime("2026-07-15", "10:00", PACIFIC) == _utc(2026, 7, 15, 17)


def test_resolver_returns_utc_aware():
    got = S.resolve_mission_datetime("2026-07-15", "10:00", PACIFIC)
    assert got.tzinfo == datetime.timezone.utc


def test_resolver_takes_the_zone_it_is_given():
    # The zone is the timezone setting's, never a fixed Pacific: Honolulu has no daylight
    # saving and sits at UTC-10, and in UTC the wall clock is the instant.
    assert S.resolve_mission_datetime("2026-07-15", "10:00", "Pacific/Honolulu") == _utc(2026, 7, 15, 20)
    assert S.resolve_mission_datetime("2026-07-15", "10:00", "UTC") == _utc(2026, 7, 15, 10)


def test_module_default_is_the_v2_local_default():
    # The module-level default the engine falls back on is the V2 local default,
    # 2026-01-01 10:00 Pacific, built through the same resolver.
    assert (S.DEFAULT_DATE_TEXT, S.DEFAULT_TIME_TEXT) == ("2026-01-01", "10:00")
    assert S.mission_datetime == _utc(2026, 1, 1, 18)
    assert S.mission_datetime == S.resolve_mission_datetime(
        S.DEFAULT_DATE_TEXT, S.DEFAULT_TIME_TEXT, CONST.V2_MISSION_INPUT_TIMEZONE
    )


def test_resolver_raises_on_text_it_cannot_parse():
    # Until F-1 (WP-3, 2026-12-09) the resolver swallowed bad text and planned the default
    # day instead. Now settings.py checks the text first, so text that still doesn't parse
    # is an engine bug and raises; an offset is never read as a zone.
    for date_text, time_text in (("not-a-date", "10:00"), ("2026-01-01", "nonsense"),
                                 ("2026-01-01", "10:00Z"), ("2026-02-30", "10:00")):
        with pytest.raises(ValueError):
            S.resolve_mission_datetime(date_text, time_text, PACIFIC)


def test_unknown_zone_is_never_replaced():
    # A zone the tz database lacks raises, rather than quietly becoming Pacific.
    with pytest.raises(zoneinfo.ZoneInfoNotFoundError):
        S.resolve_mission_datetime("2026-01-01", "10:00", "Mars/Olympus_Mons")


def _clock_change_reason(date_text, time_text, timezone_name=PACIFIC):
    with pytest.raises(OBJ.PlanRefused) as refused:
        S.resolve_mission_datetime(date_text, time_text, timezone_name)
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.setting) == ("invalid_input", "time")
    assert "--timezone UTC" in reason.message
    assert reason.detail == {"given": time_text, "date": date_text, "timezone": timezone_name}
    return reason


def test_daylight_saving_gap_and_repeat_are_refused():
    # 2026-03-08: Pacific clocks jump from 02:00 to 03:00, so 02:30 never happens.
    gap = _clock_change_reason("2026-03-08", "02:30")
    assert "doesn't exist" in gap.message

    # 2026-11-01: they fall back from 02:00 to 01:00, so 01:30 happens twice, an hour apart.
    repeat = _clock_change_reason("2026-11-01", "01:30")
    assert "happens twice" in repeat.message

    # Either side of each change is one instant, and resolves.
    assert S.resolve_mission_datetime("2026-03-08", "01:59", PACIFIC) == _utc(2026, 3, 8, 9, 59)
    assert S.resolve_mission_datetime("2026-03-08", "03:00", PACIFIC) == _utc(2026, 3, 8, 10)
    assert S.resolve_mission_datetime("2026-11-01", "00:59", PACIFIC) == _utc(2026, 11, 1, 7, 59)
    assert S.resolve_mission_datetime("2026-11-01", "02:00", PACIFIC) == _utc(2026, 11, 1, 10)

    # The same wall-clock times in UTC, the refusal's own suggestion, are ordinary.
    assert S.resolve_mission_datetime("2026-03-08", "02:30", "UTC") == _utc(2026, 3, 8, 2, 30)
    assert S.resolve_mission_datetime("2026-11-01", "01:30", "UTC") == _utc(2026, 11, 1, 1, 30)


def test_daylight_saving_is_refused_in_the_zone_given():
    # Not only Pacific: London's clocks skip 01:00-02:00 on 2026-03-29 and repeat it on
    # 2026-10-25.
    gap = _clock_change_reason("2026-03-29", "01:30", "Europe/London")
    assert "doesn't exist" in gap.message
    repeat = _clock_change_reason("2026-10-25", "01:30", "Europe/London")
    assert "happens twice" in repeat.message
    assert S.resolve_mission_datetime("2026-03-29", "02:00", "Europe/London") == _utc(2026, 3, 29, 1)


# ---- create_sun_state: date metadata + azimuth follow the passed instant -------


def test_sun_state_metadata_matches_passed_date():
    # REGRESSION for the Step A latent bug: day/hour/minute must be derived from the
    # passed date, not from the old V1 constants. Would fail against pre-fix code.
    instant = _utc(2026, 7, 15, 17, 30)
    ss = S.create_sun_state(CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, instant)
    assert ss.current_day == 15
    assert ss.current_hour == 17
    assert ss.current_minute == 30


def test_azimuth_varies_with_date():
    # The whole point of Step A: a different instant moves the sun, which is what
    # will drive glint ranking in Step C.
    winter = S.create_sun_state(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, _utc(2026, 1, 1, 18)
    )
    summer = S.create_sun_state(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, _utc(2026, 7, 1, 20)
    )
    assert winter.azimuth != pytest.approx(summer.azimuth, abs=1.0)
