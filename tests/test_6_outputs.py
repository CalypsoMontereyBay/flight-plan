"""
Tier 5 -- rendering invariants.

Top of the cake: depends on everything below. Two halves:

  1. KML/PNG. The delimiter segment builder turns the classified route into full science
     legs (not stubs) with clean boundaries. The aliasing assert specifically guards the
     flush bug we fixed (segments must not share a mutable list object).
  2. QGC .plan (J-7), the file the aircraft would actually fly. Every expected MAVLink value
     is a literal from the MAVLink spec or is read out of one of the repo's three files that
     QGC wrote: exp2.plan and exp..plan, QGC's own exports, and roundtrip_qgc.plan, our
     default plan (then flown by the S2) after a QGC load and save. None comes from
     constants.py: a test that read the QGC constants back would pass on the very typo it
     exists to catch. Since K-3 the default aircraft is the S3, a VTOL, so the checks that
     depend on a fixed wing's commands fly a PX4 fixed wing built from literals.
  3. The terminal summary, the only RPIC-facing text the engine writes today, and since K-6
     the pilot notes the planner attaches to every plan.
"""

import copy
import io
import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

from shapely.geometry import Point

import aircraft_math as A
import constants as CONST
import flight_plan_maker
import geo as G
import objects as OBJ
import outputs as OUT
import planner as P


def _plan_route_segs():
    plan = P.plan_default_mission("t4")
    route = OUT._route_coords(plan)
    segs = OUT._segment_builder(route)
    return plan, route, segs


def test_science_segment_count_and_no_stubs():
    plan, _, segs = _plan_route_segs()
    science_segs = [pts for cat, pts in segs if cat == CONST.WAYPOINT_ACTION_SCIENCE]

    # one continuous green run per science leg
    assert len(science_segs) == plan.science_lines
    # each green run spans collect_start -> line_label -> collect_stop (>= 3 pts), never a stub
    for pts in science_segs:
        assert len(pts) >= 3


def test_no_aliasing():
    # GUARDS THE FLUSH BUG: every segment must own a distinct point list. If the final
    # flush ever slips back inside the loop, segments alias one growing list and this drops.
    _, _, segs = _plan_route_segs()
    assert len({id(pts) for _, pts in segs}) == len(segs)


def test_segment_boundaries_are_shared():
    # consecutive segments meet at a shared coordinate so the polylines connect with no gap
    _, _, segs = _plan_route_segs()
    for current, following in zip(segs, segs[1:]):
        assert current[1][-1] == following[1][0]


def test_route_extent():
    _, route, _ = _plan_route_segs()
    with pytest.raises(ValueError):
        OUT._route_extent([])

    lons = [pt[0] for pt in route]
    lats = [pt[1] for pt in route]
    assert OUT._route_extent(route) == (min(lons), max(lons), min(lats), max(lats))


def test_sun_vector():
    # dx = length * sin(az), dy = length * cos(az); azimuth is compass (0 = north = +y).
    # dx is additionally divided by cos(lat) -- see test_sun_arrow_points_true.
    lat = CONST.M1_MOORING_LAT

    dx, dy = OUT._sun_vector(0, 10, lat)
    assert dx == pytest.approx(0, abs=1e-9)
    assert dy == pytest.approx(10)

    dx, dy = OUT._sun_vector(90, 10, lat)
    assert dx == pytest.approx(10 / math.cos(math.radians(lat)))
    assert dy == pytest.approx(0, abs=1e-9)


def test_sun_arrow_points_true():
    # REGRESSION: the arrow is drawn in DEGREES of lon/lat onto axes whose aspect is
    # 1/cos(lat). A degree of longitude is shorter than a degree of latitude by
    # cos(lat), so without that correction the arrow renders ~5.5 deg off true at
    # Monterey -- it drew the sun-to-track angle as 84.5 deg on a plan holding 90.0,
    # which is exactly the kind of error that makes a correct plan look broken.
    #
    # This pins the PROPERTY (the arrow points where the sun actually is) rather than
    # the formula, so it survives any future change to how the vector is built.
    lat = CONST.M1_MOORING_LAT
    aspect = 1 / math.cos(math.radians(lat))   # matches axes.set_aspect in write_png

    for azimuth in (0, 45, 90, 147.18, 180, 237.18, 315):
        dx, dy = OUT._sun_vector(azimuth, 10, lat)
        rendered = math.degrees(math.atan2(dx, dy * aspect)) % CONST.FULL_CIRCLE_DEG
        assert rendered == pytest.approx(azimuth % CONST.FULL_CIRCLE_DEG, abs=1e-6)


"""
============================================================================
==           QGC .plan (J-7) -- the machine-consumed output               ==
============================================================================
"""

# MAV_CMD and MAV_TYPE values from the MAVLink common message set
# (https://mavlink.io/en/messages/common.html). Literals on purpose: these tests check
# constants.py against the standard, so they must not read constants.py.
MAV_CMD_NAV_WAYPOINT = 16
MAV_CMD_NAV_LAND = 21
MAV_CMD_NAV_TAKEOFF = 22
MAV_CMD_NAV_VTOL_TAKEOFF = 84
MAV_CMD_NAV_VTOL_LAND = 85
MAV_CMD_NAV_LOITER_TO_ALT = 31
MAV_CMD_DO_CHANGE_SPEED = 178
MAV_CMD_DO_SET_CAM_TRIGG_DIST = 206

MAV_TYPE_FIXED_WING = 1
MAV_TYPE_QUADROTOR = 2
MAV_TYPE_HEXAROTOR = 13
MAV_TYPE_VTOL_TILTROTOR = 21
MAV_TYPE_VTOL_FIXEDROTOR = 22

MAV_AUTOPILOT_GENERIC = 0
MAV_AUTOPILOT_PX4 = 12

# MAV_FRAME values (MAVLink common): cruise and loiter items are AMSL (GLOBAL, 0), takeoff
# and land relative to home (GLOBAL_RELATIVE_ALT, 3), DO items the mission frame (2).
MAV_FRAME_GLOBAL = 0
MAV_FRAME_MISSION = 2
MAV_FRAME_GLOBAL_RELATIVE_ALT = 3

CAMERA_KEYWORDS = ("cam_on", "cam_off")
# The items with no position: the camera toggles and, since F-2, a multirotor's speed item.
DO_KEYWORDS = CAMERA_KEYWORDS + ("speed",)

REPO_ROOT = Path(__file__).parent.parent


def _reference_plan(filename):
    with open(REPO_ROOT / filename, encoding="utf-8") as reference:
        return json.load(reference)


def _reference_item(reference_plan, command):
    # the first SimpleItem in a QGC export that carries this MAV_CMD
    return next(
        item for item in reference_plan["mission"]["items"]
        if item["type"] == "SimpleItem" and item["command"] == command
    )


def _default_plan():
    return P.plan_default_mission("t5_plan")


def _vehicle(vehicle_type, hover_speed_ms=0):
    # A QGC-flown PX4 vehicle under any MAVLink identity, with the retired S2's performance as
    # literals. Since F-2 a vehicle that orbits carries its orbit's radius (500 m here, the
    # S3's), and a multirotor its acceleration (3 m/s^2, PX4's MPC_ACC_HOR default) instead.
    multirotor = vehicle_type in (MAV_TYPE_QUADROTOR, MAV_TYPE_HEXAROTOR)
    return OBJ.Vehicle(90, 15, 3.35, 1.80, 57, 10, 12, 18, vehicle_type, MAV_AUTOPILOT_PX4,
                       hover_speed_ms=hover_speed_ms,
                       climb_orbit_radius_m=None if multirotor else 500,
                       horizontal_acceleration_ms2=3 if multirotor else None)


def _plan_built_with(aircraft=None, mission_request=None):
    # The default mission with the aircraft or the mission request swapped out, through the
    # same build_candidate_plan the entry point uses. The budget is the aircraft's own.
    sun_state, default_request, weather_state, sun_az = P._build_dated_objects(
        P.DEFAULT_MISSION_DATETIME
    )
    aircraft = aircraft or P._BlackSwift_S3
    return P.build_candidate_plan(
        mission_aircraft=aircraft,
        mission_aircraft_endurance_m=A.max_planned_distance_m(
            aircraft, CONST.RTH_SEED_RESERVE_FRACTION
        ),
        payload=P._Calypso_payload,
        mission_request=mission_request or default_request,
        mission_weather=weather_state,
        mission_azimuth=sun_az,
        mission_sun_state=sun_state,
        candidate_name="t5_variant"
    )


