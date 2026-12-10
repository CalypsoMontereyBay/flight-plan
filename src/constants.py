"""
For the second build of the engine, this file will hold all of the constants used/assumed.

    1. We use these assumed "constants" in order to avoid magic numbers and assist the user.

    2. We will be assuming the aircraft type, and therefore, its properties.

    3. We will no longer be assuming constant date and time, but other constants to assist in dynamic dating will exist.

    4. The coordinates of the M1 Mooring station are also found here and will be used
    even after the first version of the engine works.

    5. Legal status is no longer assumed to be true in V2.

    6. Flight path constants like altitude, line lengths, etc are also found here for now.

    7. Wind is now a feature being accounted for in our dynamic weather, any related constants will be put here.
"""

# Be sure to iterate with every push that results in the end of one step and the beginning of a new one.
# Version 3 will begin after Step F
ENGINE_VERSION = "2.F-1"

# M1 Mooring station coordinates are defined below:

M1_MOORING_LONG = -122.020
M1_MOORING_LAT = 36.750

# Launch point coordinate constants: the UCSC Coastal Science Campus -- TERRACE POINT,
# Santa Cruz (north shore) -- the standing default launch/land site since 2026-09-08 and
# set here in Step J-1. It replaced a south-shore position 14,615 m from M1.
#
# LAUNCH AND LAND ARE THE SAME POINT; the V1 split into a beach launch and a separate
# road landing collapsed to one pad.
#
# Terrace Point measures 22,386 m from M1 (bearing 169.6 deg). Round-trip transit alone
# is ~44.8 km = ~41.5 min of a 90 min endurance, which is why the grid budget reserves the
# transit first -- see CLAUDE.md, Step J-4.
V1_LAUNCH_POINT_LONG = -122.06538
V1_LAUNCH_POINT_LAT = 36.94840

# Land point coordinate constants: IDENTICAL to the launch point above (one pad).

V1_LAND_POINT_LONG = -122.06538
V1_LAND_POINT_LAT = 36.94840

TERRACE_POINT_AMSL_m = 16

'''
CFE VERSION 2 CONSTANTS ARE DEFINED BELOW:
ASSUMPTIONS REMAINING FROM V1 ARE ALSO DEFINED BELOW
========================================================================================
'''

# Local date/time defaults if user does not specify:

V2_DEFAULT_MISSION_LOCAL_HOUR = 10  # 10 AM PT

V2_DEFAULT_MISSION_LOCAL_MINUTE = 0

V1_DEFAULT_MISSION_DAY_OF_MONTH = 1

V1_DEFAULT_MISSION_YEAR = 2026

V1_DEFAULT_MISSION_MONTH = 1

V2_MISSION_INPUT_TIMEZONE = "America/Los_Angeles"  # String used in ZoneInfo

#--------------------------------------------

V1_POINTS_PER_LINE = 5

V1_DEFAULT_MISSION_CLOUD_COVER = 0  # Units = %

V1_DEFAULT_LEGAL_STATUS = True

V1_DEFAULT_AIRCRAFT_ALTITUDE_m = 609.6  # Units = m. 609.6m = 2000 FT exactly when accounting for takeoff
# elevation.
# NOTE: 2000 FT AGL is ABOVE the Part 107 ceiling of 400 FT. validator.py (V2 step E)
# must gate on the ceiling this mission is actually authorized for, not on 400 by default.

V1_DEFAULT_LAND_ALTITUDE_m = 0  # Units = m.

V1_DEFAULT_LINE_LENGTH_km = 2  # Units = km. 2 km = ~6562 FT.

V1_DEFAULT_LINE_SPACING_km = 0.15  # Units = km. 0.15 km = ~500 FT.

V1_DEFAULT_GRID_WIDTH_km = 3.2187  # Units = km. 3.2187 km = 2.00 MI -> ~10560 FT.
# NOTE: currently DECLARED BUT NEVER READ. The grid is sized from the endurance budget
# in geo._initial_total_lines_from_budget, not from this width. Changing this value has
# no effect on a plan until a width cap is actually wired into the grid builder.
# ⚠️ 2026-09-08: this and the two length/spacing constants above were removal candidates.
# They are now REINSTATED as the defaults behind user-settable grid dimensions (Step F).
# Do not delete them.

