"""
planner.py is the "Hub" for the engine. This program puts all of the pieces together.

It is knowledgeable of the other files while each module is not.

planner.py pulls the sun state (sun.py) and grid geometry (geo.py), then converts waypoints from
their geometric form into Waypoint objects so they can be placed into a Mission
Request object. The best corner is picked for the start of the mission route within the grid.
Then, this file returns a candidate plan that is scored.

planner.py stitches the engine's calculations together and presents a candidate.
"""

import itertools
import math

import constants as CONST
import weather
from aircraft_math import (
    max_planned_distance_m, route_duration_min, battery_margin_min, rollout_inset_m,
    entry_pushback_m, waypoint_capture_distance_m, climb_duration_min, descent_duration_min,
    descent_overrun_min, cruise_distance_m, multirotor_inset_m,
)
from geo import (
    make_lawnmower_grid_through_m1, distance_between, bearing_between, destination_point,
    GridDoesNotFit,
)
from objects import Vehicle, Sensor, Waypoint, MissionRequest, Weather, CandidatePlan, PlanRefused, Reason
from profiles import load_aircraft, load_sites, resolve_place
from sun import create_sun_state, resolve_mission_datetime, mission_datetime as DEFAULT_MISSION_DATETIME

# Step 1: Build the components of a candidate plan by assembling the
# objects I need.

# Step 1.1: Assemble the aircraft and get its constraints from aircraft math. The BlackSwift
# S3, a tilt-rotor VTOL, is the default aircraft since Step K-3 (the S2 is end of life). Since
# F-1 (WP-6) it comes from profiles.py's built-in profile, the one source of its numbers, and
# since F-2 that profile is a file, profiles/aircraft/blackswift_s3.json.

_BlackSwift_S3_profile = load_aircraft("blackswift_s3")
_BlackSwift_S3 = _BlackSwift_S3_profile.vehicle
_BlackSwift_S3_record = _BlackSwift_S3_profile.record

# Amount of distance the aircraft can use for its mission (Using the alias function, further docs in aircraft_math.py)
# The reserve is the fixed RTH_SEED_RESERVE_FRACTION (15%). The wind-derived reserve that was
# meant to replace it (_rth_safe_budget, C-2 step 5) was CANCELLED on 2026-09-08, so this
# budget is not RTH-cleared and is not meant to be -- see CLAUDE.md, constraint 4.
_BlackSwift_S3_usable_endurance_m = max_planned_distance_m(
    _BlackSwift_S3, CONST.RTH_SEED_RESERVE_FRACTION
)

# Step 1.2: Assemble the Sensor object. Since F-2 the payload is the aircraft profile's;
# the overlaps stay constants until F-3 makes them settings.


def _payload_sensor(payload):
    """
    The Sensor an aircraft profile's payload describes, with the mission's overlaps.
    """

    return Sensor(
        payload["cross_track_fov_deg"],
        payload["along_track_fov_deg"],
        CONST.V1_DEFAULT_CROSSTRACK_OVERLAP_PCT,
        CONST.V2_DEFAULT_ALONGTRACK_OVERLAP_PCT,
        payload["off_nadir_deg"],
        mounting=payload["mounting"],
        sensor_name=payload["sensor_name"],
    )


_Calypso_payload = _payload_sensor(_BlackSwift_S3_profile.payload)

# Step 1.3: the places. Since F-1 (WP-6) they are Sites, the engine's built-ins from
# profiles/sites.json unless the settings name others; the request carries the sites and
# planner builds the launch and land waypoints from them per plan.

_BUILT_IN_SITES = load_sites()

# Step 1.4: the date/time dependent objects are built per run by a builder function.


def _build_dated_objects(mission_datetime, design_wind_aloft_ms=CONST.DEFAULT_DESIGN_WIND_ALOFT_ms,
                         launch_site=None, land_site=None, centre_site=None):
    """
    Build the objects that depend on the mission datetime -- sun state, mission request
    and weather -- and return them with the sun azimuth. The mission request also carries
    the design wind, the RPIC's planning input at flight altitude, and the three sites:
    by default the built-in Terrace Point for launch and land and M1 for the centre. The
    sun and the weather come from the plan's own launch site until F-5.
    """

    launch_site = launch_site or _BUILT_IN_SITES["terrace_point"]
    land_site = land_site or launch_site
    centre_site = centre_site or _BUILT_IN_SITES["m1"]

    sun_state = create_sun_state(launch_site.latitude, launch_site.longitude, mission_datetime)

    mission_request = MissionRequest(
        mission_name="V2 Generated Mission",
        launch_site=launch_site,
        land_site=land_site,
        centre_site=centre_site,
        altitude_m=CONST.V1_DEFAULT_AIRCRAFT_ALTITUDE_m,
        valid_time=mission_datetime,
        design_wind_aloft_ms=design_wind_aloft_ms,
        require_m1_overflight=True,
        notes="V2 Grid",
    )

    # Ask the weather leaf for live NWS data; it returns None when weather cannot be
    # produced (out of forecast horizon, or any fetch/parse failure).
    mission_weather = weather.get_weather(launch_site.latitude, launch_site.longitude, mission_datetime)

    # Fallback: the V1-style clear-sky / zero-wind stub, so a plan is always produced.
    if mission_weather is None:
        mission_weather = Weather(
            launch_site.latitude,
            launch_site.longitude,
            mission_datetime,
            CONST.V1_DEFAULT_MISSION_CLOUD_COVER,
            CONST.DEFAULT_ZERO_WIND,
            CONST.DEFAULT_WIND_DIRECTION_deg,
            CONST.DEFAULT_WIND_GUST_ms,
            CONST.DEFAULT_VISIBILITY_m,
            CONST.DEFAULT_WEATHER_CONDITION,
        )

    mission_az = sun_state.azimuth

    return (sun_state, mission_request, mission_weather, mission_az)


def _site_name(site, role):
    # "terrace_point" -> "Terrace-Point-Launch"; a "lat,lon,elevation_m" place has no name.
    if site.name is None:
        return role
    return "-".join(part.capitalize() for part in site.name.split("_")) + f"-{role}"


def _site_waypoints(mission_request: MissionRequest, cruise_speed_ms):
    """
    The launch, land and centre waypoints, built from the request's sites (F-1, WP-6), as
    the module singletons were before: the launch at mission altitude, the land at
    V1_DEFAULT_LAND_ALTITUDE_m, and the centre the M1 overflight marker.
    """

    launch_site = mission_request.launch_site
    land_site = mission_request.land_site
    centre_site = mission_request.centre_site

    launch_wp = Waypoint(
        "WP000", launch_site.latitude, launch_site.longitude, mission_request.altitude,
        cruise_speed_ms, CONST.WAYPOINT_ACTION_LAUNCH, "Launch point", _site_name(launch_site, "Launch"),
    )
    land_wp = Waypoint(
        "WP_END", land_site.latitude, land_site.longitude, CONST.V1_DEFAULT_LAND_ALTITUDE_m,
        cruise_speed_ms, CONST.WAYPOINT_ACTION_LAND, "land waypoint", _site_name(land_site, "Land"),
    )
    centre_wp = Waypoint(
        "WP_M1", centre_site.latitude, centre_site.longitude, mission_request.altitude,
        cruise_speed_ms, CONST.WAYPOINT_ACTION_M1_OVERFLIGHT, "grid centre", _site_name(centre_site, "Centre"),
    )
    return launch_wp, land_wp, centre_wp


def _candidate_orientation(sun_az):
    """
    Return the two candidate grid orientations for a sun azimuth, as a tuple: the headings
    SCIENCE_RELATIVE_AZIMUTH_deg either side of the sun. Both are valid for science lines;
    _pick_best_orientation scores them and breaks the tie.
    """

    # NOTE (V2C): with the along-track mount the target is 90 deg of relative
    # azimuth, so these two candidates come out 180 deg apart -- the SAME grid
    # axis flown in opposite directions, not two distinct grids. The pair is kept
    # because _pick_best_orientation still uses it to resolve the entry corner,
    # and because a future target != 90 would separate them again.

    potential_orientation_one = (
        sun_az + CONST.SCIENCE_RELATIVE_AZIMUTH_deg
    ) % CONST.AZIMUTH_THREE_SIXTY

    potential_orientation_two = (
        sun_az - CONST.SCIENCE_RELATIVE_AZIMUTH_deg
    ) % CONST.AZIMUTH_THREE_SIXTY

    return (potential_orientation_one, potential_orientation_two)


