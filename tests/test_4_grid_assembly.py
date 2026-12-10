"""
Tier 3 -- grid geometry indicators.

This tier does NOT test the grid builders for their own sake; it asserts structural
invariants that can only hold if the Tier 0/1 math underneath is correct. If a math
tier is green but this tier is red, the bug is in the assembly/wiring, not arithmetic.

Per the harness design, the assembled-grid invariants are read off the REAL mission
(planner.plan_default_mission) and expressed as relationships in N (= plan.total_lines),
so they survive constant changes. The line primitive make_line_through_point is a leaf,
so it is exercised directly.
"""

import datetime
import json

import pytest
from shapely.geometry import Point

import aircraft_math as A
import constants as CONST
import geo as G
import planner as P


def _m1_point():
    return Point(CONST.M1_MOORING_LONG, CONST.M1_MOORING_LAT)


def test_make_line_through_point_structure():
    orientation = 90.0
    line_length = 2000.0                       # >> 2 * inset, so the normal branch runs
    inset = 300.0                              # geo places whatever inset it is handed
    line = G.make_line_through_point(_m1_point(), orientation, line_length, inset)
    coords = list(line.coords)

    assert len(coords) == CONST.V1_POINTS_PER_LINE            # [turn, collect, center, collect, turn]

    start, c_start, center, c_end, end = (Point(*c) for c in coords)

    # full length + symmetry about the center
    assert G.distance_between(start, end) == pytest.approx(line_length, abs=1.0)
    assert G.distance_between(center, start) == pytest.approx(line_length / 2, abs=1.0)
    assert G.distance_between(center, end) == pytest.approx(line_length / 2, abs=1.0)

    # collinear along the orientation (ties back to Tier 0 geodesy)
    assert P._angular_distance(G.bearing_between(start, center), orientation) == pytest.approx(0, abs=0.5)
    assert P._angular_distance(G.bearing_between(center, end), orientation) == pytest.approx(0, abs=0.5)

    # collection points sit one inset in from each turn
    assert G.distance_between(start, c_start) == pytest.approx(inset, abs=1.0)
    assert G.distance_between(end, c_end) == pytest.approx(inset, abs=1.0)

    # a negative inset would put the camera on before the turn
    with pytest.raises(ValueError):
        G.make_line_through_point(_m1_point(), orientation, line_length, -1)


def test_assembled_grid_invariants():
    plan = P.plan_default_mission("t2")
    N = plan.total_lines
    assert N is not None                       # a built plan always has its metrics populated
    grid_wps = plan.grid_waypoints             # the grid alone, without the phase waypoints (F-2)
    assert grid_wps is not None

    assert len(grid_wps) == CONST.V1_POINTS_PER_LINE * N   # 5 points per line
    assert N % 2 == 1                                      # odd -> center line through M1

    # the M1 overflight waypoint is coincident with the mooring
    m1_wps = [w for w in plan.waypoints if w.action == CONST.WAYPOINT_ACTION_M1_OVERFLIGHT]
    assert len(m1_wps) == 1
    m1_pt = Point(m1_wps[0].longitude, m1_wps[0].latitude)
    assert G.distance_between(m1_pt, _m1_point()) == pytest.approx(0, abs=1.0)

    # TWO budget assertions, because they catch different failures and the J-4 transit
    # fix is exactly the bug that looked fine under only the first one.
    #
    #   1. the grid fits the budget geo was HANDED  -> geo respected its instructions
    #   2. the whole FLIGHT fits the battery        -> those instructions were correct
    #
    # Before J-4 the engine passed (1) while failing (2) by 45 km: geo was handed the
    # entire battery, sized a grid that consumed all of it, and the transit to M1 was
    # never paid for. Keep both -- dropping (1) loses the ability to tell which half
    # broke when (2) goes red.
    grid_distance = plan.total_grid_distance_m
    grid_budget = plan.grid_budget_m
    assert grid_distance is not None and grid_budget is not None
    assert grid_distance <= grid_budget

    total_flight = plan.total_flight_distance
    usable = plan.usable_endurance_distance_m
    assert total_flight is not None and usable is not None
    assert total_flight <= usable

    # the transit is real and is being paid for: the flown route must exceed the grid by
    # the launch/land legs. A regression that silently reverts to the grid-only figure
    # makes these equal, which is precisely the defect this tier now guards.
    assert total_flight > grid_distance
    assert plan.grid_budget_m < usable

    # and the battery is the plan's own aircraft's. K-3 swapped the default aircraft; a
    # budget left behind from the old one would pass every check above.
    assert usable == pytest.approx(
        A.max_planned_distance_m(plan.aircraft, CONST.RTH_SEED_RESERVE_FRACTION)
    )

    # metric relationships. V2C: the along-track mount put both leg directions the
    # same angular distance off the sun, so EVERY line collects -- the old
    # science/transit split is gone and nothing is traverse-only.
    assert plan.science_lines == N
    assert plan.traverse_lines == 0
    assert plan.offset_lines == N - 1


def _mission_request_launching_from(launch_point_lat, launch_point_long,
                                    design_wind_aloft_ms=CONST.DEFAULT_DESIGN_WIND_ALOFT_ms,
                                    climb_waypoint=None, land_point=None,
                                    elevation_m=16.0, land_elevation_m=None):
    # A MissionRequest identical to the default except for where the aircraft starts and
    # ends, and optionally its design wind, climb point, landing point and elevations. Unless
    # a land_point (lat, lon) is given, launch and land are the same pad, as at Terrace
    # Point. Pads sit at Terrace Point's 16 m unless told otherwise, so the plans these tests
    # compare differ only where they mean to. Since F-1 (WP-6) the request takes Sites.
    import objects

    land_lat, land_long = land_point or (launch_point_lat, launch_point_long)
    launch = objects.Site(None, launch_point_lat, launch_point_long, elevation_m)
    land = objects.Site(
        None, land_lat, land_long, elevation_m if land_elevation_m is None else land_elevation_m
    )
    return objects.MissionRequest(
        mission_name="transit fit probe",
        launch_site=launch,
        land_site=land,
        centre_site=P._BUILT_IN_SITES["m1"],
        altitude_m=CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        valid_time=P.DEFAULT_MISSION_DATETIME,
        design_wind_aloft_ms=design_wind_aloft_ms,
        require_m1_overflight=True,
        notes="transit fit probe",
        climb_waypoint=climb_waypoint,
    )


def _distance_from_the_pad(plan):
    # The distance along the plan's own waypoints, starting at the pad: a VTOL's first
    # waypoint is its takeoff point, its transition distance out (F-2); anything else's is
    # the pad itself.
    wps = plan.waypoints
    if wps[0] is not plan.launch_waypoint:
        wps = [plan.launch_waypoint] + wps
    return sum(G.distance_between(a.point, b.point) for a, b in zip(wps, wps[1:]))