"""
V1_EMERGENCY_RESERVE_FRACTION = (
    0.15  # 15% battery/distance reserve held as a hard limit.
)

**NOTE** RETIRED AS OF CFE V2C-2!!!! SEE RTH_SEED_RESERVE_FRACTION
"""

# The payload's FOVs, off-nadir angle, mounting and name live in each aircraft's profile
# since F-2 (profiles/aircraft/*.json): the Calypso SST camera's are 48 and 36.8 deg, 30 deg
# off-nadir, along-track, still the Grey Paper numbers. FOV values are AIRFRAME-RELATIVE,
# and the mounting decides which formula geo.py uses for each axis -- see the MOUNTING
# NOTE at the top of geo.py. The overlaps below stay here until F-3 makes them settings.

V1_DEFAULT_CROSSTRACK_OVERLAP_PCT = 50  # Units = %. Side-lap between adjacent science swaths.
# 50% also buys margin against crab-induced strip shear: at the 15 deg tolerance the
# imaged strip shifts ~182 m between opposite-direction legs, leaving ~131 m of true overlap.
V2_DEFAULT_ALONGTRACK_OVERLAP_PCT = 50  # Units = %. Forward-lap between consecutive frames; sets the trigger distance.

'''
========================================================================================
'''

'''
AIRCRAFT (Step F-2, 12/10/2026):
Every aircraft is a JSON profile since F-2. The built-ins are profiles/aircraft/*.json --
the BlackSwift S3 (the regression anchor), and the PROVISIONAL PX4 VTOL and hexacopter --
and a user's own profile is a file at a path they give. The S3's numbers, and the
provenance of each, moved from this file into blackswift_s3.json's notes. profiles.py loads
and checks them.
========================================================================================
'''

# MAVLink MAV_AUTOPILOT_PX4. A PX4 vehicle needs TRIG_MODE=4 set for the plan's distance
# triggering, and a pilot note says so (F-2).
PX4_FIRMWARE_TYPE = 12

'''
========================================================================================
'''

'''
ROLLOUT HOTFIX CONSTANTS (10/08/2026):
The first three come from the uas_sim calibration sweep of 10/08/2026, flown in PX4 SITL on
a Gazebo model of the BlackSwift S2, not on the airframe itself. Further in-depth
explanations for each are in S2 Rollout Calibration Results.md. These constants are S2/PX4 placeholders
for the S3, but the S2 sweep was cancelled and BlackSwift has declined to share an S3 model.
The rollout section in aircraft_math reads them, and planner and the entry point default to the design wind below.
========================================================================================
'''

ROLLOUT_RADIUS_FACTOR = 2.5  # Units = none, multiplies R_g. Slope of the D_level envelope.

ROLLOUT_SETTLE_ALLOWANCE_m = 80  # Units = m. With the factor, clears every flight in the worst wind direction.

# Kept apart from the settle allowance on purpose: this one is how early PX4 switches
# waypoints, and BlackSwift's own autopilot may differ.
PX4_CAMERA_EARLY_START_m = 70  # Units = m. PX4 turned the camera on up to 71 m early.

# Strat 1's cap (F-1.5, option B, decided 11/06/2026). The pushback grows with tan(theta/2),
# which runs to infinity at a 180 deg reversal. Above this arrival angle the pushback is
# computed at the cap, the plan keeps the true angle, and a pilot note warns that line 1's
# first images may be banked. 120 is just past the 117.7 deg entry the sweep validated.
STRAT1_MAX_ARRIVAL_deg = 120  # Units = degrees, the arrival angle onto line 1.

# The 90th percentile of the 10:00-local wind at 609.6 m over M1, 2022-2025: Open-Meteo's
# archived model winds, interpolated between 950 and 925 hPa, computed 10/09/2026. The mean
# is 4.9 m/s, and 9 m/s is exceeded on about 9% of mornings. Over M1 the morning wind aloft
# is ~1.15x the 10 m wind, not the 1/7 power law's 1.79x, so never derive this from a 10 m
# value that way. The RPIC overrides it per plan with --design-wind; the forecast never does.
DEFAULT_DESIGN_WIND_ALOFT_ms = 9  # Units = m/s, at flight altitude, NOT at 10 m.

'''
========================================================================================
'''

'''
CLIMB ORBIT AND HAND-OFF CONSTANTS (Step K-1, 10/27/2026):
For any vehicle that climbs in an orbit to a takeoff waypoint, as a VTOL or fixed wing does.
The orbit's radius is the aircraft profile's since F-2 (the S3's 500 m); these describe the
site and the operation. planner reads them (Step K-4).
========================================================================================
'''

