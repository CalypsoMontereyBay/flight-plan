"""
Tier 4 -- the flight phases each class of vehicle flies (Step F-2).

Drives the real planner through plan_mission with the built-in profiles, and checks the
phase waypoints, the budget they cost and the route as flown against the rules the user
settled on 2026-11-06 and 2026-12-10 (CLAUDE.md, "F-2, agreed 2026-12-10"): a VTOL takes
off toward a point its transition distance out, climbs in an orbit centred
max(r + 100, transition distance + r) from the pad, and comes home over a top of descent to
a low waypoint 10 m above the land site, 300 m out; a multirotor climbs and lands vertically,
stops at every corner and has no orbit and no Strat 1. Every expected value is re-derived
from the plan's own aircraft and sites, never a default-plan literal.

The default date, 2026-01-01, is in the past, so no forecast is fetched: the weather is the
clear-sky stub.
"""

import math

import pytest

import aircraft_math as A
import constants as CONST
import geo as G
import objects
import planner as P


VTOL = "px4_vtol_provisional"
HEXACOPTER = "px4_hexacopter_provisional"
BOAT_NEAR_M1 = "36.768,-122.020,2"        # ~2 km north of M1, on a deck 2 m above the sea
BOAT_FAR_NORTH = "36.786,-122.020,2"      # ~4 km north of M1: a return leg that holds the descent
BOAT_WIDE_ENTRY = "36.7617,-122.0284,2"   # a hexacopter from here turns onto line 1 past 120 deg


def _settings(file_values=None):
    # Resolved settings as the entry point makes them: the file's values and nothing on the
    # command line.
    import settings as S

    values = {"aircraft": "blackswift_s3", **(file_values or {})}
    return S.resolve(values, {setting.key: None for setting in S.SETTINGS})


def _plan(aircraft, **values):
    return P.plan_mission(_settings({"aircraft": aircraft, **values}))


def _distance_from_the_pad(plan):
    # The distance along the plan's own waypoints, from the pad: a VTOL's first waypoint is
    # its takeoff point, off the pad.
    wps = plan.waypoints
    if wps[0] is not plan.launch_waypoint:
        wps = [plan.launch_waypoint] + wps
    return sum(G.distance_between(a, b) for a, b in zip(wps, wps[1:]))


def _grid_ids(plan):
    return [f"WP{index:03d}" for index in range(1, CONST.V1_POINTS_PER_LINE * plan.total_lines + 1)]


