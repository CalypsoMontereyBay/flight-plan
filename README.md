# Calypso Flight Planning Engine — V2

A **sun-aware** flight-planning engine for an uncrewed aircraft (by default the BlackSwift S3,
a tilt-rotor VTOL; since Step F-2 any aircraft an aircraft profile describes, with a
provisional PX4 VTOL and PX4 hexacopter built in) that collects ocean-color and Sea Surface Temperature data. The aircraft can only
collect valid science when its science legs are flown **90° in azimuth relative
to the sun** (to avoid sun glint), so the engine builds a lawnmower data collection grid centered on the M1 Mooring Station in the Pacific Ocean, orients it for minimum glint, picks the launch-nearest corner as the start, and exports the route for review.

> **Direction as of 2026-09-08**
>
> The engine is moving from a single-mission tool to something partner organizations can
> run. Four constraints now drive development, and they supersede earlier planning:
>
> 1. **A QGC-compatible `.plan` (JSON) writer is the exclusive priority.** All other V2 work
>    is sidelined until it exists — including the half-built V2C wind work. ✅ **It shipped
>    on 2026-09-30** (Step J).
> 2. **The mission becomes configurable:** line length, grid width, center point, launch and
>    landing points, desired grid area (when feasible), along- **and** cross-track overlap,
>    and camera viewing angle.
> 3. **The aircraft becomes configurable:** fixed-wing, quadcopter, or hexacopter, with every
>    fixed-wing performance number user-settable.
> 4. **Wind is compensated onboard.** All aircraft are assumed to carry wind sensing and to
>    adjust heading and speed in flight. The engine therefore **never rejects a plan and never
>    rotates a grid because of wind** — it computes wind effects and reports them to a
>    separate pilot-notes document. Grid orientation answers to the sun and to data quality
>    alone.
>
> Default launch/land is the **UCSC Coastal Science Campus — Terrace Point** (Santa Cruz).
> See [`CLAUDE.md`](CLAUDE.md) for the full roadmap and the current defect list.

---

> **Payload note:** the SST camera is mounted **along-track** — pitched forward under the
> nose at 30° off-nadir. Because a ±90° relative azimuth is satisfied flying the grid axis in
> *either* direction, **every** leg of the lawnmower collects science, not just alternating
> ones. The engine was built around a cross-track mount (135°, 40° off-nadir) through V1;
> see the mounting note at the top of `src/geo.py` before changing any field-of-view math.

The engine produces five artifacts per run:

- **`.kml`** — for visual review in QGroundControl, BlackSwift's FMS, or Google Earth.
- **`.png`** — a quick visual reference (grid, route, launch/land/M1 markers, sun arrow, metrics).
- **`.plan`** — a QGroundControl mission file (JSON) that QGC loads as a mission. None has
  been flown yet; see the warning box below.
- **`.settings.json`** — the run's resolved settings, itself a valid mission file for a
  re-run (Step F-1).
- **`.kmz`** — a DJI WPML route file (`wpmz/template.kml` + `wpmz/waylines.wpml` in a ZIP)
  for DJI Pilot 2, FlightHub 2 or the Cloud API. Nothing DJI has been flown yet, and the
  drone/payload identity inside it is a placeholder (M3E) until an airframe is named; see
  `claude_prompts/research-dji-wpml.md`.

> **Note on KML + QGroundControl:** a KML in QGC is **visualization only** — it
> does *not* import as a flyable mission with auto-generated headings. That is why the
> engine also writes the `.plan` (Step J, complete 2026-09-30).

The `.plan` is a **plain waypoint list, never a survey block** — a survey item lets the
ground station regenerate the lawnmower from its own parameters, which would discard the
sun-oriented geometry this engine exists to compute. Camera control is **baked into the
file** using distance-based triggering, both to cut pilot workload and because constant
ground spacing holds regardless of what wind does to ground speed.

**Each class of aircraft flies its own takeoff and landing** (Step F-2, 2026-12-10):