# Keeps the whole climbing orbit off the pad: the orbit's centre sits at least one radius
# plus this clearance out along the departure bearing. Since F-2 a VTOL's centre sits one
# radius past its takeoff transition point when that is further out (the user, Q4).
CLIMB_ORBIT_PAD_CLEARANCE_m = 100  # Units = m.

# The S3 orbits after the takeoff file and after the last mission waypoint until the
# operator moves it on. Each hand-off a profile has is budgeted this much.
OPERATOR_HANDOFF_RESERVE_min = 1  # Units = minutes, per hand-off.

# The flown path (F-2) draws an orbit as points this many degrees apart around its centre.
FLOWN_PATH_ORBIT_STEP_deg = 10  # Units = degrees.

'''
========================================================================================
'''

'''
NWS SERVICE CONSTANTS:
========================================================================================
'''

NWS_BASE_URL = "https://api.weather.gov"
NWS_USER_AGENT = "Calypso Flight Engine (rwandel@ucsc.edu)"
NWS_REQUEST_TIMEOUT_s = 10  # CFE will wait for 10 seconds before bailing
NWS_MAX_RETRIES = 1  # CFE will retry the api request once before bailing
NWS_ACCEPT_HEADER = "application/geo+json"  # NWS api output formatting
NWS_FORECAST_HORIZON_days = 7  # NWS forecasting horizon
NWS_WIND_HEIGHT_m = 10  # Units = m. NWS forecasts the sustained wind at 10 m; the summary labels it there and never scales it aloft.
WEATHER_SOURCE_NWS = "NWS"  # tags a Weather object as live NWS data (vs the "STUB" fallback)
WEATHER_SOURCE = "NWS"

# What a pilot note calls each NWS gridpoint field that weather.py can mark stale, in the
# order a note lists them (Step K-6).
NWS_FIELD_LABELS = {
    "windSpeed": "wind speed",
    "windGust": "wind gust",
    "windDirection": "wind direction",
    "skyCover": "cloud cover",
    "visibility": "visibility",
}

'''
========================================================================================
'''

'''
WEATHER OBJECT ASSUMPTIONS FOR TESTING AND IDEAL WEATHER SCENARIOS ARE DEFINED BELOW:
========================================================================================
'''

DEFAULT_ZERO_WIND = 0  # Units = m/s

CLEAR_SKY_THRESHOLD_PERCENTAGE = 95  # Units = % (When 95% or more of the sky is clear, the engine considers the sky clear)

OVERCAST_SKY_THRESHOLD_PERCENTAGE = 85  # Units = % (When 85% or more of the sky is clouded, the engine considers the sky overcast)

DEFAULT_WIND_DIRECTION_deg = None

DEFAULT_WIND_GUST_ms = 0

DEFAULT_VISIBILITY_m = 16100  # ~10 miles (METAR reports max out at +10 SM)
# ⚠️ VISIBILITY IS A SHORT-TERM FORECAST ONLY. NWS publishes visibility for roughly the
# next 8-30 HOURS -- the span is volatile and has been measured as low as 8.7 h -- while
# windSpeed / windDirection / skyCover all run ~176 h and comfortably cover the 7-day
# NWS_FORECAST_HORIZON_days below. So on any plan more than about a day out, visibility is
# NOT a forecast: weather.py marks it in Weather.stale_fields and substitutes this default.
# Never gate VLOS on visibility without first checking Weather.is_stale("visibility") --
# a defaulted 10 miles reads as perfect conditions and is the most permissive possible
# input to a legality check. The horizon stays at 7 days because it fits the WIND fields,
# which are what the wind math consumes (the RTH gate it was sized for is cancelled).

DEFAULT_WEATHER_CONDITION = "clear"

KMH_TO_MS = 1 / 3.6  # conversion factor for wind speed

'''
========================================================================================

'''

'''
WAYPOINT ACTION CONSTANTS FOR TRANSLATING BETWEEN CFE LANGUAGE AND QGC JSON VALUES:
========================================================================================

'''

# WAYPOINT DEFAULTS AND ACTION CONSTANTS HERE:
# NOTE: NOT QGC ACTIONS, SIMPLE STRINGS FOR DENOTATION