def _boat_plan():
    # Launch and land on the same boat, ~2 km north of M1: the Tier 3 boat geometry. The deck
    # sits at Terrace Point's 16 m, as the Tier 3 pads do, so only the place differs.
    boat = OBJ.Site(None, CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG, 16.0)
    boat_request = OBJ.MissionRequest(
        mission_name="boat launch",
        launch_site=boat,
        land_site=boat,
        centre_site=P._BUILT_IN_SITES["m1"],
        altitude_m=CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        valid_time=P.DEFAULT_MISSION_DATETIME,
        design_wind_aloft_ms=CONST.DEFAULT_DESIGN_WIND_ALOFT_ms,
        require_m1_overflight=True,
        notes="boat launch",
    )
    return _plan_built_with(mission_request=boat_request)


def _settings_values(values):
    # A plan made from settings, as the entry point makes it, for the built-in PX4 profiles.
    import settings as S

    return P.plan_mission(S.resolve(values, {setting.key: None for setting in S.SETTINGS}))


# A boat 2 km north of M1 on a 2 m deck: a hexacopter can't reach M1 from Terrace Point.
BOAT_DECK = "36.768,-122.02,2"


def _hexacopter_plan():
    # The provisional PX4 hexacopter, launched from and landing on the boat (F-2).
    return _settings_values({"aircraft": "px4_hexacopter_provisional", "launch": BOAT_DECK})


def _px4_vtol_plan():
    # The provisional PX4 VTOL from Terrace Point (F-2).
    return _settings_values({"aircraft": "px4_vtol_provisional"})


def _fixed_wing_plan():
    # The default mission flown by a PX4 fixed wing, the vehicle class QGC's exports were
    # made for. The default aircraft, the S3, is a VTOL.
    return _plan_built_with(aircraft=_vehicle(MAV_TYPE_FIXED_WING))


def _serialized(plan):
    # (neutral items, QGC document). Items and document items share an order, so zipping
    # them pairs each QGC item with the neutral item it was built from.
    items = OUT._plan_items(plan)
    return items, OUT._serialize_qgc(plan, items)


def _numbers_in(node):
    # every int/float anywhere in a JSON document; bools and nulls are not numbers here
    if isinstance(node, dict):
        for value in node.values():
            yield from _numbers_in(value)
    elif isinstance(node, list):
        for value in node:
            yield from _numbers_in(value)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        yield node


def _reject_non_json(token):
    raise ValueError(f"{token} is not valid JSON")


def _camera_item_shape(qgc_item):
    # a camera item minus its position in the file and its trigger distance
    return {
        key: (value[1:] if key == "params" else value)
        for key, value in qgc_item.items() if key != "doJumpId"
    }


def test_plan_aircraft_is_a_vehicle():
    # The writer branches on four Vehicle fields. J-2 built the class and it went unused for
    # three steps, because no test looked. This one looks.
    aircraft = _default_plan().aircraft
    assert isinstance(aircraft, OBJ.Vehicle)

    # Since K-3 the default aircraft is the S3: a tilt-rotor VTOL on generic firmware,
    # built with the facts K-2 added. BlackSwift's figure: it captures waypoints 126 m early.
    assert aircraft.vehicle_type == MAV_TYPE_VTOL_TILTROTOR
    assert aircraft.firmware_type == MAV_AUTOPILOT_GENERIC
    assert aircraft.is_VTOL
    assert aircraft.hover_speed_ms > 0
    assert aircraft.transition_height_agl_m is not None
    assert A.waypoint_capture_distance_m(aircraft) == pytest.approx(126)


def test_item_count_and_order():
    # A waypoint becomes one item, except collect_start and collect_stop, which each add a
    # camera item. Since F-2 the waypoints carry the phases: the S3, a VTOL, flies takeoff,
    # loiter-to-altitude, 5N grid navs, a top of descent and a low waypoint (both navs) and
    # land, so 7N + 2 + the loiter + its homeward navs. Asserted in N, never as a count, so
    # a grid-size change passes straight through.
    plan = _default_plan()
    items, doc = _serialized(plan)
    qgc_items = doc["mission"]["items"]
    n = plan.total_lines
    assert n is not None
    homeward_navs = sum(wp is not None for wp in (plan.top_of_descent_waypoint, plan.low_waypoint))
    assert homeward_navs == 2

    assert len(items) == len(qgc_items) == len(plan.waypoints) + 2 * n
    assert len(plan.waypoints) == CONST.V1_POINTS_PER_LINE * n + 3 + homeward_navs

    keywords = [item["Keyword"] for item in items]
    assert keywords.count("nav") == CONST.V1_POINTS_PER_LINE * n + homeward_navs
    assert keywords.count("cam_on") == keywords.count("cam_off") == n
    assert keywords[:2] == ["takeoff", "loiter_to_alt"]
    assert keywords.count("takeoff") == keywords.count("loiter_to_alt") == 1
    assert keywords[-3:] == ["nav", "nav", "land"] and keywords.count("land") == 1


def test_do_jump_ids_are_contiguous_from_one():
    # doJumpId is position in THIS file, assigned while serializing. It must never be taken
    # from waypoint_ID, which stops lining up after the first camera item.
    _, doc = _serialized(_default_plan())
    jump_ids = [item["doJumpId"] for item in doc["mission"]["items"]]
    assert jump_ids == list(range(1, len(jump_ids) + 1))


def test_commands_follow_the_mavlink_spec():
    # A misplaced bracket in the _QGC_COMMAND lookup once crashed on the first item; a wrong
    # integer in the QGC constants would write silently. Both fail here. A fixed wing's
    # takeoff and land; the VTOL column is pinned in test_vtol_uses_the_vtol_commands.
    expected = {
        "takeoff": MAV_CMD_NAV_TAKEOFF,
        "loiter_to_alt": MAV_CMD_NAV_LOITER_TO_ALT,
        "nav": MAV_CMD_NAV_WAYPOINT,
        "cam_on": MAV_CMD_DO_SET_CAM_TRIGG_DIST,
        "cam_off": MAV_CMD_DO_SET_CAM_TRIGG_DIST,
        "land": MAV_CMD_NAV_LAND,
    }
    items, doc = _serialized(_fixed_wing_plan())
    for item, qgc_item in zip(items, doc["mission"]["items"]):
        assert qgc_item["command"] == expected[item["Keyword"]]


def test_frames_match_qgcs_own_exports():
    # The J-5 audit found _QGC_ALT_FRAME's AMSL and MISSION rows swapped: every cruise
    # waypoint in the mission frame, and the file still wrote without an error. The expected
    # frame and AltitudeMode for each class of item come from QGC's own files.
    exp2 = _reference_plan("exp2.plan")
    takeoff_ref = _reference_item(exp2, MAV_CMD_NAV_TAKEOFF)
    cruise_ref = _reference_item(exp2, MAV_CMD_NAV_WAYPOINT)
    do_ref = _reference_item(_reference_plan("exp..plan"), MAV_CMD_DO_CHANGE_SPEED)

    # exp2.plan lands with a fwLandingPattern rather than a NAV_LAND. Its altitudes are
    # relative, which is why our NAV_LAND shares the takeoff's relative frame.
    landing_pattern = next(
        item for item in exp2["mission"]["items"]
        if item.get("complexItemType") == "fwLandingPattern"
    )
    assert landing_pattern["altitudesAreRelative"] is True

    relative = (takeoff_ref["frame"], takeoff_ref["AltitudeMode"])
    expected = {
        "takeoff": relative,
        "land": relative,
        "nav": (cruise_ref["frame"], cruise_ref["AltitudeMode"]),
        # The loiter climbs to cruise altitude, so it shares the cruise frame (F-2).
        "loiter_to_alt": (cruise_ref["frame"], cruise_ref["AltitudeMode"]),
        "cam_on": (do_ref["frame"], None),
        "cam_off": (do_ref["frame"], None),
        "speed": (do_ref["frame"], None),
    }
    for plan in (_default_plan(), _hexacopter_plan()):
        items, doc = _serialized(plan)
        for item, qgc_item in zip(items, doc["mission"]["items"]):
            assert (qgc_item["frame"], qgc_item.get("AltitudeMode")) == expected[item["Keyword"]]


def test_key_sets_match_qgcs_own_exports():
    # Top-level, header and positional-item keys as exp2.plan writes them. Camera items are
    # DO items, so their keys come from exp..plan's DO_CHANGE_SPEED, which carries none of
    # the three altitude keys.
    exp2 = _reference_plan("exp2.plan")
    cruise_ref = _reference_item(exp2, MAV_CMD_NAV_WAYPOINT)
    do_ref = _reference_item(_reference_plan("exp..plan"), MAV_CMD_DO_CHANGE_SPEED)

    for plan in (_default_plan(), _hexacopter_plan()):
        items, doc = _serialized(plan)
        assert set(doc) == set(exp2)
        assert set(doc["mission"]) == set(exp2["mission"])

        for item, qgc_item in zip(items, doc["mission"]["items"]):
            reference = do_ref if item["Keyword"] in DO_KEYWORDS else cruise_ref
            assert set(qgc_item) == set(reference)