def test_transit_seed_retry_converges():
    # J-4 fallback path. The seed transit runs out to the centre and back, which at Terrace
    # Point is accurate to ~1% and fits on the first pass -- so the retry branch never
    # executes on the default mission and would rot untested.
    #
    # Launching AT M1 makes the seed 0, so geo is handed the whole battery. Whether the real
    # transit out to the nearest grid corner and back still fits depends on how much of the
    # budget the chosen N left over, and that slack moves with the collection inset. So the
    # probe plans for every design wind up to the aircraft's rating: at least one of them
    # must take 2 or more passes (measured 2026-12-09: 13 to 15 m/s do), and every one must
    # converge on a grid that actually fits. Since F-1 (WP-4) the plan records its passes;
    # until then this test inferred the re-seed from the budget, which K-4 made true anyway.
    sun_state, _, weather_state, sun_az = P._build_dated_objects(P.DEFAULT_MISSION_DATETIME)
    usable = P._BlackSwift_S3_usable_endurance_m
    passes = []

    for design_wind_ms in range(P._BlackSwift_S3.vehicle_wind_rating + 1):
        request = _mission_request_launching_from(
            CONST.M1_MOORING_LAT, CONST.M1_MOORING_LONG, design_wind_ms
        )
        plan = P.build_candidate_plan(
            P._BlackSwift_S3, usable, P._Calypso_payload, request,
            weather_state, sun_az, sun_state, "transit_retry",
        )
        assert plan.total_lines is not None              # a built plan always has its metrics populated
        assert plan.total_grid_distance_m is not None and plan.grid_budget_m is not None
        assert plan.fit_passes is not None and plan.fit_passes >= 1
        assert plan.climb_duration_min is not None and plan.handoff_reserve_min is not None
        passes.append(plan.fit_passes)

        # A zero seed hands pass 1 the budget minus the phases, so only a re-seed with the
        # measured transit can hand geo less than that.
        phase_m = A.cruise_distance_m(plan.aircraft, plan.climb_duration_min + plan.handoff_reserve_min)
        if plan.fit_passes == 1:
            assert plan.grid_budget_m == pytest.approx(usable - phase_m)
        else:
            assert plan.grid_budget_m < usable - phase_m

        # converged on something flyable
        assert plan.total_flight_distance <= usable
        assert plan.total_grid_distance_m <= plan.grid_budget_m
        assert plan.total_lines % 2 == 1

    assert max(passes) >= 2


def test_transit_seed_counts_the_landing_leg():
    # F-1 (WP-4). The seed is d(launch, centre) + d(centre, land), so a boat launch near M1
    # that lands at Terrace Point pays for the 20 km flight home before geo sizes the grid.
    # The old seed, 2 * d(launch, M1), counted the boat's short leg twice and handed geo
    # some 20 km it would later have to take back on a second pass.
    boat = (CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG)      # ~2 km north of M1
    shore = (CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG)
    request = _mission_request_launching_from(*boat, land_point=shore)
    plan = _plan_flown_by(P._BlackSwift_S3, request, "boat_lands_ashore")

    launch, land, centre = request.launch_site, request.land_site, request.centre_site
    seed_m = G.distance_between(launch, centre) + G.distance_between(centre, land)
    assert G.distance_between(centre, land) > 5 * G.distance_between(launch, centre)

    assert plan.climb_duration_min is not None and plan.handoff_reserve_min is not None
    phase_m = A.cruise_distance_m(plan.aircraft, plan.climb_duration_min + plan.handoff_reserve_min)
    usable = plan.usable_endurance_distance_m
    assert usable is not None and plan.total_flight_distance is not None

    # The seed was right, so the first pass fit, and geo was handed exactly what it left.
    assert plan.fit_passes == 1
    assert plan.grid_budget_m == pytest.approx(usable - seed_m - phase_m)
    assert plan.total_flight_distance <= usable

    # and the plan really does fly home to the shore
    assert (plan.waypoints[-1].latitude, plan.waypoints[-1].longitude) == shore


def test_closer_launch_buys_more_science():
    # The operational payoff of the transit fix, pinned as an invariant: transit is paid
    # out of the same battery as the grid, so moving the launch point nearer M1 must buy
    # flight lines. This is the "or a stationary boat" escape hatch from the roadmap, and
    # it can only be true once the budget arithmetic accounts for the transit at all --
    # before J-4 the engine returned N=15 from anywhere, because it never paid for one.
    from_shore = P.plan_default_mission("shore")

    sun_state, _, weather_state, sun_az = P._build_dated_objects(P.DEFAULT_MISSION_DATETIME)
    boat_request = _mission_request_launching_from(
        CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG      # ~2 km north of M1
    )
    from_boat = P.build_candidate_plan(
        P._BlackSwift_S3, P._BlackSwift_S3_usable_endurance_m, P._Calypso_payload,
        boat_request, weather_state, sun_az, sun_state, "boat",
    )

    # both plans are built, so the metrics compared below are populated
    assert from_boat.total_lines is not None and from_shore.total_lines is not None
    assert from_boat.total_grid_distance_m is not None and from_shore.total_grid_distance_m is not None
    assert from_boat.total_flight_distance is not None and from_shore.total_flight_distance is not None
    assert from_boat.usable_endurance_distance_m is not None
    assert from_shore.usable_endurance_distance_m is not None

    assert from_boat.total_lines > from_shore.total_lines
    assert from_boat.total_grid_distance_m > from_shore.total_grid_distance_m

    # both remain flyable -- more science, not an overrun
    assert from_boat.total_flight_distance <= from_boat.usable_endurance_distance_m
    assert from_shore.total_flight_distance <= from_shore.usable_endurance_distance_m

    # J-4.5: the approach bearing is DERIVED, not a property of the site. From shore it
    # sits near the pad->M1 reciprocal because 22 km of transit dominates a few-km grid
    # (pinned in Tier 4). Move the pad next to the grid and that reasoning evaporates --
    # the arrival swings tens of degrees. A hardcoded 344.6 would be wrong here, which is
    # exactly why the pilot-notes figure has to be recomputed per plan.
    assert P._angular_distance(
        from_boat.approach_bearing_deg, from_shore.approach_bearing_deg
    ) > 20


def test_flight_splits_into_grid_and_transit():
    # J-6 reports the flight as a grid part and a transit part. The grid is costed on its own
    # (cruise over the grid distance plus all N-1 turns) and the transit is the remainder,
    # so these closed-form relationships hold on any plan. Checked from the shore AND from
    # the boat, so they hold for two different N rather than one literal.
    #
    # A split by distance share looks right and is not: it spreads the grid's turn time into
    # the transit (42.4 / 30.5 min instead of 41.6 / 31.3 on the default plan).
    sun_state, _, weather_state, sun_az = P._build_dated_objects(P.DEFAULT_MISSION_DATETIME)
    boat_request = _mission_request_launching_from(
        CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG      # ~2 km north of M1
    )
    from_boat = P.build_candidate_plan(
        P._BlackSwift_S3, P._BlackSwift_S3_usable_endurance_m, P._Calypso_payload,
        boat_request, weather_state, sun_az, sun_state, "boat_split",
    )

    for plan in (P.plan_default_mission("shore_split"), from_boat):
        n = plan.total_lines
        grid_m = plan.total_grid_distance_m
        transit_m = plan.transit_distance_m
        flight_m = plan.total_flight_distance
        grid_min = plan.grid_duration_min
        transit_min = plan.transit_duration_min
        total_min = plan.duration

        # every part of the split reaches the plan
        assert n is not None and grid_m is not None and transit_m is not None
        assert flight_m is not None and total_min is not None
        assert grid_min is not None and transit_min is not None

        cruise_ms = plan.aircraft.vehicle_cruise_speed
        turn_penalty_s = plan.aircraft.vehicle_turn_penalty

        # the distances split the flight, and the transit is real
        assert transit_m > 0
        assert grid_m + transit_m == pytest.approx(flight_m)

        # and the flight is the route actually handed downstream, waypoint to waypoint. Line
        # 1's lead-in (Strat 1) is flown but sits outside geo's grid, so leaving it out of the
        # transit would still split cleanly and would fail only here.
        # Since F-2 a VTOL's first waypoint is its takeoff point, its transition distance off
        # the pad, so the walk starts at the pad itself.
        flown_m = _distance_from_the_pad(plan)
        assert flown_m == pytest.approx(flight_m, abs=1.0)

        # the durations split the total
        assert grid_min + transit_min == pytest.approx(total_min)

        # the grid carries every turn: N lines -> N-1 turns (60 s per minute)
        assert grid_min == pytest.approx((grid_m / cruise_ms + (n - 1) * turn_penalty_s) / 60)

        # so the transit is cruise plus the phases flown outside the grid: the climb orbit,
        # whatever descent the approach can't hold, and the two hand-offs (K-4). Rebased
        # from pure cruise when K-4 stopped counting them as zero.
        phase_min = plan.phase_duration_min
        assert phase_min is not None and phase_min > 0
        assert transit_min == pytest.approx(transit_m / cruise_ms / 60 + phase_min)