def _score_glint(potential_orientation_deg, sun_az_deg):
    """
    The engine's ONLY ranking function so far (Step D adds cloud cover). Golf-style glint
    penalty: 0 = perfect (the leg sits exactly SCIENCE_RELATIVE_AZIMUTH_deg off the sun
    azimuth), higher = worse. No orientation can score below zero.

    Scored against the target AND its mirror (360 - target) because glint
    geometry is symmetric about the solar principal plane -- sun off the left
    shoulder is as good as sun off the right.

    potential_orientation_deg: heading flown on the leg (0..360)
    sun_az_deg: sun azimuth at the mission time (0..360)
    """

    # finds how far off each azimuth candidate heading is from the desired 0 score.
    azimuth_delta = (potential_orientation_deg - sun_az_deg) % CONST.AZIMUTH_THREE_SIXTY

    mirror_azimuth_deg = CONST.FULL_CIRCLE_DEG - CONST.SCIENCE_RELATIVE_AZIMUTH_deg

    # _angular_distance wraps correctly for ANY target; a raw abs() difference
    # only happened to work for the old 135/225 pair.
    return min(
        _angular_distance(azimuth_delta, CONST.SCIENCE_RELATIVE_AZIMUTH_deg),
        _angular_distance(azimuth_delta, mirror_azimuth_deg),
    )


def _score_candidate(potential_orientation_candidate_deg, sun_az):
    """
    Score a candidate orientation by its science leg's deviation from the target relative
    azimuth.
    """

    science_leg_score = _score_glint(potential_orientation_candidate_deg, sun_az)

    return science_leg_score


def _passes_glint_gate(score):
    """
    Whether a candidate's score is within V1_GLINT_TOLERANCE_DEG. Candidates that fail are
    dropped by _pick_best_orientation.
    """

    return score <= CONST.V1_GLINT_TOLERANCE_DEG


def _build_grid_for_orientation(
    orientation_deg, mission_request: MissionRequest, payload: Sensor, usable_distance_m,
    collection_inset_m
):
    """
    Thin wrapper around geo.make_lawnmower_grid_through_m1 that pulls the grid
    parameters out of the mission/payload objects for a single orientation.

    Returns geo's (flight_lines, route_points, metrics) tuple unchanged.
    """

    if payload.mounting != CONST.SENSOR_MOUNT_ALONG_TRACK:
        raise ValueError(f"V2 only allows for along track payload mounting in accordance with geo.py math; Sensor declares: {payload.mounting}")

    return make_lawnmower_grid_through_m1(
        mission_request.centre_site,
        orientation_deg,
        usable_distance_m,
        mission_request.altitude,
        payload.cross_track_fov,
        payload.cross_track_overlap,
        off_nadir_deg=payload.off_nadir,
        along_track_fov_deg=payload.along_track_fov,
        along_track_overlap_pct=payload.along_track_overlap,
        collection_inset_m=collection_inset_m,
    )


def _pick_best_orientation(
    candidates: tuple,
    sun_az_deg,
    mission_request: MissionRequest,
    payload: Sensor,
    predicted_grid_distance_m,
    collection_inset_m,
):
    """
    Score both candidate science headings (glint, science-leg only), keep the
    ones that clear the glint gate, build each survivor's grid, and return the
    winner together with its already-built grid so build_candidate_plan never
    rebuilds.

    Tiebreak (the V1 norm, since both ideal candidates score 0): choose the
    orientation whose nearest grid endpoint is closest to the launch point,
    which minimizes the transit leg flown from launch into the grid.

    Returns:
        (winning_orientation_deg, winning_score, flight_lines, route_points, metrics)
    """
    launch_point = mission_request.launch_point

    # Collect (orientation, score) for every candidate that clears the gate.
    gate_passers = []
    for candidate_orientation in candidates:
        candidate_score = _score_candidate(candidate_orientation, sun_az_deg)
        if _passes_glint_gate(candidate_score):
            gate_passers.append((candidate_orientation, candidate_score))

    if len(gate_passers) == 0:
        raise ValueError("No candidate orientations passed the glint gate!")

    # Build each survivor's grid once and keep the one with the closest entry
    # corner. The running-best comparison covers the 1-passer and multi-passer
    # cases uniformly, so no branching is needed here or in the caller.
    best_entry = (
        None  # (corner_dist, orientation, score, flight_lines, route_points, metrics)
    )

    for orientation_deg, orientation_score in gate_passers:
        flight_lines, route_points, metrics = _build_grid_for_orientation(
            orientation_deg, mission_request, payload, predicted_grid_distance_m,
            collection_inset_m
        )
        nearest_corner_dist_m = min(
            distance_between(launch_point, route_points[0]),
            distance_between(launch_point, route_points[-1]),
        )

        if best_entry is None or nearest_corner_dist_m < best_entry[0]:
            best_entry = (
                nearest_corner_dist_m,
                orientation_deg,
                orientation_score,
                flight_lines,
                route_points,
                metrics,
            )

    # Cannot trigger today: gate_passers is non-empty (checked above), so the loop always sets
    # best_entry. Stated in code so a future edit that breaks the invariant fails here, by
    # name, rather than as "cannot unpack None" on the next line.
    if best_entry is None:
        raise ValueError("No grid was built for any gate-passing orientation!")

    _, winning_orientation, winning_score, flight_lines, route_points, metrics = (
        best_entry
    )

    return (winning_orientation, winning_score, flight_lines, route_points, metrics)


def _reorient_to_launch(route_points: list, m1_idx, launch_point: Waypoint):
    """
    Fly the grid forwards or reversed (H + 180), whichever starts at the corner closer to
    the launch point. Returns the route and the M1 index, both adjusted if reversed.
    """

    last_wp_dist_to_launch = distance_between(launch_point, route_points[-1])

    first_wp_dist_to_launch = distance_between(launch_point, route_points[0])

    if last_wp_dist_to_launch < first_wp_dist_to_launch:

        updated_route_list = route_points[::-1]
        updated_m1_idx = len(route_points) - 1 - m1_idx

        return (updated_route_list, updated_m1_idx)
    else:
        return (route_points, m1_idx)


def _apply_entry_pushback(route_points: list, arrival_origin, aircraft: Vehicle, design_wind_aloft_ms):
    """
    Strat 1 (camera rollout fast track, 2026-10): move line 1's first turn waypoint back
    along line 1, so the turn in from the transit has rolled out before the camera starts.
    The distance is aircraft_math.entry_pushback_m at the arrival angle, and it is 0 for a
    turn of 90 deg or less. arrival_origin is where the aircraft comes from: the climb point.

    Since F-1 (WP-4) the angle the pushback is sized for is capped at
    STRAT1_MAX_ARRIVAL_deg (F-1.5, option B). The formula runs to infinity at a reversal,
    and nothing has validated it past the 117.7 deg the PX4 sweep flew. The true angle is
    still returned, and the plan's pilot notes say when the cap applied. Returns
    (route_points, pushback_m, arrival_angle_deg), with only the first point moved.
    """

    first_turn = route_points[0]
    collect_start = route_points[1]

    # The turn at line 1's first waypoint: 0 deg flies straight on, 180 deg reverses.
    inbound_bearing_deg = bearing_between(arrival_origin, first_turn)
    line_bearing_deg = bearing_between(first_turn, collect_start)
    arrival_angle_deg = _angular_distance(inbound_bearing_deg, line_bearing_deg)

    # A multirotor doesn't bank through the turn: it stops at the corner (F-2), so it has
    # nothing to roll out of and Strat 1 doesn't apply. The angle is still reported.
    if aircraft.is_multirotor:
        return (route_points, 0.0, arrival_angle_deg)

    sized_angle_deg = min(arrival_angle_deg, CONST.STRAT1_MAX_ARRIVAL_deg)
    pushback_m = entry_pushback_m(aircraft, design_wind_aloft_ms, sized_angle_deg)

    if pushback_m == 0:
        return (route_points, pushback_m, arrival_angle_deg)

    # Measured from collect_start, so the moved waypoint stays on line 1's own geodesic and
    # sits exactly inset + pushback before the camera starts. Moving it back widens the
    # arrival angle slightly. The formula's margin covers that, so it is not iterated.
    outward_bearing_deg = bearing_between(collect_start, first_turn)
    lead_in_m = distance_between(collect_start, first_turn) + pushback_m
    moved_first_turn = destination_point(collect_start, outward_bearing_deg, lead_in_m)

    return ([moved_first_turn] + route_points[1:], pushback_m, arrival_angle_deg)


