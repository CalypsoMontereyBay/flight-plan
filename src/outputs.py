"""
The outputs.py file takes the data from our candidate plan and produces output. It writes
five artifacts:

    KML           for review in QGroundControl, BlackSwift's FMS, or Google Earth. In QGC a
                  KML is VISUALIZATION ONLY -- it does not import as a flyable mission.
    PNG           a visual reference for the RPIC; it serves no other purpose.
    .plan         the QGC mission file (JSON, Step J-5): the one that can be uploaded and
                  flown on a PX4 vehicle.
    .settings.json  the run's resolved settings, itself a valid mission file (F-1, WP-7).
    .kmz          the DJI WPML route file (wpmz/template.kml + wpmz/waylines.wpml in a ZIP),
                  for DJI Pilot 2 / FlightHub 2 / the Cloud API. Research and mapping
                  decisions: claude_prompts/research-dji-wpml.md.

A run writes all five files or none. A sixth artifact -- a PILOT-NOTES document carrying the
wind / crab / return-time reporting -- is planned, deliberately kept OUT of the
machine-readable outputs.

This file does not check if output is "correct", it is simply a black box
that takes the data the engine produces and produces output.

This follows my design of "dumb unidirectionality", meaning that files
are only as knowledgeable of the rest of the program as they have to be
and the engine's pipeline follows a linear, unidirectional computational flow.

**NOTE**: outputs.py may not always be the last link in the chain, once legal
and other sources of validation are needed, its position may change to only produce
output from validated data.
"""

import io
import json
import math
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # the PNG backend must be selected BEFORE pyplot is imported
import matplotlib.pyplot as plt
import simplekml
from simplekml.base import Kmlable

import constants as CONST
from objects import CandidatePlan, Waypoint

# ElementTree's namespace registry is global to the process. Nothing else in the engine
# uses ElementTree, so outputs.py owns it: the default namespace is KML 2.2 and "wpml" is
# DJI's wpmz namespace, the www. forms every known-working route file uses (research file).
ET.register_namespace("", CONST.WPML_KML_NAMESPACE)
ET.register_namespace("wpml", CONST.WPML_WPMZ_NAMESPACE)


"""
============================================================================
==      SECTION 0: SHARED HELPERS (used by BOTH the KML and PNG writers)  ==
============================================================================
"""


def _route_coords(plan: CandidatePlan):
    """
    Walk the candidate plan's route into (lon, lat, alt, action) tuples, one per waypoint,
    in flight order. The shared spine consumed by BOTH write_kml and write_png.
    """

    kml_wp_list = []
    for point in plan.waypoints:

        # Each element in the list is a tuple containing a given waypoint's coordinates, altitude,
        # and action.
        kml_wp = (point.longitude, point.latitude, point.altitude, point.action)
        kml_wp_list.append(kml_wp)

    return kml_wp_list


def _segment_builder(route: list):
    """
    Split the route into (category, points) runs: collect_start opens a science run,
    collect_stop closes it, and everything else is transit. Consecutive runs share their
    boundary point so the drawn polylines connect.
    """

    collecting = False
    current_category = CONST.WAYPOINT_ACTION_TRANSIT
    current_pts = []
    segments = []

    for lon, lat, alt, action in route:

        point = (lon, lat)

        if action == CONST.WAYPOINT_ACTION_COLLECT_START and not collecting:

            current_pts.append(point)   # append the last gray point
            segments.append((current_category, current_pts))

            collecting = True   # starting collection
            current_category = CONST.WAYPOINT_ACTION_SCIENCE

            current_pts = [point]   # The first green point

        elif action == CONST.WAYPOINT_ACTION_COLLECT_STOP and collecting:

            current_pts.append(point)   # append the last green point
            segments.append((current_category, current_pts))

            collecting = False  # stopping collection
            current_category = CONST.WAYPOINT_ACTION_TRANSIT

            current_pts = [point]   # The first gray point

        else:
            current_pts.append(point)  # add everything else

    # flush final run:
    # Do not put inside the loop: will append the list to itself, ballooning the number of line segments incorrectly
    if current_pts:
        segments.append((current_category, current_pts))

    return segments


def run_stamp():
    """
    The timestamp a run's files share: now, to the second (F-1, WP-7). The entry point makes
    one and hands it to every writer, so a run's files never straddle a second.
    """

    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _output_path(plan_name: str, extension: str, out_dir: str = "EMPTY", stamp=None):
    """
    Build a timestamped output path, creating the output directory if it does not exist.
    The stamp is the run's (run_stamp), or now when none is given.
    """

    # "EMPTY" is the sentinel for "caller gave no directory" -> fall back to the
    # configured default output directory from constants.
    if out_dir == "EMPTY":
        out_dir = CONST.OUTPUT_DIRECTORY

    # Always make sure the resolved directory exists (idempotent).
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    output_path = f"{out_dir}/{plan_name}_{stamp or run_stamp()}.{extension}"

    return output_path


def _metrics_caption(plan: CandidatePlan):
    """
    The plan's headline metrics as one comma-separated line, for the KML description and
    the PNG title.
    """

    return f"{plan.chosen_orientation:.2f}, {plan.score:.2f}, {plan.grid_area_m2:.4f}, {plan.total_lines}, {plan.duration:.2f}, {plan.margin:.2f}"