def test_higher_design_wind_never_gives_more_lines():
    # Camera rollout fix. The design wind sets the inset at both ends of every line, so
    # a windier plan flies longer lines and the same battery buys no more of them. Planned
    # for every design wind up to the aircraft's rating, so it holds wherever the step to
    # fewer lines falls, not at one pinned wind.
    plans = [
        P.plan_default_mission("design_wind", design_wind_aloft_ms=design_wind_ms)
        for design_wind_ms in range(P._BlackSwift_S3.vehicle_wind_rating + 1)
    ]

    for calmer, windier in zip(plans, plans[1:]):
        assert calmer.total_lines is not None and windier.total_lines is not None
        assert calmer.collection_inset_m is not None and windier.collection_inset_m is not None
        assert windier.collection_inset_m > calmer.collection_inset_m
        assert windier.total_lines <= calmer.total_lines

    # and every one of them still fits the battery
    for plan in plans:
        assert plan.total_flight_distance is not None
        assert plan.usable_endurance_distance_m is not None
        assert plan.total_flight_distance <= plan.usable_endurance_distance_m

    # a negative design wind is a typo, never a calm day
    with pytest.raises(ValueError):
        _mission_request_launching_from(CONST.M1_MOORING_LAT, CONST.M1_MOORING_LONG, -1)


def test_viewing_geometry_reaches_the_plan():
    # V2C-1 wiring: geo measures the swath and the parallax during grid assembly and
    # ships them in the metrics dict. Before set_grid_metrics learned to read those two
    # keys they died at that boundary -- computed, carried, and silently dropped. This
    # pins the whole path, so a typo'd metrics key (which .get() swallows into None)
    # can never go unnoticed again.
    plan = P.plan_default_mission("t2_geom")

    assert plan.sensor is not None            # a built plan always carries its payload
    assert plan.cross_track_width_m is not None
    assert plan.parallax_m is not None

    # both are pure functions of altitude + off-nadir, so they must agree with the
    # primitives called directly on the plan's own altitude
    altitude = plan.mission_request.altitude
    off_nadir = plan.sensor.off_nadir

    assert plan.parallax_m == pytest.approx(G.sensor_parallax_m(altitude, off_nadir))
    assert plan.cross_track_width_m == pytest.approx(
        G.ground_swath_width_m(altitude, plan.sensor.cross_track_fov, off_nadir)
    )

    # the swath is what sets line spacing: offset = swath * (1 - overlap)
    assert plan.offset_distance_m == pytest.approx(
        G.offset_distance_m(plan.cross_track_width_m, plan.sensor.cross_track_overlap)
    )


def test_selected_datetime_threads_into_plan():
    # Step A end-to-end indicator: an explicitly chosen mission instant flows all
    # the way through plan_default_mission into the built plan's sun state. If the
    # date/time plumbing regresses, the metadata here stops matching the input.
    chosen = datetime.datetime(2026, 7, 15, 17, 0, tzinfo=datetime.timezone.utc)  # 10:00 PDT
    plan = P.plan_default_mission("t2_dt", chosen)

    assert plan.total_lines is not None          # a real plan actually built
    assert plan.sun_state.current_day == 15      # metadata reflects the chosen instant,
    assert plan.sun_state.current_hour == 17     # not the V1 default
    assert plan.weather.valid_time == chosen     # weather stub carries the same instant


def test_planner_uses_weather_leaf(monkeypatch):
    # Step B wiring: the planner must call weather.get_weather and, when it returns a
    # populated Weather (not None), use THAT object on the plan rather than the stub.
    import weather
    import objects
    sentinel = objects.Weather(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG,
        datetime.datetime(2026, 7, 15, 17, 0, tzinfo=datetime.timezone.utc),
        42, 7.0, 180, 12.0, 9000, "overcast", source=CONST.WEATHER_SOURCE_NWS,
    )
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: sentinel)

    plan = P.plan_default_mission("t3_wx")
    assert plan.weather is sentinel                          # planner used the leaf's result
    assert plan.weather.source == CONST.WEATHER_SOURCE_NWS


# ---- Step K-4: takeoff and landing phases --------------------------------------------


def _plan_flown_by(vehicle, mission_request=None, name="k4_variant"):
    # The default mission, or mission_request, flown by vehicle on its own battery.
    sun_state, default_request, weather_state, sun_az = P._build_dated_objects(
        P.DEFAULT_MISSION_DATETIME
    )
    return P.build_candidate_plan(
        vehicle, A.max_planned_distance_m(vehicle, CONST.RTH_SEED_RESERVE_FRACTION),
        P._Calypso_payload, mission_request or default_request, weather_state, sun_az,
        sun_state, name,
    )


def _s3_with(climb_rate_ms=None, descent_rate_ms=None, waypoint_lookahead_s=None):
    # The S3 with its climb and descent rates, or its lookahead, swapped out.
    import objects

    s3 = P._BlackSwift_S3
    return objects.Vehicle(
        s3.vehicle_endurance, s3.vehicle_wind_rating,
        climb_rate_ms or s3.vehicle_climb_rate, descent_rate_ms or s3.vehicle_descent_rate,
        s3.vehicle_turn_radius, s3.vehicle_turn_penalty, s3.vehicle_stall_speed,
        s3.vehicle_cruise_speed, s3.vehicle_type, s3.firmware_type,
        hover_speed_ms=s3.hover_speed_ms,
        transition_height_agl_m=s3.transition_height_agl_m,
        waypoint_lookahead_s=waypoint_lookahead_s or s3.waypoint_lookahead_s,
        takeoff_transition_distance_m=s3.takeoff_transition_distance_m,
        climb_orbit_radius_m=s3.climb_orbit_radius_m,
        operator_handoffs=s3.operator_handoffs,
    )


def _approach_leg_m(plan):
    # The leg the descent is flown along (F-2): from the last grid waypoint to the low
    # waypoint, or to the land point for a vehicle with none.
    grid = plan.grid_waypoints
    assert grid is not None
    end = plan.low_waypoint if plan.low_waypoint is not None else plan.land_waypoint
    return G.distance_between(grid[-1], end)