def test_a_px4_vtol_flies_its_phases_from_terrace_point():
    # The provisional PX4 VTOL from Terrace Point: off the pad toward the climb point, round
    # the orbit, the grid, then home over the top of descent and the low waypoint.
    plan = _plan(VTOL)
    aircraft = plan.aircraft
    request = plan.mission_request
    pad, land = plan.launch_waypoint, plan.land_waypoint
    takeoff, climb = plan.takeoff_waypoint, plan.climb_waypoint
    top, low, grid = plan.top_of_descent_waypoint, plan.low_waypoint, plan.grid_waypoints
    assert pad is not None and land is not None and takeoff is not None and climb is not None
    assert top is not None and low is not None and grid is not None
    assert aircraft.is_VTOL and not aircraft.is_multirotor

    # the sequence, and its waypoint names
    assert plan.waypoints == [takeoff, climb] + grid + [top, low, land]
    assert [wp.waypoint_ID for wp in plan.waypoints] == (
        ["WP_TAKEOFF", "WP_CLIMB"] + _grid_ids(plan) + ["WP_TOD", "WP_LOW", "WP_END"]
    )

    # The takeoff point: the profile's transition distance out on the bearing to the climb
    # point, at the transition height above the launch pad.
    transition_m = plan.transition_height_agl_m
    out_m = aircraft.takeoff_transition_distance_m
    assert (transition_m, out_m) == (10, 300)
    assert G.distance_between(pad, takeoff) == pytest.approx(out_m, abs=0.01)
    assert P._angular_distance(
        G.bearing_between(pad, takeoff), G.bearing_between(pad, climb)
    ) == pytest.approx(0, abs=1e-6)
    assert takeoff.altitude == pytest.approx(request.launch_site.elevation_m + transition_m)

    # The climb centre: max(r + 100, transition distance + r) from the pad, 380 m for an
    # 80 m orbit, so the takeoff point sits on the orbit's near edge.
    radius_m = plan.climb_orbit_radius_m
    assert radius_m is not None and out_m is not None
    assert radius_m == aircraft.climb_orbit_radius_m == 80
    centre_m = max(radius_m + CONST.CLIMB_ORBIT_PAD_CLEARANCE_m, out_m + radius_m)
    assert G.distance_between(pad, climb) == pytest.approx(centre_m, abs=0.01)
    assert G.distance_between(takeoff, climb) == pytest.approx(radius_m, abs=0.01)

    # The low waypoint: the transition distance out from the land on the bearing to the last
    # grid waypoint, 10 m above the land site.
    assert G.distance_between(land, low) == pytest.approx(out_m, abs=0.01)
    assert P._angular_distance(
        G.bearing_between(land, low), G.bearing_between(land, grid[-1])
    ) == pytest.approx(0, abs=1e-6)
    assert low.altitude == pytest.approx(request.land_site.elevation_m + CONST.TRANSITION_REL_m)

    # The top of descent: one descent distance (the descent to the low waypoint, flown at
    # cruise) before the low waypoint, toward the last grid waypoint, at cruise altitude.
    assert plan.descent_height_m is not None
    descent_m = A.cruise_distance_m(aircraft, A.descent_duration_min(aircraft, plan.descent_height_m))
    assert G.distance_between(top, low) == pytest.approx(descent_m, abs=0.01)
    assert P._angular_distance(
        G.bearing_between(low, top), G.bearing_between(low, grid[-1])
    ) == pytest.approx(0, abs=1e-6)
    assert top.altitude == request.altitude
    assert plan.descent_overrun_min == 0

    # The S3's orbit is 500 m round a centre 800 m out, by the same rule.
    s3 = P.plan_mission(_settings())
    assert s3.climb_orbit_radius_m == 500
    assert G.distance_between(s3.launch_waypoint, s3.climb_waypoint) == pytest.approx(800, abs=0.01)


def test_a_hexacopter_cannot_reach_m1_from_terrace_point():
    # 30 minutes at 10 m/s is 15.3 km of usable distance, a third of the 45 km round trip
    # from Terrace Point to M1, so the plan is refused for the battery.
    with pytest.raises(objects.PlanRefused) as refused:
        _plan(HEXACOPTER)
    assert [reason.rule for reason in refused.value.reasons] == ["battery"]


def test_a_hexacopter_climbs_and_lands_vertically_from_a_boat():
    # A multirotor climbs straight up over the pad, has no orbit and no Strat 1, stops at
    # every corner, and lands straight down from a low waypoint over the land point.
    plan = _plan(HEXACOPTER, launch=BOAT_NEAR_M1)
    aircraft = plan.aircraft
    request = plan.mission_request
    pad, land, low, grid = plan.launch_waypoint, plan.land_waypoint, plan.low_waypoint, plan.grid_waypoints
    assert low is not None and grid is not None and plan.total_lines is not None
    assert aircraft.is_multirotor and not aircraft.is_VTOL

    # no orbit: it takes off from the pad itself
    assert plan.climb_waypoint is None and plan.climb_orbit_radius_m is None
    assert plan.takeoff_waypoint is pad
    homeward = [wp for wp in (plan.top_of_descent_waypoint, low) if wp is not None]
    assert plan.waypoints == [pad] + grid + homeward + [land]
    assert [wp.waypoint_ID for wp in plan.waypoints[1:-len(homeward) - 1]] == _grid_ids(plan)

    # the low waypoint sits straight over the land point, 10 m above it
    assert G.distance_between(low, land) == pytest.approx(0, abs=1e-6)
    assert low.altitude == pytest.approx(request.land_site.elevation_m + CONST.TRANSITION_REL_m)

    # No Strat 1: the corner is a stop, not a banked turn. The inset is the distance to get
    # back up to cruise from a standstill, V^2 / 2a.
    cruise_ms, accel_ms2 = aircraft.vehicle_cruise_speed, aircraft.horizontal_acceleration_ms2
    assert plan.entry_pushback_m == 0
    assert plan.collection_inset_m == pytest.approx(cruise_ms ** 2 / (2 * accel_ms2))

    # it leaves the pad for line 1's first turn, with nothing in between
    assert plan.departure_bearing_deg == pytest.approx(G.bearing_between(pad, grid[0]), abs=1e-9)

    # The climb is the whole height from the deck, and the descent the whole height to the
    # land. The return leg holds the descent down to the low waypoint where it can; the
    # last 10 m are vertical over the pad, and always cost their time.
    assert plan.transition_height_agl_m is None
    assert plan.climb_height_m == pytest.approx(request.altitude - request.launch_site.elevation_m)
    assert plan.descent_height_m == pytest.approx(request.altitude - request.land_site.elevation_m)
    leg_m = G.distance_between(grid[-1], low)
    assert plan.descent_overrun_min == pytest.approx(
        A.descent_overrun_min(aircraft, plan.descent_height_m, leg_m, CONST.TRANSITION_REL_m)
    )
    assert plan.descent_overrun_min >= A.descent_duration_min(aircraft, CONST.TRANSITION_REL_m)