WAYPOINT_ACTION_LAUNCH = "launch"
WAYPOINT_ACTION_TRANSIT = "transit"
WAYPOINT_ACTION_SCIENCE = "science"
WAYPOINT_ACTION_M1_OVERFLIGHT = "m1_overflight"
WAYPOINT_ACTION_TURN = "turn"
WAYPOINT_ACTION_LAND = "land"
WAYPOINT_ACTION_COLLECT_START = "collect_start"
WAYPOINT_ACTION_COLLECT_STOP = "collect_stop"
WAYPOINT_ACTION_LINE_LABEL = "line_label"
WAYPOINT_ACTION_CLIMB_ORBIT = "climb_orbit"
# F-2: the homeward phase waypoints. The aircraft leaves cruise altitude at the top of
# descent, and descends along the approach to the low waypoint, 10 m above the land site,
# before it lands (the user, Q6).
WAYPOINT_ACTION_TOP_OF_DESCENT = "top_of_descent"
WAYPOINT_ACTION_LOW_APPROACH = "low_approach"

'''
========================================================================================

'''

'''
SENSOR MOUNTING CONSTANTS FOR V2:
========================================================================================

'''

SENSOR_MOUNT_ALONG_TRACK = "along_track"
SENSOR_MOUNT_CROSS_TRACK = "cross_track"

'''
========================================================================================
'''

'''
SUN AZIMUTH AND OTHER ANGULAR CONSTANTS:
========================================================================================

'''


# Azimuth Constant for planner.py:

SCIENCE_RELATIVE_AZIMUTH_deg = 90  # Units = degrees.

AZIMUTH_THREE_SIXTY = 360  # Units = degrees.

DEGREE_ONE_EIGHTY = 180  # Units = degrees

DEGREE_NINETY = 90  # Units = degrees

FULL_CIRCLE_DEG = 360  # Units = degrees, second 360 for readability when not dealing with azimuth


# Glint "Gate threshold" for proper ranking purposes

V1_GLINT_TOLERANCE_DEG = 15  # Units = degrees. Max allowed deviation of the science line from the ideal 90 before a plan is rejected
# Held at 15 rather than tightened to 10 for V2C: the camera boresight follows the FUSELAGE,
# so crosswind crab spends this budget before the grid geometry gets any of it. 15 deg allows
# ~4.66 m/s of crosswind across the science axis at cruise; 10 deg would allow only 3.13 m/s.
# ⚠️ 2026-09-08: that crosswind relationship is REPORTED to the RPIC as science-quality
# headroom, never enforced -- the feasibility gate C-2 was going to build is cancelled. This
# constant still gates ORIENTATION SELECTION in planner._passes_glint_gate, which is grid
# geometry vs. the sun and has nothing to do with wind. That use stays.

'''
========================================================================================
'''

'''
OUTPUT CONSTANTS FOR V2:
========================================================================================
'''


OUTPUT_DIRECTORY = "./CALYPSO_OUTPUT"

EXTENSION_KML = "kml"

EXTENSION_PNG = "png"

PNG_PLOTTING_MARGIN = 0.05  # Units = degrees. Allows for axis plotting with a 5 percent margin on each side

# FOR V2 ONLY:

EXTENSION_JSON = "json"

EXTENSION_PLAN = "plan"

EXTENSION_XML = "xml"  # BlackSwift's flight plans (Step K-5).

EXTENSION_SETTINGS = "settings.json"  # A run's resolved settings, a valid mission file (Step F-1, WP-7).

EXTENSION_KMZ = "kmz"  # A run's DJI WPML route file: wpmz/template.kml + wpmz/waylines.wpml in a ZIP.

# Printed with every terminal summary, and owed to the pilot-notes document once it exists.
# Every stop item fires one final frame, as QGC writes it (see roundtrip_qgc.plan). Nobody
# has checked that frame's glint or the aircraft's attitude as it leaves the line, so the
# RPIC treats it as unusable until someone does.
RPIC_NOTE_FINAL_FRAME = (
    "Disregard the last photograph of each science line. The camera fires one final frame "
    "where triggering stops, at the end of the line as the aircraft heads into the turn, and "
    "that frame's glint and attitude have not been verified."
)