def _homeward_m(plan):
    # The distance flown home along the plan's own waypoints, from the last grid waypoint.
    wps = plan.waypoints
    home = wps[wps.index(plan.grid_waypoints[-1]):]
    return sum(G.distance_between(a, b) for a, b in zip(home, home[1:]))


def _climb_centre_m(plan):
    # Where the default climb orbit's centre sits (F-2, the user's Q4): one radius plus the
    # pad clearance, or one radius past the VTOL's takeoff transition point, whichever is
    # further. For the S3, max(500 + 100, 300 + 500) = 800 m.
    radius_m = plan.climb_orbit_radius_m
    return max(radius_m + CONST.CLIMB_ORBIT_PAD_CLEARANCE_m,
               (plan.aircraft.takeoff_transition_distance_m or 0) + radius_m)


def test_takeoff_and_landing_phases_are_paid_for():
    # K-4. The climb is flown in an orbit and costs its whole duration. The descent is flown
    # along the approach and costs only what the approach can't hold. Each of the two
    # operator hand-offs has a reserve. Checked from the shore, whose 23 km approach holds
    # the whole descent, and from the boat, whose short approach does not.
    boat_request = _mission_request_launching_from(
        CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG      # ~2 km north of M1
    )
    shore = P.plan_default_mission("phases_shore")
    boat = _plan_flown_by(P._BlackSwift_S3, boat_request, "phases_boat")

    for plan in (shore, boat):
        aircraft = plan.aircraft
        n = plan.total_lines
        flight_m = plan.total_flight_distance
        usable_m = plan.usable_endurance_distance_m
        phase_min = plan.phase_duration_min
        assert n is not None and flight_m is not None and usable_m is not None
        assert phase_min is not None and plan.transition_height_agl_m is not None

        # the climb and the descent span the transition height over each pad to cruise
        request = plan.mission_request
        climb_m = request.altitude - (request.launch_site.elevation_m + plan.transition_height_agl_m)
        descent_m = request.altitude - (request.land_site.elevation_m + plan.transition_height_agl_m)
        assert plan.climb_duration_min == pytest.approx(A.climb_duration_min(aircraft, climb_m))
        assert plan.descent_duration_min == pytest.approx(A.descent_duration_min(aircraft, descent_m))

        # the descent's overrun is what the plan's own approach leg can't hold. Since F-2 the
        # descent ends at the low waypoint, so the leg runs from the last grid waypoint to it.
        approach_m = _approach_leg_m(plan)
        assert plan.descent_overrun_min == pytest.approx(
            A.descent_overrun_min(aircraft, descent_m, approach_m)
        )

        climb_min = plan.climb_duration_min
        overrun_min = plan.descent_overrun_min
        handoff_min = plan.handoff_reserve_min
        assert climb_min is not None and overrun_min is not None and handoff_min is not None
        # one reserve per hand-off in the aircraft's profile: the S3 has two (F-2)
        assert aircraft.operator_handoffs == 2
        assert handoff_min == pytest.approx(aircraft.operator_handoffs * CONST.OPERATOR_HANDOFF_RESERVE_min)
        assert phase_min == pytest.approx(climb_min + overrun_min + handoff_min)

        # the duration is the route at cruise plus the phases, and the battery pays for both
        assert plan.duration == pytest.approx(A.route_duration_min(flight_m, n, aircraft) + phase_min)
        assert flight_m + A.cruise_distance_m(aircraft, phase_min) <= usable_m

    assert shore.descent_overrun_min == 0
    assert boat.descent_overrun_min is not None and boat.descent_overrun_min > 0


def test_slower_climbs_never_give_more_lines():
    # The phases are reserved before geo sizes the grid, so an aircraft that spends longer
    # climbing and descending flies the same grid or a smaller one, and at some rate a
    # smaller one: the reservation reaches the sizing.
    lines = []
    for rate_ms in (100, 3, 1, 0.5):
        plan = _plan_flown_by(_s3_with(climb_rate_ms=rate_ms, descent_rate_ms=rate_ms))
        assert plan.total_lines is not None
        lines.append(plan.total_lines)

    assert all(slower <= faster for faster, slower in zip(lines, lines[1:]))
    assert lines[-1] < lines[0]


def test_a_top_of_descent_the_vehicle_would_skip_is_left_out():
    # F-2's top of descent sits one descent distance before the low waypoint. A descent of
    # 100 m/s puts it ~123 m out, inside the S3's 126 m capture distance, where the S3 would
    # skip it. It is left out (found by the F-2 test work), the descent starts at the last
    # grid waypoint, the long leg holds it, and the plan is made, not refused.
    plan = _plan_flown_by(_s3_with(climb_rate_ms=100, descent_rate_ms=100))
    assert plan.top_of_descent_waypoint is None and plan.low_waypoint is not None
    assert plan.descent_overrun_min == 0
    capture_m = A.waypoint_capture_distance_m(plan.aircraft)
    assert capture_m is not None
    legs = list(zip(plan.waypoints[1:], plan.waypoints[2:]))
    assert all(G.distance_between(a, b) >= capture_m for a, b in legs)

    # At the S3's own rate the top of descent is kilometres out, and stays.
    assert P.plan_default_mission("tod").top_of_descent_waypoint is not None


def _geo_first_turn(plan):
    # Line 1's first turn as geo placed it, before Strat 1 moved it back along line 1.
    turn, collect_start = plan.grid_waypoints[0], plan.grid_waypoints[1]
    return G.destination_point(
        collect_start.point,
        G.bearing_between(collect_start, turn),
        G.distance_between(collect_start, turn) - plan.entry_pushback_m,
    )