def _transition_height_agl_m(aircraft: Vehicle):
    """
    Height above home at which a VTOL transitions to forward flight: its own, or else the
    one every VTOL uses, TRANSITION_REL_m. None for a vehicle that never transitions.
    """

    if not aircraft.is_VTOL:
        return None

    if aircraft.transition_height_agl_m is None:
        return CONST.TRANSITION_REL_m

    return aircraft.transition_height_agl_m


def _climb_orbit_centre_distance_m(orbit_radius_m, takeoff_transition_distance_m):
    """
    How far from the pad the default climb orbit's centre sits: one radius plus the pad
    clearance, so the whole orbit stays clear of the pad, or one radius past a VTOL's takeoff
    transition point when that is further out, so it finishes its transition at or before
    the orbit's near edge (F-2, the user's Q4).
    """

    return max(
        orbit_radius_m + CONST.CLIMB_ORBIT_PAD_CLEARANCE_m,
        (takeoff_transition_distance_m or 0) + orbit_radius_m,
    )


def _default_climb_waypoint(launch_wp: Waypoint, line_one_turn, altitude_m, cruise_speed_ms,
                            orbit_radius_m, takeoff_transition_distance_m=None):
    """
    The centre of the climb orbit when the request gives none, toward line 1's first turn as
    geo placed it, _climb_orbit_centre_distance_m from the pad. It is placed before Strat 1
    moves that turn (F-1, WP-4), so the arrival onto line 1 is measured from where the
    aircraft really comes from.
    """

    departure_bearing_deg = bearing_between(launch_wp, line_one_turn)
    centre = destination_point(
        launch_wp, departure_bearing_deg,
        _climb_orbit_centre_distance_m(orbit_radius_m, takeoff_transition_distance_m)
    )

    return Waypoint(
        "WP_CLIMB",
        centre.y,
        centre.x,
        altitude_m,
        cruise_speed_ms,
        CONST.WAYPOINT_ACTION_CLIMB_ORBIT,
        "climb orbit centre",
        "Climb-Orbit",
    )


def _check_climb_orbit_clears_line_one(launch_wp: Waypoint, line_one_turn, orbit_radius_m,
                                       takeoff_transition_distance_m=None):
    """
    Refuse a plan whose default climb orbit would hold line 1's first turn (F-1, WP-4). The
    orbit's centre sits _climb_orbit_centre_distance_m out from the pad, toward that turn, so
    the turn is inside the orbit when the pad is nearer it than the orbit's far edge, one
    radius further (F-2). This is for now: the user wants a launch inside or too close to the
    grid to have its plan modified instead, a design still to be discussed.
    """

    centre_m = _climb_orbit_centre_distance_m(orbit_radius_m, takeoff_transition_distance_m)
    needed_m = centre_m + orbit_radius_m
    distance_m = distance_between(launch_wp, line_one_turn)

    if distance_m < needed_m:
        raise PlanRefused(Reason(
            "geometry",
            f"Line 1's first turn is {distance_m:.0f} m from the launch, but the climb orbit "
            f"reaches {needed_m:.0f} m out (its centre {centre_m:g} m from the pad, then its "
            f"{orbit_radius_m:g} m radius), so the turn would fall inside it. A climb point or "
            f"a smaller orbit radius, both settings from F-3, would fix it.",
            setting="launch",
            detail={"distance_m": distance_m, "needed_m": needed_m},
        ))


def _check_minimum_legs(waypoints: list, capture_distance_m):
    """
    Refuse a plan with a leg between consecutive waypoints shorter than the vehicle's
    capture distance. The vehicle would move on before reaching the waypoint and skip it,
    camera item and all. This is geometry, not weather: a sizing failure, like a grid too
    small for three lines. Since F-1 (WP-4) the caller hands it the legs actually flown,
    from the climb point on.
    """

    for leg_start, leg_end in zip(waypoints, waypoints[1:]):
        leg_m = distance_between(leg_start, leg_end)

        if leg_m < capture_distance_m:
            raise PlanRefused(Reason(
                "geometry",
                f"The leg from {leg_start.waypoint_ID} to {leg_end.waypoint_ID} is "
                f"{leg_m:.1f} m, shorter than the vehicle's {capture_distance_m:.1f} m "
                f"capture distance, so the vehicle would skip {leg_end.waypoint_ID}.",
                detail={
                    "from": leg_start.waypoint_ID, "to": leg_end.waypoint_ID,
                    "leg_m": leg_m, "capture_distance_m": capture_distance_m,
                },
            ))


"""
PHASES (F-2): the takeoff, climb and homeward waypoints each class of vehicle flies, and the
route as flown in 3D.
"""


def _takeoff_waypoint(launch_wp: Waypoint, climb_waypoint, aircraft: Vehicle, launch_elevation_m,
                      transition_height_agl_m):
    """
    The takeoff item's own point. A VTOL's sits its takeoff transition distance out from the
    pad toward the climb point (QGC's 300 m default), so PX4 knows which way to transition
    (2026-11-06); every other vehicle's is the pad itself, the launch waypoint.
    """

    distance_m = aircraft.takeoff_transition_distance_m or 0
    if not aircraft.is_VTOL or distance_m == 0 or climb_waypoint is None:
        return launch_wp

    point = destination_point(launch_wp, bearing_between(launch_wp, climb_waypoint), distance_m)
    return Waypoint(
        "WP_TAKEOFF", point.y, point.x, launch_elevation_m + transition_height_agl_m,
        aircraft.vehicle_cruise_speed, CONST.WAYPOINT_ACTION_LAUNCH, "takeoff transition point",
        launch_wp.target_name,
    )


def _low_height_agl_m(aircraft: Vehicle, transition_height_agl_m):
    """
    How far above the land site the low waypoint sits: a VTOL's transition height, a
    multirotor's TRANSITION_REL_m (10 m, the user's Q6), and None for a fixed wing, which has
    no low waypoint.
    """

    if aircraft.is_VTOL:
        return transition_height_agl_m
    if aircraft.is_multirotor:
        return CONST.TRANSITION_REL_m
    return None