# PILOT NOTES (Step K-6, 11/03/2026). planner._pilot_notes decides which apply to a plan
# and fills them in; the summary prints every one, and the pilot-notes document will
# inherit the same list. A note REPORTS: none of them rejects or reshapes a plan
# (constraint 4).

PILOT_NOTE_DESIGN_WIND_OVER_RATING = (
    "The design wind, {design_ms:.1f} m/s at flight altitude, exceeds the aircraft's "
    "{rating_ms:.1f} m/s wind rating."
)

# The 1.15 is the mean morning ratio of the wind at 609.6 m to the 10 m wind over M1
# (archived model winds, 2022-2025; see DEFAULT_DESIGN_WIND_ALOFT_ms). The note quotes it
# and the engine never applies it: the comparison is with the forecast as NWS gives it.
PILOT_NOTE_FORECAST_WIND_OVER_RATING = (
    "The forecast wind at {height_m} m, {forecast}, exceeds the aircraft's {rating_ms:.1f} m/s "
    "wind rating. In the morning the wind at flight altitude over M1 runs about 1.15 times "
    "the 10 m wind."
)

PILOT_NOTE_NO_FORECAST = (
    "No live NWS forecast was available for this date and time: it is in the past, more "
    "than {horizon_days} days out, or NWS could not be reached. The plan holds clear-sky, "
    "calm defaults, and the wind has not been checked against the aircraft's wind rating. "
    "Re-run the plan within {horizon_days} days of the flight."
)

PILOT_NOTE_DEFAULTED_FIELDS = (
    "NWS has no forecast at the mission time for {fields}, so the plan uses a default in "
    "place of each forecast. Check {pronoun} before the flight."
)

# Appended to PILOT_NOTE_DEFAULTED_FIELDS when the sustained wind is one of the defaults.
PILOT_NOTE_WIND_UNCHECKED = (
    " The sustained wind has not been checked against the aircraft's wind rating."
)

# Since F-2 the hand-offs are a profile's count (2 for the S3, 0 for a PX4 vehicle, whose
# mission runs straight through), and the note appears only when there are any.
PILOT_NOTE_HANDOFF = (
    "The aircraft holds {count} {times} in this flight until you move it on (the S3 holds at "
    "the climb point after takeoff, and after the last waypoint). The plan budgets "
    "{reserve_min:g} min for each hand-off."
)

# Step F-2 (12/10/2026). A profile marked provisional is a stand-in, not the airframe that
# will fly. Printed first: every figure in the plan rests on it.
PILOT_NOTE_PROVISIONAL_AIRCRAFT = (
    "The aircraft profile, {name}, is PROVISIONAL: its numbers are placeholders, not your "
    "airframe's. Plan with your aircraft's own profile before you fly."
)

# Step F-2 (12/10/2026). PX4 triggers the camera by distance only in TRIG_MODE 4, a vehicle
# parameter the .plan cannot set.
PILOT_NOTE_TRIG_MODE = (
    "Set TRIG_MODE=4 (distance) on the vehicle before you upload this plan. Its camera items "
    "trigger by distance, which PX4 does only in that mode."
)

# Step F-1 (11/08/2026). When line 1's arrival angle is above STRAT1_MAX_ARRIVAL_deg, the
# lead-in is sized at the cap and the plan keeps the true angle, so the turn may not have
# finished when the camera starts.
PILOT_NOTE_STRAT1_CAPPED = (
    "The turn onto line 1 is {arrival_deg:.1f} deg, wider than the {cap_deg:g} deg its "
    "lead-in is sized for, so the aircraft may still be banked when it takes line 1's first "
    "images."
)

# Step F-1 (11/08/2026). A re-run of a resolved-settings file written by a different
# ENGINE_VERSION. The plan is still made; this says it may not match the original.
PILOT_NOTE_ENGINE_VERSION_CHANGED = (
    "These settings were written by engine version {settings_version}, and this plan was "
    "made by version {engine_version}, so it may differ from the plan they first made."
)

'''
========================================================================================
'''

'''
CFE V2C DEPRECATED EMERGENCY AND RTH CONSTANTS:
========================================================================================
'''