"""
============================================================================
==              SECTION 1: PNG HELPERS                                    ==
============================================================================
"""


def _route_extent(route: list):
    """
    Geographic bounds of the route, (min lon, max lon, min lat, max lat), for placing PNG
    elements such as the sun arrow.
    """

    lons = []

    lats = []

    # length checking route to gracefully handle a case in which an error
    # has occurred and the helper receives an empty route list.
    if not route:

        raise ValueError("Route list is empty and it should not be!")

    else:

        for point in route:

            lons.append(point[0])
            lats.append(point[1])

        return (min(lons), max(lons), min(lats), max(lats))


def _site_waypoints(plan: CandidatePlan):
    """
    The plan's launch, land and centre waypoints, which planner builds from the request's
    sites and sets on every plan (F-1, WP-6). A plan without them wasn't made by planner.
    """

    launch_wp, land_wp, centre_wp = plan.launch_waypoint, plan.land_waypoint, plan.centre_waypoint
    if launch_wp is None or land_wp is None or centre_wp is None:
        raise ValueError("The plan has no site waypoints; only a plan planner built can be drawn.")
    return launch_wp, land_wp, centre_wp


def _poi_markers(plan: CandidatePlan):
    """
    The launch, land and M1 points of interest as (action, lon, lat, alt) tuples.
    """

    launch_wp, land_wp, centre_wp = _site_waypoints(plan)

    poi_list = []

    poi_list.append(
        (
            launch_wp.action,
            launch_wp.longitude,
            launch_wp.latitude,
            launch_wp.altitude,
        )
    )

    poi_list.append(
        (
            land_wp.action,
            land_wp.longitude,
            land_wp.latitude,
            land_wp.altitude,
        )
    )

    poi_list.append(
        (
            centre_wp.action,
            centre_wp.longitude,
            centre_wp.latitude,
            centre_wp.altitude,
        )
    )

    return poi_list


def _png_color(category: str):
    """
    Map a segment category to a matplotlib color for the PNG route.

    NOTE: write_kml does NOT call this -- it applies simplekml.Color directly. Keeping the
    science=green / transit=gray choice here documents the shared color convention in one
    place so the two outputs stay visually consistent.
    """

    if category == CONST.WAYPOINT_ACTION_SCIENCE:

        return "green"

    else:

        return "gray"


def _sun_vector(sun_az_deg, length, latitude_deg):
    """
    Convert a sun azimuth into the (dx, dy) of the PNG's sun-position arrow.
    """

    # math.sin/cos expect RADIANS; azimuth comes in as degrees (0 = north,
    # clockwise), so convert first. dx uses sin, dy uses cos so the arrow
    # points along the compass bearing with north = +y.
    sun_az_rad = math.radians(sun_az_deg)

    # LATITUDE CORRECTION: dx/dy are DEGREES of lon/lat, and a degree of longitude
    # is shorter on the ground than a degree of latitude by cos(lat). The axes carry
    # the matching aspect (1/cos(lat)), so without dividing dx by cos(lat) the arrow
    # renders ~5.5 deg off true at Monterey -- it drew the sun-to-track angle as 84.5
    # deg when the plan actually holds 90.0. The flight lines are unaffected because
    # they are real geodesic points; only this synthetic vector needed the correction.
    dx = (length * math.sin(sun_az_rad)) / math.cos(math.radians(latitude_deg))

    dy = length * math.cos(sun_az_rad)

    return (dx, dy)