def test_a_hexacopters_long_return_gets_a_top_of_descent():
    # From 4 km north of M1 the return leg is long enough to hold the descent to the low
    # waypoint, so a top of descent sits one descent distance before it, and only the last
    # 10 m are charged.
    plan = _plan(HEXACOPTER, launch=BOAT_FAR_NORTH)
    aircraft = plan.aircraft
    top, low, grid = plan.top_of_descent_waypoint, plan.low_waypoint, plan.grid_waypoints
    assert top is not None and low is not None and grid is not None
    assert plan.waypoints[-3:] == [top, low, plan.land_waypoint]

    assert plan.descent_height_m is not None
    above_low_m = plan.descent_height_m - CONST.TRANSITION_REL_m
    descent_m = A.cruise_distance_m(aircraft, A.descent_duration_min(aircraft, above_low_m))
    assert G.distance_between(top, low) == pytest.approx(descent_m, abs=0.01)
    assert top.altitude == plan.mission_request.altitude
    assert plan.descent_overrun_min == pytest.approx(A.descent_duration_min(aircraft, CONST.TRANSITION_REL_m))


def test_a_multirotor_gets_no_strat_one_note_past_the_cap():
    # The Strat 1 cap's note warns of a banked first image. A multirotor stops at the corner,
    # so even a turn onto line 1 wider than 120 deg gets no note, and no pushback.
    plan = _plan(HEXACOPTER, launch=BOAT_WIDE_ENTRY)
    angle = plan.entry_arrival_angle_deg
    assert angle is not None and angle > CONST.STRAT1_MAX_ARRIVAL_deg
    assert plan.entry_pushback_m == 0

    capped_words = CONST.PILOT_NOTE_STRAT1_CAPPED.split("{")[0]
    assert not [note for note in plan.pilot_notes if note.startswith(capped_words)]

    # The same angle on a vehicle that banks does get it.
    vtol = _plan(VTOL)
    notes = P._pilot_notes(vtol.aircraft, vtol.weather, 9, CONST.OPERATOR_HANDOFF_RESERVE_min, angle)
    assert [note for note in notes if note.startswith(capped_words)]


@pytest.mark.parametrize("aircraft, launch", [(VTOL, "terrace_point"), (HEXACOPTER, BOAT_NEAR_M1),
                                              (HEXACOPTER, BOAT_FAR_NORTH)])