def _homeward_waypoints(last_grid_wp: Waypoint, land_wp: Waypoint, aircraft: Vehicle,
                        land_elevation_m, low_height_agl_m, altitude_m, descent_height_m,
                        capture_distance_m=None):
    """
    (top_of_descent, low) for the flight home (F-2, the user's Q6). The low waypoint sits
    low_height_agl_m above the land site: a VTOL's its takeoff transition distance out on
    the approach, mirroring its takeoff, and a multirotor's straight over the land point.
    The top of descent sits one descent distance (the descent to the low waypoint, flown at
    cruise) back toward the last grid waypoint, at cruise altitude, and is None when the
    approach is too short to hold the descent. Both None for a fixed wing.

    A vehicle that captures its waypoints early would skip a top of descent within its
    capture distance of the waypoint before or after it, so there it is left out: the
    descent then starts at the last grid waypoint, and the leg still holds it.
    """

    if low_height_agl_m is None:
        return (None, None)

    back_bearing_deg = bearing_between(land_wp, last_grid_wp)
    out_m = (aircraft.takeoff_transition_distance_m or 0) if aircraft.is_VTOL else 0
    approach_m = distance_between(last_grid_wp, land_wp)

    if out_m >= approach_m:
        raise PlanRefused(Reason(
            "geometry",
            f"The last line ends {approach_m:.0f} m from the landing, inside the {out_m:g} m "
            f"the aircraft needs to transition back to hover before it lands.",
            setting="land",
            detail={"approach_m": approach_m, "needed_m": out_m},
        ))

    low_point = destination_point(land_wp, back_bearing_deg, out_m) if out_m > 0 else land_wp.point
    low_wp = Waypoint(
        "WP_LOW", low_point.y, low_point.x, land_elevation_m + low_height_agl_m,
        aircraft.vehicle_cruise_speed, CONST.WAYPOINT_ACTION_LOW_APPROACH, "low waypoint", "Low-Approach",
    )

    vertical_m = low_height_agl_m if aircraft.is_multirotor else 0
    descent_m = cruise_distance_m(aircraft, descent_duration_min(aircraft, descent_height_m - vertical_m))
    leg_m = distance_between(last_grid_wp, low_wp)
    if leg_m <= descent_m:
        return (None, low_wp)
    if capture_distance_m is not None and min(descent_m, leg_m - descent_m) < capture_distance_m:
        return (None, low_wp)

    top_point = destination_point(low_wp, bearing_between(low_wp, last_grid_wp), descent_m)
    top_wp = Waypoint(
        "WP_TOD", top_point.y, top_point.x, altitude_m, aircraft.vehicle_cruise_speed,
        CONST.WAYPOINT_ACTION_TOP_OF_DESCENT, "top of descent", "Top-Of-Descent",
    )
    return (top_wp, low_wp)


def _orbit_point(centre, bearing_deg, radius_m, altitude_m):
    point = destination_point(centre, bearing_deg, radius_m)
    return (point.x, point.y, altitude_m)


def _helix(centre, radius_m, start_bearing_deg, start_altitude_m, end_altitude_m, climb_turn_deg,
           exit_bearing_deg):
    """
    The climb orbit as flown, clockwise (as the loiter item's positive radius commands): a
    helix from start_bearing_deg rising climb_turn_deg of arc to end_altitude_m, then level
    round to exit_bearing_deg, where the aircraft leaves on the tangent. Points every
    FLOWN_PATH_ORBIT_STEP_deg, plus the two ends.
    """

    step = CONST.FLOWN_PATH_ORBIT_STEP_deg
    points = []
    turned = 0.0
    while turned < climb_turn_deg:
        rise = start_altitude_m + (end_altitude_m - start_altitude_m) * turned / climb_turn_deg
        points.append(_orbit_point(centre, start_bearing_deg + turned, radius_m, rise))
        turned += step
    points.append(_orbit_point(centre, start_bearing_deg + climb_turn_deg, radius_m, end_altitude_m))

    level_deg = (exit_bearing_deg - (start_bearing_deg + climb_turn_deg)) % CONST.FULL_CIRCLE_DEG
    turned = step
    while turned < level_deg:
        points.append(_orbit_point(centre, start_bearing_deg + climb_turn_deg + turned, radius_m, end_altitude_m))
        turned += step
    points.append(_orbit_point(centre, exit_bearing_deg, radius_m, end_altitude_m))
    return points


def _flown_path(aircraft: Vehicle, mission_request: MissionRequest, launch_wp, land_wp, takeoff_wp,
                climb_waypoint, orbit_radius_m, transition_height_agl_m, grid_wps, top_wp, low_wp):
    """
    The route as flown in 3D (F-2, the user's Q8): (longitude, latitude, metres above sea
    level) in flight order. A multirotor climbs straight up over the pad and comes straight
    down over the land point. A VTOL climbs to its transition height over the pad, flies out
    to its takeoff point, and climbs a clockwise helix round the climb orbit, leaving on the
    tangent toward line 1. Home, it descends from the top of descent to the low waypoint,
    flies on at that height to the land point, and hovers down. A fixed wing climbs out to
    the orbit and glides straight from the last line to the pad.

    Approximations, stated: the orbit's distance isn't flown in the budget (K-4's rule), and
    when the approach is too short to hold the descent, the overrun is drawn as a vertical
    drop at the low waypoint, where a fixed-wing PX4 vehicle really orbits it down.
    """

    altitude_m = mission_request.altitude
    launch_floor_m = mission_request.launch_site.elevation_m
    land_floor_m = mission_request.land_site.elevation_m
    path = [(launch_wp.longitude, launch_wp.latitude, launch_floor_m)]

    if aircraft.is_multirotor:
        path.append((launch_wp.longitude, launch_wp.latitude, altitude_m))
    else:
        start_m = launch_floor_m + (transition_height_agl_m if aircraft.is_VTOL else CONST.TAKEOFF_REL_m)
        if aircraft.is_VTOL:
            path.append((launch_wp.longitude, launch_wp.latitude, start_m))
            if takeoff_wp is not launch_wp:
                path.append((takeoff_wp.longitude, takeoff_wp.latitude, start_m))

        # The orbit's near edge, facing the pad: a VTOL's takeoff point when its transition
        # distance sets the centre.
        entry_bearing_deg = bearing_between(climb_waypoint, launch_wp)
        climb_m = max(0.0, altitude_m - start_m)
        climb_turn_deg = math.degrees(
            climb_m / aircraft.vehicle_climb_rate * aircraft.vehicle_cruise_speed / orbit_radius_m
        )
        first_turn = grid_wps[0]
        to_line_deg = bearing_between(climb_waypoint, first_turn)
        reach_m = distance_between(climb_waypoint, first_turn)
        tangent_deg = math.degrees(math.acos(min(1.0, orbit_radius_m / reach_m)))
        path.extend(_helix(
            climb_waypoint, orbit_radius_m, entry_bearing_deg, start_m, altitude_m,
            max(climb_turn_deg, 1e-9), (to_line_deg - tangent_deg) % CONST.FULL_CIRCLE_DEG,
        ))

    path.extend((wp.longitude, wp.latitude, wp.altitude) for wp in grid_wps)

    if low_wp is None:
        path.append((land_wp.longitude, land_wp.latitude, land_floor_m))
        return path

    if top_wp is not None:
        path.append((top_wp.longitude, top_wp.latitude, top_wp.altitude))
        path.append((low_wp.longitude, low_wp.latitude, low_wp.altitude))
    else:
        leg_m = distance_between(grid_wps[-1], low_wp)
        reached_m = altitude_m - leg_m / aircraft.vehicle_cruise_speed * aircraft.vehicle_descent_rate
        path.append((low_wp.longitude, low_wp.latitude, max(low_wp.altitude, reached_m)))
        if reached_m > low_wp.altitude:
            path.append((low_wp.longitude, low_wp.latitude, low_wp.altitude))

    if distance_between(low_wp, land_wp) > 0:
        path.append((land_wp.longitude, land_wp.latitude, low_wp.altitude))
    path.append((land_wp.longitude, land_wp.latitude, land_floor_m))
    return path


def _approach_origin(mission_waypoints: list, land_wp: Waypoint):
    # The start of the last leg flown into the land point: the last waypoint before the land
    # that isn't over it (a multirotor's low waypoint is).
    for wp in reversed(mission_waypoints[:-1]):
        if distance_between(wp, land_wp) > 0:
            return wp
    raise ValueError("No waypoint leads to the land point.")


def _join_words(words: list):
    """
    "a", "a and b", "a, b and c": a list as a note reads it.
    """

    if len(words) <= 1:
        return "".join(words)

    return ", ".join(words[:-1]) + " and " + words[-1]