# V2C-2 EMERGENCY CONSTANTS AND RTH CONSTANTS:
#
# ⚠️ 2026-09-08: the RTH safety GATE these were sized for is CANCELLED. Aircraft are now
# assumed to sense wind and compensate in flight, so the engine may not reject a plan or
# shrink a grid on wind. RTH_SEED_RESERVE_FRACTION is still read (it is the reserve the
# distance budget uses). The rest are now REPORTING inputs at best -- their fate is decided
# when C-2 resumes as a reporting step. DO NOT DELETE THEM before then: the reasoning behind
# each number is recorded here and in the 2026-08-19 log entry, and re-deriving it is
# expensive. See CLAUDE.md, "Operating constraints -- 2026-09-08".

RTH_SAFETY_FACTOR = 1.25  # See explanation below
"""
Manual operation of a UAS vs. Autopilot is far less efficient. However,
it is paramount that a human operator has the ability to assume manual control
in the event of an emergency. That being said, humans aren't perfect. This safety factor
is multipled with the derived minimum amount of battery needed to make it safely home
from anywhere on the route, fully manually.
"""

RTH_TERMINAL_ALLOWANCE_min = 3.0  # flight time set aside for go-arounds/pattern once above landing location.

MANUAL_RTH_MAX_CROSSWIND_ms = 7.5  # Units: m/s. Half the aircraft's autopilot wind rating, but ultimately pilot dependent

RTH_INCLUDES_GLIDE = False  # RTH procedures never lack thrust from the motors.

RTH_SEED_RESERVE_FRACTION = 0.15  # Fixed point iteration seed for calculating emergency flight distances and RTH feasability.

RTH_MAX_ITERATIONS = 12  # Prevents the engine from creating a grid whose derived RTH battery time blows up so high that no grid fits.

'''
========================================================================================
'''

# ---------------------------------------------------------------------------------------
# V2 J-4: transit-aware grid sizing.
#
# ⚠️ This is NOT an RTH constant and must not be folded into RTH_MAX_ITERATIONS. The RTH
# loop was a WEATHER gate (cancelled 2026-09-08). This one bounds a purely GEOMETRIC
# convergence: planner seeds the grid budget with 2 x d(launch, M1), then re-measures the
# transit against the real entry/exit corners. The seed is accurate to ~0.40% at the
# Terrace Point geometry, so pass 1 almost always fits. Each retry re-seeds with the
# MEASURED transit, which is strictly larger than the estimate that just failed, so the
# budget strictly shrinks and the loop is guaranteed to terminate. 3 is headroom for a
# launch point close to the grid (a boat launch), where the seed is proportionally worse.
TRANSIT_FIT_MAX_PASSES = 3


'''
======================================================================================
QGROUNDCONTROL JSON FIELD CONSTANTS ARE LISTED BELOW.
QGC requires very precise strings and values for '.plan' files to function correctly.
Therefore, these constants are protected for proper use.
======================================================================================
'''


_QGC_FILETYPE = "Plan"

_QGC_VERSION = 1

_QGC_MISSION_VERSION = 2

_QGC_GROUNDSTATION = "QGroundControl"

#OPTIONAL GEOFENCE PARAMETER, OMITTED FOR NOW
_QGC_GEOFENCE = {
    "circles": [],
    "polygons": [],
    "version": 2
}

#OPTIONAL SAFE RETURN COORDINATE LOCATIONS, OMITTED FOR NOW, WILL INCORPORATE LATER
_QGC_RALLYPOINTS = {
    "points": [],
    "version": 2
}

#FAA height regs most often matter above "Ground Level", ie: the launch point.
#Therefore, Altitude must be relative to the launch pad.
# 1 now matches _QGC_MISSION_GLOBAL_RELATIVE_ALT_FRAME when it is set to 3.
_QGC_GLOBAL_PLAN_ALTITUDE_MODE = 0


'''
MAVLINK COMMAND & CONTROL CONSTANTS ARE LISTED BELOW
(INTEGERS REPRESENT MAV_CMD & MAV_FRAME VALUES IN THE QGC JSON FOR EACH WAYPOINT)
THESE COMMANDS WILL BE ASSIGNED AND PROPERLY TRANSLATED BETWEEN THE ENGINE AND QGC VIA
THE WAYPOINT AND CANDIDATE PLAN OBJECTS.

LISTED ORDER: [2, 3, 16, 21, 22, 84, 85, 206]

See More: https://mavlink.io/en/messages/common.html#mav_commands

EACH SECTION OF CONSTANTS BELOW FOLLOWS THE ABOVE LISTED ORDER
========================================================================================
'''

_TAKEOFF_LANDING_ALT_FRAME = 3
_TAKEOFF_LAND_ALT_MODE = 1