def test_nulls_match_qgcs_own_export():
    # QGC writes AMSLAltAboveTerrain as null (no terrain data) and cruise yaw as null (no
    # commanded nose direction). A number in either would be a fabricated altitude or a
    # commanded yaw.
    cruise_ref = _reference_item(_reference_plan("exp2.plan"), MAV_CMD_NAV_WAYPOINT)
    assert cruise_ref["AMSLAltAboveTerrain"] is None
    assert cruise_ref["params"][3] is None

    items, doc = _serialized(_default_plan())
    for item, qgc_item in zip(items, doc["mission"]["items"]):
        if item["Keyword"] in DO_KEYWORDS:
            continue
        assert qgc_item["AMSLAltAboveTerrain"] is None
        if item["Keyword"] == "nav":
            assert qgc_item["params"][3] is None


def test_header_matches_the_vehicle_and_qgcs_export():
    # The vehicle fields come from the plan's own Vehicle. The fixed fields are what QGC
    # writes, including globalPlanAltitudeMode 0 (mixed), because takeoff and land are
    # relative while cruise is AMSL.
    exp2 = _reference_plan("exp2.plan")
    plan = _default_plan()
    aircraft = plan.aircraft
    assert isinstance(aircraft, OBJ.Vehicle)

    _, doc = _serialized(plan)
    mission = doc["mission"]
    assert mission["vehicleType"] == aircraft.vehicle_type
    assert mission["firmwareType"] == aircraft.firmware_type
    assert mission["cruiseSpeed"] == aircraft.vehicle_cruise_speed
    assert mission["hoverSpeed"] == aircraft.hover_speed_ms

    assert mission["globalPlanAltitudeMode"] == exp2["mission"]["globalPlanAltitudeMode"]
    assert mission["version"] == exp2["mission"]["version"]
    for key in ("fileType", "groundStation", "version", "geoFence", "rallyPoints"):
        assert doc[key] == exp2[key]


def test_camera_toggles_pair_and_follow_their_nav():
    # One on/off pair per science line, alternating, starting on and ending off, so the file
    # never ends still triggering. Each camera item sits directly after the nav item of the
    # waypoint that caused it.
    plan = _default_plan()
    items, _ = _serialized(plan)
    keywords = [item["Keyword"] for item in items]

    assert plan.science_lines is not None
    assert [k for k in keywords if k in CAMERA_KEYWORDS] == ["cam_on", "cam_off"] * plan.science_lines

    caused_by = {
        "cam_on": CONST.WAYPOINT_ACTION_COLLECT_START,
        "cam_off": CONST.WAYPOINT_ACTION_COLLECT_STOP,
    }
    for index, item in enumerate(items):
        if item["Keyword"] in CAMERA_KEYWORDS:
            previous = items[index - 1]
            assert previous["Keyword"] == "nav"
            assert previous["Source_Action"] == item["Source_Action"] == caused_by[item["Keyword"]]


def test_trigger_distance_comes_from_the_plan():
    # Pins the metrics path end to end (geo -> metrics -> plan -> file). The distance is the
    # plan's live value, not the 280.74 snapshot in constants.py. Distance 0 is what stops
    # triggering in MAVLink.
    plan = _default_plan()
    assert plan.camera_trigger_distance_m is not None
    assert plan.camera_trigger_distance_m > 0

    items, doc = _serialized(plan)
    for item, qgc_item in zip(items, doc["mission"]["items"]):
        if item["Keyword"] == "cam_on":
            assert qgc_item["params"][0] == plan.camera_trigger_distance_m
        elif item["Keyword"] == "cam_off":
            assert qgc_item["params"][0] == 0


def test_camera_items_match_qgcs_round_trip():
    # roundtrip_qgc.plan is our default plan after QGC loaded and saved it (2026-09-30), and
    # the first file in which QGC itself wrote DO_SET_CAM_TRIGG_DIST items. QGC folds each
    # camera item into the waypoint before it and writes it back from its own template, so
    # its version is what QGC would upload. The round trip changed exactly one thing:
    # params[2], "trigger once immediately", went from 0 to 1 on every stop item. Ours must
    # now match QGC's field for field, apart from the jump id and the trigger distance (the
    # plan's own, pinned above). Checked on the shore and boat plans, so it holds for two N.
    round_trip = _reference_plan("roundtrip_qgc.plan")
    qgc_camera = [
        item for item in round_trip["mission"]["items"]
        if item["command"] == MAV_CMD_DO_SET_CAM_TRIGG_DIST
    ]
    # A distance of 0 stops triggering, which is what tells QGC's stop items from its start
    # items. Every item of a kind must be alike, so each kind has one template.
    templates = {
        "cam_on": [_camera_item_shape(item) for item in qgc_camera if item["params"][0] > 0],
        "cam_off": [_camera_item_shape(item) for item in qgc_camera if item["params"][0] == 0],
    }
    for shapes in templates.values():
        assert shapes and all(shape == shapes[0] for shape in shapes)

    for plan in (_default_plan(), _boat_plan()):
        items, doc = _serialized(plan)
        for item, qgc_item in zip(items, doc["mission"]["items"]):
            if item["Keyword"] in CAMERA_KEYWORDS:
                assert _camera_item_shape(qgc_item) == templates[item["Keyword"]][0]


def test_summary_carries_the_rpic_note(capsys):
    # Every stop item fires one final frame (pinned just above). Nobody has yet checked that
    # frame's glint, or the aircraft's attitude as it leaves the line for the turn, so the
    # RPIC is told to disregard it on every run. The summary is the only RPIC-facing text the
    # engine writes today; the pilot-notes document will owe the same note.
    flight_plan_maker._print_summary(
        _default_plan(), "t5.kml", "t5.png", "t5.plan", P.DEFAULT_MISSION_DATETIME
    )
    assert CONST.RPIC_NOTE_FINAL_FRAME in capsys.readouterr().out


def test_summary_reports_the_design_wind_beside_the_forecast(capsys, monkeypatch):
    # The summary shows the design wind the plan was sized for and the inset it gave, with
    # the forecast beside them, reported only. The forecast is printed at the 10 m NWS gives
    # it, never scaled to flight altitude: over M1 the 1/7 law overstates the wind aloft.
    import weather
    forecast = OBJ.Weather(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, P.DEFAULT_MISSION_DATETIME,
        42, 7.0, 300, 9.0, 9000, "overcast", wind_is_measured=True,
        source=CONST.WEATHER_SOURCE_NWS,
    )
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: forecast)

    plan = P.plan_default_mission("t5_wind", design_wind_aloft_ms=12)
    assert plan.collection_inset_m is not None

    # sized for the design wind, never the forecast (constraint 4), with the S3's own early
    # camera start, its capture distance
    capture_m = A.waypoint_capture_distance_m(plan.aircraft)
    assert capture_m is not None
    assert plan.collection_inset_m == pytest.approx(
        A.rollout_inset_m(plan.aircraft, 12, camera_early_start_m=capture_m)
    )

    flight_plan_maker._print_summary(plan, "t5.kml", "t5.png", "t5.plan", P.DEFAULT_MISSION_DATETIME)
    out = capsys.readouterr().out
    assert "12.0 m/s at flight altitude" in out
    assert f"Collection Inset: {round(plan.collection_inset_m, 2)} m" in out
    assert "7.0 m/s from 300 deg at 10 m" in out

    # with no forecast for the date, the summary says so rather than showing a calm wind
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: None)
    flight_plan_maker._print_summary(
        _default_plan(), "t5.kml", "t5.png", "t5.plan", P.DEFAULT_MISSION_DATETIME
    )
    assert "Forecast Wind: none" in capsys.readouterr().out


"""
============================================================================
==            Pilot notes and the phases in the summary (K-6)              ==
============================================================================
"""


def _forecast(sustained_ms, gust_ms, stale_fields=None):
    # A live NWS forecast for the default mission. A wind field weather.py could not fill is
    # in stale_fields, and the wind counts as measured only when speed and direction both are.
    stale = set(stale_fields or ())
    return OBJ.Weather(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, P.DEFAULT_MISSION_DATETIME,
        42, sustained_ms, 300, gust_ms, 9000, "overcast",
        wind_is_measured=not ({"windSpeed", "windDirection"} & stale),
        stale_fields=stale, source=CONST.WEATHER_SOURCE_NWS,
    )


def _notes_for(monkeypatch, forecast, design_wind_ms=CONST.DEFAULT_DESIGN_WIND_ALOFT_ms):
    # The default mission's pilot notes with the weather leaf answering `forecast` (None is
    # the leaf's "no forecast", which sends the planner to its clear-sky stub).
    import weather
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: forecast)
    return P.plan_default_mission("t5_notes", design_wind_aloft_ms=design_wind_ms).pilot_notes