def _forecast_wind_figure(sustained_ms, gust_ms):
    """
    The forecast wind as a pilot note quotes it, from whichever halves are real forecasts.
    """

    if sustained_ms is None:
        return f"gusts of {gust_ms:.1f} m/s"

    if gust_ms is None:
        return f"{sustained_ms:.1f} m/s"

    return f"{sustained_ms:.1f} m/s gusting {gust_ms:.1f} m/s"


def _pilot_notes(aircraft: Vehicle, mission_weather: Weather, design_wind_aloft_ms,
                 handoff_reserve_min, entry_arrival_angle_deg, extra_notes=(),
                 provisional_name=None):
    """
    The notes the RPIC reads with this plan, most urgent first. They report and never
    reject or reshape the plan (constraint 4):

      1. a provisional aircraft profile, a stand-in for the real airframe (F-2), named by
         provisional_name; None when the profile isn't provisional
      2. a wind above the aircraft's wind rating: the design wind aloft, or the forecast's
         sustained wind or gust at 10 m, compared as NWS gives it and never scaled aloft
      3. weather that is not a forecast: no live forecast at all, or the fields NWS has no
         forecast for at the mission time, which weather.py filled with defaults
      4. a turn onto line 1 wider than Strat 1's cap, whose lead-in is sized at the cap,
         so line 1's first images may be banked (F-1, WP-4). Only for a vehicle that banks
         through its turns: a multirotor stops at the corner (F-2)
      5. any extra notes the caller passes, such as plan_mission's re-run on a different
         engine version (F-1, WP-6)
      6. TRIG_MODE=4 on a PX4 vehicle, whose distance triggering needs it (F-2)
      7. the operator hand-offs the plan budgets for, when the profile has any (F-2)
      8. the final frame of each science line

    A default never stands in for a forecast here. A wind that weather.py defaulted is not
    compared with the rating, and the note says it was not checked, because a defaulted
    wind reads as dead calm.
    """

    notes = []

    if provisional_name is not None:
        notes.append(CONST.PILOT_NOTE_PROVISIONAL_AIRCRAFT.format(name=provisional_name))

    rating_ms = aircraft.vehicle_wind_rating
    is_forecast = mission_weather.source == CONST.WEATHER_SOURCE_NWS

    if design_wind_aloft_ms > rating_ms:
        notes.append(CONST.PILOT_NOTE_DESIGN_WIND_OVER_RATING.format(
            design_ms=design_wind_aloft_ms, rating_ms=rating_ms
        ))

    if is_forecast:
        sustained_ms = None if mission_weather.is_stale("windSpeed") else mission_weather.wind_speed
        gust_ms = None if mission_weather.is_stale("windGust") else mission_weather.wind_gusts

        if any(wind_ms is not None and wind_ms > rating_ms for wind_ms in (sustained_ms, gust_ms)):
            notes.append(CONST.PILOT_NOTE_FORECAST_WIND_OVER_RATING.format(
                height_m=CONST.NWS_WIND_HEIGHT_m,
                forecast=_forecast_wind_figure(sustained_ms, gust_ms),
                rating_ms=rating_ms,
            ))

    if not is_forecast:
        notes.append(CONST.PILOT_NOTE_NO_FORECAST.format(
            horizon_days=CONST.NWS_FORECAST_HORIZON_days
        ))

    elif mission_weather.stale_fields:
        # Known fields in the order the labels list them, then any other name as NWS spells it.
        stale = mission_weather.stale_fields
        labels = [label for field, label in CONST.NWS_FIELD_LABELS.items() if field in stale]
        labels += sorted(field for field in stale if field not in CONST.NWS_FIELD_LABELS)

        note = CONST.PILOT_NOTE_DEFAULTED_FIELDS.format(
            fields=_join_words(labels), pronoun="it" if len(labels) == 1 else "them"
        )
        if mission_weather.is_stale("windSpeed"):
            note += CONST.PILOT_NOTE_WIND_UNCHECKED
        notes.append(note)

    if not aircraft.is_multirotor and entry_arrival_angle_deg > CONST.STRAT1_MAX_ARRIVAL_deg:
        notes.append(CONST.PILOT_NOTE_STRAT1_CAPPED.format(
            arrival_deg=entry_arrival_angle_deg, cap_deg=CONST.STRAT1_MAX_ARRIVAL_deg
        ))

    notes.extend(extra_notes)

    if aircraft.firmware_type == CONST.PX4_FIRMWARE_TYPE:
        notes.append(CONST.PILOT_NOTE_TRIG_MODE)

    handoffs = aircraft.operator_handoffs
    if handoffs > 0 and handoff_reserve_min > 0:
        notes.append(CONST.PILOT_NOTE_HANDOFF.format(
            count=handoffs, times="time" if handoffs == 1 else "times", reserve_min=handoff_reserve_min
        ))

    notes.append(CONST.RPIC_NOTE_FINAL_FRAME)

    return tuple(notes)


def _angular_distance(heading1_deg, heading2_deg):
    """
    Smallest angle between two headings, in degrees (0..180).
    """

    return abs(
        (
            ((heading2_deg - heading1_deg) + CONST.DEGREE_ONE_EIGHTY)
            % CONST.FULL_CIRCLE_DEG
            - CONST.DEGREE_ONE_EIGHTY
        )
    )