- **A VTOL** (the S3, or the PX4 VTOL) takes off vertically to 10 m above the pad and
  transitions toward a **takeoff point** 300 m out (QGC's default), so a PX4 VTOL knows which
  way to go. It then climbs in a **climb orbit** to mission altitude: a loiter-to-altitude item
  whose centre sits one orbit radius past the takeoff point, or one radius plus 100 m from
  the pad if that is further (800 m out for the S3's 500 m orbit, 380 m for the PX4 VTOL's
  80 m). On the way home it leaves cruise altitude at a **top of descent**, descends along
  the approach to a **low waypoint** 10 m above the landing site and 300 m out, and then
  VTOL-lands on the pad.
- **A multirotor** (the PX4 hexacopter) climbs straight up over the pad to mission
  altitude, and a speed item sets its cruise speed (PX4 otherwise flies 5 m/s). It stops at
  each corner of the grid (a conservative assumption, until the simulator shows its real
  corner speed). Home, it descends along the return leg to a low waypoint 10 m over the pad,
  then lands vertically.

Every waypoint's acceptance radius is left to the vehicle (0 in the file). The **approach
direction is a recommendation to the RPIC**, not part of the flight plan. The pilot can take
manual control of the landing, as with any QGC plan.

> **The engine does not write the S3's own files.** BlackSwift's flight management system
> flies the S3 from three XML files (takeoff, mission and landing). That writer was left
> unbuilt on purpose on 2026-11-03, because the default aircraft may change. The engine
> writes the `.plan` for every aircraft. See Step K in [`CLAUDE.md`](CLAUDE.md).

A sixth artifact — a **PDF pilot-notes document** carrying the wind/crab/return numbers — is
planned, so that reporting stays out of the machine-readable outputs. Its
first job is that landing recommendation, and **the engine already computes the input**:
every plan carries the bearing it departs on (**176.1°** from Terrace Point) and the one it
arrives home on (**343.2°** for the S3). The notes compare the arrival against the into-wind heading
and state the component the pilot will actually meet — a wind from about **163.2°** is a
pure tailwind on that approach, which is the case worth warning about as the aircraft
slows to transition. The notes will also carry the **final-frame note** the terminal
summary prints today: disregard the last photograph of each science line (see below). An
emergency belly landing is possible on the S3, but it may damage the front two motors and
the props.

> The arrival bearing is **recomputed for every plan, never assumed.** From shore it barely
> moves, because the 22 km run to the mooring dominates a grid a few kilometres across. From
> a boat 2 km off M1 it swings by more than 30°.

---

## Requirements

- **Python 3.12 or newer.** Developed and tested on **Python 3.14.4**.
- The Python packages listed in [`requirements.txt`](requirements.txt):

  | Package | Version | Used by |
  |---|---|---|
  | `pyproj` | 3.7.2 | geodesic math (bearings, destination points) — `geo.py` |
  | `shapely` | 2.1.2 | geometry primitives (`Point`, `LineString`) — `geo.py`, `objects.py` |
  | `simplekml` | 1.3.6 | KML output — `outputs.py` |
  | `matplotlib` | 3.10.9 | PNG output — `outputs.py` |
  | `pysolar` | 0.13 | sun azimuth/elevation — `sun.py` |
  | `requests` | 2.34.2 | NWS weather API client — `weather.py` |
  | `numpy` | 2.4.4 | pulled in transitively by the above |

---

## Setup (one time)

All commands are run from the **repository root** (`flight-plan/`, the folder that
contains `flight_plan_maker.py`).

**1. Create a virtual environment** named `.venv` in the repo root:

```bash
cd /path/to/flight-plan
python3 -m venv .venv
```

**2. Activate it:**

```bash
# macOS / Linux
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Your shell prompt should now be prefixed with `(.venv)`.

**3. Install the dependencies into the active venv:**

```bash
pip install -r requirements.txt
```

---

## Generating a flight plan

**Always activate the virtual environment first** so the engine finds its
packages (this avoids `ModuleNotFoundError`):

```bash
cd /path/to/flight-plan
source .venv/bin/activate          # macOS / Linux  (Windows: .venv\Scripts\Activate.ps1)
python flight_plan_maker.py --aircraft blackswift_s3
```

The aircraft is required (Step F-1): a built-in's name, or a path to your own aircraft
profile file (Step F-2; see "Your own aircraft" below). That single command runs the whole engine and writes a
timestamped `.kml`, `.png`, QGroundControl `.plan`, `.settings.json` and DJI `.kmz`, all
under one stamp, then prints a summary, e.g.:

```
Settings (* = default):
  name            "V2 Plan" *
  out_dir         "./CALYPSO_OUTPUT" *
  date            "2026-01-01" *
  time            "10:00" *
  timezone        "America/Los_Angeles" *
  aircraft        "blackswift_s3"
  sites           [] *
  launch          "terrace_point" *
  land            "terrace_point" *
  centre          "m1" *
  design_wind_ms  9.0 *
Mission : V2 Plan
Aircraft: BlackSwift S3 (TiltRotor VTOL, MAVLink 21)
When    : 2026-01-01 10:00 America/Los_Angeles  (2026-01-01 18:00 UTC)
Lines   : 9  |  Glint Score: 0.0
Total Flight Duration: 74.3 min
Transit Flight: 40.79 min, 45218.88 meters
Grid Flight: 33.53 min, 42241.59 meters
Phases: climb 2.90 min | descent overrun 0.00 min | hand-offs 2.00 min (all inside Transit Flight's time)
Margin: 15.7 min
Departure Bearing: 176.08 deg | Approach Bearing: 343.24 deg
Climb Orbit: 500 m radius around 36.94121, -122.06477, from its 10 m transition above home to 609.6 m
Design Wind: 9.0 m/s at flight altitude (planning input) | Collection Inset: 601.92 m
Line 1 Lead-in: 110.26 m, for a 118.96 deg turn in from the transit
Forecast Wind: none for this date and time (reported only, never applied)
KML -> ./CALYPSO_OUTPUT/V2 Plan_20261210-132731.kml
PNG -> ./CALYPSO_OUTPUT/V2 Plan_20261210-132731.png
PLAN -> ./CALYPSO_OUTPUT/V2 Plan_20261210-132731.plan
SETTINGS -> ./CALYPSO_OUTPUT/V2 Plan_20261210-132731.settings.json
KMZ -> ./CALYPSO_OUTPUT/V2 Plan_20261210-132731.kmz
RPIC NOTE: No live NWS forecast was available for this date and time: it is in the past, more than 7 days out, or NWS could not be reached. The plan holds clear-sky, calm defaults, and the wind has not been checked against the aircraft's wind rating. Re-run the plan within 7 days of the flight.
RPIC NOTE: The aircraft holds 2 times in this flight until you move it on (the S3 holds at the climb point after takeoff, and after the last waypoint). The plan budgets 1 min for each hand-off.
RPIC NOTE: Disregard the last photograph of each science line. The camera fires one final frame where triggering stops, at the end of the line as the aircraft heads into the turn, and that frame's glint and attitude have not been verified.
```

> ⚠️ **Read every `RPIC NOTE`.** They report and never change the plan. The engine adds
> one when it applies, most urgent first:
>
> - **A PROVISIONAL aircraft profile,** first: its numbers are stand-ins, not your
>   airframe's (the built-in PX4 VTOL and hexacopter).
> - **A wind above the aircraft's wind rating** (15 m/s for the S3): the design wind you
>   set, or the forecast's sustained wind or gust at 10 m. The forecast is compared as NWS
>   gives it, not scaled to flight altitude, so the note also reminds you that the morning
>   wind aloft runs about 1.15 times the 10 m wind.
> - **Weather that isn't a forecast.** Either there was no live forecast at all (the date is
>   in the past or more than 7 days out, or NWS was unreachable), or NWS had no forecast at
>   the mission time for some fields, which the engine then filled with defaults. The note
>   names them. Visibility is the usual one, because NWS forecasts it only 8 to 30 hours
>   ahead. A wind that was filled with a default is never compared with the rating, and
>   the note says it went unchecked.
> - **A turn onto the first line wider than 120°.** The straight before line 1 is sized
>   for 120° at most, so the first photographs of that line may be taken banked. (Not for
>   a multirotor, which stops at the corner.)
> - **A re-run on a different engine version** (see `--mission` below).
> - **`TRIG_MODE=4`** on a PX4 vehicle: its camera items trigger by distance, which PX4
>   does only in that mode, and the `.plan` can't set it.
> - **The operator hand-offs,** when the aircraft's profile has any (the S3's two: it
>   orbits after its climb and after the last waypoint until you move it on).
> - **The last photograph of each science line,** on every run, until that frame is
>   characterized. Every line ends with one extra photograph where triggering stops,
>   because that is how QGroundControl writes a camera-stop item. Nobody has yet checked
>   its sun glint or the aircraft's attitude as it leaves the line, so treat it as unusable.
>
> The `Settings` block shows every setting the plan was made with; a `*` marks a default.
> The `When` line shows the takeoff time in the `timezone` setting's zone, named, and the
> **UTC** instant the engine actually computed the sun position with.
>
> The `Design Wind` line is the wind at flight altitude that the plan is sized for, which
> you set with `--design-wind-ms`. After every turn the aircraft needs a straight stretch to
> level out before the camera starts, and that stretch grows with the wind: 601.92 m at the
> default 9 m/s. `Line 1 Lead-in` is the extra straight before the first line, because the
> turn in from the transit is sharper than the turns between lines. `Forecast Wind` is the
> National Weather Service forecast, which is for 10 m above the sea. It is shown for
> comparison only and never changes the plan. Don't read it as the wind at flight altitude:
> on a Monterey Bay morning the wind at 2000 ft runs about 1.15 times the 10 m wind.
>
> ✅ **`Total Flight Duration` and `Margin` cover the whole flight**: transit since
> 2026-09-17, and climb, descent and the operator hand-offs since 2026-10-27. They used to
> measure the grid alone, which made a 106-minute flight look like it had 11 minutes to
> spare on a 90-minute battery. The engine now reserves the round trip to the grid centre,
> the climb (the S3's 2.9 min orbit, or a multirotor's vertical climb) and any operator
> hand-offs its profile has (the S3's two, 1 min each; none for the PX4 profiles) *before* deciding how many flight
> lines fit. The descent is flown along the approach, so it costs extra time only when the
> approach is too short to hold it. The `Phases` line shows each of them, and
> `Transit Flight`'s time includes them. `Climb Orbit` is where a VTOL climbs, on the
> departure bearing and clear of the pad; for a multirotor it reads "none: it climbs
> vertically over the pad". The rates are provisional (see the warning box
> below).

### Settings

Every setting is a flag on the command line and a key in a mission file, with the same
name: the flag is `--` plus the key with `_` turned to `-`. `python flight_plan_maker.py
--list-settings` lists them all with their units, defaults and ranges.

| Setting (key / flag) | Default | Meaning |
|---|---|---|
| `name` / `--name` | `V2 Plan` | The plan's name, which starts every output file's name. |
| `out_dir` / `--out-dir` | `./CALYPSO_OUTPUT` | Where the files are written (created if missing). A relative path is taken from the working directory. |
| `date` / `--date` | `2026-01-01` | The local date of takeoff, exactly `YYYY-MM-DD`. |
| `time` / `--time` | `10:00` | The local time of takeoff, exactly `HH:MM` on a 24 h clock, with no offset. |
| `timezone` / `--timezone` | `America/Los_Angeles` | The IANA zone `date` and `time` are given in. A time that a daylight-saving change skips or repeats is refused; use `UTC` then. |
| `aircraft` / `--aircraft` | required | A built-in aircraft (`blackswift_s3`, `px4_vtol_provisional`, `px4_hexacopter_provisional`), or a path to your own aircraft profile file. |
| `sites` / `--sites` | none | Your own site files, `{"sites": [{"name", "label", "lat", "lon", "elevation_m"}]}`, whose names can then be used as places. |
| `launch` / `--launch` | `terrace_point` | Where the aircraft takes off: a site name, or `lat,lon,elevation_m`. Write a place that starts with a minus sign as `--launch=-33.86,151.21,0`. |
| `land` / `--land` | the launch | Where it lands: a site name, or `lat,lon,elevation_m`. |
| `centre` / `--centre` | `m1` | The centre of the grid: a site name, or `lat,lon,elevation_m`. |
| `design_wind_ms` / `--design-wind-ms` | `9` | The wind the plan is sized for, in m/s **at flight altitude**, not the 10 m forecast. A higher value gives longer, safer straights after each turn and may fit fewer lines. Must be 0 or more. (`--design-wind` is retired.) |

Three flags exist only on the command line:

- `--mission FILE` reads a mission file, a JSON object of settings. A flag overrides the
  file, which overrides the defaults. The summary marks values as default or given, never
  as file or flag, so the same settings either way write the same files.
- `--json` prints one JSON object instead of the summary, for scripts and AI agents:
  `status` (`written`, `refused` or `error`), every setting with its source, the plan's
  figures, the files and the pilot notes, or the refusal's reasons.
- `--list-settings` lists every setting, then exits.

**Refusals.** A plan the aircraft can't fly is never written. Bad input, a grid no battery
could fit, or geometry the aircraft can't fly (a pad so close to the grid that the climb
orbit would hold the first turn) is refused with every reason the engine found. The exit
code is 0 when the plan is written, 1 when it is refused (nothing is written), and 2 on an
engine error (a run writes all five files or none, so an error part-way through writing
removes what it wrote).

**Re-running a plan.** Every run writes `<name>_<stamp>.settings.json`, itself a mission
file: the places as coordinates, the aircraft by name with a fingerprint of its profile, and
the engine version. `--mission` with that file makes the same plan again. If the
aircraft's profile has changed since, it is refused; a different engine version adds a
pilot note.

**Your own aircraft** (Step F-2). An aircraft profile is one JSON object in a file you keep
wherever you like; pass its path to `--aircraft` (a relative path is taken from the working
directory). The built-ins in `profiles/aircraft/` use the same format, so copy one to start.
The keys a profile takes depend on its MAVLink `vehicle_type`: every profile takes the
common ones below; a VTOL (21, 22) and a fixed wing (1) add `turn_radius_m`,
`turn_penalty_s`, `stall_speed_ms` and `climb_orbit_radius_m`, and a VTOL also
`hover_speed_ms`, `transition_height_agl_m` and `takeoff_transition_distance_m`; a
multirotor (2, 13, 14, 43) adds `hover_speed_ms` and `horizontal_acceleration_ms2`. An
unknown key, a missing one or a bad value is refused, every problem at once. For example:

```json
{
    "name": "Our hexacopter",
    "notes": "PX4 defaults where we haven't measured our own.",
    "vehicle_type": 13,
    "firmware_type": 12,
    "endurance_min": 30,
    "cruise_speed_ms": 10,
    "wind_rating_ms": 10,
    "climb_rate_ms": 3,
    "descent_rate_ms": 1.5,
    "hover_speed_ms": 10,
    "horizontal_acceleration_ms2": 3,
    "operator_handoffs": 0,
    "payload": {
        "sensor_name": "FLIR Boson",
        "cross_track_fov_deg": 48,
        "along_track_fov_deg": 36.8,
        "mounting": "along_track",
        "off_nadir_deg": 30
    }
}
```

`provisional` (true or false), `notes` and `waypoint_lookahead_s` are optional. The resolved
settings record a profile only by its reference, name and fingerprint, so its numbers never
leave your machine. The built-in PX4 profiles are marked `"provisional": true`: stand-ins
until the test airframes' numbers arrive.

```bash
python flight_plan_maker.py --aircraft blackswift_s3 --name my_mission --out-dir ./outputs
python flight_plan_maker.py --aircraft blackswift_s3 --date 2026-07-15 --time 14:30    # afternoon sun
python flight_plan_maker.py --aircraft blackswift_s3 --design-wind-ms 12               # 12 m/s at altitude
python flight_plan_maker.py --aircraft blackswift_s3 --launch 36.768,-122.02,2 --land terrace_point   # a boat launch, landing ashore
python flight_plan_maker.py --aircraft px4_vtol_provisional                             # the PX4 VTOL from Terrace Point
python flight_plan_maker.py --aircraft px4_hexacopter_provisional --launch 36.768,-122.02,2   # the hexacopter, from a boat
python flight_plan_maker.py --aircraft ./my_aircraft.json --launch 36.768,-122.02,2      # your own profile (the example hexacopter needs a boat)
python flight_plan_maker.py --mission my_mission.json --json                            # a mission file, JSON out
python flight_plan_maker.py --list-settings                                             # every setting
```

> **Output directory:** the default `out_dir` is `./CALYPSO_OUTPUT`, taken from the working
> directory and created on first run. Pass `--out-dir` to write elsewhere.

When finished, leave the environment with:

```bash
deactivate
```

---

## Project layout

```
flight-plan/
├── flight_plan_maker.py     # terminal entry point (run this)
├── requirements.txt         # runtime dependencies
├── requirements-dev.txt     # test-only dependencies (pytest)
├── conftest.py              # puts src/ on sys.path for the test suite
├── pytest.ini               # test config + the tiered -x "gate"
├── pyrightconfig.json       # editor: resolves the flat src/ imports (Pylance/Pyright)
├── README.md
├── src/
│   ├── constants.py         # engine constants (M1, overlaps, date/time defaults, weather, QGC)
│   ├── objects.py           # Aircraft, Vehicle, Sensor, Weather, CurrentSunState, Waypoint,
│   │                        #   MissionRequest, CandidatePlan, Site, Reason, PlanRefused
│   ├── settings.py          # every setting defined once: flags, mission files, checks
│   ├── profiles.py          # sites and aircraft: the built-ins and your own files
│   ├── sun.py               # local->UTC datetime resolver + pysolar CurrentSunState (azimuth/elev)
│   ├── aircraft_math.py     # endurance -> distance budget, duration, battery margin
│   ├── geo.py               # geodesic math + M1-centered lawnmower grid geometry
│   ├── weather.py           # leaf: live NWS weather -> Weather object (or None -> stub)
│   ├── planner.py           # the hub: assembles objects, scores glint, builds the plan
│   ├── outputs.py           # KML, PNG, QGC .plan, resolved-settings and DJI KMZ writers
│   └── validator.py         # docstring only, NO CODE — its docstring describes the
│                            #   CANCELLED RTH gate; read it as history (see CLAUDE.md, Step E)
├── profiles/
│   ├── sites.json           # the built-in sites: Terrace Point and M1
│   └── aircraft/            # the built-in aircraft: blackswift_s3.json, and the PROVISIONAL
│                            #   px4_vtol_provisional.json and px4_hexacopter_provisional.json
└── tests/                   # tiered pytest harness (test_0_* … test_7_*, eleven files)
```

---

## Running the tests

The suite is a **tiered gate** (eleven files, 249 tests): primitives and the refusal
contract (`test_0`); date/time + sun, the settings, and the sites and aircraft profiles
(`test_1_*`); derived math incl. the wind triangle and the multirotor's corners (`test_2`);
the weather leaf (`test_3`); grid, classification, each aircraft class's phases
(`test_5_phases`) and rendering indicators (`test_4`–`test_6`); and the entry point
(`test_7`). `pytest.ini` sets `-x` (fail-fast), so a run stops at
the first broken tier — fix the lowest red tier, re-run, climb.

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt   # one time: installs pytest
pytest                                # runs all tiers, gated
```

To see every test in one tier despite a failure: `pytest tests/test_2_derived_math.py -o addopts=""`.

---

## V2 status & remaining assumptions

V1 (proof-of-engine) is complete. **Done:** Step A — selectable mission date/time
(`--date` / `--time`, Monterey local → UTC), which drives the sun azimuth and therefore
glint; Step B — live **NWS weather** (`weather.py`), a leaf that populates the `Weather`
object for in-horizon dates and gracefully falls back to a clear-sky stub otherwise; and
Step C-1 — the **along-track payload mount** (90° relative azimuth, 30° off-nadir, every
leg collecting).

**Step J is complete (2026-09-30).** Every run writes a QGroundControl `.plan`: a plain
waypoint list with distance-triggered camera items, sized against a budget that pays for
the transit. The summary reports the grid/transit split, both bearings and the RPIC note.
The file has been round-tripped through QGC: QGC changed one camera value on load and
save, the engine now writes that value too, and a fresh plan matches QGC's save exactly.

**Step K, adopting the BlackSwift S3, closed on 2026-11-03.** BlackSwift retired the S2.
The S3 is now the default aircraft, and its takeoff, climb orbit, descent and hand-offs are
budgeted. The summary shows the climb orbit and phase times, and pilot notes for winds
above the aircraft's rating and for weather that isn't a forecast. The engine does **not**
write the S3's three XML files: that writer was left unbuilt on purpose, because the
default aircraft may change.

**Step F-1, the settings and the places, is built (2026-12-09).** Every setting is a flag
and a mission-file key; the launch, land and centre are settable (a built-in site, a site
from your own file, or coordinates); a plan the aircraft can't fly is refused with its
reasons; `--json` serves scripts and agents; and every run writes its resolved settings,
which re-make the plan.

**Step F-2, aircraft profiles and PX4-correct plans, is built (2026-12-10).** Aircraft
are JSON profiles (three built in, two of them provisional PX4 stand-ins, or your own by
path), and each class flies its own phases in the `.plan`: a VTOL's takeoff point, climb
orbit, top of descent and low waypoint, and a multirotor's vertical climb, speed item and
vertical landing. Nothing has been flown, and the QGC round trips on the two test
aircraft are still to do.

**Remaining work, in execution order:** the **maps** step for the organization's new
requirements (permission-only airspace on every figure, a 0.25 nmi standoff from land and
a geofence: designed on 2026-12-09 and 2026-12-10, not built); the rest of **F** (the
remaining settings, the grid model, the sun at mid-grid, and the legality checks), which
took in **G** (aircraft configurability, built in F-2) and **E**'s legality checks; then
**C-2**, wind/boresight reporting (half built, re-scoped from a safety gate to
report-only); and **D**, sun/cloud-quality ranking.

> ### ⚠️ A generated plan is a planning sketch, not a flyable mission
>
> This box lists the reasons that still stand. What has been fixed is kept below as history.
>
> **1. No legality is checked yet.** Since Step F-1 (2026-12-09) a plan the aircraft can't
> fly is refused with its reasons: bad input, no grid that fits the battery, or geometry the
> aircraft can't fly. Legality (altitude ceiling, airspace, the sanctuary's zones,
> daylight, line of sight) is Step F-6 and isn't built, so a plan can still be illegal.
> `src/validator.py` holds a docstring and no code, and that docstring describes the
> **cancelled** return-to-home gate: the engine never gates on wind.
>
> **2. No output has ever been flown.** The PX4 plans follow PX4's source as read on
> 2026-11-06, and their QGC round trips are still to do.
>
> **3. The camera-rollout fix is built, but its constants are provisional** (2026-10-18).
> Each line now leaves a straight stretch after its turn, sized from the design wind, so
> the aircraft is level before the camera starts (601.9 m for the S3 at the default 9 m/s). The sizes
> come from a simulator calibration of PX4 flying a model of the BlackSwift S2. The S2 is
> end of life, and the S3 that replaces it is flown by BlackSwift's own flight management
> system, which is nothing like PX4. So the constants are provisional placeholders for the
> S3. The S2 simulation that was to check the finished geometry was cancelled, and
> BlackSwift has declined to share an S3 model or its numbers, so no S3 check is planned.
> And on a day windier than the design wind, the first photograph of some lines may be
> taken while the aircraft is still banked, so set `--design-wind-ms` for the day.
>
> **4. Climb, descent and hand-offs use provisional rates** (2026-10-27). They are now
> budgeted, but the S3's climb and descent rates are the retired S2's, and BlackSwift can't
> share the S3's. Since F-2 each class is charged its own phases (a multirotor climbs
> straight up), and only a profile with hand-offs is charged them.
>
> **5. The built-in PX4 VTOL and hexacopter are PROVISIONAL** (2026-12-10): the S2's
> PX4-flown numbers and PX4's defaults, until the test airframes' real numbers arrive. The
> hexacopter's corners are assumed to be full stops until the simulator shows otherwise.
>
> #### ✅ Fixed on 2026-10-18
>
> **The camera used to start before the aircraft had rolled out of its turns.** Each
> science line's first photograph was taken while the S2 was still banked (20–35° in
> simulation), and it was the only photograph of the first ~54 m of that line's science
> area. The camera started 52 m after each turn point, less than the S2's 57 m turn radius
> in still air. The straight is now sized from the design wind, and the turn onto the first
> line gets extra room.
>
> #### ✅ Fixed on 2026-09-17
>
> **The distance budget used to leave out the transit legs.** The engine budgeted and
> reported the **grid only**, so nothing paid for the flight out to the mooring and back —
> 112,187 m actually flown from the old south-shore pads against a 90-minute battery,
> reported as +11.4 min of margin. (From Terrace Point the same defect would have flown
> 127,559 m.)
> The engine now reserves the round trip *before* choosing how many flight lines fit. The
> default mission became **9 lines / 77,296 m / 72.9 min / 17.1 min margin** on the S2
> (9 lines / 87,460 m / 74.3 min / 15.7 min on the S3 today, climb and hand-offs included),
> and `Total Flight Duration` and `Margin` describe the route that would actually be flown.
>
> **The launch/land coordinates used to be stale**, holding a south-shore position while
> their waypoint names said Seymour. They now hold **Terrace Point** (36.94840 N,
> 122.06538 W) — a single pad for both launch and land, **22,386 m from M1**.