def _notes_saying(notes, *phrases):
    return [note for note in notes if all(phrase in note for phrase in phrases)]


def test_pilot_notes_flag_a_wind_above_the_rating(monkeypatch):
    # A wind above the plan's own aircraft's wind rating gets a note, never a rejection
    # (constraint 4). The forecast is compared at the 10 m NWS gives it, unscaled, and the
    # design wind as the RPIC typed it. At the rating is not above it.
    rating = P._BlackSwift_S3.vehicle_wind_rating

    notes = _notes_for(monkeypatch, _forecast(rating, rating), design_wind_ms=rating)
    assert not _notes_saying(notes, "exceeds")

    notes = _notes_for(monkeypatch, _forecast(rating + 1, rating + 2))
    assert _notes_saying(notes, "forecast wind at 10 m", f"{rating + 1:.1f} m/s gusting {rating + 2:.1f} m/s", "exceeds")
    assert not _notes_saying(notes, "design wind")

    # a gust alone is enough
    notes = _notes_for(monkeypatch, _forecast(rating - 5, rating + 1))
    assert _notes_saying(notes, "forecast wind at 10 m", f"gusting {rating + 1:.1f} m/s", "exceeds")

    notes = _notes_for(monkeypatch, _forecast(1, 2), design_wind_ms=rating + 1)
    assert _notes_saying(notes, "design wind", f"{rating + 1:.1f} m/s", "exceeds")
    assert not _notes_saying(notes, "forecast wind")


def test_pilot_notes_use_the_plans_own_wind_rating(monkeypatch):
    # The rating is the plan's own aircraft's, never the default aircraft's. A 12 m/s
    # forecast is inside the S3's rating and above this vehicle's 10 m/s one.
    assert not _notes_saying(_notes_for(monkeypatch, _forecast(12, 12)), "exceeds")

    lower_rated = OBJ.Vehicle(90, 10, 3.35, 1.80, 57, 10, 12, 18, MAV_TYPE_FIXED_WING,
                              MAV_AUTOPILOT_PX4, climb_orbit_radius_m=500)
    notes = _plan_built_with(aircraft=lower_rated).pilot_notes
    assert _notes_saying(notes, "forecast wind at 10 m", "10.0 m/s wind rating", "exceeds")


def test_pilot_notes_never_compare_a_default_with_the_rating(monkeypatch):
    # weather.py fills a field NWS has no forecast for with a default, and a defaulted wind
    # reads as calm. So a default is never compared with the rating, and when the sustained
    # wind is one, the note says the wind went unchecked.
    rating = P._BlackSwift_S3.vehicle_wind_rating

    notes = _notes_for(monkeypatch, _forecast(rating - 5, rating + 10, stale_fields={"windGust"}))
    assert not _notes_saying(notes, "exceeds")
    assert _notes_saying(notes, "for wind gust,", "Check it")
    assert not _notes_saying(notes, "has not been checked")

    notes = _notes_for(
        monkeypatch, _forecast(rating + 10, rating - 5, stale_fields={"windSpeed", "windDirection"})
    )
    assert not _notes_saying(notes, "exceeds")
    assert _notes_saying(notes, "for wind speed and wind direction,", "Check them", "has not been checked")

    # no forecast at all: the stub's calm wind is never compared either
    notes = _notes_for(monkeypatch, None)
    assert _notes_saying(notes, "No live NWS forecast", "has not been checked")
    assert not _notes_saying(notes, "exceeds")


def test_pilot_notes_say_when_the_weather_is_not_a_forecast(monkeypatch):
    # A full forecast raises no weather note. Visibility past NWS's short coverage, the
    # everyday case for a plan more than a day out, is named.
    notes = _notes_for(monkeypatch, _forecast(3, 5))
    assert not _notes_saying(notes, "NWS")

    notes = _notes_for(monkeypatch, _forecast(3, 5, stale_fields={"visibility"}))
    assert _notes_saying(notes, "for visibility,", "Check it")
    assert not _notes_saying(notes, "has not been checked")


def test_summary_prints_the_phases_and_every_pilot_note(capsys, monkeypatch):
    # Every note the planner attached reaches the summary, most urgent first, with the
    # final-frame note last. The summary shows the climb orbit and the phase times that the
    # transit time includes.
    rating = P._BlackSwift_S3.vehicle_wind_rating
    import weather
    monkeypatch.setattr(
        weather, "get_weather",
        lambda lat, lon, when: _forecast(rating + 1, rating + 2, stale_fields={"visibility"}),
    )
    plan = P.plan_default_mission("t5_summary", design_wind_aloft_ms=rating + 1)

    notes = plan.pilot_notes
    order = [
        _notes_saying(notes, "design wind")[0],
        _notes_saying(notes, "forecast wind")[0],
        _notes_saying(notes, "for visibility,")[0],
        _notes_saying(notes, "hand-off")[0],
        CONST.RPIC_NOTE_FINAL_FRAME,
    ]
    assert list(notes) == order

    flight_plan_maker._print_summary(plan, "t5.kml", "t5.png", "t5.plan", P.DEFAULT_MISSION_DATETIME)
    out = capsys.readouterr().out
    for note in notes:
        assert f"RPIC NOTE: {note}" in out

    assert plan.climb_duration_min is not None
    assert plan.descent_overrun_min is not None
    assert plan.handoff_reserve_min is not None
    assert f"climb {plan.climb_duration_min:.2f} min" in out
    assert f"descent overrun {plan.descent_overrun_min:.2f} min" in out
    assert f"hand-offs {plan.handoff_reserve_min:.2f} min" in out

    climb_wp = plan.climb_waypoint
    assert climb_wp is not None
    assert f"{plan.climb_orbit_radius_m:g} m radius around {climb_wp.latitude:.5f}, {climb_wp.longitude:.5f}" in out
    assert plan.transition_height_agl_m is not None
    assert f"from its {plan.transition_height_agl_m:g} m transition above home to" in out

    # a vehicle that never transitions climbs from the pad
    flight_plan_maker._print_summary(
        _fixed_wing_plan(), "t5.kml", "t5.png", "t5.plan", P.DEFAULT_MISSION_DATETIME
    )
    assert "from the pad to" in capsys.readouterr().out


def test_positions_come_from_the_waypoints():
    # Every coordinate reaches the file from the waypoint it describes, in flight order, and
    # the display altitude agrees with the uploaded one (params[6]).
    plan = _default_plan()
    _, doc = _serialized(plan)
    positional = [
        qgc_item for qgc_item in doc["mission"]["items"]
        if qgc_item["command"] != MAV_CMD_DO_SET_CAM_TRIGG_DIST
    ]

    assert len(positional) == len(plan.waypoints)
    for waypoint, qgc_item in zip(plan.waypoints, positional):
        assert qgc_item["params"][4:6] == [waypoint.latitude, waypoint.longitude]
        assert qgc_item["Altitude"] == qgc_item["params"][6]


def test_altitudes_by_class():
    # Cruise flies the plan's own altitude, AMSL. Takeoff and land are relative to home: the
    # land altitude must be 0 (anything else lands above or below the pad), and the
    # climb-out must sit above the pad and below the cruise altitude. Both takeoff branches:
    # the default S3 transitions, and a fixed wing climbs out. Since F-2 the low waypoint is
    # the one nav item below cruise: 10 m above the land site (the user's Q6), AMSL.
    for plan in (_default_plan(), _fixed_wing_plan()):
        cruise_altitude_m = plan.mission_request.altitude
        items, doc = _serialized(plan)
        by_action = {}
        for item, qgc_item in zip(items, doc["mission"]["items"]):
            if item["Keyword"] == "nav":
                by_action.setdefault(item["Source_Action"], []).append(qgc_item)
            else:
                by_action.setdefault(item["Keyword"], []).append(qgc_item)

        low = by_action.pop(CONST.WAYPOINT_ACTION_LOW_APPROACH, [])
        assert all(qgc_item["Altitude"] == cruise_altitude_m for action, qgc_items in by_action.items()
                   if action not in ("takeoff", "land") for qgc_item in qgc_items if "Altitude" in qgc_item)
        assert by_action["land"][0]["Altitude"] == 0
        assert 0 < by_action["takeoff"][0]["Altitude"] < cruise_altitude_m
        if low:
            assert low[0]["Altitude"] == plan.mission_request.land_site.elevation_m + 10
            assert low[0]["frame"] == MAV_FRAME_GLOBAL

    # A multirotor climbs straight up to the mission altitude, given above home (F-2).
    hexacopter = _hexacopter_plan()
    _, doc = _serialized(hexacopter)
    takeoff = doc["mission"]["items"][0]
    assert takeoff["command"] == MAV_CMD_NAV_TAKEOFF and takeoff["frame"] == MAV_FRAME_GLOBAL_RELATIVE_ALT
    assert takeoff["Altitude"] == hexacopter.mission_request.altitude - 2

    # A fixed wing climbs out to the height QGC kept when it loaded and saved our S2 plan.
    _, doc = _serialized(_fixed_wing_plan())
    round_trip_takeoff = _reference_item(_reference_plan("roundtrip_qgc.plan"), MAV_CMD_NAV_TAKEOFF)
    assert doc["mission"]["items"][0]["Altitude"] == round_trip_takeoff["Altitude"]