def write_kml(plan: CandidatePlan, out_dir: str = "EMPTY", stamp=None):
    """
    Write the plan's route and points of interest as a KML, and return its path.

    QGC REMINDER: a KML uploaded to QGroundControl is VISUALIZATION ONLY. QGC draws the
    LineStrings/Placemarks for review, but it does NOT turn them into a flyable mission.
    The flyable file is the QGC ".plan" that write_qgc_plan writes; this KML is for
    human/Google Earth review.
    """

    launch_wp, land_wp, centre_wp = _site_waypoints(plan)

    # Section #1: Prep -- establish the kml, get the route list, the line segments, and
    # the output path.

    # simplekml numbers every element from a counter that lasts the whole Python process, so
    # a second KML made in the same process would get different ids. Restarting it makes the
    # file a function of the plan alone, the same however many plans came before (F-1, WP-9:
    # CLI and mission file must write identical files).
    Kmlable._globalid = 0
    kml = simplekml.Kml()

    route = _route_coords(plan)

    # _segment_builder expects the (lon, lat, alt, action) tuples from
    # _route_coords -- NOT raw Waypoint objects (those aren't subscriptable).
    segments = _segment_builder(route)

    path = _output_path(plan.name, CONST.EXTENSION_KML, out_dir, stamp)

    # Section #2: Set the document name and metadata

    kml.document.name = plan.name

    kml.document.description = _metrics_caption(plan)

    # Section #3: Draw the route

    for category, pts in segments:

        ls = kml.newlinestring(name=category)

        # IF YOU OPEN THIS FILE IN A CODE EDITOR WITH PYLANCE: there is no error in the lines
        # that set .coords, .extrude and .altitudemode. simplekml uses its own special syntax
        # rules and logic that make this valid, so the pyright warning is disabled per line.

        ls.coords = pts  # type: ignore

        ls.extrude = 0  # pyright: ignore[reportAttributeAccessIssue]

        ls.altitudemode = (
            simplekml.AltitudeMode.relativetoground
        )  # pyright: ignore[reportAttributeAccessIssue]

        ls.style.linestyle.width = 3

        if category == CONST.WAYPOINT_ACTION_SCIENCE:

            ls.style.linestyle.color = simplekml.Color.green

        else:

            ls.style.linestyle.color = simplekml.Color.gray

    # Section #4: Markers at POIs

    # Establish each POI
    launch_marker = kml.newpoint(name=launch_wp.action)

    land_marker = kml.newpoint(name=land_wp.action)

    m1_marker = kml.newpoint(name=centre_wp.action)

    # Set the coordinates and altitude of each POI
    launch_marker.coords = [  # pyright: ignore[reportAttributeAccessIssue]
        (
            launch_wp.longitude,
            launch_wp.latitude,
            launch_wp.altitude,
        )
    ]

    land_marker.coords = [  # pyright: ignore[reportAttributeAccessIssue]
        (
            land_wp.longitude,
            land_wp.latitude,
            land_wp.altitude,
        )
    ]

    m1_marker.coords = [  # pyright: ignore[reportAttributeAccessIssue]
        (
            centre_wp.longitude,
            centre_wp.latitude,
            centre_wp.altitude,
        )
    ]

    # Set the altitude mode of each POI
    launch_marker.altitudemode = (
        simplekml.AltitudeMode.relativetoground
    )  # pyright: ignore[reportAttributeAccessIssue]

    land_marker.altitudemode = (
        simplekml.AltitudeMode.relativetoground
    )  # pyright: ignore[reportAttributeAccessIssue]

    m1_marker.altitudemode = (
        simplekml.AltitudeMode.relativetoground
    )  # pyright: ignore[reportAttributeAccessIssue]

    # Set the styling of each POI
    launch_marker.style.iconstyle.color = simplekml.Color.green

    land_marker.style.iconstyle.color = simplekml.Color.red

    m1_marker.style.iconstyle.color = simplekml.Color.coral

    # Section #5: Save and return

    # J-6 WARNING GATE: kml.save() opens its file with codecs.open(), which Python 3.14
    # deprecates, so every write_kml run printed a DeprecationWarning. kml.kml() returns the
    # exact string save() writes, so we write it ourselves instead: UTF-8, and newline="" so
    # line endings stay "\n" on Windows too, exactly as save()'s binary-mode write left them.
    with open(path, "w", encoding="utf-8", newline="") as kml_file:
        kml_file.write(kml.kml())

    return path


def write_png(plan: CandidatePlan, out_dir: str = "EMPTY", stamp=None):
    """
    Draw the plan as a PNG for the RPIC, and return its path. Same spine as write_kml;
    the only differences are output-type dependent.
    """

    _, _, centre_wp = _site_waypoints(plan)

    # Step 0, establish the png infrastructure by calling the helpers

    route = _route_coords(plan)

    segments = _segment_builder(route)

    path = _output_path(plan.name, CONST.EXTENSION_PNG, out_dir, stamp)

    pois = _poi_markers(plan)

    geo_bounds = _route_extent(route)

    # Step 1: establish the plot for the png and set its bounds and settings

    figures, axes = plt.subplots(figsize=(8, 8))

    axes.set_aspect(1 / math.cos(math.radians(CONST.M1_MOORING_LAT)))

    axes.set_xlabel("Longitude")

    axes.set_ylabel("Latitude")

    lower_lon, upper_lon, lower_lat, upper_lat = geo_bounds

    # Margin must be a fraction of the SPAN, not of the coordinate value.
    # (lon ~ -121.9, so lon * 0.05 would shove the view ~6 degrees sideways.)
    lon_margin = (upper_lon - lower_lon) * CONST.PNG_PLOTTING_MARGIN
    lat_margin = (upper_lat - lower_lat) * CONST.PNG_PLOTTING_MARGIN

    axes.set_xlim(lower_lon - lon_margin, upper_lon + lon_margin)
    axes.set_ylim(lower_lat - lat_margin, upper_lat + lat_margin)

    # Step 2: draw the route on the PNG, one polyline per segment:

    seen_cats = set()

    for category, points in segments:

        # each segment is its OWN list of (lon, lat) points -> unpack per segment
        xs = [pt[0] for pt in points]
        ys = [pt[1] for pt in points]

        color = _png_color(category)

        # label each category only once so the legend isn't flooded
        if category not in seen_cats:
            label = category
        else:
            label = None

        axes.plot(xs, ys, color=color, linewidth=1.5, label=label)

        seen_cats.add(category)

    # Step 3: Draw the markers:

    # _poi_markers labels each POI with its waypoint ACTION, so the style dict
    # must be keyed on the action strings (M1's action is "m1_overflight",
    # not "M1") or every M1 marker would KeyError.
    style = {
        CONST.WAYPOINT_ACTION_LAUNCH: ("^", "green"),
        CONST.WAYPOINT_ACTION_LAND: ("v", "red"),
        CONST.WAYPOINT_ACTION_M1_OVERFLIGHT: ("*", "coral"),
    }

    # alt has to be unpacked but it is not used
    for label, lon, lat, alt in pois:

        symbol, color = style[label]

        axes.scatter(lon, lat, marker=symbol, c=color, s=120, label=label, zorder=5)

    # Step 4: Sun Arrow visualizer:

    sun_az = plan.sun_state.azimuth

    span = max((upper_lon - lower_lon), (upper_lat - lower_lat))

    dx, dy = _sun_vector(
        sun_az,
        length=(0.15 * span),
        latitude_deg=centre_wp.latitude,
    )

    axes.annotate(
        "",
        xy=(
            (centre_wp.longitude + dx),
            (centre_wp.latitude + dy),
        ),
        xytext=(
            centre_wp.longitude,
            centre_wp.latitude,
        ),
        arrowprops=dict(color="orange", width=2),
    )

    # text() needs (x, y, string); anchor the label at the sun-arrow tip.
    axes.text(
        centre_wp.longitude + dx,
        centre_wp.latitude + dy,
        f"sun azimuth: {sun_az:.0f} deg",
        color="orange",
    )

    # Step 5: Put the title, Legend, and Grid

    axes.set_title(
        f"{plan.name}\nCaption Values in Order (L -> R): Chosen Orientation, Plan Score, Grid Area (m^2), Total Line Number, Plan Duration (minutes), Battery Margin Remaining (mins)\n{_metrics_caption(plan)}"
    )

    axes.legend(loc="best")

    axes.grid(True, alpha=0.3)

    # Save the figure and return the path

    figures.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(figures)

    return path