_CRUISING_MISSION_ALT_FRAME = 0
_CRUISING_MISSION_ALT_MODE = 2

_QGC_AMSL_ALT_ABOVE_TERRAIN = None

#.plan files do not have a field for a mission frame, just a global altitude mode??? (CLAUDE see exp2.plan)
_QGC_MAV_FRAME_MISSION = 2



'''
========================================================================================
'''

#For CMD #16: Alt, Long, Lat are filled in by CFE plan generated waypoints
HOLD_TIME_s = 0

# 0 = the vehicle's own acceptance radius (PX4's NAV_ACC_RAD), on every nav item: the user's
# decision (Q23, 11/06/2026), made in F-2. It was 28.5, half the retired S2's turn radius.
ACCEPTANCE_RADIUS_m = 0

PASS_RADIUS_m = 0

# Yaw angle must be null or some other NaN to follow generated waypoint headings from CFE
WP_YAW_deg = None

'''
========================================================================================
'''

ABORT_REL_m = 50

ABORT_AMSL_m = 50 + TERRACE_POINT_AMSL_m

LAND_YAW_deg = None

LANDING_REL_m = 0

LANDING_AMSL_m = TERRACE_POINT_AMSL_m

'''
========================================================================================
'''

#FIXED WING TAKEOFF

TAKEOFF_PITCH_deg = 15

TAKEOFF_YAW_deg = None

TAKEOFF_REL_m = 50

TAKEOFF_AMSL_m = 50 + TERRACE_POINT_AMSL_m

'''
========================================================================================
'''

#VTOL TAKEOFF

TRANSITION_HEADING_SETTING = 3

TRANSITION_YAW_deg = None

# Every VTOL transitions 10 m above home, the standard set by the user on 10/27/2026: the
# low end of BlackSwift's 10-15 m best-efficiency band. It is a VTOL takeoff's altitude in
# the .plan, and where the engine starts counting the climb.
TRANSITION_REL_m = 10

TRANSITION_AMSL_m = 10 + TERRACE_POINT_AMSL_m

'''
========================================================================================
'''

LANDING_BEHAVIOR = 0

APPROACH_AMSL_m = None

VTOL_LANDING_YAW_deg = None

GROUND_REL_m = 0

GROUND_AMSL_m = TERRACE_POINT_AMSL_m

'''
========================================================================================
'''

'''
F-2 (12/10/2026, added with the user's permission): the phase items.

MAV_CMD_NAV_LOITER_TO_ALT (31) is the orbit climb at the climb point: param1 = 1 holds the
orbit until the aircraft heads for the next waypoint, param2 is the radius (positive =
clockwise), param4 = 1 leaves the orbit on its tangent. It flies cruise altitude, AMSL.

MAV_CMD_DO_CHANGE_SPEED (178) sets a multirotor's cruise speed after takeoff (PX4 otherwise
flies MPC_XY_CRUISE): param1 is the speed type (1 = ground speed, as QGC writes it for a
multirotor), param2 the speed, param3 = -1 leaves the throttle alone.
========================================================================================
'''

LOITER_HEADING_REQUIRED = 1

LOITER_EXIT_TANGENT = 1

SPEED_TYPE_GROUND = 1

SPEED_THROTTLE_NO_CHANGE = -1

'''
========================================================================================
'''

'''
**NOTE** MAY BECOME DEPRECATED DEPENDING ON BOSON INTEGRATION
WITH FCU
'''

#**CLAUDE**: Replace "stub" with actuall FLIR BOSON Shutter speed
CAM_SHUTTER_INTEGRATION_millis = 0

# For DO_SET_CAM_TRIGG_DIST items param[3], (param[2]): fire one camera frame now
# QGC writes a 1 in on starts and stops. 
CAM_TRIGGER_ONCE_IMMEDIATELY = 1

CAM_TRIGGER_DISTANCE_m = 280.74

TARGET_CAM_ID = 0

'''
========================================================================================
'''

# Mapping MAVLINK command values to actual commands they represent for building the JSON

_QGC_CMD_NAV_WAYPOINT = 16

_QGC_CMD_NAV_LAND = 21

_QGC_CMD_NAV_TAKEOFF = 22

_QGC_CMD_VTOL_LAND = 85

_QGC_CMD_VTOL_TAKEOFF = 84