def test_climb_point_sits_on_the_departure_bearing_clear_of_the_pad():
    # By default the climb orbit is centred on the departure bearing, toward line 1's first
    # turn as geo placed it: one radius plus the pad clearance out, or one radius past the
    # VTOL's takeoff transition point when that is further (F-2, Q4; 800 m for the S3).
    # Since F-1 (WP-4) it is placed before Strat 1 moves that turn, and the turn onto line 1
    # is measured from it.
    plan = P.plan_default_mission("climb_point")
    climb = plan.climb_waypoint
    radius_m = plan.climb_orbit_radius_m
    angle = plan.entry_arrival_angle_deg
    pad = plan.launch_waypoint
    grid = plan.grid_waypoints
    assert grid is not None
    assert climb is not None and radius_m is not None and angle is not None
    geo_turn = _geo_first_turn(plan)

    # the aircraft leaves the pad for the climb point, which lies between the pad and the turn
    assert plan.departure_bearing_deg == pytest.approx(G.bearing_between(pad, climb), abs=1e-6)
    assert P._angular_distance(
        G.bearing_between(pad, climb), G.bearing_between(pad, geo_turn)
    ) == pytest.approx(0, abs=1e-6)
    assert G.distance_between(pad, climb) < G.distance_between(pad, geo_turn)

    # the arrival onto line 1 is the turn from the climb point onto the line, at geo's corner
    assert P._angular_distance(
        G.bearing_between(climb, geo_turn), G.bearing_between(geo_turn, grid[1])
    ) == pytest.approx(angle, abs=1e-6)

    # and the whole orbit clears the pad, and starts no nearer than the takeoff point
    assert G.distance_between(pad, climb) == pytest.approx(_climb_centre_m(plan), abs=0.01)
    assert _climb_centre_m(plan) == 800
    assert G.distance_between(pad, climb) - radius_m >= CONST.CLIMB_ORBIT_PAD_CLEARANCE_m

    # A climb point the request gives is used as given, off the default's axis. The
    # outbound transit runs through it, the aircraft departs toward it, and line 1's entry
    # is measured from it, so the turn the route flies from it matches the recorded angle.
    import objects

    given_point = G.destination_point(pad, 200, 3000)
    given = objects.Waypoint(
        "WP_CLIMB", given_point.y, given_point.x, CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        P._BlackSwift_S3.vehicle_cruise_speed, CONST.WAYPOINT_ACTION_CLIMB_ORBIT,
        "given climb", "Given-Climb",
    )
    request = _mission_request_launching_from(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, climb_waypoint=given
    )
    given_plan = _plan_flown_by(P._BlackSwift_S3, request, "given_climb")
    given_pad = given_plan.launch_waypoint
    given_grid = given_plan.grid_waypoints
    assert given_grid is not None
    angle = given_plan.entry_arrival_angle_deg
    assert given_plan.climb_waypoint is given
    assert given_plan.entry_pushback_m is not None and angle is not None

    # The seed runs launch -> centre -> land and never through the climb point, which only
    # the measured transit flies through (F-1, WP-4).
    assert given_plan.climb_duration_min is not None and given_plan.handoff_reserve_min is not None
    assert given_plan.usable_endurance_distance_m is not None
    phase_m = A.cruise_distance_m(
        given_plan.aircraft, given_plan.climb_duration_min + given_plan.handoff_reserve_min
    )
    seed_m = (G.distance_between(request.launch_site, request.centre_site)
              + G.distance_between(request.centre_site, request.land_site))
    assert given_plan.fit_passes == 1
    assert given_plan.grid_budget_m == pytest.approx(given_plan.usable_endurance_distance_m - seed_m - phase_m)

    outbound_m = (G.distance_between(given_pad, given) + G.distance_between(given, given_grid[0])
                  + given_plan.entry_pushback_m)
    assert given_plan.transit_distance_m == pytest.approx(outbound_m + _homeward_m(given_plan))
    assert given_plan.departure_bearing_deg == pytest.approx(G.bearing_between(given_pad, given))

    # the VTOL's takeoff point sits on the way to the given climb point, its transition
    # distance out (F-2)
    takeoff = given_plan.takeoff_waypoint
    assert G.distance_between(given_pad, takeoff) == pytest.approx(300, abs=0.01)
    assert P._angular_distance(
        G.bearing_between(given_pad, takeoff), G.bearing_between(given_pad, given)
    ) == pytest.approx(0, abs=1e-6)

    flown = P._angular_distance(
        G.bearing_between(given, given_grid[0]), G.bearing_between(given_grid[0], given_grid[1])
    )
    assert 0 <= flown - angle < 1


def test_no_leg_is_shorter_than_the_capture_distance():
    # The S3 moves on to its next waypoint 126 m before reaching it, so a shorter leg would
    # be skipped, camera item and all. Every leg of the default plan is longer.
    plan = P.plan_default_mission("legs")
    capture_m = A.waypoint_capture_distance_m(plan.aircraft)
    assert capture_m is not None
    # Since F-2 every waypoint is off the pad: the S3's first is its takeoff point, 300 m out.
    wps = plan.waypoints
    assert wps[0] is not plan.launch_waypoint
    assert min(G.distance_between(a, b) for a, b in zip(wps, wps[1:])) >= capture_m

    # A vehicle that captured 420 m early (a 10 s lookahead at 21 m/s) would skip the
    # 313.4 m legs between lines, so the plan is refused (F-1, WP-4), with the leg named.
    import objects

    with pytest.raises(objects.PlanRefused) as refused:
        _plan_flown_by(_s3_with(waypoint_lookahead_s=10))
    (reason,) = refused.value.reasons
    assert reason.rule == "geometry"
    assert reason.detail["capture_distance_m"] == pytest.approx(420)
    assert reason.detail["leg_m"] < 420
    assert reason.detail["from"] in reason.message and reason.detail["to"] in reason.message

    # The legs checked are the legs flown, from the climb point. A climb point 60 m behind
    # line 1's first turn, on the line's own axis, flies straight on (no Strat 1), so the
    # leg from it to the turn is 60 m, and is refused.
    geo_turn = _geo_first_turn(plan)
    grid = plan.grid_waypoints
    assert grid is not None
    outward_deg = G.bearing_between(grid[1], geo_turn)
    behind = G.destination_point(geo_turn, outward_deg, 60)
    climb = objects.Waypoint(
        "WP_CLIMB", behind.y, behind.x, CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        P._BlackSwift_S3.vehicle_cruise_speed, CONST.WAYPOINT_ACTION_CLIMB_ORBIT, "climb", "Climb",
    )
    request = _mission_request_launching_from(
        CONST.V1_LAUNCH_POINT_LAT, CONST.V1_LAUNCH_POINT_LONG, climb_waypoint=climb
    )
    with pytest.raises(objects.PlanRefused) as refused:
        _plan_flown_by(P._BlackSwift_S3, request, "short_climb_leg")
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.detail["from"], reason.detail["to"]) == ("geometry", "WP_CLIMB", "WP001")
    assert reason.detail["leg_m"] == pytest.approx(60, abs=0.5)


def test_the_legs_checked_start_at_the_climb_point(monkeypatch):
    # The takeoff from the pad isn't a leg the vehicle captures: it climbs, then flies on.
    # So the check is handed every mission waypoint off the pad, the legs actually flown, and
    # never the pad itself. Since F-2 a VTOL's first waypoint is its takeoff point 300 m out,
    # so its leg to the climb point is checked too. (A real pad that close to line 1 can't
    # be built to show this: the pad's own position sizes the grid, and the corner moves
    # away from it.)
    handed = []
    monkeypatch.setattr(P, "_check_minimum_legs", lambda waypoints, capture_m: handed.append(waypoints))
    plan = P.plan_default_mission("legs_handed")

    (legs,) = handed
    assert plan.launch_waypoint not in legs
    assert legs[0] is plan.takeoff_waypoint and legs[1] is plan.climb_waypoint
    assert legs == plan.waypoints


# ---- Step F-1, WP-4: the item 11 fixes ------------------------------------------------