"""
============================================================================
==                   SECTION 2: JSON HELPERS + WRITER                     ==
============================================================================
"""


def _nav(wp: Waypoint):
    """
    The most standard item a CFE plan can have -- a plain cruise waypoint -- in
    vehicle-neutral form. Most of a plan's items are these, so the helper keeps
    _plan_items' loop short.
    """

    return {
        "Keyword": "nav",
        "Alt_Frame_Ref": "AMSL",
        "Latitude": wp.latitude,
        "Longitude": wp.longitude,
        "Altitude_m": wp.altitude
    }


def _plan_items(plan: CandidatePlan):
    """
    Walk the waypoints and build the vehicle-neutral item list: the "translation layer"
    that the QGC serializer (and any future dialect) turns into MAVLink commands once the
    vehicle is known. One waypoint can become two items: collect_start and collect_stop
    each add a camera item after their nav item.

    ITEM SHAPE:
      1. ALL ITEMS CONTAIN AT LEAST: {Keyword, Alt_Frame_Ref, Source_Action}
      2. POSITIONAL ITEMS ALSO CONTAIN: {Latitude, Longitude, Altitude_m}
      3. CAMERA ITEMS CONTAIN {Trigger_Distance_m} INSTEAD
      4. THE LOITER ITEM ALSO CONTAINS {Radius_m}; THE SPEED ITEM CONTAINS {Speed_ms} (F-2)

    **NOTE** MAVLink does not require position info for camera commands.

    Since F-2 the waypoints carry each class's phases, and each becomes its item: the climb
    orbit a loiter-to-altitude item, and the top of descent and the low waypoint plain nav
    items. A multirotor's takeoff adds a speed item, because PX4 otherwise flies its
    MPC_XY_CRUISE default rather than the cruise speed the plan was costed at.
    """

    planned_items = []
    aircraft = plan.aircraft

    for wp in plan.waypoints:

        if wp.action == CONST.WAYPOINT_ACTION_LAUNCH:
            # A VTOL climbs vertically to its takeoff altitude and transitions there, so its
            # takeoff altitude is the transition height the plan carries. A multirotor climbs
            # straight up to the mission altitude, above home (F-2); a fixed wing climbs out.
            if aircraft.is_multirotor:
                takeoff_altitude_m = plan.mission_request.altitude - plan.mission_request.launch_site.elevation_m
            elif plan.transition_height_agl_m is None:
                takeoff_altitude_m = CONST.TAKEOFF_REL_m
            else:
                takeoff_altitude_m = plan.transition_height_agl_m

            items = [{"Keyword": "takeoff", "Alt_Frame_Ref": "RELATIVE",
                      "Latitude": wp.latitude, "Longitude": wp.longitude,
                      "Altitude_m": takeoff_altitude_m}]

            if aircraft.is_multirotor:
                items.append({"Keyword": "speed", "Alt_Frame_Ref": "MISSION",
                              "Speed_ms": aircraft.vehicle_cruise_speed})

        elif wp.action == CONST.WAYPOINT_ACTION_CLIMB_ORBIT:
            items = [{**_nav(wp), "Keyword": "loiter_to_alt", "Radius_m": plan.climb_orbit_radius_m}]

        elif wp.action == CONST.WAYPOINT_ACTION_LAND:
            items = [{"Keyword": "land", "Alt_Frame_Ref": "RELATIVE",
                      "Latitude": wp.latitude, "Longitude": wp.longitude,
                      "Altitude_m": CONST.LANDING_REL_m}]

        elif wp.action == CONST.WAYPOINT_ACTION_COLLECT_START:
            items = [_nav(wp),
                     {"Keyword": "cam_on", "Alt_Frame_Ref": "MISSION",
                      "Trigger_Distance_m": plan.camera_trigger_distance_m}]

        elif wp.action == CONST.WAYPOINT_ACTION_COLLECT_STOP:
            items = [_nav(wp),
                     {"Keyword": "cam_off", "Alt_Frame_Ref": "MISSION",
                      "Trigger_Distance_m": 0}]

        else:
            items = [_nav(wp)]

        for item in items:
            item["Source_Action"] = wp.action

        planned_items.extend(items)

    return planned_items