def test_bearings_are_not_serialized():
    # J-4.5's bearings are reporting-only. In the file, a heading would be a commanded yaw,
    # which the null-yaw decision rules out. Neither bearing may appear as any number.
    plan = _default_plan()
    departure = plan.departure_bearing_deg
    approach = plan.approach_bearing_deg
    assert departure is not None and approach is not None

    _, doc = _serialized(plan)
    numbers = list(_numbers_in(doc))
    for bearing in (departure, approach):
        assert not any(math.isclose(number, bearing, abs_tol=1e-6) for number in numbers)


def test_no_engine_fields_reach_the_file():
    # Every QGC item is built field by field. A lazy dict(item) spread would carry our
    # provenance field and the neutral keys into a file QGC has to parse.
    _, doc = _serialized(_default_plan())
    text = json.dumps(doc)
    for key in ("Source_Action", "Keyword", "Alt_Frame_Ref", "Altitude_m", "Trigger_Distance_m"):
        assert f'"{key}"' not in text


def test_neutral_items_are_read_only_and_distinct():
    # _plan_items builds a fresh list of fresh dicts on every call, and serializing never
    # modifies it. The distinct-objects check is the one that would have caught the
    # aliasing defect where 47 waypoint slots shared 20 dicts.
    plan = _default_plan()
    items = OUT._plan_items(plan)
    snapshot = copy.deepcopy(items)

    OUT._serialize_qgc(plan, items)

    assert items == snapshot
    assert len({id(item) for item in items}) == len(items)
    assert OUT._plan_items(plan) == snapshot


def test_home_is_the_launch_site():
    # Home is wherever THIS plan launches, at its own height above sea level (F-1, WP-7):
    # Terrace Point's 16 m from the shore, a 2 m deck from a boat. Asserted on a boat launch as
    # well as the shore, because a hardcoded site passes on the shore plan alone. Since F-2 a
    # VTOL's takeoff item sits 300 m out toward the climb point, so home is never read from it;
    # a fixed wing's takeoff item stays on home.
    deck = OBJ.Site(None, CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG, 2.0)
    boat = _plan_built_with(mission_request=OBJ.MissionRequest(
        "boat launch", deck, deck, P._BUILT_IN_SITES["m1"], CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        P.DEFAULT_MISSION_DATETIME, CONST.DEFAULT_DESIGN_WIND_ALOFT_ms,
    ))

    homes = []
    for plan in (_default_plan(), boat):
        _, doc = _serialized(plan)
        home = doc["mission"]["plannedHomePosition"]
        takeoff = doc["mission"]["items"][0]
        launch = plan.mission_request.launch_site

        assert home == [launch.latitude, launch.longitude, launch.elevation_m]
        # The S3's takeoff item: 300 m from home (QGC's default transition distance), on the
        # bearing to the climb point. The literal is the 2026-11-06 decision.
        takeoff_point = Point(takeoff["params"][5], takeoff["params"][4])
        home_point = Point(home[1], home[0])
        assert G.distance_between(home_point, takeoff_point) == pytest.approx(300, abs=1e-6)
        assert G.bearing_between(home_point, takeoff_point) == pytest.approx(
            G.bearing_between(home_point, plan.climb_waypoint), abs=1e-6
        )
        homes.append(home)

    # A fixed wing and a multirotor take off from home itself.
    for plan in (_fixed_wing_plan(), _hexacopter_plan()):
        _, doc = _serialized(plan)
        assert doc["mission"]["items"][0]["params"][4:6] == doc["mission"]["plannedHomePosition"][:2]

    shore_home, boat_home = homes
    assert shore_home == [36.94840, -122.06538, 16]
    assert boat_home[:2] != shore_home[:2] and boat_home[2] == 2.0


def test_vtol_uses_the_vtol_commands():
    # The takeoff and land columns switch on is_VTOL; cruise and camera items do not change.
    # Checked on a fixed-rotor VTOL and on the default S3, a tilt-rotor.
    fixed_rotor = _plan_built_with(aircraft=_vehicle(MAV_TYPE_VTOL_FIXEDROTOR, hover_speed_ms=5))
    for plan in (fixed_rotor, _default_plan()):
        items, doc = _serialized(plan)
        commands = {}
        for item, qgc_item in zip(items, doc["mission"]["items"]):
            commands.setdefault(item["Keyword"], set()).add(qgc_item["command"])

        assert commands["takeoff"] == {MAV_CMD_NAV_VTOL_TAKEOFF}
        assert commands["loiter_to_alt"] == {MAV_CMD_NAV_LOITER_TO_ALT}
        assert commands["land"] == {MAV_CMD_NAV_VTOL_LAND}
        assert commands["nav"] == {MAV_CMD_NAV_WAYPOINT}
        assert commands["cam_on"] == commands["cam_off"] == {MAV_CMD_DO_SET_CAM_TRIGG_DIST}


def test_vtol_takeoff_climbs_to_the_transition_height():
    # A VTOL climbs vertically to its takeoff altitude and transitions there. Since
    # 2026-10-27 that is 10 m above home for every VTOL, the low end of BlackSwift's
    # best-efficiency band: on the S3, which carries it, and on a VTOL that carries none and
    # takes the standard.
    fixed_rotor = _plan_built_with(aircraft=_vehicle(MAV_TYPE_VTOL_FIXEDROTOR, hover_speed_ms=5))
    for plan in (_default_plan(), fixed_rotor):
        _, doc = _serialized(plan)
        takeoff = doc["mission"]["items"][0]
        assert takeoff["command"] == MAV_CMD_NAV_VTOL_TAKEOFF
        assert takeoff["Altitude"] == takeoff["params"][6] == 10

    # A VTOL that carries its own transition height takes off to that, not to the standard.
    own_height = OBJ.Vehicle(90, 15, 3.35, 1.80, 57, 10, 12, 18, MAV_TYPE_VTOL_TILTROTOR,
                             MAV_AUTOPILOT_PX4, hover_speed_ms=5, transition_height_agl_m=15,
                             climb_orbit_radius_m=500)
    plan = _plan_built_with(aircraft=own_height)
    assert plan.transition_height_agl_m == 15
    _, doc = _serialized(plan)
    assert doc["mission"]["items"][0]["Altitude"] == 15

    # a fixed wing never transitions, and keeps its climb-out altitude
    assert _fixed_wing_plan().transition_height_agl_m is None


def test_multirotor_uses_standard_commands_and_its_hover_speed():
    # A multirotor takes off vertically but never transitions, so it is not a VTOL: plain
    # takeoff and land, and no loiter (it climbs straight up, F-2). Its hover speed reaches
    # the header, where a fixed wing's is 0.
    plan = _plan_built_with(aircraft=_vehicle(MAV_TYPE_QUADROTOR, hover_speed_ms=5))
    _, doc = _serialized(plan)
    mission = doc["mission"]

    assert mission["items"][0]["command"] == MAV_CMD_NAV_TAKEOFF
    assert mission["items"][-1]["command"] == MAV_CMD_NAV_LAND
    assert MAV_CMD_NAV_LOITER_TO_ALT not in {item["command"] for item in mission["items"]}
    assert mission["vehicleType"] == MAV_TYPE_QUADROTOR
    assert mission["hoverSpeed"] == 5

    _, fixed_wing_doc = _serialized(_fixed_wing_plan())
    assert fixed_wing_doc["mission"]["hoverSpeed"] == 0