def test_a_climb_orbit_holding_line_one_is_refused():
    # The default climb orbit is centred toward line 1's first turn, max(r + 100, transition
    # distance + r) out (F-2, Q4). A pad nearer that turn than the orbit's far edge, one
    # radius further, would put the turn inside the orbit, so the plan is refused, for now
    # (the user, 2026-11-06), with both distances in the reason. For a 500 m orbit with no
    # transition distance the edge is 600 + 500 = 1,100 m; for the S3, which transitions
    # 300 m out, it is 800 + 500 = 1,300 m.
    import objects

    radius_m = P._BlackSwift_S3.climb_orbit_radius_m
    transition_m = P._BlackSwift_S3.takeoff_transition_distance_m
    assert (radius_m, transition_m) == (500, 300)
    pad = objects.Waypoint(
        "WP000", CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG,
        CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m, P._BlackSwift_S3.vehicle_cruise_speed,
        CONST.WAYPOINT_ACTION_LAUNCH, "launch", "Test-Launch",
    )

    def check(distance_m, radius_m=radius_m, transition_m=None):
        turn = G.destination_point(pad.point, 90, distance_m)
        P._check_climb_orbit_clears_line_one(pad, turn, radius_m, transition_m)

    with pytest.raises(objects.PlanRefused) as refused:
        check(800)
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.setting) == ("geometry", "launch")
    assert "800 m" in reason.message and "1100 m" in reason.message
    assert reason.detail["distance_m"] == pytest.approx(800, abs=0.01)
    assert reason.detail["needed_m"] == 1100

    # at the boundary the orbit just clears the turn; a smaller orbit needs less room
    check(1100.01)
    with pytest.raises(objects.PlanRefused):
        check(1099)
    check(800, radius_m=300)

    # A transition distance shorter than the clearance changes nothing; one longer moves
    # the far edge out with it.
    check(1100.01, transition_m=100)
    with pytest.raises(objects.PlanRefused) as refused:
        check(1299, transition_m=transition_m)
    assert refused.value.reasons[0].detail["needed_m"] == 1300
    check(1300.01, transition_m=transition_m)

    # And the planner refuses it. A pad 800 m north of the boat plan's line 1 corner sits
    # beside the grid, so whatever grid its own budget buys, line 1's first turn is too close.
    boat = _plan_flown_by(P._BlackSwift_S3, _mission_request_launching_from(
        CONST.M1_MOORING_LAT + 0.018, CONST.M1_MOORING_LONG), "boat_for_the_orbit")
    beside = G.destination_point(_geo_first_turn(boat), 0, 800)
    with pytest.raises(objects.PlanRefused) as refused:
        _plan_flown_by(P._BlackSwift_S3, _mission_request_launching_from(beside.y, beside.x), "beside")
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.setting) == ("geometry", "launch")
    assert reason.detail["distance_m"] < reason.detail["needed_m"] == 1300
    assert f"{reason.detail['distance_m']:.0f} m" in reason.message

    # The check is for the default climb point only, for now: the same pad with a climb point
    # the request gives 1.5 km off is built, though line 1's turn is nearer than 1,300 m.
    off = G.destination_point(beside, 0, 1500)
    climb = objects.Waypoint(
        "WP_CLIMB", off.y, off.x, CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        P._BlackSwift_S3.vehicle_cruise_speed, CONST.WAYPOINT_ACTION_CLIMB_ORBIT, "climb", "Climb",
    )
    given = _plan_flown_by(P._BlackSwift_S3, _mission_request_launching_from(
        beside.y, beside.x, climb_waypoint=climb), "beside_given_climb")
    assert given.climb_waypoint is climb
    assert G.distance_between(given.launch_waypoint, _geo_first_turn(given)) < 1300


def test_the_orbit_check_looks_at_geos_turn_before_strat_one(monkeypatch):
    # The orbit holds the turn as geo placed it. Strat 1 then moves the turn farther out, so
    # checking the moved turn would let a closer pad through. The check runs once per fit
    # pass, on geo's turn.
    handed = []
    check = P._check_climb_orbit_clears_line_one

    def spy(launch_wp, line_one_turn, *rest):
        handed.append(line_one_turn)
        check(launch_wp, line_one_turn, *rest)

    monkeypatch.setattr(P, "_check_climb_orbit_clears_line_one", spy)
    plan = P.plan_default_mission("orbit_check_spy")
    assert plan.entry_pushback_m is not None and plan.entry_pushback_m > 0
    assert len(handed) == plan.fit_passes
    assert G.distance_between(handed[-1], _geo_first_turn(plan)) < 1e-3


def test_geos_other_value_errors_stay_engine_errors(monkeypatch):
    # Only geo's "no grid fits" becomes a refusal. Any other ValueError from geo is an engine
    # bug, and planner must let it through as one (decision 4).
    def not_sized(*args, **kwargs):
        raise ValueError("usable_distance_m must be positive")

    monkeypatch.setattr(P, "make_lawnmower_grid_through_m1", not_sized)
    with pytest.raises(ValueError, match="must be positive"):
        P.plan_default_mission("engine_error")


def test_strat_one_is_capped_at_120_degrees_with_a_note():
    # F-1.5, option B. Strat 1's lead-in runs to infinity at a reversal, so it is sized at
    # no more than 120 deg, just past the 117.7 deg the PX4 sweep validated. The plan keeps
    # the true angle and a pilot note says line 1's first images may be banked. A boat 1 km
    # north of M1 arrives at about 163 deg, and was pushed back 891 m before the cap.
    assert CONST.STRAT1_MAX_ARRIVAL_deg == 120
    plan = _plan_flown_by(P._BlackSwift_S3, _mission_request_launching_from(
        CONST.M1_MOORING_LAT + 0.009, CONST.M1_MOORING_LONG), "capped")
    angle = plan.entry_arrival_angle_deg
    wind_ms = plan.mission_request.design_wind_aloft_ms
    assert angle is not None and plan.entry_pushback_m is not None
    assert angle > 120

    assert plan.entry_pushback_m == pytest.approx(A.entry_pushback_m(plan.aircraft, wind_ms, 120))
    assert plan.entry_pushback_m < A.entry_pushback_m(plan.aircraft, wind_ms, angle) / 5

    note = CONST.PILOT_NOTE_STRAT1_CAPPED.format(arrival_deg=angle, cap_deg=120)
    notes: list[str] = list(plan.pilot_notes)
    assert note in notes and f"{angle:.1f} deg" in note
    # after the weather notes, before the hand-offs and the final frame
    handoff = CONST.PILOT_NOTE_HANDOFF.format(
        count=2, times="times", reserve_min=CONST.OPERATOR_HANDOFF_RESERVE_min
    )
    no_forecast = CONST.PILOT_NOTE_NO_FORECAST.format(horizon_days=CONST.NWS_FORECAST_HORIZON_days)
    assert notes.index(no_forecast) == notes.index(note) - 1
    assert notes.index(note) < notes.index(handoff) < notes.index(CONST.RPIC_NOTE_FINAL_FRAME)

    # The default plan's turn is under the cap: its pushback is the plain formula, no note.
    capped_words = CONST.PILOT_NOTE_STRAT1_CAPPED.split("{")[0]
    default = P.plan_default_mission("uncapped")
    assert default.entry_arrival_angle_deg is not None and default.entry_arrival_angle_deg <= 120
    assert default.entry_pushback_m == pytest.approx(
        A.entry_pushback_m(default.aircraft, wind_ms, default.entry_arrival_angle_deg)
    )
    assert not [n for n in default.pilot_notes if n.startswith(capped_words)]

    # The note starts only past the cap: none at exactly 120 deg, one just past it.
    def notes_at(angle_deg):
        return P._pilot_notes(plan.aircraft, plan.weather, wind_ms, CONST.OPERATOR_HANDOFF_RESERVE_min, angle_deg)

    assert not [n for n in notes_at(120) if n.startswith(capped_words)]
    assert len(notes_at(119)) == len(notes_at(120)) == len(notes_at(120.5)) - 1