def test_px4_phases_split_and_fit(aircraft, launch):
    # The J-6 split and the J-4 fit hold for each class: grid and transit sum to the flight
    # and the duration, the flight is the distance along the plan's own waypoints from the
    # pad, and the battery pays for the flight and the phases.
    plan = _plan(aircraft, launch=launch)
    flight_m, usable_m = plan.total_flight_distance, plan.usable_endurance_distance_m
    phase_min = plan.phase_duration_min
    lines = plan.total_lines
    grid_m, transit_m = plan.total_grid_distance_m, plan.transit_distance_m
    grid_min, transit_min = plan.grid_duration_min, plan.transit_duration_min
    assert flight_m is not None and usable_m is not None and phase_min is not None and lines is not None
    assert grid_m is not None and transit_m is not None
    assert grid_min is not None and transit_min is not None

    assert grid_m + transit_m == pytest.approx(flight_m)
    assert grid_min + transit_min == pytest.approx(plan.duration)
    assert _distance_from_the_pad(plan) == pytest.approx(flight_m, abs=1.0)
    assert plan.duration == pytest.approx(
        A.route_duration_min(flight_m, lines, plan.aircraft) + phase_min
    )
    assert flight_m + A.cruise_distance_m(plan.aircraft, phase_min) <= usable_m

    # the grid carries every change of line; a multirotor's costs two full-stop corners
    expected_s = (2 * A.multirotor_corner_penalty_s(plan.aircraft) if plan.aircraft.is_multirotor
                  else plan.aircraft.vehicle_turn_penalty)
    assert grid_min == pytest.approx(
        (grid_m / plan.aircraft.vehicle_cruise_speed
         + (lines - 1) * expected_s) / 60
    )


def test_the_pilot_notes_follow_the_profile():
    # A provisional profile's note comes first; a PX4 vehicle needs TRIG_MODE=4; the
    # hand-offs are the profile's, the S3's two and a PX4 vehicle's none (F-2).
    for aircraft, launch in ((VTOL, "terrace_point"), (HEXACOPTER, BOAT_NEAR_M1)):
        plan = _plan(aircraft, launch=launch)
        notes = list(plan.pilot_notes)
        assert plan.profiles is not None
        name = plan.profiles["aircraft"]["name"]
        assert plan.aircraft_provisional
        assert notes[0] == CONST.PILOT_NOTE_PROVISIONAL_AIRCRAFT.format(name=name)
        assert CONST.PILOT_NOTE_TRIG_MODE in notes
        assert notes.index(CONST.PILOT_NOTE_TRIG_MODE) < notes.index(CONST.RPIC_NOTE_FINAL_FRAME)
        assert plan.aircraft.operator_handoffs == 0 and plan.handoff_reserve_min == 0
        assert not [note for note in notes if "hand-off" in note]
        assert notes[-1] == CONST.RPIC_NOTE_FINAL_FRAME

    s3 = P.plan_mission(_settings())
    notes = list(s3.pilot_notes)
    handoff = CONST.PILOT_NOTE_HANDOFF.format(
        count=2, times="times", reserve_min=CONST.OPERATOR_HANDOFF_RESERVE_min
    )
    assert not s3.aircraft_provisional
    assert CONST.PILOT_NOTE_TRIG_MODE not in notes
    assert not [note for note in notes if "PROVISIONAL" in note]
    assert s3.handoff_reserve_min == pytest.approx(2 * CONST.OPERATOR_HANDOFF_RESERVE_min)
    assert notes[-2:] == [handoff, CONST.RPIC_NOTE_FINAL_FRAME]


def test_px4_vehicles_have_no_leg_check(monkeypatch):
    # The shortest-leg check is for a vehicle that captures its waypoints early (a
    # lookahead). PX4 vehicles have none, so it never runs for them; the S3's does.
    handed = []
    monkeypatch.setattr(P, "_check_minimum_legs", lambda waypoints, capture_m: handed.append(waypoints))

    for aircraft, launch in ((VTOL, "terrace_point"), (HEXACOPTER, BOAT_NEAR_M1)):
        plan = _plan(aircraft, launch=launch)
        assert A.waypoint_capture_distance_m(plan.aircraft) is None
    assert handed == []

    P.plan_mission(_settings())
    assert len(handed) == 1


def _index_of(path, waypoint):
    # Where a waypoint's own point sits on the flown path.
    target = (waypoint.longitude, waypoint.latitude, waypoint.altitude)
    return path.index(target)