def test_a_px4_vtol_flies_the_agreed_phase_items():
    # The 2026-11-06 design, with the user's 2026-12-10 answers: VTOL takeoff at the
    # transition height toward a point 300 m out, a loiter-to-altitude at the climb point
    # (heading required, the orbit's radius, exit on the tangent), the grid, a top of descent
    # and a low waypoint 10 m over the land site, then VTOL land on the pad.
    plan = _px4_vtol_plan()
    items, doc = _serialized(plan)
    qgc_items = doc["mission"]["items"]
    commands = [qgc_item["command"] for qgc_item in qgc_items]

    assert commands[:2] == [MAV_CMD_NAV_VTOL_TAKEOFF, MAV_CMD_NAV_LOITER_TO_ALT]
    assert commands[-3:] == [MAV_CMD_NAV_WAYPOINT, MAV_CMD_NAV_WAYPOINT, MAV_CMD_NAV_VTOL_LAND]
    assert [item["Source_Action"] for item in items[-3:-1]] == [
        CONST.WAYPOINT_ACTION_TOP_OF_DESCENT, CONST.WAYPOINT_ACTION_LOW_APPROACH,
    ]

    takeoff, loiter = qgc_items[0], qgc_items[1]
    assert plan.takeoff_waypoint is not None and plan.climb_waypoint is not None
    assert takeoff["frame"] == MAV_FRAME_GLOBAL_RELATIVE_ALT and takeoff["Altitude"] == 10
    assert takeoff["params"][4:6] == [plan.takeoff_waypoint.latitude, plan.takeoff_waypoint.longitude]

    climb = plan.climb_waypoint
    assert loiter["frame"] == MAV_FRAME_GLOBAL and loiter["AltitudeMode"] == 2
    assert loiter["params"] == [1, 80, 0, 1, climb.latitude, climb.longitude, plan.mission_request.altitude]
    assert loiter["Altitude"] == plan.mission_request.altitude

    low, land = qgc_items[-2], qgc_items[-1]
    assert low["Altitude"] == 16 + 10 and low["frame"] == MAV_FRAME_GLOBAL
    assert land["params"][4:6] == doc["mission"]["plannedHomePosition"][:2]

    # No speed item: a VTOL flies its own airspeed trim (only a multirotor gets one).
    assert MAV_CMD_DO_CHANGE_SPEED not in commands
    assert doc["mission"]["vehicleType"] == MAV_TYPE_VTOL_FIXEDROTOR
    assert doc["mission"]["firmwareType"] == MAV_AUTOPILOT_PX4


def test_a_hexacopter_flies_the_agreed_phase_items():
    # A multirotor climbs straight up over the pad to the mission altitude, then a speed
    # item sets its cruise (ground speed, throttle unchanged, as QGC writes it for a
    # multirotor), flies the grid, descends to a low waypoint 10 m over the land point, and
    # lands vertically. No loiter: it has no climb orbit.
    plan = _hexacopter_plan()
    items, doc = _serialized(plan)
    qgc_items = doc["mission"]["items"]
    commands = [qgc_item["command"] for qgc_item in qgc_items]
    home = doc["mission"]["plannedHomePosition"]

    assert commands[:2] == [MAV_CMD_NAV_TAKEOFF, MAV_CMD_DO_CHANGE_SPEED]
    assert commands[-1] == MAV_CMD_NAV_LAND
    assert MAV_CMD_NAV_LOITER_TO_ALT not in commands

    speed = qgc_items[1]
    assert speed["params"] == [1, 10, -1, 0, 0, 0, 0]
    assert speed["frame"] == MAV_FRAME_MISSION and "Altitude" not in speed

    takeoff = qgc_items[0]
    assert takeoff["params"][4:6] == home[:2]
    assert takeoff["Altitude"] == plan.mission_request.altitude - home[2]

    low = qgc_items[-2]
    assert items[-2]["Source_Action"] == CONST.WAYPOINT_ACTION_LOW_APPROACH
    assert low["params"][4:6] == home[:2] and low["Altitude"] == home[2] + 10

    mission = doc["mission"]
    assert (mission["vehicleType"], mission["firmwareType"]) == (MAV_TYPE_HEXAROTOR, MAV_AUTOPILOT_PX4)
    assert mission["cruiseSpeed"] == mission["hoverSpeed"] == 10


def test_every_vehicle_keeps_its_own_acceptance_radius():
    # The user's Q23 (2026-11-06), made in F-2: every nav item's acceptance radius (param2)
    # is 0, so each vehicle uses its own. The S2-era 28.5 m is gone.
    for plan in (_default_plan(), _px4_vtol_plan(), _hexacopter_plan(), _fixed_wing_plan()):
        _, doc = _serialized(plan)
        navs = [item for item in doc["mission"]["items"] if item["command"] == MAV_CMD_NAV_WAYPOINT]
        assert navs and all(item["params"][1] == 0 for item in navs)


def test_px4_plans_carry_their_pilot_notes():
    # A provisional profile says so first; a PX4 vehicle is told to set TRIG_MODE=4; only a
    # profile with hand-offs (the S3's two) gets the hand-off note (F-2).
    for plan in (_px4_vtol_plan(), _hexacopter_plan()):
        notes = plan.pilot_notes
        assert plan.profiles is not None
        assert notes[0] == CONST.PILOT_NOTE_PROVISIONAL_AIRCRAFT.format(name=plan.profiles["aircraft"]["name"])
        assert CONST.PILOT_NOTE_TRIG_MODE in notes and "TRIG_MODE=4" in CONST.PILOT_NOTE_TRIG_MODE
        assert not _notes_saying(notes, "hand-off")
        assert notes[-1] == CONST.RPIC_NOTE_FINAL_FRAME

    s3_notes = _default_plan().pilot_notes
    assert CONST.PILOT_NOTE_TRIG_MODE not in s3_notes
    assert not _notes_saying(s3_notes, "PROVISIONAL")
    assert CONST.PILOT_NOTE_HANDOFF.format(count=2, times="times", reserve_min=1) in s3_notes


def test_bad_input_fails_loudly():
    # Steps F and G will add item kinds. A forgotten branch must fail at plan time, not write
    # a null for QGC's parser to find.
    with pytest.raises(ValueError):
        OUT._qgc_params({"Keyword": "loiter"}, False)

    # A plan planner didn't build has no site waypoints to draw, and no settings to write.
    plan = _default_plan()
    bare = OBJ.CandidatePlan(
        "bare", plan.mission_request, plan.aircraft, plan.sun_state, plan.weather,
        plan.chosen_orientation, plan.sensor, plan.waypoints,
    )
    with pytest.raises(ValueError, match="site waypoints"):
        OUT._site_waypoints(bare)
    with pytest.raises(ValueError, match="settings"):
        OUT.resolved_settings(plan)


def test_written_file_is_the_serialized_document(tmp_path):
    # What reaches disk is exactly the document the tests above checked: valid JSON with no
    # NaN or Infinity, in QGC's own formatting (sorted keys, 4-space indent, final newline),
    # so a diff against a QGC re-export stays readable.
    plan = _default_plan()
    path = Path(OUT.write_qgc_plan(plan, str(tmp_path)))

    assert path.parent == tmp_path
    assert path.suffix == f".{CONST.EXTENSION_PLAN}"

    text = path.read_text(encoding="utf-8")
    on_disk = json.loads(text, parse_constant=_reject_non_json)

    assert on_disk == OUT._serialize_qgc(plan, OUT._plan_items(plan))
    assert text == json.dumps(on_disk, indent=4, sort_keys=True) + "\n"


"""
============================================================================
==     A run's files: one stamp, and the resolved settings (F-1, WP-7)     ==
============================================================================
"""


def _settings_plan(file_values=None):
    # A plan made from settings, the way the entry point will make it.
    import settings as S

    values = {"aircraft": "blackswift_s3", **(file_values or {})}
    return P.plan_mission(S.resolve(values, {setting.key: None for setting in S.SETTINGS}))


def test_a_runs_files_share_one_stamp(tmp_path):
    # Each writer takes the run's stamp, so a run's files never straddle a second, and the
    # settings file sits beside the flight files under the same name.
    plan = _settings_plan()
    stamp = OUT.run_stamp()
    paths = [
        OUT.write_kml(plan, str(tmp_path), stamp),
        OUT.write_png(plan, str(tmp_path), stamp),
        OUT.write_qgc_plan(plan, str(tmp_path), stamp),
        OUT.write_resolved_settings(plan, str(tmp_path), stamp),
        OUT.write_kmz(plan, str(tmp_path), stamp),
    ]
    names = [Path(path).name for path in paths]
    assert names == [f"{plan.name}_{stamp}.{extension}" for extension in ("kml", "png", "plan", "settings.json", "kmz")]
    assert all(Path(path).parent == tmp_path for path in paths)

    # The stamp is to the second, as the files have always been named.
    assert len(stamp) == len("20261209-120000") and stamp[8] == "-"
    assert stamp.replace("-", "").isdigit()