def _qgc_params(item, is_vtol):
    """
    Build the seven-element QGC params array for one neutral item, depending on its keyword
    and the vehicle class. An unknown keyword raises.
    """

    keyword = item["Keyword"]

    if keyword == "takeoff":
        if is_vtol:
            return [0, CONST.TRANSITION_HEADING_SETTING, 0, CONST.TRANSITION_YAW_deg,
                    item["Latitude"], item["Longitude"], item["Altitude_m"]]

        else:
            return [CONST.TAKEOFF_PITCH_deg, 0, 0, CONST.TAKEOFF_YAW_deg,
                    item["Latitude"], item["Longitude"], item["Altitude_m"]]

    if keyword == "land":
        if is_vtol:
            return [CONST.LANDING_BEHAVIOR, 0, CONST.APPROACH_AMSL_m, CONST.VTOL_LANDING_YAW_deg,
                    item["Latitude"], item["Longitude"], item["Altitude_m"]]

        else:
            return [CONST.ABORT_REL_m, 0, 0, CONST.LAND_YAW_deg,
                    item["Latitude"], item["Longitude"], item["Altitude_m"]]

    if keyword in ("cam_on", "cam_off"):
        return [item["Trigger_Distance_m"], CONST.CAM_SHUTTER_INTEGRATION_millis, CONST.CAM_TRIGGER_ONCE_IMMEDIATELY, CONST.TARGET_CAM_ID,
                0, 0, 0]

    if keyword == "loiter_to_alt":
        return [CONST.LOITER_HEADING_REQUIRED, item["Radius_m"], 0, CONST.LOITER_EXIT_TANGENT,
                item["Latitude"], item["Longitude"], item["Altitude_m"]]

    if keyword == "speed":
        return [CONST.SPEED_TYPE_GROUND, item["Speed_ms"], CONST.SPEED_THROTTLE_NO_CHANGE, 0,
                0, 0, 0]

    if keyword == "nav":
        return [CONST.HOLD_TIME_s, CONST.ACCEPTANCE_RADIUS_m, CONST.PASS_RADIUS_m, CONST.WP_YAW_deg,
                item["Latitude"], item["Longitude"], item["Altitude_m"]]

    raise ValueError(f"Invalid Keyword detected: {keyword}.")


"""
========================================================================================
"""

# The QGC lookup tables below link CFE item keywords and altitude references to the
# integers QGC expects.

# TABLE #1: Keyword -> Command:

# Order: "Keyword" : (Non_VTOL, VTOL)

_QGC_COMMAND = {

    "nav": (CONST._QGC_CMD_NAV_WAYPOINT, CONST._QGC_CMD_NAV_WAYPOINT),

    "takeoff": (CONST._QGC_CMD_NAV_TAKEOFF, CONST._QGC_CMD_VTOL_TAKEOFF),

    "land": (CONST._QGC_CMD_NAV_LAND, CONST._QGC_CMD_VTOL_LAND),

    "cam_on": (CONST._QGC_CMD_DO_SET_CAM_TRIGGER_DIST, CONST._QGC_CMD_DO_SET_CAM_TRIGGER_DIST),

    "cam_off": (CONST._QGC_CMD_DO_SET_CAM_TRIGGER_DIST, CONST._QGC_CMD_DO_SET_CAM_TRIGGER_DIST),

    "loiter_to_alt": (CONST._QGC_CMD_NAV_LOITER_TO_ALT, CONST._QGC_CMD_NAV_LOITER_TO_ALT),

    "speed": (CONST._QGC_CMD_DO_CHANGE_SPEED, CONST._QGC_CMD_DO_CHANGE_SPEED)

}

# TABLE #2: Alt_Frame_Ref -> (MAV_FRAME, QGC AltitudeMode):

# Two different enums that both use small integers -- this table is the one place they meet.
# None = the item has no altitude, so _qgc_item omits all three altitude keys.

# **NOTE** "AMSL" is the CRUISE row. _CRUISING_MISSION_ALT_FRAME is named for the cruise leg of
# the mission, and is NOT MAV_FRAME_MISSION -- that one is _QGC_MAV_FRAME_MISSION, used only by
# the camera items.

_QGC_ALT_FRAME = {

    "RELATIVE": (CONST._TAKEOFF_LANDING_ALT_FRAME, CONST._TAKEOFF_LAND_ALT_MODE),

    "AMSL": (CONST._CRUISING_MISSION_ALT_FRAME, CONST._CRUISING_MISSION_ALT_MODE),

    "MISSION": (CONST._QGC_MAV_FRAME_MISSION, None)
}

"""
========================================================================================
"""