@pytest.mark.parametrize("aircraft, launch", [(VTOL, "terrace_point"), (HEXACOPTER, BOAT_NEAR_M1),
                                              ("blackswift_s3", "terrace_point")])
def test_the_flown_path_runs_pad_to_pad_through_the_grid(aircraft, launch):
    # The route as flown in 3D (F-2, Q8): it starts on the launch pad and ends on the land
    # pad, passes every grid waypoint in order at its altitude, and never flies above the
    # mission altitude or below the lower pad.
    plan = _plan(aircraft, launch=launch)
    assert plan.flown_path is not None and plan.grid_waypoints is not None
    path = list(plan.flown_path)
    request = plan.mission_request
    pad, land = plan.launch_waypoint, plan.land_waypoint
    assert pad is not None and land is not None

    assert path[0] == (pad.longitude, pad.latitude, request.launch_site.elevation_m)
    assert path[-1] == (land.longitude, land.latitude, request.land_site.elevation_m)

    indices = [_index_of(path, wp) for wp in plan.grid_waypoints]
    assert indices == sorted(indices) and len(set(indices)) == len(indices)

    floor_m = min(request.launch_site.elevation_m, request.land_site.elevation_m)
    assert all(floor_m <= altitude <= request.altitude for _, _, altitude in path)

    # Home: the low waypoint, then the land point below it.
    if plan.low_waypoint is not None:
        assert _index_of(path, plan.low_waypoint) > indices[-1]


def test_a_multirotors_flown_path_climbs_straight_up():
    plan = _plan(HEXACOPTER, launch=BOAT_NEAR_M1)
    path, grid, low = plan.flown_path, plan.grid_waypoints, plan.low_waypoint
    pad = plan.launch_waypoint
    land = plan.land_waypoint
    assert path is not None and grid is not None and low is not None
    assert pad is not None and land is not None

    # straight up over the pad to the mission altitude, then out to line 1
    assert path[1] == (pad.longitude, pad.latitude, plan.mission_request.altitude)
    assert path[2] == (grid[0].longitude, grid[0].latitude, plan.mission_request.altitude)

    # and straight down over the land point from the low waypoint
    assert path[-2][:2] == (land.longitude, land.latitude)
    assert path[-2][2] == pytest.approx(low.altitude)


@pytest.mark.parametrize("aircraft", [VTOL, "blackswift_s3"])
def test_a_vtols_flown_path_climbs_a_helix_round_the_orbit(aircraft):
    # A VTOL climbs over the pad to its transition height, flies out to its takeoff point,
    # then climbs round the orbit: every point between the takeoff point and line 1 lies on
    # the orbit, rising to the mission altitude and never falling.
    plan = _plan(aircraft)
    grid = plan.grid_waypoints
    assert plan.flown_path is not None and grid is not None
    path = list(plan.flown_path)
    request = plan.mission_request
    pad, takeoff, climb = plan.launch_waypoint, plan.takeoff_waypoint, plan.climb_waypoint
    radius_m = plan.climb_orbit_radius_m
    assert pad is not None and takeoff is not None and climb is not None
    assert radius_m is not None and plan.transition_height_agl_m is not None
    start_m = request.launch_site.elevation_m + plan.transition_height_agl_m

    assert path[1] == (pad.longitude, pad.latitude, start_m)
    takeoff_at = _index_of(path, takeoff)
    assert path[takeoff_at][2] == pytest.approx(start_m)

    orbit = path[takeoff_at + 1:_index_of(path, grid[0])]
    assert len(orbit) > 3
    for lon, lat, _ in orbit:
        assert G.distance_between(G.Point(lon, lat), climb) == pytest.approx(radius_m, abs=0.5)

    altitudes = [start_m] + [altitude for _, _, altitude in orbit]
    assert all(lower <= higher + 1e-9 for lower, higher in zip(altitudes, altitudes[1:]))
    assert orbit[-1][2] == pytest.approx(request.altitude)

    # The helix's climbing arc is the climb flown at cruise speed round the orbit.
    climbing = [point for point in orbit if point[2] < request.altitude - 1e-6]
    climb_turn_deg = math.degrees(
        (request.altitude - start_m) / plan.aircraft.vehicle_climb_rate
        * plan.aircraft.vehicle_cruise_speed / radius_m
    )
    assert len(climbing) == math.ceil(climb_turn_deg / CONST.FLOWN_PATH_ORBIT_STEP_deg)