Still assumed (V2 work in progress):

- The aircraft is a **profile** (Step F-2): the **BlackSwift S3, a tilt-rotor VTOL** (90 min,
  21 m/s cruise) anchors the tests, and the PX4 VTOL and hexacopter are provisional
  stand-ins until your own profiles replace them. Nothing is ever hand-launched. BlackSwift
  retired the S2 on 2026-10-13. The S3's turn radius (77.6 m) is derived, and its climb and
  descent rates are the S2's until better numbers exist.
- **Legal** to fly (no airspace / Part 107 checks yet — step **E**). ⚠️ The default
  altitude is **2000 ft**, five times the Part 107 ceiling of 400 ft. COA authorization is
  in progress with partner organizations and may permit **higher**, so the engine should
  eventually gate on the ceiling a mission is actually authorized for rather than a
  hard-coded 400 ft. Until then, **do not treat a generated plan as flyable as-is**.
- The grid is always centered on the **M1 mooring**, always includes an **M1 overflight**,
  and is always sized from the endurance budget rather than from a requested size. All
  three become user-settable in step **F**, along with line length, grid width, launch and
  landing points, along- and cross-track overlap, and the camera viewing angle.
- **Where you launch from is the biggest lever on how much science you get.** From Terrace
  Point the round trip to the mooring consumes **47% of the usable battery** before a single
  science line is flown. Launching from a stationary boat 2 km off M1 takes the same
  aircraft from 9 flight lines to 13. Since Step F-1 the launch, land and centre are
  settings (`--launch`, `--land`, `--centre`), an efficiency feature, not just a
  convenience one.
- **A design wind of 9 m/s at flight altitude**, unless you set another with
  `--design-wind-ms`. It sizes the straight after every turn. The engine never takes it from
  the forecast: the forecast is for 10 m, and choosing the day's value is the pilot's call.
- **Sun glint** is the only ranking metric (science legs held 90° off the sun at a 15°
  tolerance). Cloud cover is fetched but not yet folded into ranking (step **D**).
- The 90° is measured on the **camera boresight**, which follows the fuselage, so crosswind
  crab shifts it — roughly 4.7 m/s of crosswind across the science axis consumes the full
  15° at cruise. As of 2026-09-08 this is **reported, never enforced**: aircraft are assumed
  to sense and compensate for wind in flight, so no plan is rejected and no grid is rotated
  because of it (step **C-2**, re-scoped to math + reporting).
- The imaged strip sits **352 m forward** of the aircraft (30° off-nadir at 2000 ft). Each
  flight line is extended to compensate; the crab-induced sideways shear of that strip is
  reported but not corrected.