def test_the_settings_file_is_a_mission_file_that_remakes_the_plan(tmp_path):
    # The resolved settings read back through settings.read_mission_file to the same
    # settings, with the places as coordinates, and re-running them makes the same .plan.
    import profiles
    import settings as S

    boats = tmp_path / "boats.json"
    boats.write_text(json.dumps({"sites": [{"name": "rv_one", "lat": 36.768, "lon": -122.020, "elevation_m": 2}]}))
    given = {"name": "Dawn pass", "sites": [str(boats)], "launch": "rv_one", "land": "terrace_point",
             "design_wind_ms": 12, "date": "2026-02-15", "time": "08:30"}
    plan = _settings_plan(given)
    path = Path(OUT.write_resolved_settings(plan, str(tmp_path), OUT.run_stamp()))

    text = path.read_text(encoding="utf-8")
    assert text.endswith("\n")
    file_values = S.read_mission_file(path)

    # Every setting, in the listing's order, then the reserved block.
    assert list(file_values) == [setting.key for setting in S.SETTINGS] + ["resolved"]

    # The places are the coordinates the plan used, so no site file is needed any more.
    assert file_values["sites"] == []
    assert file_values["launch"] == "36.768,-122.02,2"
    assert file_values["land"] == "36.9484,-122.06538,16"
    assert file_values["centre"] == "36.75,-122.02,0"

    # Everything else is the setting's own value.
    settings = plan.settings
    assert settings is not None
    for key in ("name", "out_dir", "date", "time", "timezone", "aircraft", "design_wind_ms"):
        assert file_values[key] == settings.value(key)

    resolved = file_values["resolved"]
    assert resolved["engine_version"] == CONST.ENGINE_VERSION
    assert resolved["given"] == [setting.key for setting in S.SETTINGS if setting.key in given or setting.key == "aircraft"]
    assert resolved["places"] == {"launch": "rv_one", "land": "terrace_point", "centre": "m1"}
    # The aircraft by reference and hash: no profile numbers leave the machine.
    assert resolved["profiles"] == {"aircraft": profiles.load_aircraft("blackswift_s3")[1]}
    assert "cruise_speed_ms" not in text

    # Re-running the file makes the same plan, with no note, though the site file is gone.
    boats.unlink()
    rerun = P.plan_mission(S.resolve(file_values, {setting.key: None for setting in S.SETTINGS}))
    assert OUT._serialize_qgc(rerun, OUT._plan_items(rerun)) == OUT._serialize_qgc(plan, OUT._plan_items(plan))
    assert rerun.pilot_notes == plan.pilot_notes
    # and writes the same settings again, but for the given list: a re-run gives every key
    assert {k: v for k, v in OUT.resolved_settings(rerun).items() if k != "resolved"} == {
        k: v for k, v in file_values.items() if k != "resolved"
    }


def test_home_is_the_launch_not_the_land():
    # A boat launch that lands ashore, on a deck that isn't a whole number of metres: home is
    # the launch, at the deck's own height.
    deck = OBJ.Site(None, CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG, 2.5)
    plan = _plan_built_with(mission_request=OBJ.MissionRequest(
        "boat to shore", deck, P._BUILT_IN_SITES["terrace_point"], P._BUILT_IN_SITES["m1"],
        CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m, P.DEFAULT_MISSION_DATETIME, CONST.DEFAULT_DESIGN_WIND_ALOFT_ms,
    ))
    _, doc = _serialized(plan)
    assert doc["mission"]["plannedHomePosition"] == [deck.latitude, deck.longitude, 2.5]


def test_the_stamp_is_used_and_defaults_to_now(tmp_path):
    # A fixed stamp, never now, so a writer that ignored it would be caught.
    plan = _settings_plan()
    stamp = "20000101-000000"
    writers = (OUT.write_kml, OUT.write_png, OUT.write_qgc_plan, OUT.write_resolved_settings, OUT.write_kmz)
    names = [Path(write(plan, str(tmp_path / "given"), stamp)).name for write in writers]
    assert names == [f"{plan.name}_{stamp}.{ext}" for ext in ("kml", "png", "plan", "settings.json", "kmz")]

    # Without a stamp, each writer names its file by now, to the second; so does run_stamp.
    before = datetime.now().replace(microsecond=0)
    stamps = [OUT.run_stamp()]
    for write in writers:
        name = Path(write(plan, str(tmp_path / "now"))).name
        match = re.fullmatch(rf"{re.escape(plan.name)}_(\d{{8}}-\d{{6}})\..+", name)
        assert match, name
        stamps.append(match[1])
    after = datetime.now()
    assert all(before <= datetime.strptime(stamp_text, "%Y%m%d-%H%M%S") <= after for stamp_text in stamps)


def test_the_settings_file_text(tmp_path, monkeypatch):
    # Four-space indent, the listing's order, a final newline, and this engine's version.
    monkeypatch.setattr(CONST, "ENGINE_VERSION", "2.F-test")
    plan = _settings_plan()
    text = Path(OUT.write_resolved_settings(plan, str(tmp_path), "X")).read_text(encoding="utf-8")
    on_disk = json.loads(text, parse_constant=_reject_non_json)
    assert text == json.dumps(on_disk, indent=4) + "\n"
    assert on_disk["resolved"]["engine_version"] == "2.F-test"


def test_a_failed_write_leaves_no_file(tmp_path, monkeypatch):
    # The text is made before the file is opened, so a plan without settings, or a NaN,
    # leaves nothing behind.
    with pytest.raises(ValueError, match="settings"):
        OUT.write_resolved_settings(_default_plan(), str(tmp_path), "X")
    monkeypatch.setattr(OUT, "resolved_settings", lambda plan: {"design_wind_ms": float("nan")})
    with pytest.raises(ValueError):
        OUT.write_resolved_settings(_settings_plan(), str(tmp_path), "Y")
    monkeypatch.setattr(OUT, "_serialize_qgc", lambda plan, items: {"altitude": float("nan")})
    with pytest.raises(ValueError):
        OUT.write_qgc_plan(_default_plan(), str(tmp_path), "Z")
    assert list(tmp_path.iterdir()) == []


def test_a_rerun_writes_the_same_plan_file(tmp_path):
    # Byte for byte, not just equal values: a site file's 2 and a re-read 2.0 compare equal
    # in Python and write differently.
    import settings as S

    boats = tmp_path / "boats.json"
    boats.write_text(json.dumps({"sites": [{"name": "rv_one", "lat": 36.768, "lon": -122.020, "elevation_m": 2}]}))
    plan = _settings_plan({"sites": [str(boats)], "launch": "rv_one", "land": "terrace_point"})
    settings_path = OUT.write_resolved_settings(plan, str(tmp_path / "first"), "X")
    rerun = P.plan_mission(S.resolve(S.read_mission_file(settings_path), {s.key: None for s in S.SETTINGS}))
    first = Path(OUT.write_qgc_plan(plan, str(tmp_path / "first"), "X")).read_bytes()
    again = Path(OUT.write_qgc_plan(rerun, str(tmp_path / "again"), "X")).read_bytes()
    assert again == first


"""
============================================================================
==       The DJI WPML KMZ -- the route file for Pilot 2 / Cloud API        ==
============================================================================

The format facts these tests pin come from DJI's Cloud API WPML tutorial and its
Cloud-API-Doc repo, not from constants.py (the house rule): literals here check the
constants against the standard. Research and mapping decisions: the writer's own header
in outputs.py and claude_prompts/research-dji-wpml.md.
"""

# DJI's namespaces and member names, as literals: the www. forms every known-working
# route file uses (the research file records the non-www discrepancy).
KML_22 = "{http://www.opengis.net/kml/2.2}"
WPMZ = "{http://www.dji.com/wpmz/1.0.2}"
TEMPLATE_MEMBER = "wpmz/template.kml"
WAYLINES_MEMBER = "wpmz/waylines.wpml"

# The missionConfig elements DJI's waylines.wpml reference marks required.
REQUIRED_MISSION_ELEMENTS = (
    "flyToWaylineMode", "finishAction", "exitOnRCLost", "executeRCLostAction",
    "takeOffSecurityHeight", "globalTransitionalSpeed", "globalRTHHeight",
    "droneInfo", "payloadInfo",
)


def _kmz_members(plan):
    # {member name: parsed root} from the writer's own bytes, before any file exists.
    with zipfile.ZipFile(io.BytesIO(OUT._kmz_bytes(plan))) as kmz:
        return {name: ET.fromstring(kmz.read(name)) for name in kmz.namelist()}


def _wayline_placemarks(plan):
    # The execution file's Placemarks, in document order.
    root = _kmz_members(plan)[WAYLINES_MEMBER]
    return root.iter(f"{KML_22}Placemark")


def _wpml_text(element, path):
    # The text at a path inside an element. ET's find() answers None for a missing path
    # and .text is None for an empty element, so the helper fails the test loudly instead
    # of crashing on None -- a missing WPML element is exactly what these tests catch.
    node = element.find(path)
    assert node is not None, f"missing element: {path}"
    assert node.text is not None, f"empty element: {path}"
    return node.text


def _placemark_index(placemark):
    return int(_wpml_text(placemark, f"{WPMZ}index"))