"""
AUDIT PROPOSALS (F-2 test audit)
"""


def test_a_vtol_landing_inside_its_transition_distance_is_refused():
    # a last line ending nearer the land than the VTOL's transition distance (300 m)
    # leaves no room to transition back to hover: refused (geometry, setting land).
    import profiles
    vtol = profiles.load_aircraft(VTOL).vehicle
    plan = _plan(VTOL)
    assert plan.grid_waypoints is not None
    land, last = plan.land_waypoint, plan.grid_waypoints[-1]
    assert land is not None

    def homeward(distance_m):
        point = G.destination_point(land, G.bearing_between(land, last), distance_m)
        near = objects.Waypoint(last.waypoint_ID, point.y, point.x, last.altitude, last.speed, last.action)
        return P._homeward_waypoints(near, land, vtol, 16, 10, 609.6, 609.6 - 16 - 10)

    with pytest.raises(objects.PlanRefused) as refused:
        homeward(200)
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.setting) == ("geometry", "land")
    assert reason.detail["needed_m"] == 300
    assert homeward(301)[1] is not None


@pytest.mark.parametrize("aircraft", [VTOL, "blackswift_s3"])
def test_the_helix_turns_clockwise_from_the_near_edge_to_the_tangent(aircraft):
    # the orbit is flown clockwise (the loiter item's positive radius), joined
    # at its near edge, facing the pad, and left on the tangent that points at line 1.
    plan = _plan(aircraft)
    assert plan.flown_path is not None
    path, grid, climb, pad = list(plan.flown_path), plan.grid_waypoints, plan.climb_waypoint, plan.launch_waypoint
    assert grid is not None and climb is not None and pad is not None
    orbit = path[_index_of(path, plan.takeoff_waypoint) + 1:_index_of(path, grid[0])]
    bearings = [G.bearing_between(climb, G.Point(lon, lat)) for lon, lat, _ in orbit]

    assert all(0 <= (later - earlier) % 360 < 180 for earlier, later in zip(bearings, bearings[1:]))
    assert P._angular_distance(bearings[0], G.bearing_between(climb, pad)) == pytest.approx(0, abs=1e-6)

    exit_point = G.Point(orbit[-1][0], orbit[-1][1])
    assert P._angular_distance(
        G.bearing_between(exit_point, grid[0]), (bearings[-1] + 90) % 360
    ) == pytest.approx(0, abs=0.5)


def test_a_short_return_drops_the_rest_of_the_descent_at_the_low_waypoint():
    # with no top of descent, the leg holds what it can (descent rate over the leg at
    # cruise), and the rest is dropped vertically at the low waypoint, never all at once.
    plan = _plan(HEXACOPTER, launch=BOAT_NEAR_M1)
    aircraft, grid, low, land = plan.aircraft, plan.grid_waypoints, plan.low_waypoint, plan.land_waypoint
    assert grid is not None and low is not None and land is not None
    assert plan.top_of_descent_waypoint is None
    reached_m = plan.mission_request.altitude - (
        G.distance_between(grid[-1], low) / aircraft.vehicle_cruise_speed * aircraft.vehicle_descent_rate
    )
    assert reached_m > low.altitude
    assert plan.flown_path is not None
    assert plan.flown_path[-3] == pytest.approx((land.longitude, land.latitude, reached_m))


@pytest.mark.parametrize("aircraft, launch", [(VTOL, "terrace_point"), ("blackswift_s3", "terrace_point"),
                                              (HEXACOPTER, BOAT_NEAR_M1)])