def test_no_grid_that_fits_is_refused_as_battery():
    # A launch too far from the centre leaves no grid that fits the battery. It is refused
    # (battery), never built and never an engine error (F-1, WP-4). Two ways in:
    import objects

    usable = P._BlackSwift_S3_usable_endurance_m
    default = P.plan_default_mission("battery_reference")
    assert default.climb_duration_min is not None and default.handoff_reserve_min is not None
    phase_m = A.cruise_distance_m(default.aircraft, default.climb_duration_min + default.handoff_reserve_min)

    def refusal_from(distance_m):
        pad = G.destination_point(P._BUILT_IN_SITES["m1"].point, 340, distance_m)
        with pytest.raises(objects.PlanRefused) as refused:
            _plan_flown_by(P._BlackSwift_S3, _mission_request_launching_from(pad.y, pad.x), "too_far")
        (reason,) = refused.value.reasons
        assert reason.rule == "battery"
        assert reason.detail["usable_distance_m"] == pytest.approx(usable)
        return reason

    # The round trip alone is more than the battery, so nothing is left: refused before geo.
    reason = refusal_from(usable / 2 + 5000)
    assert reason.detail["grid_budget_m"] <= 0
    assert "leaves nothing for a grid" in reason.message

    # 1 km is left, too little for any grid: geo's own refusal to size one becomes the reason.
    reason = refusal_from((usable - phase_m - 1000) / 2)
    assert reason.detail["grid_budget_m"] == pytest.approx(1000, abs=1)
    assert "too little for the smallest grid" in reason.message

    # geo's "no grid fits" is its own ValueError subclass, so planner refuses exactly that.
    # geo's other ValueErrors, such as a non-positive budget, stay engine errors.
    payload = P._Calypso_payload

    def grid(distance_m):
        return G.make_lawnmower_grid_through_m1(
            P._BUILT_IN_SITES["m1"], 90, distance_m, CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
            payload.cross_track_fov, payload.cross_track_overlap, payload.off_nadir,
            payload.along_track_fov, payload.along_track_overlap, 600,
        )

    assert issubclass(G.GridDoesNotFit, ValueError)
    with pytest.raises(G.GridDoesNotFit):
        grid(1000)
    with pytest.raises(ValueError) as not_sized:
        grid(0)
    assert not isinstance(not_sized.value, G.GridDoesNotFit)


# ---- Step F-1, WP-6: plan_mission and sites on the request ----------------------------


def _settings(file_values=None):
    # Resolved settings as the entry point will make them: the file's values, nothing on the
    # command line, and the built-in S3 unless the test names another aircraft.
    import settings as S

    values = {"aircraft": "blackswift_s3", **(file_values or {})}
    return S.resolve(values, {setting.key: None for setting in S.SETTINGS})


BOAT_NEAR_M1 = "36.768,-122.020,2"      # ~2 km north of M1, on a deck 2 m above the sea


def test_plan_mission_makes_the_default_plan_from_default_settings():
    # Default settings describe the default mission: the built-in S3 from Terrace Point
    # around M1, on 2026-01-01 at 10:00 Pacific. plan_mission and the plan_default_mission
    # wrapper make the same plan.
    import profiles

    settings = _settings()
    plan = P.plan_mission(settings)
    default = P.plan_default_mission("V2 Plan")

    assert plan.name == settings.value("name") == "V2 Plan"
    assert plan.total_lines == default.total_lines
    assert plan.duration == pytest.approx(default.duration)
    assert [(w.latitude, w.longitude) for w in plan.waypoints] == [
        (w.latitude, w.longitude) for w in default.waypoints
    ]

    # The plan carries what it was made from, and the aircraft as a record, not numbers.
    assert plan.settings is settings
    assert plan.profiles == {"aircraft": profiles.load_aircraft("blackswift_s3")[1]}
    assert default.settings is None and default.profiles is None
    assert P._BlackSwift_S3_record == profiles.load_aircraft("blackswift_s3")[1]


def test_the_waypoints_come_from_the_sites():
    # The request carries Sites, and planner builds the launch and land waypoints from them.
    # The outputs draw the plan's own: the route's first and last, and the centre's marker.
    import outputs

    plan = P.plan_mission(_settings({"launch": BOAT_NEAR_M1, "land": "terrace_point"}))
    request = plan.mission_request
    launch, land, centre = plan.launch_waypoint, plan.land_waypoint, plan.centre_waypoint
    assert launch is not None and land is not None and centre is not None

    assert (request.launch_site.latitude, request.launch_site.longitude, request.launch_site.elevation_m) == (36.768, -122.020, 2)
    assert request.land_site.name == "terrace_point" and request.centre_site.name == "m1"
    # The land is the route's last waypoint. The S3 is a VTOL, so its first is the takeoff
    # point, its transition distance off the launch pad toward the climb point (F-2).
    assert land is plan.waypoints[-1]
    assert plan.waypoints[0] is plan.takeoff_waypoint and plan.takeoff_waypoint is not launch
    assert G.distance_between(launch, plan.takeoff_waypoint) == pytest.approx(300, abs=0.01)
    assert (launch.latitude, launch.longitude) == (36.768, -122.020)
    assert (land.latitude, land.longitude) == (36.94840, -122.06538)
    assert (centre.latitude, centre.longitude) == (36.750, -122.020)
    assert launch.altitude == centre.altitude == request.altitude
    assert land.altitude == CONST.V1_DEFAULT_LAND_ALTITUDE_m

    markers = outputs._poi_markers(plan)
    assert [(m[1], m[2]) for m in markers] == [
        (launch.longitude, launch.latitude), (land.longitude, land.latitude),
        (centre.longitude, centre.latitude),
    ]


def test_a_boat_launch_climbs_and_descends_from_its_own_pads():
    # Each pad has its own elevation (F-1, WP-6). A boat at 2 m that lands at Terrace Point
    # climbs from 2 m and descends to 16 m, each plus the transition height.
    plan = P.plan_mission(_settings({"launch": BOAT_NEAR_M1, "land": "terrace_point"}))
    altitude_m = plan.mission_request.altitude
    transition_m = plan.transition_height_agl_m
    assert transition_m is not None
    assert plan.climb_height_m is not None and plan.descent_height_m is not None

    assert plan.climb_height_m == pytest.approx(altitude_m - (2 + transition_m))
    assert plan.descent_height_m == pytest.approx(altitude_m - (16 + transition_m))
    assert plan.descent_height_m < plan.climb_height_m

    assert plan.climb_duration_min == pytest.approx(A.climb_duration_min(plan.aircraft, plan.climb_height_m))
    assert plan.descent_duration_min == pytest.approx(A.descent_duration_min(plan.aircraft, plan.descent_height_m))
    approach_m = _approach_leg_m(plan)
    assert plan.descent_overrun_min == pytest.approx(
        A.descent_overrun_min(plan.aircraft, plan.descent_height_m, approach_m)
    )

    # The reverse trip lands on the boat, whose short approach can't hold the descent, so the
    # overrun is charged, and on the descent's own height, which is now the larger one.
    back = P.plan_mission(_settings({"land": BOAT_NEAR_M1}))
    assert back.climb_height_m is not None and back.descent_height_m is not None
    assert back.descent_height_m > back.climb_height_m
    approach_m = _approach_leg_m(back)
    assert back.descent_overrun_min is not None and back.descent_overrun_min > 0
    assert back.descent_overrun_min == pytest.approx(
        A.descent_overrun_min(back.aircraft, back.descent_height_m, approach_m)
    )