def _qgc_item(item, jump_id, is_vtol):
    """
    Build one QGC SimpleItem from one neutral item. Built field by field into a NEW dict,
    so nothing of ours (Source_Action) can reach the file.
    """

    alt_frame, alt_mode = _QGC_ALT_FRAME[item["Alt_Frame_Ref"]]

    qgc_item = {
        "autoContinue": CONST._QGC_AUTOCONTINUE,
        "command": _QGC_COMMAND[item["Keyword"]][1 if is_vtol else 0],
        "doJumpId": jump_id,
        "frame": alt_frame,
        "params": _qgc_params(item, is_vtol),
        "type": CONST._QGC_SIMPLE_ITEM
    }

    # QGC writes the three altitude keys only on items that have an altitude: exp..plan's
    # DO_CHANGE_SPEED item carries none of them. Camera items are DO items too.
    if alt_mode is not None:
        qgc_item["AMSLAltAboveTerrain"] = CONST._QGC_AMSL_ALT_ABOVE_TERRAIN
        qgc_item["Altitude"] = item["Altitude_m"]
        qgc_item["AltitudeMode"] = alt_mode

    return qgc_item


def _qgc_home(plan: CandidatePlan):
    """
    The plan's home position: its own launch site's latitude, longitude and elevation above
    sea level (F-1, WP-7). Home is wherever THIS plan launches -- never a fixed site, so a
    boat launch gets its own home and its own deck height. It comes from the launch site,
    not the takeoff item, which a VTOL's sits its transition distance out (F-2).
    """

    launch_site = plan.mission_request.launch_site
    return [launch_site.latitude, launch_site.longitude, launch_site.elevation_m]


def _serialize_qgc(plan: CandidatePlan, items):
    """
    Build the entire .plan document from the neutral item list. Reads the items, never
    writes them; each QGC item is built by _qgc_item.
    """

    is_vtol = plan.aircraft.is_VTOL

    return {
        "fileType": CONST._QGC_FILETYPE,
        "geoFence": CONST._QGC_GEOFENCE,
        "groundStation": CONST._QGC_GROUNDSTATION,
        "mission": {
            "cruiseSpeed": plan.aircraft.vehicle_cruise_speed,
            "firmwareType": plan.aircraft.firmware_type,
            "globalPlanAltitudeMode": CONST._QGC_GLOBAL_PLAN_ALTITUDE_MODE,
            "hoverSpeed": plan.aircraft.hover_speed_ms,
            # doJumpId is position in THIS file: 1-based, contiguous
            "items": [_qgc_item(item, n, is_vtol) for n, item in enumerate(items, start=1)],
            "plannedHomePosition": _qgc_home(plan),
            "vehicleType": plan.aircraft.vehicle_type,
            "version": CONST._QGC_MISSION_VERSION
        },
        "rallyPoints": CONST._QGC_RALLYPOINTS,
        "version": CONST._QGC_VERSION
    }


def write_qgc_plan(plan: CandidatePlan, out_dir: str = "EMPTY", stamp=None):
    """
    Write the plan as a QGC .plan file, and return its path.
    """

    flight_plan = _serialize_qgc(plan, _plan_items(plan))

    # QGC's own formatting (sorted keys, 4-space indent) keeps a diff against a QGC
    # re-export readable. allow_nan=False: a stray NaN is not valid JSON. The text is made
    # before the file is opened, so a failure leaves no half-written file (F-1, WP-7).
    text = json.dumps(flight_plan, indent=4, sort_keys=True, allow_nan=False) + "\n"
    path = _output_path(plan.name, CONST.EXTENSION_PLAN, out_dir, stamp)

    with open(path, "w", encoding="utf-8") as plan_file:
        plan_file.write(text)

    return path


"""
SECTION 3: THE RESOLVED SETTINGS (F-1, WP-7)
"""


def _place_text(site):
    # "lat,lon,elevation_m" in Python's shortest exact text. profiles keeps every site number
    # in one form (a whole number as an int), so it reads back as the same numbers and a re-run
    # writes the same text again.
    return f"{site.latitude},{site.longitude},{site.elevation_m}"


def resolved_settings(plan: CandidatePlan):
    """
    The plan's resolved settings as a mission file (F-1, WP-7, decision 6): every setting's
    value, then the one reserved key, resolved. Feeding it back with --mission makes the same
    plan.

    - The places are written as "lat,lon,elevation_m" from the sites the plan used, so a
      later edit to a site file can't change a re-run, and sites is written empty, because
      nothing needs the files any more.
    - The aircraft is written by reference, and resolved records each profile as
      {"ref", "name", "sha256"}, so a private profile's numbers never leave the machine.
    - resolved also holds the engine version, the settings that were given (not defaulted),
      and the places as they were named.
    """

    settings = plan.settings
    if settings is None or plan.profiles is None:
        raise ValueError("Only a plan made from settings (planner.plan_mission) has settings to write.")

    request = plan.mission_request
    entries = settings.as_json()
    document = {key: entry["value"] for key, entry in entries.items()}
    document["sites"] = []
    document["launch"] = _place_text(request.launch_site)
    document["land"] = _place_text(request.land_site)
    document["centre"] = _place_text(request.centre_site)

    document["resolved"] = {
        "engine_version": CONST.ENGINE_VERSION,
        "given": [key for key, entry in entries.items() if entry["source"] == "given"],
        "places": {key: settings.value(key) for key in ("launch", "land", "centre")},
        "profiles": plan.profiles,
    }
    return document