_QGC_CMD_DO_SET_CAM_TRIGGER_DIST = 206

_QGC_CMD_NAV_LOITER_TO_ALT = 31  # F-2, with the user's permission.

_QGC_CMD_DO_CHANGE_SPEED = 178  # F-2, with the user's permission.

_QGC_SIMPLE_ITEM = "SimpleItem"

_QGC_AUTOCONTINUE = True

'''
========================================================================================
'''

'''
========================================================================================
DJI WPML (KMZ) ROUTE-FILE CONSTANTS.
WPML is DJI's KML-based route standard, read by DJI Pilot 2, FlightHub 2 and the Cloud API.
A route file is a ZIP named .kmz holding wpmz/template.kml and wpmz/waylines.wpml; the names
and paths are DJI's and are not negotiable (see the Cloud API tutorial's WPML overview).
Research, sources and the mapping decisions behind these values: claude_prompts/research-dji-wpml.md.

⚠️ The drone/payload enums below are PLACEHOLDERS (DJI's M3E figures): this engine's
aircraft are PX4 vehicles, not DJI's. Which DJI airframe a plan will be flown on decides
these two numbers; change them here when that is known.
========================================================================================
'''

# Namespaces. Both the www. forms: DJI's Cloud-API-Doc repo, the current Cloud API pages
# and every known-working route file use them; the non-www forms that appear on some
# developer.dji.com pages and in the wild are the documented discrepancy (research file).
WPML_KML_NAMESPACE = "http://www.opengis.net/kml/2.2"
WPML_WPMZ_NAMESPACE = "http://www.dji.com/wpmz/1.0.2"

# The two mandatory members of the archive, in DJI's order. No res/ folder: we ship no
# auxiliary files.
WPML_TEMPLATE_MEMBER = "wpmz/template.kml"
WPML_WAYLINES_MEMBER = "wpmz/waylines.wpml"

# Fixed ZIP entry timestamp: a re-run of the same plan is byte-identical (the writer builds
# its bytes before it opens the file, WP-7's discipline).
WPML_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)

# missionConfig: take off safely to the security height, fly the wayline, go home when done,
# and on link loss fly back to the takeoff point. The security height is DJI's documented
# minimum default; the plan's own takeoff altitude carries the real climb.
WPML_FLY_TO_WAYLINE_MODE = "safely"
WPML_FINISH_ACTION = "goHome"  # The plan lands on its pad, and the pad is home.
WPML_EXIT_ON_RC_LOST = "executeLostAction"
WPML_EXECUTE_RC_LOST_ACTION = "goBack"
WPML_TAKEOFF_SECURITY_HEIGHT_m = 20  # Units = m. Range [1.2, 1500]; DJI's sample default.
WPML_AUTHOR = "Calypso Flight Engine"

# The coordinate and height contract: WGS84 positions, heights above the takeoff point --
# the same contract as the .plan's relative altitudes.
WPML_COORDINATE_MODE = "WGS84"
WPML_HEIGHT_MODE = "relativeToStartPoint"

# Every waypoint's yaw follows the track (the camera is hard-mounted, as in the .plan's
# null WP_YAW_deg), and turns pass through the point on a continuous-curvature arc, hugging
# the survey lines as closely as the format allows.
WPML_HEADING_MODE = "followWayline"
WPML_TURN_MODE = "toPointAndPassWithContinuityCurvature"
WPML_TURN_DAMPING_DIST_m = 0.2  # Units = m. The working example's value.
WPML_USE_STRAIGHT_LINE = 1  # Required with a ...WithContinuityCurvature turn mode.

# Actions: each camera-on item fires one photo when the aircraft reaches its waypoint.
# WPML has no stop-photo action, so a camera-off item writes nothing (research file).
WPML_ACTION_TRIGGER = "reachPoint"
WPML_ACTION_GROUP_MODE = "sequence"
WPML_ACTION_TAKE_PHOTO = "takePhoto"

# The placeholder airframe: DJI's M3E (droneEnumValue 77, sub 0) with its camera
# (payloadEnumValue 66, 66-0-0), from DJI's product-support enum table.
WPML_DRONE_ENUM_VALUE = 77
WPML_DRONE_SUB_ENUM_VALUE = 0
WPML_PAYLOAD_ENUM_VALUE = 66
WPML_PAYLOAD_POSITION_INDEX = 0

'''
========================================================================================
'''