def test_the_sun_and_the_weather_come_from_the_launch(monkeypatch):
    # Until F-5 the sun and the forecast are taken at the plan's own launch point, and the
    # clear-sky stub carries its coordinates.
    import sun
    import weather

    asked = []
    monkeypatch.setattr(weather, "get_weather", lambda lat, lon, when: asked.append((lat, lon, when)))

    plan = P.plan_mission(_settings({"launch": BOAT_NEAR_M1, "land": "terrace_point"}))
    when = sun.mission_datetime          # the default settings' 2026-01-01 10:00 Pacific
    assert asked == [(36.768, -122.020, when)]
    assert plan.weather.valid_time == when
    assert (plan.weather.latitude, plan.weather.longitude) == (36.768, -122.020)
    assert plan.sun_state.azimuth == pytest.approx(sun.create_sun_state(36.768, -122.020, when).azimuth)


def test_sites_from_a_users_file_and_land_following_launch(tmp_path):
    # A user's site file names its sites, and a land that isn't given is the launch's site.
    path = tmp_path / "boats.json"
    path.write_text(json.dumps({"sites": [
        {"name": "rv_one", "lat": 36.768, "lon": -122.020, "elevation_m": 2},
    ]}))

    plan = P.plan_mission(_settings({"sites": [str(path)], "launch": "rv_one"}))
    assert plan.mission_request.launch_site is plan.mission_request.land_site
    assert plan.mission_request.launch_site.name == "rv_one"
    assert plan.climb_height_m == pytest.approx(plan.descent_height_m)


def test_every_bad_input_is_refused_together():
    # An unknown site, an unknown aircraft and a time a clock change skips come back as one
    # refusal, in that order. The land that only followed the launch adds no second reason.
    import objects

    with pytest.raises(objects.PlanRefused) as refused:
        P.plan_mission(_settings({
            "launch": "nowhere", "aircraft": "blackswift_s4", "date": "2026-03-08", "time": "02:30",
        }))
    reasons = refused.value.reasons
    assert [reason.setting for reason in reasons] == ["launch", "aircraft", "time"]
    assert {reason.rule for reason in reasons} == {"invalid_input"}

    # A bad site file and an unknown centre are collected the same way.
    with pytest.raises(objects.PlanRefused) as refused:
        P.plan_mission(_settings({"sites": ["no/such/sites.json"], "centre": "m2"}))
    assert [reason.setting for reason in refused.value.reasons] == ["sites"]

    # A malformed resolved block is reported even when the aircraft doesn't load.
    with pytest.raises(objects.PlanRefused) as refused:
        P.plan_mission(_settings({"aircraft": "blackswift_s4", "resolved": {}}))
    assert [reason.setting for reason in refused.value.reasons] == ["aircraft", None]
    assert refused.value.reasons[1].detail == {"key": "resolved"}

    # A land that is given is resolved on its own, and the centre after it.
    with pytest.raises(objects.PlanRefused) as refused:
        P.plan_mission(_settings({"land": "pier", "centre": "m2"}))
    assert [reason.setting for reason in refused.value.reasons] == ["land", "centre"]


def test_a_rerun_checks_the_aircraft_and_the_engine_version():
    # A resolved-settings file records the engine version and the aircraft's fingerprint.
    # Re-run with the same of both, the plan is made with no note. A changed fingerprint is
    # refused; a different engine version adds a pilot note; a block that records neither
    # can't be checked, and is refused.
    import objects
    import profiles

    record = profiles.load_aircraft("blackswift_s3")[1]

    def rerun(resolved):
        return P.plan_mission(_settings({"resolved": resolved}))

    same = rerun({"engine_version": CONST.ENGINE_VERSION, "profiles": {"aircraft": record}})
    assert not [note for note in same.pilot_notes if "engine version" in note]
    assert same.settings is not None and same.settings.resolved is not None

    with pytest.raises(objects.PlanRefused) as refused:
        rerun({"engine_version": CONST.ENGINE_VERSION,
               "profiles": {"aircraft": {**record, "sha256": "0" * 64}}})
    (reason,) = refused.value.reasons
    assert (reason.rule, reason.setting) == ("invalid_input", "aircraft")
    assert reason.detail == {"recorded_sha256": "0" * 64, "sha256": record["sha256"]}

    older = rerun({"engine_version": "2.F-0", "profiles": {"aircraft": record}})
    note = CONST.PILOT_NOTE_ENGINE_VERSION_CHANGED.format(
        settings_version="2.F-0", engine_version=CONST.ENGINE_VERSION
    )
    notes: list[str] = list(older.pilot_notes)
    assert note in notes
    assert notes == [*same.pilot_notes[:-2], note, *same.pilot_notes[-2:]]

    for malformed in ({}, {"engine_version": CONST.ENGINE_VERSION}, {"profiles": {"aircraft": record}},
                      {"engine_version": CONST.ENGINE_VERSION, "profiles": {"aircraft": {"ref": record["ref"]}}}):
        with pytest.raises(objects.PlanRefused) as refused:
            rerun(malformed)
        (reason,) = refused.value.reasons
        assert reason.detail == {"key": "resolved"}


def test_the_grid_is_centred_on_the_centre_site():
    # A centre other than M1 moves the grid: the centre line passes over it, and the seed
    # runs out to it and back, so a nearer centre buys lines.
    plan = P.plan_mission(_settings({"centre": "36.800,-122.100,0"}))
    default = P.plan_mission(_settings())
    request = plan.mission_request
    assert (request.centre_site.latitude, request.centre_site.longitude) == (36.800, -122.100)

    (overflight,) = [w for w in plan.waypoints if w.action == CONST.WAYPOINT_ACTION_M1_OVERFLIGHT]
    assert G.distance_between(overflight, request.centre_site) < 1
    assert plan.centre_waypoint is not None
    assert (plan.centre_waypoint.latitude, plan.centre_waypoint.longitude) == (36.800, -122.100)

    seed_m = (G.distance_between(request.launch_site, request.centre_site)
              + G.distance_between(request.centre_site, request.land_site))
    assert plan.climb_duration_min is not None and plan.handoff_reserve_min is not None
    assert plan.usable_endurance_distance_m is not None
    phase_m = A.cruise_distance_m(plan.aircraft, plan.climb_duration_min + plan.handoff_reserve_min)
    assert plan.fit_passes == 1
    assert plan.grid_budget_m == pytest.approx(plan.usable_endurance_distance_m - seed_m - phase_m)
    assert plan.grid_budget_m is not None and default.grid_budget_m is not None
    assert plan.grid_budget_m > default.grid_budget_m


def test_the_plan_is_made_from_the_settings_given():
    # Every setting plan_mission reads reaches the plan: the name, the takeoff time in its
    # own zone, and the design wind.
    plan = P.plan_mission(_settings({
        "name": "dawn_patrol", "date": "2026-06-21", "time": "18:00", "timezone": "UTC",
        "design_wind_ms": 0,
    }))
    assert plan.name == "dawn_patrol"
    assert plan.weather.valid_time == datetime.datetime(2026, 6, 21, 18, 0, tzinfo=datetime.timezone.utc)
    assert plan.mission_request.design_wind_aloft_ms == 0