def write_resolved_settings(plan: CandidatePlan, out_dir: str = "EMPTY", stamp=None):
    """
    Write the plan's resolved settings as <name>_<stamp>.settings.json beside its other
    files, and return the path. The keys keep the settings' own order, so the file reads
    like the listing.
    """

    # The text is made before the file is opened, so a plan without settings, or a NaN,
    # leaves no empty or half-written file behind.
    text = json.dumps(resolved_settings(plan), indent=4, allow_nan=False) + "\n"
    path = _output_path(plan.name, CONST.EXTENSION_SETTINGS, out_dir, stamp)

    with open(path, "w", encoding="utf-8") as settings_file:
        settings_file.write(text)

    return path


"""
SECTION 4: THE DJI WPML KMZ (a route file for DJI Pilot 2 / FlightHub 2 / the Cloud API)

Like the QGC dialect, this writer is a TRANSLATOR: it reads _plan_items' neutral item list
and writes DJI's dialect of it, so the KMZ and the .plan can never disagree about what the
mission is. Research, sources and every mapping decision: claude_prompts/research-dji-wpml.md.
"""


def _wpml_execute_height_m(item, launch_elevation_m):
    """
    One neutral item's executeHeight under relativeToStartPoint: metres above the takeoff
    point. Cruise (nav) items carry AMSL altitudes and lose the launch site's elevation;
    takeoff and land items are already relative and pass through.
    """

    if item["Alt_Frame_Ref"] == "AMSL":
        return item["Altitude_m"] - launch_elevation_m

    return item["Altitude_m"]


def _wpml_placemarks(plan):
    """
    The neutral item list as WPML placemark data, in flight order: one entry per positional
    item (takeoff/nav/land), each with its executeHeight and the camera keywords that hung
    off it. A cam_on item becomes a takePhoto action on the placemark before it; a cam_off
    item writes no action -- WPML has no stop-photo action, and our camera fires per
    trigger distance, so there is nothing to stop (research file).
    """

    launch_elevation_m = plan.mission_request.launch_site.elevation_m

    placemarks = []

    for item in _plan_items(plan):

        keyword = item["Keyword"]

        if keyword in ("cam_on", "cam_off", "speed"):
            if keyword == "cam_on":
                if not placemarks:
                    raise ValueError("A camera item arrived before any positional item.")
                placemarks[-1]["photos"] += 1
            # A speed item writes nothing either: every placemark already flies the plan's
            # cruise speed (_wpml_placemark).
            continue

        # The climb orbit's loiter is a waypoint to WPML, which has no loiter-to-altitude.
        if keyword not in ("takeoff", "nav", "loiter_to_alt", "land"):
            raise ValueError(f"Invalid Keyword detected: {keyword}.")

        placemarks.append({
            "longitude": item["Longitude"],
            "latitude": item["Latitude"],
            "execute_height_m": _wpml_execute_height_m(item, launch_elevation_m),
            "photos": 0,
        })

    return placemarks


def _wpml_element(parent, tag, text=None, wpml=True):
    # One element in DJI's wpmz namespace (the default for wpml: tags) or in KML 2.2.
    namespace = CONST.WPML_WPMZ_NAMESPACE if wpml else CONST.WPML_KML_NAMESPACE
    element = ET.SubElement(parent, f"{{{namespace}}}{tag}")
    if text is not None:
        element.text = text
    return element


def _wpml_action_group(placemark, index, photo_count):
    # One actionGroup per photo the placemark's camera-on item owes it: fire on reach, one
    # frame, named wp<index>. The group's ids and indices are the placemark's own wpml:index.
    for shot in range(photo_count):
        group = _wpml_element(placemark, "actionGroup")
        _wpml_element(group, "actionGroupId", str(index))
        _wpml_element(group, "actionGroupStartIndex", str(index))
        _wpml_element(group, "actionGroupEndIndex", str(index))
        _wpml_element(group, "actionGroupMode", CONST.WPML_ACTION_GROUP_MODE)
        trigger = _wpml_element(group, "actionTrigger")
        _wpml_element(trigger, "actionTriggerType", CONST.WPML_ACTION_TRIGGER)
        action = _wpml_element(group, "action")
        _wpml_element(action, "actionId", str(shot))
        _wpml_element(action, "actionActuatorFunc", CONST.WPML_ACTION_TAKE_PHOTO)
        params = _wpml_element(action, "actionActuatorFuncParam")
        _wpml_element(params, "payloadPositionIndex", str(CONST.WPML_PAYLOAD_POSITION_INDEX))
        _wpml_element(params, "fileSuffix", f"wp{index:04d}")


def _wpml_placemark(folder, placemark_data, index, speed_ms):
    # One Placemark: position, index, height, speed, heading, turn, and its photo actions.
    # Both DJI files carry the same placemarks; template.kml and waylines.wpml differ only
    # in their Folder's own fields and the template's authorship block (research file).
    placemark = _wpml_element(folder, "Placemark", wpml=False)

    point = _wpml_element(placemark, "Point", wpml=False)
    _wpml_element(point, "coordinates", f"{placemark_data['longitude']:.8f},{placemark_data['latitude']:.8f}", wpml=False)

    _wpml_element(placemark, "index", str(index))
    _wpml_element(placemark, "executeHeight", f"{placemark_data['execute_height_m']:.2f}")
    _wpml_element(placemark, "waypointSpeed", f"{speed_ms:.1f}")

    heading = _wpml_element(placemark, "waypointHeadingParam")
    _wpml_element(heading, "waypointHeadingMode", CONST.WPML_HEADING_MODE)

    turn = _wpml_element(placemark, "waypointTurnParam")
    _wpml_element(turn, "waypointTurnMode", CONST.WPML_TURN_MODE)
    _wpml_element(turn, "waypointTurnDampingDist", f"{CONST.WPML_TURN_DAMPING_DIST_m:.1f}")

    _wpml_element(placemark, "useStraightLine", str(CONST.WPML_USE_STRAIGHT_LINE))

    _wpml_action_group(placemark, index, placemark_data["photos"])