def test_the_flown_path_ends_level_over_the_land_then_straight_down(aircraft, launch):
    # from the low waypoint it flies on at that height to the land point, then hovers down.
    plan = _plan(aircraft, launch=launch)
    land, low = plan.land_waypoint, plan.low_waypoint
    assert land is not None and low is not None and plan.flown_path is not None
    assert plan.flown_path[-2] == pytest.approx((land.longitude, land.latitude, low.altitude))


def test_a_hexacopters_approach_comes_from_its_last_line():
    # the low waypoint sits over the land point, so the approach is measured from the
    # last waypoint before it that isn't (here the last grid waypoint).
    plan = _plan(HEXACOPTER, launch=BOAT_NEAR_M1)
    grid, land = plan.grid_waypoints, plan.land_waypoint
    assert grid is not None and land is not None and plan.top_of_descent_waypoint is None
    assert plan.approach_bearing_deg == pytest.approx(G.bearing_between(grid[-1], land), abs=1e-9)


def test_strat_one_never_moves_a_multirotors_line_one():
    # Defensive (the profile loader zeroes a multirotor's turn radius, so through
    # plan_mission the pushback is 0 either way): a multirotor with a radius still gets none.
    hexa = objects.Vehicle(30, 10, 3, 1.5, 57, 10, 0, 10, 13, 12, hover_speed_ms=10,
                           horizontal_acceleration_ms2=3)
    plan = _plan(HEXACOPTER, launch=BOAT_WIDE_ENTRY)
    assert plan.grid_waypoints is not None and plan.launch_waypoint is not None
    route = [wp.point for wp in plan.grid_waypoints]
    moved, pushback_m, angle = P._apply_entry_pushback(list(route), plan.launch_waypoint.point, hexa, 9)
    assert angle > CONST.STRAT1_MAX_ARRIVAL_deg
    assert pushback_m == 0 and moved == route


def test_the_hand_off_note_counts_the_profiles_hand_offs(monkeypatch):
    # a profile with one hand-off budgets one reserve, and its note says "1 time".
    import profiles
    monkeypatch.setitem(profiles.BUILT_IN_AIRCRAFT, "one_handoff",
                        {**profiles.BUILT_IN_AIRCRAFT["blackswift_s3"], "operator_handoffs": 1})
    plan = _plan("one_handoff")
    reserve = CONST.OPERATOR_HANDOFF_RESERVE_min
    assert plan.handoff_reserve_min == pytest.approx(reserve)
    assert CONST.PILOT_NOTE_HANDOFF.format(count=1, times="time", reserve_min=reserve) in plan.pilot_notes


def test_a_hexacopters_first_pass_reserves_its_vertical_landing():
    # the first pass's phase reserve includes the last 10 m straight down, so geo is
    # handed the battery less the seed and every phase, the vertical landing included.
    plan = _plan(HEXACOPTER, launch=BOAT_NEAR_M1)
    aircraft = plan.aircraft
    launch, centre, land = plan.launch_waypoint, plan.centre_waypoint, plan.land_waypoint
    assert plan.fit_passes == 1 and plan.climb_duration_min is not None and plan.handoff_reserve_min is not None
    seed_m = G.distance_between(launch, centre) + G.distance_between(centre, land)
    phases_min = (plan.climb_duration_min + plan.handoff_reserve_min
                  + A.descent_duration_min(aircraft, CONST.TRANSITION_REL_m))
    assert plan.grid_budget_m == pytest.approx(
        plan.usable_endurance_distance_m - seed_m - A.cruise_distance_m(aircraft, phases_min), abs=0.01
    )


def test_the_plan_flies_its_profiles_payload(monkeypatch):
    # plan_mission builds the sensor from the profile's payload, not the S3's.
    import profiles
    vtol = profiles.BUILT_IN_AIRCRAFT[VTOL]
    payload = {**vtol["payload"], "sensor_name": "other camera", "off_nadir_deg": 20, "cross_track_fov_deg": 40}
    monkeypatch.setitem(profiles.BUILT_IN_AIRCRAFT, "other_payload", {**vtol, "payload": payload})
    sensor = _plan("other_payload").sensor
    assert sensor is not None
    assert (sensor.sensor_name, sensor.off_nadir, sensor.cross_track_fov) == ("other camera", 20, 40)