def _placemark_coordinates(placemark):
    return _wpml_text(placemark, f"{KML_22}Point/{KML_22}coordinates")


def test_kmz_is_a_zip_with_the_two_required_members(tmp_path):
    # DJI: the archive's names are fixed or the file may fail to be read. Both members
    # parse as XML rooted at a KML 2.2 <kml>, and the file on disk is that same ZIP.
    plan = _default_plan()
    members = _kmz_members(plan)
    assert list(members) == [TEMPLATE_MEMBER, WAYLINES_MEMBER]
    for root in members.values():
        assert root.tag == f"{KML_22}kml"

    path = Path(OUT.write_kmz(plan, str(tmp_path), "X"))
    assert path.name == f"{plan.name}_X.kmz"
    assert zipfile.is_zipfile(path)
    with zipfile.ZipFile(path) as kmz:
        assert kmz.read(WAYLINES_MEMBER) == ET.tostring(
            members[WAYLINES_MEMBER], encoding="utf-8", xml_declaration=True)


def test_kmz_declares_djis_namespaces():
    # The www. forms, in both documents, as DJI's own files and Cloud-API-Doc write them.
    with zipfile.ZipFile(io.BytesIO(OUT._kmz_bytes(_default_plan()))) as kmz:
        for member in (TEMPLATE_MEMBER, WAYLINES_MEMBER):
            raw = kmz.read(member)
            assert b'xmlns="http://www.opengis.net/kml/2.2"' in raw
            assert b'xmlns:wpml="http://www.dji.com/wpmz/1.0.2"' in raw


def test_kmz_mission_config_carries_the_required_elements():
    # DJI's required mission parameters, and the contracts the research file records:
    # WGS84 positions, heights relative to the takeoff point, and the placeholder M3E
    # drone/payload enums (77/0 and 66) until the user names a real DJI airframe.
    plan = _default_plan()
    for root in _kmz_members(plan).values():
        config = root.find(f".//{WPMZ}missionConfig")
        assert config is not None
        for element in REQUIRED_MISSION_ELEMENTS:
            assert config.find(f"{WPMZ}{element}") is not None, element
        assert _wpml_text(config, f"{WPMZ}droneInfo/{WPMZ}droneEnumValue") == "77"
        assert _wpml_text(config, f"{WPMZ}payloadInfo/{WPMZ}payloadEnumValue") == "66"

        folder = root.find(f"{KML_22}Document/{KML_22}Folder")
        assert folder is not None
        assert _wpml_text(folder, f"{WPMZ}waylineCoordinateSysParam/{WPMZ}coordinateMode") == "WGS84"
        assert _wpml_text(folder, f"{WPMZ}waylineCoordinateSysParam/{WPMZ}heightMode") == "relativeToStartPoint"

    members = _kmz_members(plan)
    template_folder = members[TEMPLATE_MEMBER].find(f"{KML_22}Document/{KML_22}Folder")
    waylines_folder = members[WAYLINES_MEMBER].find(f"{KML_22}Document/{KML_22}Folder")
    assert template_folder is not None and waylines_folder is not None
    assert _wpml_text(template_folder, f"{WPMZ}templateType") == "waypoint"
    assert waylines_folder.find(f"{WPMZ}waylineId") is not None
    # The templateId links the two files and both start their wayline at 0.
    assert _wpml_text(template_folder, f"{WPMZ}templateId") == _wpml_text(waylines_folder, f"{WPMZ}templateId") == "0"


def test_kmz_has_one_placemark_per_position_item_in_flight_order():
    # The KMZ is the neutral item list's positional items and nothing else: the camera
    # items became actions instead (pinned below). Indices run from 0, monotonously, as
    # DJI requires, and every coordinate is its neutral item's, in order.
    # Since F-2 the loiter is a placemark too, and a multirotor's speed item writes nothing.
    for plan in (_default_plan(), _hexacopter_plan()):
        _check_kmz_placemarks(plan)


def _check_kmz_placemarks(plan):
    items = [item for item in OUT._plan_items(plan) if item["Keyword"] not in DO_KEYWORDS]
    placemarks = list(_wayline_placemarks(plan))

    assert len(placemarks) == len(items) == len(plan.waypoints)
    assert [_placemark_index(p) for p in placemarks] == list(range(len(placemarks)))
    for placemark, item in zip(placemarks, items):
        assert _placemark_coordinates(placemark) == f"{item['Longitude']:.8f},{item['Latitude']:.8f}"


def test_kmz_heights_are_above_the_takeoff_point():
    # relativeToStartPoint: a cruise item's AMSL altitude loses the launch site's
    # elevation; takeoff and land are already relative and pass through untouched.
    plan = _default_plan()
    launch_elevation = plan.mission_request.launch_site.elevation_m
    items = [item for item in OUT._plan_items(plan) if item["Keyword"] not in ("cam_on", "cam_off")]
    placemarks = list(_wayline_placemarks(plan))

    heights = [float(_wpml_text(p, f"{WPMZ}executeHeight")) for p in placemarks]
    for height, item in zip(heights, items):
        if item["Alt_Frame_Ref"] == "AMSL":
            assert height == pytest.approx(item["Altitude_m"] - launch_elevation)
        else:
            assert height == pytest.approx(item["Altitude_m"])

    # The relation, once concretely: the grid flies at the mission altitude above the
    # pad, not above sea level, so some placemark carries exactly that height.
    target = plan.mission_request.altitude - launch_elevation
    assert any(height == pytest.approx(target) for height in heights)


def test_kmz_camera_items_become_take_photo_actions():
    # Each camera-on item is one actionGroup on the placemark before it: reach the point,
    # fire one frame. A camera-off item writes nothing -- WPML has no stop-photo action.
    plan = _default_plan()
    n = plan.total_lines
    placemarks = list(_wayline_placemarks(plan))

    groups = [g for p in placemarks for g in p.findall(f"{WPMZ}actionGroup")]
    assert len(groups) == n  # one per science line, not two: cam_off contributes none

    for group in groups:
        index = _wpml_text(group, f"{WPMZ}actionGroupStartIndex")
        assert _wpml_text(group, f"{WPMZ}actionGroupId") == index
        assert _wpml_text(group, f"{WPMZ}actionGroupEndIndex") == index
        assert _wpml_text(group, f"{WPMZ}actionGroupMode") == "sequence"
        assert _wpml_text(group, f"{WPMZ}actionTrigger/{WPMZ}actionTriggerType") == "reachPoint"
        funcs = [_wpml_text(a, f"{WPMZ}actionActuatorFunc") for a in group.findall(f"{WPMZ}action")]
        assert funcs == ["takePhoto"]

    # The groups sit on the collect_start placemarks: every Nth+1th point of the grid
    # pattern is a line start. Asserted by relation: exactly n placemarks carry groups,
    # and none of them is the takeoff (index 0) or land (last) placemark.
    carrying = [_placemark_index(p) for p in placemarks if p.findall(f"{WPMZ}actionGroup")]
    assert len(carrying) == n
    assert 0 not in carrying and (len(placemarks) - 1) not in carrying


def test_kmz_speeds_come_from_the_aircraft():
    # The KMZ says what the .plan says: the aircraft's own cruise speed, nowhere a new number.
    plan = _default_plan()
    cruise = f"{plan.aircraft.vehicle_cruise_speed:.1f}"
    root = _kmz_members(plan)[WAYLINES_MEMBER]
    folder = root.find(f"{KML_22}Document/{KML_22}Folder")
    assert folder is not None
    assert _wpml_text(folder, f"{WPMZ}autoFlightSpeed") == cruise
    assert _wpml_text(root, f".//{WPMZ}globalTransitionalSpeed") == cruise
    speeds = {_wpml_text(p, f"{WPMZ}waypointSpeed") for p in _wayline_placemarks(plan)}
    assert speeds == {cruise}


def test_kmz_is_deterministic():
    # Byte for byte across calls and across plans: no clock, no counter, no dict order.
    # (The ZIP entries carry a fixed timestamp for exactly this.)
    plan = _default_plan()
    assert OUT._kmz_bytes(plan) == OUT._kmz_bytes(plan)
    assert OUT._kmz_bytes(plan) == OUT._kmz_bytes(_default_plan())


def test_a_failed_kmz_write_leaves_no_file(tmp_path, monkeypatch):
    # The bytes are made before the file is opened, so an engine error leaves nothing.
    def broken(plan):
        raise ValueError("the KMZ builder broke")

    monkeypatch.setattr(OUT, "_kmz_bytes", broken)
    with pytest.raises(ValueError, match="KMZ builder broke"):
        OUT.write_kmz(_default_plan(), str(tmp_path / "out"), "X")
    assert not list(tmp_path.glob("**/*"))