def _wpml_mission_config(parent, plan, speed_ms):
    # DJI's required mission parameters. The RTH height is the mission's own flight
    # altitude, so a return-home clears the grid it just flew. The drone and payload enums
    # are the placeholder M3E pair (constants.py carries the warning).
    config = _wpml_element(parent, "missionConfig")
    _wpml_element(config, "flyToWaylineMode", CONST.WPML_FLY_TO_WAYLINE_MODE)
    _wpml_element(config, "finishAction", CONST.WPML_FINISH_ACTION)
    _wpml_element(config, "exitOnRCLost", CONST.WPML_EXIT_ON_RC_LOST)
    _wpml_element(config, "executeRCLostAction", CONST.WPML_EXECUTE_RC_LOST_ACTION)
    _wpml_element(config, "takeOffSecurityHeight", f"{CONST.WPML_TAKEOFF_SECURITY_HEIGHT_m:.1f}")
    _wpml_element(config, "globalTransitionalSpeed", f"{speed_ms:.1f}")
    _wpml_element(config, "globalRTHHeight", f"{plan.mission_request.altitude:.1f}")

    drone = _wpml_element(config, "droneInfo")
    _wpml_element(drone, "droneEnumValue", str(CONST.WPML_DRONE_ENUM_VALUE))
    _wpml_element(drone, "droneSubEnumValue", str(CONST.WPML_DRONE_SUB_ENUM_VALUE))

    payload = _wpml_element(config, "payloadInfo")
    _wpml_element(payload, "payloadEnumValue", str(CONST.WPML_PAYLOAD_ENUM_VALUE))
    _wpml_element(payload, "payloadPositionIndex", str(CONST.WPML_PAYLOAD_POSITION_INDEX))


def _wpml_coordinate_sys_param(folder):
    coordinate = _wpml_element(folder, "waylineCoordinateSysParam")
    _wpml_element(coordinate, "coordinateMode", CONST.WPML_COORDINATE_MODE)
    _wpml_element(coordinate, "heightMode", CONST.WPML_HEIGHT_MODE)


def _wpml_document(plan, placemarks, template):
    # One of the archive's two XML documents. template=True builds template.kml (the
    # business-attributes file: authorship block, templateType, no waylineId); False builds
    # waylines.wpml (the execution file: waylineId). The mission config, coordinate system
    # and placemarks are the same in both.
    root = ET.Element(f"{{{CONST.WPML_KML_NAMESPACE}}}kml")
    document = _wpml_element(root, "Document", wpml=False)

    if template:
        _wpml_element(document, "author", CONST.WPML_AUTHOR)
        _wpml_element(document, "createTime", "0")
        _wpml_element(document, "updateTime", "0")

    speed_ms = plan.aircraft.vehicle_cruise_speed

    _wpml_mission_config(document, plan, speed_ms)

    folder = _wpml_element(document, "Folder", wpml=False)
    if template:
        _wpml_element(folder, "templateType", "waypoint")
    _wpml_element(folder, "templateId", "0")
    if not template:
        _wpml_element(folder, "waylineId", "0")
    _wpml_coordinate_sys_param(folder)
    _wpml_element(folder, "autoFlightSpeed", f"{speed_ms:.1f}")

    for index, placemark_data in enumerate(placemarks):
        _wpml_placemark(folder, placemark_data, index, speed_ms)

    return root


def _kmz_bytes(plan):
    # Both documents and the whole ZIP, built in memory: a failure leaves no half-written
    # file behind (WP-7's discipline). The fixed ZIP timestamp makes a re-run byte-identical.
    placemarks = _wpml_placemarks(plan)

    documents = (
        (CONST.WPML_TEMPLATE_MEMBER, _wpml_document(plan, placemarks, template=True)),
        (CONST.WPML_WAYLINES_MEMBER, _wpml_document(plan, placemarks, template=False)),
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as kmz:
        for member, root in documents:
            entry = zipfile.ZipInfo(member, date_time=CONST.WPML_ZIP_TIMESTAMP)
            entry.compress_type = zipfile.ZIP_DEFLATED
            kmz.writestr(entry, ET.tostring(root, encoding="utf-8", xml_declaration=True))

    return buffer.getvalue()


def write_kmz(plan: CandidatePlan, out_dir: str = "EMPTY", stamp=None):
    """
    Write the plan as a DJI WPML route file (.kmz), and return its path.

    The bytes are made before the file is opened, so an engine error leaves no half-written
    archive behind, and the run's other-or-nothing contract (flight_plan_maker) takes care
    of the rest.
    """

    data = _kmz_bytes(plan)
    path = _output_path(plan.name, CONST.EXTENSION_KMZ, out_dir, stamp)

    with open(path, "wb") as kmz_file:
        kmz_file.write(data)

    return path