def _classify_waypoints(
    route_points: list,
    m1_route_idx,
    launch_wp: Waypoint,
    land_wp: Waypoint,
    altitude_m,
    cruise_speed_ms
):
    """
    Walk the route and tag each point with its waypoint action from constants.py, then put
    the launch and land waypoints at either end. Returns the list of Waypoint objects that
    is "the route".
    """

    # Establish a new route list that has each waypoint tagged, as well as a global index
    tagged_route_list = []

    # Sets the launch action then adds it to the list
    if launch_wp.action != CONST.WAYPOINT_ACTION_LAUNCH:
        launch_wp.set_action(CONST.WAYPOINT_ACTION_LAUNCH)

    tagged_route_list.append(launch_wp)

    if land_wp.action != CONST.WAYPOINT_ACTION_LAND:
        land_wp.set_action(CONST.WAYPOINT_ACTION_LAND)

    leg_number = 0

    for leg in itertools.batched(route_points, CONST.V1_POINTS_PER_LINE):

        leg_start = leg_number * CONST.V1_POINTS_PER_LINE

        for local_idx, point in enumerate(leg):

            global_index = leg_start + local_idx

            if global_index == m1_route_idx:

                action = CONST.WAYPOINT_ACTION_M1_OVERFLIGHT
                target_name = "M1"

            elif local_idx in (0, (CONST.V1_POINTS_PER_LINE - 1)):

                action = CONST.WAYPOINT_ACTION_TURN
                target_name = None

            elif local_idx == (CONST.V1_POINTS_PER_LINE // 2):

                action = CONST.WAYPOINT_ACTION_LINE_LABEL
                target_name = None

            elif local_idx == 1:

                action = CONST.WAYPOINT_ACTION_COLLECT_START
                target_name = "Camera On"

            elif local_idx == (CONST.V1_POINTS_PER_LINE - 2):

                action = CONST.WAYPOINT_ACTION_COLLECT_STOP
                target_name = "Camera Off"

            else:

                action = CONST.WAYPOINT_ACTION_TRANSIT
                target_name = None

            tagged_route_list.append(
                Waypoint(
                    f"WP{global_index + 1:03d}",
                    point.y,
                    point.x,
                    altitude_m,
                    cruise_speed_ms,
                    action,
                    target_name=target_name,
                )
            )

        leg_number += 1

    tagged_route_list.append(land_wp)

    return tagged_route_list


def build_candidate_plan(
    mission_aircraft: Vehicle,
    mission_aircraft_endurance_m,
    payload: Sensor,
    mission_request: MissionRequest,
    mission_weather: Weather,
    mission_azimuth,
    mission_sun_state,
    candidate_name,
    extra_notes=(),
    provisional_name=None
):
    """
    Put it all together: send the pre-established objects through the helpers and return
    a finished, scored CandidatePlan. In order:

      1. identify the two candidate orientations
      2. size the collection inset (from the design wind, or a multirotor's acceleration),
         and reserve the transit and the takeoff and landing phases, so geo sizes the grid
         against what is left
      3. pick the best orientation (which builds the lawnmower grid through M1)
      4. reorient the grid so the route starts at the corner closest to launch, place the
         climb point (a vehicle that orbits), then move line 1's first turn waypoint back
         for the turn in from it (Strat 1, a vehicle that banks)
      5. classify each waypoint now that the orientation is final, and place the phase
         waypoints: the takeoff point, the top of descent and the low waypoint (F-2)
      6. measure the real transit and the descent's overrun; if the flight does not fit,
         re-seed and repeat
      7-10. build the CandidatePlan and set its metrics, flown path, pilot notes, duration,
            margin and score

    Since F-1 (WP-4) a plan the aircraft can't fly is refused, never built: PlanRefused
    with a battery reason when no grid fits, or a geometry reason when the climb orbit
    would hold line 1's first turn or a flown leg is shorter than the capture distance.

    Since F-2 the phases follow the vehicle's class (the user's design, 2026-11-06 and
    2026-12-10). A VTOL takes off to its transition height toward a takeoff point its
    transition distance out, climbs in the orbit, and comes home over a top of descent to a
    low waypoint before it lands. A multirotor climbs and lands vertically over the pads,
    stops at each corner, and has no orbit and no Strat 1. A fixed wing keeps K-4's orbit
    climb and glide home. provisional_name names a provisional aircraft profile, for its
    pilot note.
    """

    # Step 1, generate the potential orientation candidates, and the launch and land
    # waypoints from the request's sites (F-1, WP-6)
    mission_potential_orientations = _candidate_orientation(mission_azimuth)
    launch_wp, land_wp, centre_wp = _site_waypoints(mission_request, mission_aircraft.vehicle_cruise_speed)
    orbits = not mission_aircraft.is_multirotor

    # Step 2, size the collection inset, the straight at both ends of every line between
    # the turn waypoint and the camera. A vehicle that banks needs it to roll out of the
    # turn, sized from the plan's own aircraft and the request's design wind, a planning
    # input the RPIC owns. The forecast never sets it (constraint 4). A vehicle that
    # captures its waypoints early starts its camera early by the same distance, so its
    # capture distance replaces PX4's measured early start. A multirotor stops at the
    # corner instead, and needs only the distance to get back up to cruise (F-2, Q7).
    capture_distance_m = waypoint_capture_distance_m(mission_aircraft)

    if mission_aircraft.is_multirotor:
        collection_inset_m = multirotor_inset_m(mission_aircraft)
    elif capture_distance_m is None:
        collection_inset_m = rollout_inset_m(mission_aircraft, mission_request.design_wind_aloft_ms)
    else:
        collection_inset_m = rollout_inset_m(
            mission_aircraft, mission_request.design_wind_aloft_ms,
            camera_early_start_m=capture_distance_m
        )

    # Then size the TAKEOFF AND LANDING PHASES (K-4). A vehicle that orbits climbs from its
    # transition height (from the pad, if it never transitions) to cruise altitude, and a
    # multirotor climbs straight up from the pad; either way the climb costs its whole
    # duration. It descends to the transition height over the land point along the
    # approach, which costs time only where the approach is too short to hold it; a
    # multirotor's last 10 m are vertical, over the pad, and always cost their time (F-2).
    # Each of the profile's operator hand-offs gets a reserve.
    #
    # Heights are AMSL, and since F-1 (WP-6) each pad has its own elevation: the climb
    # starts from the launch's and the descent ends at the land's. A boat launch that lands
    # ashore climbs further than it descends. Two names, two heights, so neither comes to
    # mean the other.
    transition_height_agl_m = _transition_height_agl_m(mission_aircraft)
    low_height_agl_m = _low_height_agl_m(mission_aircraft, transition_height_agl_m)
    vertical_descent_m = (low_height_agl_m or 0) if mission_aircraft.is_multirotor else 0
    orbit_radius_m = mission_aircraft.climb_orbit_radius_m if orbits else None
    if orbits and orbit_radius_m is None:
        raise ValueError("A vehicle that climbs in an orbit needs its climb_orbit_radius_m.")

    climb_height_m = mission_request.altitude - (
        mission_request.launch_site.elevation_m + (transition_height_agl_m or 0)
    )
    descent_height_m = mission_request.altitude - (
        mission_request.land_site.elevation_m + (transition_height_agl_m or 0)
    )

    climb_min = climb_duration_min(mission_aircraft, climb_height_m)
    descent_min = descent_duration_min(mission_aircraft, descent_height_m)
    descent_distance_m = cruise_distance_m(mission_aircraft, descent_min)
    handoff_min = mission_aircraft.operator_handoffs * CONST.OPERATOR_HANDOFF_RESERVE_min

    # The approach is not known until the route is, so the first pass assumes it holds the
    # whole descent above any vertical part. The fit loop charges any overrun it measures.
    phase_reserve_m = cruise_distance_m(
        mission_aircraft, climb_min + handoff_min + descent_duration_min(mission_aircraft, vertical_descent_m)
    )

    # Then RESERVE THE TRANSIT before geo is allowed to size anything.
    #
    # geo.make_lawnmower_grid_through_m1 takes a centre, an orientation and a distance --
    # it does not know where launch is and must not learn, so this subtraction belongs to
    # the hub. The seed runs out to the centre and back to the land point (F-1, WP-4), so a
    # boat launch that lands ashore pays for the landing leg it will fly. Measured against
    # the real entry/exit corners it comes out within ~1% at the Terrace Point geometry, so
    # one pass is normally enough.
    predicted_transit_budget_m = (
        distance_between(mission_request.launch_site, mission_request.centre_site)
        + distance_between(mission_request.centre_site, mission_request.land_site)
    )

    grid_budget_m = mission_aircraft_endurance_m - predicted_transit_budget_m - phase_reserve_m

    # Steps 3-6 run inside the fit loop. A pass that does not fit re-seeds the budget with
    # the transit and phases it MEASURED rather than the ones it estimated. The pass failed
    # because grid + transit + phases exceeded the battery, so the new budget is smaller
    # than the grid that just failed: grid_budget_m strictly shrinks every pass and the
    # loop cannot spin. If nothing is left for a grid, or too little for three lines, the
    # plan is refused: no grid fits this launch point, a sizing failure and not a weather
    # veto.
    for fit_pass in range(1, CONST.TRANSIT_FIT_MAX_PASSES + 1):

        if grid_budget_m <= 0:
            raise PlanRefused(Reason(
                "battery",
                f"The flight to and from the grid, with the takeoff and landing, needs "
                f"{mission_aircraft_endurance_m - grid_budget_m:.0f} m of the aircraft's "
                f"{mission_aircraft_endurance_m:.0f} m of usable distance, which leaves "
                f"nothing for a grid. Launch or land nearer the centre.",
                detail={
                    "usable_distance_m": mission_aircraft_endurance_m,
                    "grid_budget_m": grid_budget_m,
                },
            ))

        # Step 3, pick the winning orientation AND reuse the grid the picker built
        try:
            (
                mission_orientation,
                mission_orientation_score,
                flight_lines,
                route_points,
                metrics,
            ) = _pick_best_orientation(
                mission_potential_orientations,
                mission_azimuth,
                mission_request,
                payload,
                grid_budget_m,
                collection_inset_m,
            )
        except GridDoesNotFit:
            raise PlanRefused(Reason(
                "battery",
                f"After the flight to and from the grid, with the takeoff and landing, "
                f"{grid_budget_m:.0f} m of the aircraft's {mission_aircraft_endurance_m:.0f} m "
                f"of usable distance is left, too little for the smallest grid. Launch or "
                f"land nearer the centre.",
                detail={
                    "usable_distance_m": mission_aircraft_endurance_m,
                    "grid_budget_m": grid_budget_m,
                },
            )) from None

        # Step 4, reorient the grid so the route starts at the corner closest to launch
        route_shapely_waypoints, m1_index = _reorient_to_launch(
            route_points, metrics["m1_route_index"], mission_request.launch_point
        )

        # Step 4 continued, the climb point of a vehicle that orbits: the request's, or by
        # default one toward line 1's first turn as geo placed it (F-1, WP-4), placed by
        # _climb_orbit_centre_distance_m (F-2). It comes before Strat 1, which measures the
        # turn onto line 1 from it, and the default orbit must not hold that turn. A
        # multirotor climbs over the pad and arrives from there.
        if not orbits:
            climb_waypoint = None
        elif mission_request.climb_wp is None:
            _check_climb_orbit_clears_line_one(
                launch_wp, route_shapely_waypoints[0], orbit_radius_m,
                mission_aircraft.takeoff_transition_distance_m,
            )
            climb_waypoint = _default_climb_waypoint(
                launch_wp,
                route_shapely_waypoints[0],
                mission_request.altitude,
                mission_aircraft.vehicle_cruise_speed,
                orbit_radius_m,
                mission_aircraft.takeoff_transition_distance_m,
            )
        else:
            climb_waypoint = mission_request.climb_wp

        departure_origin = climb_waypoint if climb_waypoint is not None else launch_wp

        # Step 4 continued, Strat 1. It needs the final entry corner, so it runs after the
        # reorientation, and before Step 6 measures the transit and the bearings from it.
        route_shapely_waypoints, line_one_pushback_m, entry_arrival_angle_deg = _apply_entry_pushback(
            route_shapely_waypoints,
            departure_origin.point,
            mission_aircraft,
            mission_request.design_wind_aloft_ms
        )

        # Step 5, walk the route and classify each waypoint and assign it an index, then
        # place the phase waypoints around the grid (F-2).
        classified = _classify_waypoints(
            route_shapely_waypoints,
            m1_index,
            launch_wp,
            land_wp,
            mission_request.altitude,
            mission_aircraft.vehicle_cruise_speed
        )
        grid_wps = classified[1:-1]

        takeoff_wp = _takeoff_waypoint(
            launch_wp, climb_waypoint, mission_aircraft,
            mission_request.launch_site.elevation_m, transition_height_agl_m,
        )
        top_wp, low_wp = _homeward_waypoints(
            grid_wps[-1], land_wp, mission_aircraft, mission_request.land_site.elevation_m,
            low_height_agl_m, mission_request.altitude, descent_height_m, capture_distance_m,
        )

        mission_waypoints = (
            [takeoff_wp]
            + ([climb_waypoint] if climb_waypoint is not None else [])
            + grid_wps
            + [wp for wp in (top_wp, low_wp) if wp is not None]
            + [land_wp]
        )

        # Step 6, measure the transit that was ACTUALLY planned, now that the route has
        # been reoriented and the phase waypoints are in it.
        #
        # The outbound leg runs through the climb point (the takeoff point lies on the way),
        # and includes line 1's lead-in, the pushback flown on line 1's axis before the turn
        # waypoint geo placed. geo's grid distance starts at that waypoint, so the lead-in is
        # flown but outside the grid, and the launch point sets its length. Counting it here
        # keeps grid + transit equal to the flight, and lets the re-seed below pay for it.
        # The orbit itself adds time, the climb, but no distance. The return runs along the
        # homeward waypoints, as flown.
        true_outbound_non_grid_transit_m = (
            distance_between(launch_wp, departure_origin)
            + distance_between(departure_origin, grid_wps[0])
            + line_one_pushback_m
        )
        homeward = [grid_wps[-1]] + mission_waypoints[mission_waypoints.index(grid_wps[-1]) + 1:]
        true_returning_non_grid_transit_m = sum(
            distance_between(leg_start, leg_end) for leg_start, leg_end in zip(homeward, homeward[1:])
        )

        # The aircraft leaves the pad for the climb point, or for line 1.
        departure_bearing_deg = bearing_between(launch_wp, departure_origin if orbits else grid_wps[0])

        approach_bearing_deg = bearing_between(_approach_origin(mission_waypoints, land_wp), land_wp)

        true_non_grid_transit_m = (
            true_outbound_non_grid_transit_m + true_returning_non_grid_transit_m
        )

        total_flight_distance_m = (
            true_non_grid_transit_m + metrics["total_grid_distance_m"]
        )

        # The descent is flown along the approach, from the last waypoint to the low
        # waypoint (to the pad, for a fixed wing). Whatever that leg is too short to hold is
        # lost before the transition, on top of the route, and so is a multirotor's last
        # vertical stretch.
        approach_leg_m = distance_between(grid_wps[-1], low_wp if low_wp is not None else land_wp)
        descent_overrun_time_min = descent_overrun_min(
            mission_aircraft, descent_height_m, approach_leg_m, vertical_descent_m
        )

        phase_reserve_m = cruise_distance_m(
            mission_aircraft, climb_min + descent_overrun_time_min + handoff_min
        )

        if total_flight_distance_m + phase_reserve_m <= mission_aircraft_endurance_m:
            break

        grid_budget_m = mission_aircraft_endurance_m - true_non_grid_transit_m - phase_reserve_m

    else:
        # Only reachable if the measured transit keeps growing faster than the budget
        # shrinks, which the geometry does not permit. Fail loudly rather than return a
        # plan the aircraft cannot fly.
        raise ValueError(
            f"Transit-aware grid sizing did not converge in "
            f"{CONST.TRANSIT_FIT_MAX_PASSES} passes against "
            f"{mission_aircraft_endurance_m:.0f} m of usable distance"
        )

    # Step 7, build the candidate plan

    candidate_plan = CandidatePlan(
        candidate_name,
        mission_request,
        mission_aircraft,
        mission_sun_state,
        mission_weather,
        mission_orientation,
        payload,
        mission_waypoints
    )

    # Step 8, set the plan metrics using the object's setter.
    # set_grid_metrics carries geo's grid_budget_m (endurance MINUS transit). The full
    # battery figure is a different number and only the hub knows it, so it is set here.

    candidate_plan.set_grid_metrics(metrics)

    candidate_plan.set_usable_endurance_distance_m(mission_aircraft_endurance_m)

    candidate_plan.set_total_flight_distance_m(total_flight_distance_m)

    candidate_plan.set_transit_distance_m(true_non_grid_transit_m)

    candidate_plan.set_transit_bearings(departure_bearing_deg, approach_bearing_deg)

    candidate_plan.set_entry_pushback(line_one_pushback_m, entry_arrival_angle_deg)

    candidate_plan.set_climb_orbit(climb_waypoint, orbit_radius_m, transition_height_agl_m)

    candidate_plan.set_phase_durations(
        climb_min, descent_min, descent_distance_m, descent_overrun_time_min, handoff_min
    )

    candidate_plan.set_fit_passes(fit_pass)

    candidate_plan.set_site_waypoints(launch_wp, land_wp, centre_wp)

    candidate_plan.set_phase_heights(climb_height_m, descent_height_m)

    candidate_plan.set_phase_waypoints(grid_wps, takeoff_wp, top_wp, low_wp)

    candidate_plan.set_aircraft_provisional(provisional_name is not None)

    candidate_plan.set_flown_path(_flown_path(
        mission_aircraft, mission_request, launch_wp, land_wp, takeoff_wp, climb_waypoint,
        orbit_radius_m, transition_height_agl_m, grid_wps, top_wp, low_wp,
    ))

    candidate_plan.set_pilot_notes(_pilot_notes(
        mission_aircraft, mission_weather, mission_request.design_wind_aloft_ms,
        CONST.OPERATOR_HANDOFF_RESERVE_min, entry_arrival_angle_deg, extra_notes,
        provisional_name,
    ))

    # A vehicle that captures its waypoints early must never be handed a leg it would skip.
    # The legs flown run from the first waypoint off the pad: the leg from the pad is the
    # takeoff, not a waypoint the vehicle captures (F-1, WP-4). A VTOL's takeoff point is
    # off the pad, so its leg to the climb point counts (F-2).
    if capture_distance_m is not None:
        _check_minimum_legs([wp for wp in mission_waypoints if wp is not launch_wp], capture_distance_m)

    # Step 9, calculate the duration of the flight in minutes and then send it to the
    # candidate. This consumes the TOTAL flight distance, not the grid figure -- that
    # substitution is the reporting half of the J-4 transit fix -- plus the phases flown on
    # top of the route: the climb, the descent's overrun and the hand-offs (K-4).

    phase_min = climb_min + descent_overrun_time_min + handoff_min

    candidate_plan_estimated_duration_min = route_duration_min(
        total_flight_distance_m, metrics["total_lines"], mission_aircraft
    ) + phase_min

    # The grid is costed on its own; the transit is the REMAINDER. Every turn penalty is a
    # grid turn, so the transit legs carry none. The phases happen outside the grid, and
    # the remainder picks them up without a second formula that could drift from the
    # first.
    grid_duration_min = route_duration_min(
        metrics["total_grid_distance_m"], metrics["total_lines"], mission_aircraft
    )

    transit_duration_min = candidate_plan_estimated_duration_min - grid_duration_min

    candidate_plan_estimated_battery_margin_min = battery_margin_min(
        mission_aircraft, candidate_plan_estimated_duration_min
    )

    candidate_plan.set_duration_min(candidate_plan_estimated_duration_min)

    candidate_plan.set_grid_duration_min(grid_duration_min)

    candidate_plan.set_transit_duration_min(transit_duration_min)

    candidate_plan.set_battery_margin_min(candidate_plan_estimated_battery_margin_min)

    # Step 10, retrieve the orientation score and send it to the candidate
    candidate_plan.set_score(mission_orientation_score)

    return candidate_plan


def plan_default_mission(candidate_name, mission_datetime=None,
                         design_wind_aloft_ms=CONST.DEFAULT_DESIGN_WIND_ALOFT_ms):
    """
    The default mission for mission_datetime (or the module default), planned for
    design_wind_aloft_ms, the wind at flight altitude in m/s: the built-in S3 from the
    built-in Terrace Point, around M1. Since F-1 (WP-6) plan_mission is the hub's entry from
    settings, and the entry point's since WP-8. This stays as a thin wrapper for the suite.
    """

    # With no datetime, fall back to the module-level V2 default so a plan can be
    # built from just a name (keeps the V1-era one-arg call sites working). The
    # sun resolver has no defaults of its own, so a None datetime is caught here.
    if mission_datetime is None:
        mission_datetime = DEFAULT_MISSION_DATETIME

    # unpacking dated objects:
    sun_state, mission_request, weather_state, sun_az = _build_dated_objects(
        mission_datetime, design_wind_aloft_ms
    )

    return build_candidate_plan(
        mission_aircraft=_BlackSwift_S3,
        mission_aircraft_endurance_m=_BlackSwift_S3_usable_endurance_m,
        payload=_Calypso_payload,
        mission_request=mission_request,
        mission_weather=weather_state,
        mission_azimuth=sun_az,
        mission_sun_state=sun_state,
        candidate_name=candidate_name
    )


"""
PLANNING FROM SETTINGS (F-1, WP-6)
"""


def _collect(reasons, call, *args):
    # The result of call(*args), or None with its refusal's reasons added to `reasons`.
    try:
        return call(*args)
    except PlanRefused as refused:
        reasons.extend(refused.reasons)
        return None


def _resolved_reasons(resolved, aircraft_record):
    """
    Why a re-run of a resolved-settings file can't go ahead, as a list of Reasons: the block
    doesn't record what a run writes, or the aircraft's profile isn't the one the settings
    were written for (its fingerprint changed). aircraft_record is None when the aircraft
    itself didn't load; the block's shape is still checked, so every problem is collected.
    Empty when the re-run can go ahead.
    """

    profiles = resolved.get("profiles")
    recorded = profiles.get("aircraft") if isinstance(profiles, dict) else None
    if (
        not isinstance(resolved.get("engine_version"), str)
        or not isinstance(recorded, dict)
        or not isinstance(recorded.get("sha256"), str)
    ):
        return [Reason(
            "invalid_input",
            "The resolved block doesn't record the engine version and the aircraft's "
            "fingerprint, as a run writes them, so this re-run can't be checked.",
            detail={"key": "resolved"},
        )]

    if aircraft_record is not None and recorded["sha256"] != aircraft_record["sha256"]:
        return [Reason(
            "invalid_input",
            f"The aircraft profile {aircraft_record['ref']} isn't the one these settings were "
            f"written for: its fingerprint has changed since, so this re-run wouldn't make "
            f"the same plan. Remove the resolved block to plan afresh.",
            setting="aircraft",
            detail={"recorded_sha256": recorded["sha256"], "sha256": aircraft_record["sha256"]},
        )]
    return []


def plan_mission(settings):
    """
    The hub's entry since F-1 (WP-6): the plan the resolved settings describe, `settings`
    being a settings.MissionSettings. It loads the sites and resolves the launch, the land
    (the launch's site unless given) and the centre, loads the aircraft, and resolves the
    takeoff time in its zone. Every bad input among them is collected, then refused at once.
    Since F-2 the aircraft is a built-in's name or a path to a profile file, and its payload
    is the profile's.
    On a re-run of a resolved-settings file, a changed aircraft profile is refused too, and
    a different engine version adds a pilot note. Planning itself stops at its first
    refusal (build_candidate_plan). The plan carries the settings and the aircraft's record.
    """

    reasons = []

    sites = _collect(reasons, load_sites, settings.value("sites"))
    places = {}
    if sites is not None:
        places["launch"] = _collect(reasons, resolve_place, settings.value("launch"), sites, "launch")
        # A land that only followed the launch is the launch's site, and shares its fate.
        if settings.source("land") == "default":
            places["land"] = places["launch"]
        else:
            places["land"] = _collect(reasons, resolve_place, settings.value("land"), sites, "land")
        places["centre"] = _collect(reasons, resolve_place, settings.value("centre"), sites, "centre")

    loaded = _collect(reasons, load_aircraft, settings.value("aircraft"))
    mission_datetime = _collect(
        reasons, resolve_mission_datetime,
        settings.value("date"), settings.value("time"), settings.value("timezone"),
    )

    if settings.resolved is not None:
        reasons.extend(_resolved_reasons(settings.resolved, loaded.record if loaded is not None else None))

    if reasons:
        raise PlanRefused(*reasons)

    # Every input resolved, or a reason would have been collected above.
    assert loaded is not None and mission_datetime is not None
    launch_site, land_site, centre_site = places["launch"], places["land"], places["centre"]
    assert launch_site is not None and land_site is not None and centre_site is not None
    aircraft, aircraft_record = loaded.vehicle, loaded.record

    extra_notes = []
    if settings.resolved is not None and settings.resolved["engine_version"] != CONST.ENGINE_VERSION:
        extra_notes.append(CONST.PILOT_NOTE_ENGINE_VERSION_CHANGED.format(
            settings_version=settings.resolved["engine_version"], engine_version=CONST.ENGINE_VERSION
        ))

    sun_state, mission_request, weather_state, sun_az = _build_dated_objects(
        mission_datetime, settings.value("design_wind_ms"), launch_site, land_site, centre_site
    )

    plan = build_candidate_plan(
        mission_aircraft=aircraft,
        mission_aircraft_endurance_m=max_planned_distance_m(aircraft, CONST.RTH_SEED_RESERVE_FRACTION),
        payload=_payload_sensor(loaded.payload),
        mission_request=mission_request,
        mission_weather=weather_state,
        mission_azimuth=sun_az,
        mission_sun_state=sun_state,
        candidate_name=settings.value("name"),
        extra_notes=extra_notes,
        provisional_name=aircraft_record["name"] if loaded.provisional else None,
    )
    plan.set_mission_inputs(settings, {"aircraft": aircraft_record})
    return plan
