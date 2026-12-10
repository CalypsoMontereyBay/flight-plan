# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Working agreement

- **Git is mine.** I (the user) run all git commands — `add`, `commit`, `branch`,
  `push`, `pull`, `merge`, `rebase`, tags, etc. Do **not** stage, commit, or push
  on my behalf, and do not suggest doing so as part of a task unless I explicitly
  ask. You may edit files; I will handle version control.
- **Workflow.** I usually ask you to audit/plan first and implement the code changes
  myself, then ask you to audit my work against the plan. Follow that rhythm unless I
  say otherwise.
- **QGroundControl Constants** shall only be modified by the user. Do **not** modify these constants
unless given express permission from the user.
- **Pull requests.** I open each PR by hand. Claude's review, appended to the Logs section
  of `claude_prompts/pull_requests.md`, is the PR's description: the reviewer and his agents
  read it there. Write each entry for them. It covers the scope, what merges, what isn't
  built, what's unflown or provisional, the verification, the findings and the merge
  advice.
- **This repo is public.** Never commit third-party files, such as BlackSwift's example
  plans, which are kept locally in the git-ignored `BS_EXAMPLES/`.

## Project overview

Calypso Monterey Bay flight-planning engine. A sun-aware flight planner for uncrewed
aircraft collecting ocean-color / SST data over Monterey Bay. It builds a lawnmower grid
oriented for minimum sun glint (science legs held **90° off the sun**) and exports the
route as `.kml` and `.png`. See [`README.md`](README.md) for the full description.

**V1 (proof-of-engine) is complete and tested. V2 Steps A (selectable date/time), B
(live NWS weather) and C-1 (along-track payload mount) are complete and tested. C-2 is
HALF BUILT and has been RE-SCOPED — it is no longer a gate. Step J (JSON output) is
COMPLETE as of 2026-09-30, Step K (S3 adoption) CLOSED on 2026-11-03, and Step F (mission
and aircraft configurability) is under way. Its design was settled with the user on
2026-11-06, and F-1's functions were agreed the same day. **F-1 is COMPLETE as of
2026-12-09 (189 tests):** WP-0, the shared contract, and WP-1, `settings.py`, landed on
2026-11-08, and WP-2 (`profiles.py`), WP-3 (the strict date and time), WP-4 (the item 11
fixes), WP-5 (the gust fix), WP-6 (`plan_mission` and sites on the request), WP-7 (the
outputs' home, stamp and settings file), WP-8 (the entry point), WP-9 (its tests) and
WP-10 (the audit) on 2026-12-09. **F-2 is COMPLETE as of 2026-12-10 (249 tests):** aircraft
are JSON profiles (`profiles/aircraft/`: the S3, and a PROVISIONAL PX4 VTOL and hexacopter),
and every plan flies its class's phases (see
[F-2, as built](#f-2-as-built-2026-12-10)). Next is the maps step (F-M).** See
[Operating constraints](#operating-constraints--2026-09-08-supersedes-earlier-scoping) and
the [V2 roadmap](#v2-roadmap--what-comes-next). **The user's organization added three
requirements on 2026-12-09:** permission-only airspace shown on every plan's figure, a
0.25 nmi standoff from land, and a geofence around the survey area. The user settled their
design the same day (Q15, Q18, Q19 and Q20 answered 2026-12-09; see below), and they are not built: see
[New requirements](#new-requirements-the-users-organization-2026-12-09--designed-2026-12-09-not-built).

**Step J is COMPLETE as of 2026-09-30: J-0 through J-8 are done (94 tests green, also
under `-W error`). Every run writes a QGC `.plan`, and the terminal summary reports the
grid/transit split, both bearings (J-6) and the final-frame RPIC note. 22 Tier 5 tests pin
the file against the MAVLink spec and QGC's own files (J-7). The QGC round trip is clean:
QGC changed one value, a camera-stop parameter, and the engine now writes the same value.
**BlackSwift answered on 2026-10-13: the S2 is end of life, and the S3, a VTOL, is the
default and only non-copter aircraft** (see [BlackSwift response](#blackswift-response--2026-10-13-supersedes-the-s2-vehicle-facts)). The
camera-rollout fast track was BUILT on 2026-10-18 (R-3 to R-7, 104 tests green): every line
leaves 2.5·R_g + 80 m plus the aircraft's early camera start between its turn and the
camera, sized from a design wind the RPIC sets. Its constants came from PX4 flying an S2
model, so they are provisional placeholders for the S3, and the S2 loop sweep that was to
check them is cancelled (warning box item 4).** **Step K CLOSED on 2026-11-03 (120 tests
green).** K-1 to K-4 (2026-10-27) made the S3 the default aircraft, deleted the S2's
constants, paid for the climb, descent and hand-offs, and set every VTOL to transition
10 m above home. K-6 (2026-11-03) put the climb orbit and phase times in the summary and
pilot notes on every plan, including winds above the aircraft's rating and weather that
isn't a forecast. The default plan is 9 lines, 74.3 min, with a 15.7 min margin. **K-5, the
BlackSwift XML writer, was not built** (the user, 2026-11-03): the default aircraft may
change, and no S3-only work is wanted until that is settled. Step F's design, its settings
list and its F-1 to F-7 slicing were settled on 2026-11-06 (see Step F). The two
largest defects the warning box used to carry — the transit-blind budget and the stale
launch coordinates — are **fixed**. The engine now sizes N against a budget that pays for
the commute, reports a duration for the route actually flown, and carries the approach
and departure bearings it commits the aircraft to.

## Operating constraints — 2026-09-08 (SUPERSEDES EARLIER SCOPING)

The engine is no longer a single-mission tool for one aircraft flying one site. It is
becoming a planner other partners run, and that changes the design. **These four items
override anything written before this date.** Where an older section conflicts, this
section wins.

1. **JSON output is the exclusive active priority.** A QGC-compatible `.plan` (JSON)
   writer must exist before *any* other V2 work resumes. Everything else on the roadmap —
   C-2, D, E, and the new configurability work — is **sidelined** until it lands. See
   [Step J](#j-json-plan-output--complete-2026-09-30). ✅ **It landed on 2026-09-30:**
   Step J is complete, and F is under way (F-1 complete 2026-12-09).
2. **The mission must become configurable.** Users set line length, grid width, center
   point, launch point, landing point, desired grid area (honoured when mathematically
   feasible), overlap percentage in **both** the along- and cross-track directions, and
   the camera viewing angle. See [Step F](#f-mission-and-aircraft-configurability-next--design-settled-2026-11-06).
   MAVLINK PROTOCOL MUST BE ACCOUNTED FOR (SEE LINK): https://docs.qgroundcontrol.com/master/en/qgc-dev-guide/file_formats/plan.html
3. **The aircraft must become configurable.** Fixed-wing, quadcopter, or hexacopter. For
   a fixed wing every performance constant currently hard-coded to the BlackSwift S2 (the
   S3 since K-3, 2026-10-27) must be user-settable. Multirotor constraints get scoped once the fixed-wing config lands.
   See [Step F](#f-mission-and-aircraft-configurability-next--design-settled-2026-11-06),
   which took in most of Step G on 2026-11-06.
   MAVLINK PROTOCOL MUST BE ACCOUNTED FOR (SEE LINK): https://docs.qgroundcontrol.com/master/en/qgc-dev-guide/file_formats/plan.html
4. **Wind is compensated onboard — the engine must not gate or steer on it.** Assume all
   aircraft carry wind sensing and adjust heading and speed in flight for best
   performance. Therefore:
   - **No plan may be rejected** because of crab angle or any live weather parameter.
   - **The grid never rotates in response to wind.** Orientation is decided by the sun and
     by data quality, full stop.
   - Wind math is still **computed and reported** — into a separate pilot-notes document,
     not into the `.kml` / `.png` / `.json`.
   - Net effect: **V2C is stripped to math + reporting.** Its gating and
     plan-altering functionality is cancelled, not deferred. See
     [C-2 re-scoped](#c-2-boresight--wind-reporting--re-scoped-2026-09-08-sidelined).

**Amended 2026-11-06 (the user, in Step F's design).** Where these differ from items 2 and
3, these win:
- **Item 2:** area is reported, never requested. A grid is requested as line length + grid
  width. The centre is a location, with no overflight required, and a plan can be made
  anywhere on earth.
- **Item 3:** aircraft configuration moves into Step F, multirotors included. The first
  real-world test flies a PX4 VTOL and a hexacopter through QGC.
- **Four requirements for Step F:**
  1. An unflyable plan is never written, and the user is told why.
  2. The CLI and a config file are interchangeable: the same plan made either way gives
     the same output.
  3. AI agents, as well as humans, can make plans.
  4. Every setting is listed before development starts (done: see Step F).

**Default launch/land is now UCSC Coastal Science Campus — Terrace Point** (Santa Cruz,
north shore) at **36.94840 N, 122.06538 W**, and stays that way until re-specified. This is
a standing assumption, not a per-mission choice, even though item 2 also makes it
user-settable. **Launch and land are the SAME point** — the two-waypoint (beach launch /
road land) split from V1 collapses. A boat launch is the exception: BlackSwift advises
launching from a boat and landing on solid ground (2026-10-13).

**Vehicle facts that follow from the constraints** (recorded here because they decide the
takeoff/land commands Step J must emit):
- **~~BlackSwift S2 — pure fixed wing, the default aircraft.~~ End of life (BlackSwift,
  2026-10-13).** K-3 (2026-10-27) removed it from the code.
- **The BlackSwift S3, a tri-motor VTOL, is the default and only non-copter aircraft
  (2026-10-13).** Its only airframe was destroyed in company testing; BlackSwift has since
  changed its PDB, with no change to endurance, electrics or aerodynamics. It takes off and
  lands vertically and transitions at ~10–15 m AGL; the engine sets every VTOL to
  transition 10 m above home (2026-10-27). See
  [BlackSwift response](#blackswift-response--2026-10-13-supersedes-the-s2-vehicle-facts).
- **Custom partner vehicles are essentially always rotorcraft**, flashed with PX4 and
  driven from QGC.
- **No vehicle is ever hand-launched.** Every launch is from land or a **stationary boat**.
  A boat launch near M1 is operationally significant — see the transit note in Step J.

## BlackSwift response — 2026-10-13 (SUPERSEDES the S2 vehicle facts)

BlackSwift answered our questions in a meeting on 2026-10-13. The user's write-up,
`BlackSwift Response Writeup.txt`, is kept locally in the repo root and is git-ignored; the
user removed it from the public repo and its history on 2026-11-03. Where an older section of this file
conflicts with this one, this one wins. Step K replaced the S2 in the code (K-3,
2026-10-27), and the full list of changes, with the reason for each, is in the planning artifact's
"BlackSwift response" section.

- **The S2 is end of life.** It comes out of the engine and the sim. The **S3 is the default
  and only non-copter aircraft.**
- **S3 takeoff: it never flies back over home.** It hovers to ~10–15 m AGL, transitions to
  forward flight, then climbs in an orbit to a **takeoff waypoint** between home and the
  first mission waypoint, at mission altitude. BlackSwift recommends a 300–500 m orbit
  radius, or as large as is legal. It orbits there until the operator starts the mission.
- **Three XML files per plan:** takeoff (home, takeoff waypoint, orbit radius), mission and
  landing. The S3 will not launch without the takeoff and landing files. It orbits after
  the takeoff file and after the last mission waypoint until the operator moves it on.
  There are no automatic transitions and no combined plan (as of 2026-10-13).
- **Example plan files** arrived on 2026-10-14. They are BlackSwift's, so they are kept
  locally in `BS_EXAMPLES/`, which git ignores. The user decided on 2026-11-03 to remove
  them from the repo and its history, because the repo is public. **Still to come by
  email:** the minimum waypoint acceptance radius of BlackSwift's flight management system
  (adjustable within software limits).
- **Landing (question 6, answered by the user 2026-10-27):** the S3 **descends along the
  approach**, transitions to hover 10 m over the pad, and lands vertically. The descent
  costs time only where the approach is too short to hold it.
- **Firmware: nothing like PX4 or ArduPilot** (a cascading closed-loop architecture), and
  BlackSwift simulates in JSBSim, not Gazebo. PX4 SITL results do not describe the S3.
- **Emergency belly landing** is supported, but it may damage the front two motors and the
  non-folding props.
- **Boats:** launch from a boat, and land on solid ground where possible.
- **Payload:** BlackSwift's thermal photogrammetry payload uses a FLIR camera, so a
  hard-mounted Boson-R cannot stand in for it.

**Decided 2026-10-18:** S3 adoption is its own step, **Step K**, built before Step F. Which
camera flies Calypso science on the S3 is **not decided**, so our payload model stays,
marked provisional. The rollout constants stay as provisional S2/PX4 placeholders, and the
S2 Strat 2 loop sweep is **cancelled**. Its prompt was never sent to the sim agent, so there
is nothing to call back.

**Declined (reported 2026-10-27):** BlackSwift will not share its JSBSim S3 model or the
numbers behind it, on IP grounds. No S3 data is coming from BlackSwift to replace the
provisional rollout constants (2.5, 80) or the S2 climb and descent rates, and no S3
simulation of Strat 1 or the Strat 2 loop is planned.

**Test aircraft (the user, 2026-11-06):** the first real-world test of Step F's plans flies a
PX4 VTOL and a hexacopter through QGC. The S3 stays as a built-in aircraft profile that
anchors the regression tests, and its operator hand-offs become a profile field.

**S3 numbers (2026-10-18, from the user):**
- **Given:** endurance 90 min; cruise **21 m/s**; stall speed and wind rating as the S2's;
  best transition at 10–15 m AGL. The waypoint capture distance is 2 × cruise × lookahead,
  with a lookahead of 3.0 (a BlackSwift flight-controller constant), so **126 m**.
- **Derived:** turn radius **77.6 m**, the S2's 30.1° bank flown at 21 m/s (to be confirmed
  with BlackSwift). Turn penalty **0 s**, because fly-by arcs are shorter than the corners
  the engine already counts.
- **Placeholders:** climb and descent are the S2's 3.35 and 1.80 m/s, labelled provisional.
  BlackSwift's limits can't be shared.
- **Max hover speed: 1 m/s** (the user, 2026-10-27, `BLACKSWIFT_S3_MAX_HOVER_SPEED_ms`; since
  F-2 the S3's numbers live in `profiles/aircraft/blackswift_s3.json`, and the constants
  are retired).
  The S3 isn't designed to travel laterally in hover and almost never does.
- **MAVLink identity (2026-10-27, the user):** vehicle type 21, tilt-rotor VTOL, the more
  precise term for the kind of VTOL the S3 is; firmware 0, generic, because it isn't PX4.

**How the engine treats BlackSwift's example plans (local only, not in the repo):** as the file format,
not as a template. The engine serves many vehicles that BlackSwift doesn't make, and
launch, landing and climb points are chosen for legality and operational feasibility.
- The climb orbit sits on the departure bearing, seaward and clear of the pad, with a
  500 m default radius. F-1's config can override it, and Step E checks it.
- Each operator hand-off gets a small time reserve.

**Measured at the S3 numbers:**
- The default plan returns to 9 lines (96.4 km usable): 74.3 min with a 15.7 min margin
  once K-4 paid for the phases.
- W* drops to 8.84 m/s, under the 9 m/s default, so the two turns between lines no longer fit
  in the 313.4 m line spacing at the default design wind.

> ## ⚠️ READ THIS BEFORE TRUSTING A GENERATED PLAN
>
> A generated plan is a **planning sketch for review**, never a flyable mission. This box
> lists the reasons that still stand. The ones fixed since are recorded below as history,
> because the reasoning is worth keeping and because re-measuring is expensive.
>
> **1. No legality is checked yet.** `validator.py` holds a docstring and no code, and the
> engine checks no legality. The RTH/crosswind gate C-2 was scoping is **cancelled**
> (constraint 4). **Decided 2026-11-06:** an unflyable plan (battery, invalid input,
> geometry, legality) is refused with its reasons. **F-1 built the first three
> (2026-12-09);** legality is F-6. The user's organization also wants permission-only
> areas drawn on every plan's maps, a 0.25 nmi standoff and a geofence (designed
> 2026-12-09, not built). Until F-6, two findings from
> the 2026-11-06 research stand: a Terrace Point plan climbs
> and descends below 1,000 ft over the Monterey Bay sanctuary's Zone 1, which needs a NOAA
> permit (the Calypso Project holds one, the user said on 2026-11-06), and a grid reaching
> ~3 nm southeast of M1 enters Monterey's Class C at 2,000 ft. See Step F.
>
> **2. No output has been flown.** We are still deep in the construction and design phase
> of this software and of the actual UAS hardware, and a Gazebo (GZ) simulation for our
> possible vehicle types and plans is under construction. BlackSwift's answers (2026-10-13)
> settle the takeoff question and raise a larger one: the S3 flies three XML files through
> BlackSwift's own flight management system, which the engine does not write (the user did
> not build K-5, 2026-11-03), and its firmware is nothing like PX4, so PX4 SITL and Gazebo
> runs do not describe it.
>
> **3. Climb, descent and hand-offs are modelled with provisional rates** (K-4,
> 2026-10-27). For the S3 the climb orbit costs 2.9 min and its two hand-offs 2 min, and the
> descent rides the approach and costs nothing from the shore. The S3's rates are the S2's,
> which BlackSwift can't replace. Since F-2 (2026-12-10) the phases follow the vehicle's
> class and profile: a multirotor climbs and lands vertically, and the hand-offs are the
> profile's count (none for the PX4 vehicles). The PX4 profiles' own numbers are
> provisional placeholders (item 5).
>
> **4. The camera-rollout fix is built, with provisional constants** (2026-10-18). Every
> line now leaves a collection inset of 2.5·R_g + 80 m plus the aircraft's early camera
> start (the S3's 126 m capture distance, or PX4's 70 m) between its turn waypoint and the
> camera, 601.9 m for the S3 at the 9 m/s default design wind, and line 1's first turn moves back for
> the turn in from the transit (Strat 1). The constants were calibrated on PX4 SITL flying
> an S2 model. The S2 is end of life and the S3's firmware is nothing like PX4, so they are
> **provisional placeholders** for the S3, and the S2 sweep that was to check them is
> cancelled. On a day windier than the design wind the downwind lines' first images are
> banked again. The RPIC sets the
> design wind per plan (`--design-wind-ms`, m/s at flight altitude). See the Known defects
> entry.
>
> **5. The PX4 `.plan` is built to the design, and nothing has flown it** (F-2,
> 2026-12-10). F-2 fixed the plan side of what PX4's source showed on 2026-11-06: a VTOL's
> takeoff item now sits 300 m out toward the climb point, a loiter-to-altitude (31) climbs it
> in the orbit, and a top of descent and a low waypoint 10 m over the land site bring it
> down along the approach before VTOL land. A hexacopter climbs straight up, gets a speed
> item (178) at its cruise, and descends to a low waypoint over the pad. Every nav item's
> acceptance radius is 0 (the vehicle's own), and the PX4 vehicles are charged no hand-offs.
> What still stands:
> - **The PX4 profiles are PROVISIONAL** stand-ins (the S2's PX4-flown numbers, and PX4
>   defaults), until the test airframes' real numbers arrive. Every plan made with one says
>   so in its first pilot note.
> - **`TRIG_MODE=4` is a vehicle parameter** the `.plan` can't set; every PX4 plan's pilot
>   notes say to set it.
> - **QGC round trips on both test aircraft are owed** (the user's to run).
> - **The hexacopter's corners are a full stop**, the conservative assumption, until the
>   simulator shows PX4's real corner speed (the user's open item, 2026-12-10).
> - Nothing has been flown, in SITL or for real.
>
> ### ✅ FIXED — kept as history, do not re-diagnose
>
> **~~The distance budget ignores the transit legs.~~ Fixed in J-4.** `geo` was handed the
> entire 82,620 m budget and allowed to size a grid that consumed all of it, so nothing
> paid for the 44.8 km round trip to M1. The engine emitted **N=15 = 127,559 m = 120.4 min
> against a 90 min battery, and printed +11.4 min of margin.** `planner` now reserves the
> transit before `geo` chooses N. The default mission after J-4 was **N=9 / 77,296 m /
> 72.9 min / 17.1 min margin**; the rollout fix (2026-10-18) takes it to **N=7 / 71,630 m /
> 67.3 min / 22.7 min margin**, and the S3 with its takeoff and landing phases (K-4) to
> **N=9 / 87,460 m / 74.3 min / 15.7 min margin**. See the J step table in the roadmap.
>
> **~~The launch point in `constants.py` is stale.~~ Fixed in J-1.** The constants held
> the south shore (36.637, −121.936) while the waypoint names said Seymour. They now hold
> **Terrace Point, 36.94840 N / 122.06538 W**, one pad for both launch and land, **22,386 m
> from M1**. The waypoint names followed in J-8 (`e0630ff`): `Terrace-Point-Launch` /
> `Terrace-Point-Land`.
>
> **~~No output has been round-tripped through QGC.~~ Done 2026-09-30, clean.** The `.plan`
> writer exists as of 2026-09-22 (J-5). Its key sets and per-class frames match `exp2.plan`,
> its camera items match `exp..plan`'s DO item, and since 2026-09-25 the suite enforces all
> of that (J-7). A generated file was **loaded into QGC and checked by eye** (no stray
> waypoints, a home icon, and direction lines through every waypoint), then saved by QGC
> and diffed. QGC changed one value, `params[2]` on the camera-stop items, and ours now
> matches, so every science line ends with a final frame the RPIC disregards (see the
> final-frame bullet under the J-5 writer). QGC has no Save As and its Save writes back to
> the file it opened, so a manual round trip opens a copy, then saves the copy. The full
> procedure is in [What `exp2.plan` settles](#what-exp2plan-settles).
>
> **~~The camera starts before the S2 has rolled out of its turns.~~ Fixed in code
> 2026-10-18 (fast track R-3 to R-7).** `V1_COLLECTION_INSET_m` = 52 m was shorter than the
> S2's 57 m still-air turn radius, so every line's first image was taken banked (20–35° in
> PX4 SITL), and it was the only image of the first ~54 m of the science box. The constant
> is retired, and `planner` sizes the inset from the design wind. Its constants are
> provisional for the S3 (item 4 above).
>
> The one V2C-2 change that IS live is the parallax line extension in
> `geo.make_lawnmower_grid_through_m1`. Each end of every line grows by the parallax plus
> the collection inset: 2 × (352 + 601.9) = 1,908 m per line for the S3 at the 9 m/s
> default (1,645 m for the S2 after the rollout fix, 808 m with the old 52 m inset).

## Layout

- `flight_plan_maker.py` — terminal entry point (run this). Since F-1's WP-8 its flags are
  `settings.py`'s, one per setting (`--aircraft` is required; `--list-settings` lists them
  all), plus `--mission FILE`, `--json` and `--list-settings`. `main(argv)` returns the exit
  code: 0 written, 1 refused with nothing written, 2 engine error.
  - It writes the KML, PNG, `.plan`, resolved settings and DJI `.kmz` under one stamp.
  - Then it prints the settings (defaults marked), the takeoff time in its zone and in UTC,
    the total, transit and grid duration and distance, the margin, both bearings, the
    design wind with the inset and line 1 lead-in it produced, the forecast wind beside
    them (reported only), the five output paths, and every pilot note on the plan
    (`RPIC NOTE:` lines). Since K-6 it also prints the phase times (climb, descent overrun,
    hand-offs) and the climb orbit, and since F-2 an `Aircraft:` line (the profile's name,
    its MAVLink class, and a PROVISIONAL marker when the name doesn't already say so).
  - With `--json`, standard output is one JSON object instead.

  See "WP-8, as built" under Step F.
- `src/` — engine modules:
  - `constants.py` — engine constants (M1, overlaps, date/time defaults + timezone, weather,
    actions, the QGC block). Since F-2 it holds no aircraft or payload numbers: the
    `BLACKSWIFT_S3_*` block, `CLIMB_ORBIT_RADIUS_m` and the payload's FOV, off-nadir, name and
    mounting constants retired into the aircraft profiles (the S3's provenance is in
    `blackswift_s3.json`'s `notes`).
  - `objects.py` — core classes (Aircraft, **Vehicle**, Sensor, Weather, CurrentSunState,
    Waypoint, MissionRequest, CandidatePlan, and since F-1's WP-0 Site, Reason and
    PlanRefused; see [F-1, agreed](#f-1-agreed-2026-11-06)). `Vehicle(Aircraft)` adds the MAVLink protocol
    identity Step J needs — `vehicle_type`, `firmware_type`, `is_VTOL`, `hover_speed_ms` —
    and, since K-2, the optional `transition_height_agl_m` and `waypoint_lookahead_s`.
    `MissionRequest` carries an optional `climb_waypoint` (K-2), and since F-1's WP-6 the
    launch, land and centre as `Site`s rather than waypoints.
    ✅ `planner._BlackSwift_S3` constructs one (the S3, since K-3). Since F-2 a `Vehicle` also
    carries `takeoff_transition_distance_m` (a VTOL's), `climb_orbit_radius_m` (anything but
    a multirotor), `horizontal_acceleration_ms2` (a multirotor's, required) and
    `operator_handoffs`, plus `is_multirotor`; `CandidatePlan` carries `grid_waypoints`, the
    phase waypoints, `flown_path` and `aircraft_provisional`.
  - `sun.py` — local→UTC datetime resolver (`resolve_mission_datetime(date_text, time_text, timezone_name)`,
    strict since F-1's WP-3; `mission_datetime`) + pysolar sun azimuth/elevation (`create_sun_state`).
    The two pysolar calls run inside `_pysolar_without_leap_second_warning()`; see the J-6
    warning gate below.
  - `aircraft_math.py` — endurance → distance budget, duration, battery margin, plus the
    V2C wind triangle (**reporting only** as of 2026-09-08 — see constraint 4), the
    camera-rollout math, `waypoint_capture_distance_m` (K-2), and since F-2 the multirotor's
    full-stop corners (`multirotor_inset_m`, `multirotor_corner_penalty_s`,
    `line_change_penalty_s`) and `descent_overrun_min`'s vertical tail.
  - `geo.py` — geodesic math + M1-centered lawnmower grid geometry (the M1-centering
    becomes a *default* rather than an invariant under Step F).
  - `weather.py` — **leaf**: live NWS weather for a lat/lon/datetime → populated `Weather`, or `None` (planner falls back to the stub).
  - `planner.py` — the hub: assembles objects, scores glint, builds the plan. Since F-1's
    WP-6, `plan_mission(settings)` is its entry from resolved settings; `plan_default_mission`
    stays as a thin wrapper (the S3, Terrace Point and M1).
  - `outputs.py` — KML, PNG and QGC `.plan` writers (`write_kml`, `write_png`,
    `write_qgc_plan`), and since F-1's WP-7 the resolved-settings writer
    (`write_resolved_settings`, `<name>_<stamp>.settings.json`). The pilot-notes document
    (constraint 4) is still to come. Files are named `<name>_<YYYYMMDD-HHMMSS>.<ext>`.
    Seconds were added on 2026-09-25, after two runs within one minute overwrote each other.
    Since WP-7 every writer takes the run's stamp (`run_stamp()`), so a run's files share
    one.
  - `settings.py` — **leaf** (F-1, WP-1): every mission setting defined once (`SETTINGS`), its
    CLI flags (`add_flags`), the mission file (`read_mission_file`), precedence and checks
    (`resolve` → `MissionSettings`, or one `SettingsRefused`), and `describe()` for
    `--list-settings`. The entry point imports it since WP-8. See
    [F-1, agreed](#f-1-agreed-2026-11-06).
  - `profiles.py` — **leaf** (F-1, WP-2): the sites and aircraft a plan is made from.
    `load_sites` (the built-ins plus the user's site files), `resolve_place`,
    `load_aircraft` and `fingerprint`. `planner` imports it since WP-6. Since F-2
    `load_aircraft(ref)` takes a built-in's name or a path to the user's own profile file and
    returns a `LoadedAircraft(vehicle, record, payload, provisional)`; it checks the profile's
    keys per vehicle class and every value, collecting every problem into one refusal, and
    `fingerprint` hashes the canonical JSON (a whole `21.0` hashes as `21`).
  - `validator.py` — **docstring only, no code.** Its docstring still describes the
    **cancelled** C-2 RTH/crosswind gate; read it as history, not as a spec. What
    validation survives is narrowed and sidelined — see Step E.
- `profiles/sites.json` — the built-in sites (Terrace Point and M1), in the same format as a
  user's site file. It ships with the repo, and the engine finds it beside `src/`, never in
  a user folder.
- `profiles/aircraft/*.json` — the built-in aircraft (F-2), one flat JSON object each, in the
  same format as a user's profile: `blackswift_s3.json` (the regression anchor),
  `px4_vtol_provisional.json` and `px4_hexacopter_provisional.json` (stand-ins, labelled
  PROVISIONAL, until the test airframes' numbers arrive). Each file's stem is its name.
- `tests/` — tiered pytest harness (`test_0_*` … `test_7_*`, **eleven** files since F-2 added
  `test_5_phases.py`, 249 tests as of F-2's close, `test_7_entry_point.py` the last); see
  [Setup & run](#setup--run).
- `exp2.plan`, `exp..plan` — **real QGroundControl exports for this site**, and until
  2026-09-30 the only ground truth the repo had for the `.plan` format. Several format
  questions that docs left ambiguous are settled by reading them, and the J-7 tests read
  both. `roundtrip_qgc.plan` joined them on 2026-09-30: our own default plan after a QGC
  load and save, and the first file in which QGC itself wrote camera items. `.gitignore`
  ignores `*.plan` but makes explicit exceptions for these three, so generated plans are
  never committed and the references always are. See
  [What `exp2.plan` settles](#what-exp2plan-settles).
- `conftest.py`, `pytest.ini`, `requirements-dev.txt`, `pyrightconfig.json` — test wiring
  and editor import resolution (`pyrightconfig` sets `extraPaths: ["src"]` so Pylance
  resolves the flat `import geo` / `planner` / `constants` style).

## Design conventions

- **"Dumb unidirectionality":** each module knows only as much about the rest of
  the program as it strictly needs. `planner.py` is the hub that knows the other
  modules; the other modules do not reach back. Preserve this when adding code —
  new V2 modules (e.g. a `weather.py`, a fleshed-out `validator.py`) must be **leaves**
  that `planner.py` orchestrates, not modules that reach back into the hub.
- `outputs.py` is a black box that renders whatever the plan contains — it does
  not validate correctness. (Its docstring anticipates moving *behind* validation so it
  only renders approved plans; whether that ever happens now depends on the open
  battery-feasibility decision in Step E.)
- **Compute vs. permit are separate jobs** (constraint 4 sharpens this). A module may
  calculate any number honestly — crab, ground speed, return time — without that number
  being allowed to veto or steer a plan. Wind math *reports*; it does not decide.
- Modules import flat (`import constants as CONST`, `from geo import ...`); the entry
  point and `conftest.py` put `src/` on `sys.path`.
- **Functions work from their parameters, not from module-level singletons.** `planner`
  declares `_BlackSwift_S3`, `_BlackSwift_S3_record`, `_BlackSwift_S3_usable_endurance_m`,
  `_Calypso_payload` and `_BUILT_IN_SITES` at module scope for `plan_default_mission`
  (since F-2 `plan_mission` builds its sensor from the profile's payload and passes all three
  sites, so only `plan_default_mission` reads those singletons), and
  `build_candidate_plan` *receives* everything it uses. (The `_Launch_Waypoint`, `_Land_Waypoint` and
  `_M1_Waypoint` singletons went in F-1's WP-6, when the request began carrying sites.)
  Reaching for a global inside the function would be silently correct for the default plan
  and wrong for every plan `plan_mission` makes from settings. It also makes the function
  untestable with any other site or airframe, which is not hypothetical: the J-4 retry and
  boat-launch tests both require passing a different `MissionRequest`.
- **⚠️ When a name stops describing its contents, SPLIT it — do not redefine it.** This is
  the single most repeated defect shape in this codebase, three times and counting:
  - `line_length_m` (science coverage) vs `physical_line_length_m` (what gets flown)
  - `total_grid_distance_m` (the grid) vs `total_flight_distance_m` (the whole route)
  - `grid_budget_m` (what `geo` was handed) vs `usable_endurance_distance_m` (the battery)

  Each time, one name quietly came to mean two things, every caller kept working, and the
  error only surfaced as an impossible number much later. Before reusing an existing field
  for a changed quantity, add a second field instead.
- **House style** (set by the 2026-09-22 cleanup across `src/` and `tests/`; keep new code
  consistent with it):
  - **Imports:** three groups separated by a blank line: standard library, third-party,
    engine modules. No header comments. One module per `import` line. `constants` is always
    `import constants as CONST`. The only code allowed between imports is an ordering
    constraint with a comment saying why (`matplotlib.use("Agg")`, the `sys.path` insert in
    `flight_plan_maker.py`).
  - **Documentation:** a docstring goes *inside* the `def` or `class` it documents, never as
    a bare string or comment block above it. Every class and every public module-level
    function has one. Private helpers, `__init__`, getters and setters, `main()` and tests
    may go without when the name and body say enough; a test explains itself with `#`
    comments inside. Module docstrings sit at the top, and section banners stay as
    module-level `"""` strings. Comments inside functions explain *why*. (Corrected
    2026-09-25: this line used to say *every* function, which about 180 accessors and tests
    never did. Placement is what the cleanup enforced.)
  - **Comments** start with `#` and one space; inline comments sit at least two spaces after
    the code.
  - **Formatting:** PEP 8 blank lines (two around top-level defs, one between methods), no
    trailing whitespace, one newline at EOF. No space before `(`, and `name=value` for
    keyword args.
  - **Names:** snake_case for locals, parameters and private attributes. Public attribute
    and function names are an API; tests and CLAUDE.md reference them. Rename one only
    as its own change, never as style. The known holdouts are `is_VTOL`, `waypoint_ID`,
    `to_CSV_row`, `total_flight_distance` (no `_m`), and the capitalized `planner` singletons
    (`_BlackSwift_S3`, ...). (`V1_DEFAULT_SENSOR_ALONG_TRACK_FOV_DEG` was one until F-2
    retired it into the aircraft profiles.)
  - **Tests** reach objects through public getters, never `obj._private` attributes.
  - **Writing:** comments state what is true *now*. History stays, but dated and labeled
    as history (the `⚠️ 2026-09-08` notes). A claim about a module that does not exist yet
    (validator) is written as future tense, never present.
  - **Not covered:** the QGC-constants block of `constants.py`, which is user territory, and
    line length.

## Setup & run

Run from the repo root with the virtualenv active:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python flight_plan_maker.py --aircraft blackswift_s3    # --list-settings shows every flag
```

Output defaults to `./CALYPSO_OUTPUT` (repo-relative, created on first run); pass
`--out-dir` to write elsewhere.

**Tests** (tiered gate — pure math at the bottom, grid/classification/rendering
indicators above; `pytest.ini` runs `-x` so the run stops at the first broken tier):

```bash
pip install -r requirements-dev.txt   # one time: pytest
pytest                                 # all tiers, gated bottom-up
pytest tests/test_2_derived_math.py -o addopts=""   # one tier, no fail-fast
```

## Current state — what the engine actually does (context for future work)

Read this before touching the grid, classification, or output code.

- **Selectable date/time (V2 Step A, done).** `flight_plan_maker` takes `--date`/`--time`
  as wall-clock strings in the `timezone` setting's zone (default `America/Los_Angeles`,
  Monterey local, since F-1's WP-8); `sun.resolve_mission_datetime` converts them to a
  tz-aware UTC instant (DST-aware via `zoneinfo`). **Since F-1's WP-3 (2026-12-09) it is strict:** it
  takes the date, the time and an IANA zone, has no defaults of its own, raises on text it
  can't parse, and refuses a local time a daylight-saving change skips or repeats. Since
  WP-8 the entry point hands the flags to `settings.py`, which supplies the defaults, and
  `planner.plan_mission` calls the resolver. `planner._build_dated_objects` builds the sun state /
  mission request / weather **per run** from that instant, so the sun azimuth (and thus
  glint) track the chosen time. `plan_default_mission(name, mission_datetime=None)` falls
  back to the module default. The summary echoes local + UTC.

- **Live weather (V2 Step B, done).** `weather.py` is a **leaf**: `get_weather(lat, lon, when)`
  returns a `Weather` populated from live NWS data, or `None` (outside the ~7-day forecast
  horizon, or any network/parse failure). `planner._build_dated_objects` uses it and falls
  back to the clear-sky / zero-wind stub on `None`, so a plan is always produced. Wind arrives
  in km/h (`_to_ms` → m/s); `condition` from `skyCover` thresholds; absent fields (often
  `visibility`) fall to `DEFAULT_*`. Offline tests monkeypatch the fetch (`tests/test_3_weather.py`).

- **Along-track payload mount (V2 Step C-1, done).** ⚠️ **Read the MOUNTING NOTE at the top
  of `geo.py` before touching any FOV math.** The SST camera is now pitched **along-track**
  (forward, under the nose, 30° off-nadir); it used to be rolled **cross-track** at 40°.
  Only one axis is ever tilted, and the tilt decides which formula each axis uses:
  tilted → `h·(tan(θ+fov/2) − tan(θ−fov/2))`, untilted → `2·(h/cos θ)·tan(fov/2)`.
  When the mount rotated, `ground_swath_width_m` and `ground_footprint_along_m`
  **swapped formula bodies** — that swap looks like a bug in `git blame` and is not.
  Three consequences drive everything else below:
  1. Science legs are held **90° off the sun** (was 135°), gated at `V1_GLINT_TOLERANCE_DEG`
     (held at 15°, not tightened — see the note on that constant).
  2. The cross-track swath is now **centered on the ground track**. Under the old roll it
     sat 33.8–241.9 m off to *one side*, so the "free M1 overflight" imaged nothing at M1.
  3. **Both leg directions collect science**, because `sun ± 90` describes one grid axis
     flown both ways. This is why `_candidate_orientation`'s two candidates come out 180°
     apart — documented, not a bug.
  `Sensor.mounting` records the assumption; `planner._build_grid_for_orientation` raises if
  a `Sensor` declares anything other than along-track. `geo.sensor_parallax_m` reports the
  **352 m** offset between nadir and the boresight ground point. The parallax **line
  extension** in `make_lawnmower_grid_through_m1` is live (parallax + inset at each end,
  +1,908 m/line for the S3 at the 9 m/s default); the crab-shear half
  of that correction is cancelled with the rest of C-2's plan-altering work.
  ⚠️ Step F makes off-nadir angle user-settable, so none of these numbers stay constant.
- **5-point flight lines.** `geo.make_line_through_point` emits
  `[turn, collect_start, line_label (center), collect_stop, turn]`
  (`V1_POINTS_PER_LINE = 5`, the single source of truth — do not re-hardcode `5`).
  The center is the M1 overflight if it's the center line; the
  `collect_start`/`collect_stop` points sit one collection inset in from each turn (camera
  on/off after roll-out), and line 1's first turn sits a further pushback out (see the
  camera rollout bullet below). **Every** leg collects, so the serpentine no longer
  alternates science/transit.
- **Classification.** `planner._classify_waypoints` tags purely by position within the
  5-point leg — there is no science-vs-transit decision left to make. The old
  reversal-safety hazard (that `_reorient_to_launch` flips every leg's heading) is
  **designed out** rather than guarded: reversal cannot change which legs collect when
  all of them do. The invariant now lives in the Tier 4 "heading-safety" test, which pins
  the physical requirement — every leg's flown bearing is within tolerance of 90° relative
  azimuth to the sun. Don't regress to index/parity tagging, and don't reintroduce a
  heading branch here.
- **Delimiter rendering.** `outputs._segment_builder` walks the route with a
  `collecting` flag: `collect_start` opens a green (science) run, `collect_stop`
  closes it, everything between (incl. `line_label`) is green. Science legs render as
  full lines with small symmetric gray gaps at the turns.
- **Metrics.** `science_lines = N`, `traverse_lines = 0`, `offset_lines = N-1`
  where `N = total_lines` (odd, so the center line passes through M1 → free overflight).
  `cross_track_swath_m`, `sensor_parallax_m` and `camera_trigger_distance_m` ride the same
  metrics dict and reach the plan via `set_grid_metrics`.

- **Transit-aware sizing (V2 Step J-4, done).** ⚠️ **Read this before touching the budget,
  `geo`'s signature, or anything named `*_distance_m`.** `planner.build_candidate_plan`
  reserves the transit *before* `geo` is allowed to choose N:
  1. `seed = distance(launch, centre) + distance(centre, land)` since F-1's WP-4 (it was
     `2 × distance(launch, M1)`, which a boat launch landing ashore under-counted by the
     whole flight home). From Terrace Point it falls **1.0% short** of the measured transit
     for the S3 (44,773 m against 45,219 m; 0.40% short for the S2 at J-4), and the default
     plan still fits on the first pass. The plan records its passes in `fit_passes`.
  2. `grid_budget = usable_endurance − seed`, handed to `_pick_best_orientation`. Since
     K-4 the takeoff and landing phases are subtracted too (see the K-4 bullet below).
  3. After `_reorient_to_launch` and `_classify_waypoints`, the **true** transit is measured
     from the real corners: `d(launch_wp, climb point) + d(climb point, route[1])` plus
     line 1's lead-in on the way out (K-4 and the rollout fix), and `d(route[-2], land_wp)`
     on the way back.
  4. If the total does not fit, re-seed with the **measured** transit and loop, bounded by
     `CONST.TRANSIT_FIT_MAX_PASSES`. The measured value is strictly larger than the estimate
     that just failed, so the budget strictly shrinks and the loop **cannot spin**. If
     nothing is left for a grid, or too little for three lines, the plan is refused
     (`PlanRefused`, rule `battery`, since F-1's WP-4): the honest "no grid fits this launch
     point". A budget at or below zero is refused before `geo` is called, and `geo`'s own
     "too small" raise is `geo.GridDoesNotFit(ValueError)`, the only `ValueError` planner
     turns into a refusal.
  - **The subtraction lives in `planner`, never `geo`.** `make_lawnmower_grid_through_m1`
    takes a centre, an orientation and a distance; it does not know where launch is and
    **must not learn**. Passing launch/land into `geo` is the naive fix and it breaks
    unidirectionality.
  - **⚠️ `CONST.TRANSIT_FIT_MAX_PASSES` is NOT `RTH_MAX_ITERATIONS`.** The RTH loop bounded a
    *weather* gate that was cancelled; this one bounds a *geometric* convergence. Do not
    merge them.
  - **Four names, four distances** — the distinction is load-bearing:
    - `plan.usable_endurance_distance_m` — what the **battery** affords (96,390 m for the
      S3; 82,620 m for the S2). Set by `planner`, because only the hub knows it.
    - `plan.grid_budget_m` — what `geo` was **handed** (endurance − transit − the phase
      reserve, 45,439 m; 37,847 m for the S2 at J-4, before the phases). Arrives via the
      metrics dict.
    - `plan.total_grid_distance_m` — what the **grid** costs (42,242 m; for the S2, 26,559 m
      after the rollout fix and 32,343 m at J-4). From `geo`.
    - `plan.total_flight_distance` — what is actually **flown** (87,460 m; for the S2,
      71,630 m and 77,296 m). Computed by `planner` over the classified route, and what
      `route_duration_min` consumes.

    Collapsing any two of these reintroduces the defect. It has already happened twice under
    different names — see the last bullet in [Design conventions](#design-conventions).
    Since J-6 the plan also carries the **measured transit** itself: `plan.transit_distance_m`
    (45,219 m, set by `set_transit_distance_m`; for the S2, 45,071 m and 44,953 m at J-4).
    It is stored, not derived,
    so no consumer subtracts two of the four. Since the rollout fix it includes line 1's
    lead-in (see the camera rollout bullet below).

- **Grid/transit split (V2 Step J-6, built 2026-09-25).** The summary reports the flight as a
  grid part and a transit part: `plan.grid_duration_min` / `plan.total_grid_distance_m` and
  `plan.transit_duration_min` / `plan.transit_distance_m`. Default plan for the S3 (K-4):
  **grid 33.5 min / 42,242 m, transit 40.8 min / 45,219 m, total 74.3 min**. The transit
  time includes the 4.9 min of phases. For the S2 it was 25.6 / 41.7 / 67.3 after the
  rollout fix, and 31.3 / 41.6 / 72.9 at J-6. At J-6 a boat launch 2 km from M1 flipped it
  to grid 60.5 min, transit 6.6 min: the Step F argument in two numbers. The S3's boat
  plan: grid 61.5 min, transit 13.6 min, 7.2 min of it phases (since F-1's WP-4; it was
  46.5 / 13.2 / 7.4 before the 120° cap let its 13-line grid fit).
  - **The grid is costed; the transit is the remainder.** `planner` Step 9 calls
    `route_duration_min(total_grid_distance_m, N, aircraft)` for the grid and subtracts it
    from the total. Every one of the N−1 turn penalties is a grid turn, and the transit legs
    carry none. Since K-4 the climb, the descent's overrun and the hand-offs are added to
    the total on top of `route_duration_min`, and the transit remainder picks them up. A
    separate transit formula would silently miss them, and the parts would stop summing to
    the total.
  - ⚠️ **Two wrong ways that look right.** `route_duration_min(transit_m, 0, ...)` counts
    `(0 − 1)` turns, a negative turn, and comes out 10 s short. Splitting the total by distance
    share spreads the grid's turn time into the transit and gives **42.4 / 30.5**, which is
    what the docs and the artifact quoted before this was built. Correct, on the J-6
    default plan: **41.6 / 31.3**.
  - Pinned in Tier 3 (`test_flight_splits_into_grid_and_transit`, shore and boat), in closed
    form. The line that asserts transit = distance ÷ cruise is the one to rebase in Step G.

- **Transit bearings (V2 Step J-4.5, done).** `plan.departure_bearing_deg` (**176.1°**
  for the S3 since F-1's WP-4, 176.3° before; 174.9° for the S2 after the rollout fix) and
  `plan.approach_bearing_deg` (**343.24°** since F-2, 343.3° before; 344.6° for the S2) are set by
  `set_transit_bearings` from the same waypoint pairs J-4 measures for the transit. Since
  K-4 the departure bearing points from the pad to the climb point (for a multirotor, which
  has none, to line 1's first turn, since F-2). Since F-2 the approach is measured into the
  land point from the last waypoint not over it: a VTOL's low waypoint, 300 m out on the
  approach (`planner._approach_origin`). Since WP-4 that climb
  point sits toward line 1's first turn as `geo` placed it, before Strat 1 moves the turn
  110 m back, which turned the departure 0.25°. **Reporting only** — they reach the
  terminal summary and the pilot-notes PDF, never the `.plan` (a heading in the file would
  mean a commanded yaw, which the null-yaw decision rules out).
  - ⚠️ **Measure after `_reorient_to_launch`, never before.** Reorientation decides which end
    of the serpentine the aircraft exits from; read off the raw grid the approach comes out
    ~10° wrong. Pinned by a Tier 4 assertion that the reported approach equals
    `bearing_between(waypoints[-2], waypoints[-1])`, mutation-verified to fail otherwise.
  - The approach sits **6.3° off the pad→M1 reciprocal** (349.6°) for a shore launch (5.0°
    for the S2), because 22.4 km of transit dominates a few-km grid. **A boat launch breaks
    that** — from 2 km out the S3's approach is 300.9° over a 4.0 km leg to the pad (3.7 km to the
    low waypoint) since F-2 (301.0° at F-1's WP-4)
    (55.4° before, when that boat flew 11 lines; 305.2° for the S2). Never brief the number
    from memory; recompute it.
  - Operational use: a wind **from ~163.2°** (163.3° before F-2) is a pure tailwind on the approach, which the
    S3 meets as it slows to transition to hover over the pad. A belly landing is now an
    emergency only. Crab on approach at the S3's 21 m/s cruise: 5.5° at 2 m/s crosswind,
    11.0° at 4, 16.6° at 6, 22.4° at 8, 28.4° at 10 (6.4° to 33.8° at the S2's 18 m/s).

- **Camera rollout geometry (fast track, built 2026-10-18).** ⚠️ **Read this before touching
  the inset, line 1's first waypoint, or the transit figure.**
  - `MissionRequest.design_wind_aloft_ms` is the RPIC's planning input, in m/s at flight
    altitude (`--design-wind-ms` since F-1's WP-8, `--design-wind` before; default
    `DEFAULT_DESIGN_WIND_ALOFT_ms` = 9). The summary
    prints the forecast beside it at the 10 m NWS gives it, and never applies it
    (constraint 4).
  - `planner` Step 2 sizes `collection_inset_m = rollout_inset_m(aircraft, design wind)` once,
    with the aircraft's capture distance as its early camera start when it has one (K-4),
    and hands it to `geo`, which places it at both ends of every line and extends each line
    by parallax + inset at each end. `geo` takes it as a parameter, the same contract as the
    payload figures. `V1_COLLECTION_INSET_m` is retired.
  - **Strat 1, `planner._apply_entry_pushback`.** After `_reorient_to_launch` and the climb
    point, and before the transit and bearings are measured, line 1's first turn waypoint
    moves back along line 1 by `entry_pushback_m` at the arrival angle θ (0 at θ ≤ 90°). θ is
    the turn from the climb point (since F-1's WP-4; from the pad before, when the default
    climb point was placed after the move). The plan records `entry_pushback_m` and
    `entry_arrival_angle_deg`. Moving the waypoint widens θ by ~0.26° from the shore,
    inside the formula's margin, so it is not iterated.
  - **The lead-in is counted in the transit.** `geo`'s grid distance starts at the turn
    waypoint `geo` placed, so the pushback is flown but outside the grid, and the launch
    point sets it. It is added to the outbound transit, which keeps grid + transit = flight,
    keeps the J-6 split exact, and lets the J-4 re-seed pay for it. Tier 3 also asserts that
    the flight equals the distance along the plan's own waypoints; that is the check that
    fails if the lead-in is left out.
  - ✅ **Strat 1 exploded near a reversal; capped at 120° since F-1's WP-4 (F-1.5,
    option B).** tan(θ/2) runs to infinity at 180°. Shore launches arrive at 1°–126° (60
    samples across 2026, 08:00–16:00, measured for the S3 on 2026-11-03). The Tier 3/5 boat
    launch 2 km north of M1 arrived at 178.2° with the S2, and its line 1 lead-in was
    **7,990 m**. Now the lead-in is sized at `min(θ, STRAT1_MAX_ARRIVAL_deg)`, the plan
    keeps the true θ, and above the cap a pilot note says line 1's first images may be
    banked. A boat 1 km north of M1 arrives at 162.8° and is pushed back 115.9 m, the
    formula at 120°, where it was 891 m before the cap.
  - Default plan (S3, K-4): 9 lines, inset 601.92 m, θ 118.96°, pushback 110.26 m, 65
    `.plan` items. For the S2 after the rollout fix: 7 lines, 470.62 m, 117.56°, 83.4 m, 51
    items.
  - Pinned by Tier 3 (`test_higher_design_wind_never_gives_more_lines`, the waypoint-sum
    check in `test_flight_splits_into_grid_and_transit`), Tier 4
    (`test_camera_starts_an_inset_past_every_turn`, which also pins the parallax extension,
    and `test_line_one_entry_meets_the_turn_rule`) and Tier 5
    (`test_summary_reports_the_design_wind_beside_the_forecast`,
    `test_design_wind_flag_rejects_bad_values`). The build was broken eight ways in a
    scratch copy, and every break turned at least one of them red.
  - `test_transit_seed_retry_converges` now plans every design wind from 0 to the 15 m/s
    rating from a launch at M1. At the 9 m/s default the first pass fits, so the old
    single-launch probe no longer reached the re-seed.

- **Takeoff and landing phases (V2 Step K-4, built 2026-10-27).** ⚠️ **Read the K-4 entry
  in [Step K](#k-s3-adoption-closed-2026-11-03--k-5-not-built) before touching the
  budget, the transit or the takeoff item.** In short:
  - **Climb point:** the centre of the orbit, a plan field and, since F-2, a mission waypoint
    (the loiter-to-altitude item's). A multirotor has none.
  - **Budget:** the climb and hand-offs are reserved before sizing, and the descent rides
    the approach.
  - **Takeoff altitude:** a VTOL's is its transition height (10 m standard).
  - **Camera and legs:** the S3's capture distance is its early camera start and its
    shortest allowed leg.
  - **Since F-2 (2026-12-10) the phases follow the vehicle's class** (see
    [F-2, as built](#f-2-as-built-2026-12-10)):
    - **VTOL:** takeoff to its transition height toward a takeoff point its transition
      distance out (300 m); the orbit's centre max(r + 100, transition distance + r) from
      the pad (the S3's 800 m); home over a top of descent to a low waypoint 10 m above the
      land site, 300 m out on the approach, then VTOL land.
    - **Multirotor:** a vertical climb over the pad to mission altitude (no orbit, no Strat 1),
      a full stop at each corner (inset V²/2a, each line change 2V/a), and home over a top of
      descent to a low waypoint 10 m over the land point; its last 10 m are vertical and
      always charged.
    - **Fixed wing:** K-4 as before (orbit climb, glide to the pad, no low waypoint).
    - **Hand-offs:** the profile's count × `OPERATOR_HANDOFF_RESERVE_min` (the S3's 2, the PX4
      vehicles' 0).

- **Pilot notes (V2 Step K-6, built 2026-11-03).** `planner._pilot_notes` builds a tuple of
  notes in Step 8, and `CandidatePlan.pilot_notes` carries it. The summary prints each as
  an `RPIC NOTE:` line, and the pilot-notes document will read the same tuple. The texts are
  `PILOT_NOTE_*` templates in `constants.py`, beside `RPIC_NOTE_FINAL_FRAME`. **Notes report;
  none rejects or reshapes a plan** (constraint 4). In print order, most urgent first:
  0. **A PROVISIONAL aircraft profile** (`PILOT_NOTE_PROVISIONAL_AIRCRAFT`, since F-2),
     first, because every figure in the plan rests on it.
  1. **The design wind above the aircraft's wind rating** (`vehicle_wind_rating`, strictly
     above).
  2. **The forecast's sustained wind or gust at 10 m above the rating**, compared as NWS
     gives it and never scaled aloft (the user's choice, 2026-11-03). The note quotes the
     measured morning ratio over M1, ~1.15, and the engine never applies it.
  3. **Weather that isn't a forecast.** If the weather's source isn't NWS (the stub), the
     plan had no live forecast, and the note says to re-run within 7 days of the flight. If
     NWS left fields uncovered, it names `Weather.stale_fields` by their
     `NWS_FIELD_LABELS`. Visibility is the everyday case, since NWS covers it only
     8–30 h ahead. "Out of date" means exactly this (the user's choice, 2026-11-03): no
     forecast-age or lead-time threshold exists.
  4. **A turn onto line 1 wider than Strat 1's 120° cap** (`PILOT_NOTE_STRAT1_CAPPED`,
     since F-1's WP-4): its lead-in is sized at the cap, so line 1's first images may be
     banked. Since F-2 only for a vehicle that banks: a multirotor stops at the corner.
  5. **A re-run on a different engine version** (`PILOT_NOTE_ENGINE_VERSION_CHANGED`, since
     F-1's WP-6), passed in by `plan_mission` as `extra_notes`.
  6. **`TRIG_MODE=4`** (`PILOT_NOTE_TRIG_MODE`, since F-2), for a PX4 vehicle
     (`PX4_FIRMWARE_TYPE`, 12): its distance triggering needs that vehicle parameter.
  7. **The operator hand-offs** (`PILOT_NOTE_HANDOFF`), since F-2 only when the profile has
     any, with its count (the S3's 2). Before F-2 every plan carried it.
  8. **`RPIC_NOTE_FINAL_FRAME`**, every plan, moved into the tuple unchanged.
  - ⚠️ **A default never stands in for a forecast.** A wind field `weather.py` defaulted
    reads as dead calm, so it is never compared with the rating, and when the sustained
    wind was defaulted the note says it went unchecked. The stub is never compared at all.
  - Not built, by the user's choice: the S3-only belly-landing note. The summary's phase
    line also states that `Transit Flight`'s time includes the phases.
  - The `.plan` and KML are byte-identical to K-4's (shore and live-forecast dates).

- **QGC `.plan` writer (V2 Step J-5, built 2026-09-22).** ⚠️ **Read this before touching
  Section 2 of `outputs.py`.** The call chain is
  `write_qgc_plan(plan, out_dir, stamp=None)` → `_plan_items(plan)` →
  `_serialize_qgc(plan, items)`. `_serialize_qgc` calls `_qgc_home(plan)` once for the
  header, and `_qgc_item(item, jump_id, is_vtol)` once per item. Each `_qgc_item` call reads
  `_QGC_COMMAND`, `_QGC_ALT_FRAME` and `_qgc_params(item, is_vtol)`. The rules, all
  enforced and measured:
  1. **The neutral list is read-only** once `_plan_items` returns it. Every QGC dict is
     new, built field by field, so `Source_Action` never reaches the file and a future
     `_serialize_blackswift` can consume the same list.
  2. **Structural dialect differences go in `_plan_items`; numeric ones go in the two
     tables.** No MAV_CMD or MAV_FRAME integer appears anywhere else in `outputs.py`.
  3. **`doJumpId` is assigned by `enumerate(items, start=1)` inside `_serialize_qgc`**, and
     never stored on an item.
  4. **Every number has one source.** Coordinates and altitude come from the item, and the
     serializer never re-reads a constant the item already resolved.
  5. **Unknown keywords raise** `ValueError` in `_qgc_params`. (Until F-1's WP-7 a missing
     takeoff also raised in `_qgc_home`; home no longer comes from the takeoff item.)
  - **Home position is derived**, not fixed. Since F-1's WP-7 `_qgc_home(plan)` returns the
    plan's launch site's latitude, longitude and elevation, so a boat launch gets its own
    home and its own deck height (2 m for a 2 m deck, where every home used to say 16 m).
    `_QGC_PLANNED_HOME_POSITION` was **retired**; it had put the 50 m climb-out height where
    QGC expects the home's AMSL altitude. Until WP-7 home was the takeoff item's lat/lon plus
    `TERRACE_POINT_AMSL_m`. It comes from the launch site because a VTOL's takeoff item sits
    300 m out since F-2; a multirotor's and a fixed wing's sit on home.
  - **The F-2 items (2026-12-10).** The waypoints carry the phases, and `_plan_items` turns
    each into its item: the climb point a `loiter_to_alt` (MAV_CMD 31, frame 0, params
    `[1, radius, 0, 1, lat, lon, altitude]`: heading required, tangent exit), the top of
    descent and the low waypoint plain navs (frame 0; the low one 10 m above the land site),
    and a multirotor's takeoff a `speed` item after it (MAV_CMD 178, frame 2, no altitude
    keys, params `[1, cruise, -1, 0, 0, 0, 0]`). Takeoff altitude by class: a VTOL's transition
    height, a multirotor's mission altitude less the launch elevation, a fixed wing's
    `TAKEOFF_REL_m`. `ACCEPTANCE_RADIUS_m` is 0 on every nav item (the user's Q23, made in
    F-2), so each vehicle uses its own.
  - **Camera items omit all three altitude keys** (`Altitude`, `AltitudeMode`,
    `AMSLAltAboveTerrain`), keyed on the `MISSION` row's `None`. `exp..plan`'s own DO item
    confirms this is what QGC writes; see "What `exp..plan` adds".
  - ⚠️ **`_CRUISING_MISSION_ALT_FRAME` is the CRUISE frame (0), not `MAV_FRAME_MISSION`
    (2).** The J-5 audit caught the `AMSL` and `MISSION` rows of `_QGC_ALT_FRAME` swapped.
    That would have put every cruise waypoint in the mission frame, and it fails
    silently: the file still writes. The word "MISSION" in the constant's name is the
    trap; a note beside the table says so. The constant is a QGC constant, so renaming it is
    the user's call.
  - Measured on the default plan, flown by the S3, since F-2 (2026-12-10): 68 items = 7N + 5
    (the loiter, the top of descent and the low waypoint); commands 84×1, 31×1, 16×47,
    206×18, 85×1; frames 0×48, 2×18, 3×2; header vehicle 21, firmware 0, cruise 21, hover 1;
    35,806 bytes. The S3's boat plan gives 95 = 7·13 + 4 (no top of descent: its approach is
    too short). The PX4 VTOL from Terrace Point gives 54 = 7·7 + 5 (vehicle 22, firmware 12),
    the PX4 hexacopter from the boat 25 = 7·3 + 4 (22, 178, 16×16, 206×6, 21), and a PX4 fixed
    wing flying the default mission (`_fixed_wing_plan()`, the S2's numbers) 52 = 7·7 + 3
    (22, 31, …, 21). History: through F-1 the S3's default was 65 = 7N + 2 items, 34,257
    bytes (16×45, 206×18, 84, 85), its boat 93; for the S2 at J-5, 65 items with 22/21,
    34,248 bytes (35,615 before the camera-key fix).
  - **All of the above is pinned by J-7** (`tests/test_6_outputs.py`, 22 tests). ⚠️ **Every
    expected value there is a MAVLink-spec literal or is read out of `exp2.plan`,
    `exp..plan` or `roundtrip_qgc.plan`, never out of `constants.py`.** A test that read the
    QGC constants back would pass on the typo it exists to catch. Keep it that way when
    adding tests. Verified by breaking the writer 15 ways in a scratch copy (swapped frame
    rows, a `NAV_LAND` typo, inverted VTOL columns, a hard-coded home, a leaked
    `Source_Action`, a bearing written as yaw, unsorted keys and more). Each break turned
    its test red.
  - **⚠️ The final frame and its RPIC note (2026-09-30).** The QGC round trip changed one
    value: QGC sets `params[2]` of `DO_SET_CAM_TRIGG_DIST` ("trigger once immediately") to 1
    on every stop item. It folds each camera item into the waypoint before it and writes the
    item back from its own template. Our stop items now match, so every science line ends
    with one final frame, whichever ground station uploads the plan. That frame's glint, and
    the aircraft's attitude as it leaves the line for the turn, are **unverified**. So every
    plan's pilot notes end with `CONST.RPIC_NOTE_FINAL_FRAME` (since K-6; the summary
    printed it directly before), and the summary prints it on every run, telling the RPIC to
    disregard the last photograph of each science line. **The note is permanent until that
    frame is characterized**, and the pilot-notes document inherits it. Two tests hold the
    two halves, and each turned red when broken in a scratch copy:
    `test_camera_items_match_qgcs_round_trip` (against `roundtrip_qgc.plan`, on the shore and
    boat plans) and `test_summary_carries_the_rpic_note`.

- **DJI WPML KMZ writer (built 2026-12-10, on the user's request).** Every run now writes
  a fifth artifact, `<name>_<stamp>.kmz`: DJI's WPML route file, a ZIP holding
  `wpmz/template.kml` and `wpmz/waylines.wpml` under DJI's exact names, for DJI Pilot 2 /
  FlightHub 2 / the Cloud API. `outputs.write_kmz` is a second **dialect layer** beside the
  QGC one: it reads `_plan_items`' neutral item list (so the KMZ and the `.plan` can never
  disagree about the mission), one `Placemark` per positional item with `wpml:index` from 0,
  camera items folded into `actionGroup`s (`reachPoint` trigger, one `takePhoto` each;
  `cam_off` writes nothing because WPML has no stop-photo action). Heights are
  `relativeToStartPoint` (a nav item's AMSL altitude minus the launch site's elevation),
  heading `followWayline`, turns `toPointAndPassWithContinuityCurvature` with
  `useStraightLine`, and every speed is the plan's own `vehicle_cruise_speed`. The bytes
  (both XML documents and the ZIP, fixed entry timestamps) are built before the file is
  opened, so a re-run is byte-identical and a failure leaves nothing (WP-7's discipline).
  **Namespaces are the `www.` forms** (`www.opengis.net/kml/2.2`, `www.dji.com/wpmz/1.0.2`):
  DJI's pages have shown both, but its Cloud-API-Doc repo, the current tutorial pages and
  every known-working route file use `www.`; the discrepancy is recorded in
  `claude_prompts/research-dji-wpml.md`, which holds the research, the sources and every
  mapping decision. ⚠️ **The drone/payload enums are placeholders** (DJI's M3E: 77/0 and 66)
  because the engine's aircraft are PX4 vehicles; which DJI airframe a plan will fly on is
  an open question for the user, and the constants (`WPML_DRONE_ENUM_VALUE`,
  `WPML_PAYLOAD_ENUM_VALUE` in `constants.py`) are the one edit. Nothing DJI has been flown.
  **Pinned by 9 tests** (`tests/test_6_outputs.py`, DJI-section) with the format facts as
  literals from DJI's spec, never from `constants.py` (the J-7 house rule), plus the
  entry-point tests' five-file assertions. Self-audited by breaking the writer 7 ways in a
  scratch copy (shifted index, removed photo actions, WGS84 height mode, 6-decimal
  coordinates, hard-coded speed, no de-elevation, renamed member); each break turned its
  test red. The session's process wanted a separate test-audit and doc-verify agent per
  package; no agent-spawning tool was available in that session, so one agent did the
  recall and the builder self-audited with the mutation runs above — worth a second pair of
  eyes at the next session.
  - **Since F-2 (2026-12-10):** the loiter-to-altitude item is a placemark like any
    positional item (WPML has no loiter-to-altitude), and a multirotor's speed item writes
    nothing (every placemark already flies the plan's cruise speed). So the KMZ has one
    placemark per entry of `plan.waypoints`.

- **J-6 warning gate (cleared 2026-09-22; held when J-6 landed; re-run 2026-09-25,
  2026-09-30, 2026-10-18, 2026-10-27, 2026-11-03 and 2026-12-10).** The console must stay quiet enough for J-6's new output to be read. That is
  a **state to keep**, not a task that was done once. The 2026-09-30 re-run, after the RPIC
  note joined the summary: the entry point exits 0 with nothing on stderr under `-W error`
  on the default date, a live-forecast date and an out-of-forecast date; 94 tests pass under
  `-W error`, and under `-W always` with no warnings shown; pyright reports 0 errors. The
  2026-10-18 re-run, after the design wind and forecast joined the summary, held the same
  on all three dates with 104 tests. Re-run again on 2026-10-27 after K-1 to K-4, which
  changed the numbers the summary prints but not its lines. It held on all three dates, with
  115 tests passing under `-W error` and pyright at 0 errors. Re-run on 2026-11-03 after K-6
  added the phase, climb-orbit and pilot-note lines. It held on all three dates, with 119
  tests passing under `-W error` and pyright at 0 errors, and again after K-7 with 120.
  Re-run on 2026-11-08 after F-1's WP-0: it held on all three dates, with 126 tests under
  `-W error` and pyright at 0 errors. After WP-1 the same day: 140 tests under `-W error`
  and pyright 0. The entry point was untouched, since nothing imports `settings.py` yet.
  After WP-2 (2026-12-09): 150 tests under `-W error` and pyright 0, again with the entry
  point untouched. After WP-3 and WP-5 and their test audits (2026-12-09): 154 tests under
  `-W error` and pyright 0. WP-3 changed an import and one call in the entry point, not what it prints. It
  ran under `-W error` with no flags and with `--date`. After WP-4 (2026-12-09): 159 tests
  under `-W error` and pyright 0. The entry point exited 0 with nothing on stderr under
  `-W error` on 2026-01-01, 2026-12-11 (a live-forecast date) and 2027-02-15.
  After WP-6 (2026-12-09): 168 tests under `-W error`, pyright 0, and the entry point
  clean on the same three dates. After WP-7: 170 tests under `-W error` and pyright 0; the
  entry point is unchanged until WP-8. After WP-8 and WP-9, which changed the summary: 188 tests
  under `-W error`, pyright 0, and the entry point (with `--aircraft blackswift_s3`) exiting
  0 with nothing on stderr on 2026-01-01, 2026-12-11 and 2027-02-15, and in `--json` mode.
  At WP-10, after the WP-9 audit's fixes: 189 tests under `-W error`, pyright 0, and the
  same three dates and `--json` clean. After the DJI WPML KMZ writer (2026-12-10), which
  added the summary's `KMZ ->` line and the fifth artifact: 198 tests under `-W error`,
  pyright 0, and the entry point exiting 0 with nothing on stderr on 2026-01-01,
  2026-12-11 and 2027-02-15, and in `--json` mode. After F-2 (2026-12-10), which added the
  summary's `Aircraft:` line and the new pilot notes: 249 tests under `-W error` (235 before F-2's test audit), pyright 0
  over `src`, `tests`, `flight_plan_maker.py` and `conftest.py`, and the entry point exiting
  0 with nothing on stderr for the S3 on 2026-01-01, 2026-12-11 and 2027-02-15 and in
  `--json` mode, for `px4_vtol_provisional` (also on 2026-12-11 with `--json`), and for
  `px4_hexacopter_provisional` from the boat (`--launch 36.768,-122.02,2`).
  - `simplekml`'s `codecs.open()` DeprecationWarning is **fixed at source**. `write_kml`
    writes `kml.kml()` itself with `open(..., encoding="utf-8", newline="")` instead of
    calling `kml.save()`. Verified byte-identical to `save()`.
  - pysolar 0.13's leap-second UserWarning fires for **every date after 2026-06-30**,
    because its table ends at 2025. It is filtered only in `sun.py`, by a `catch_warnings`
    scope around the two pysolar calls that matches that one message. Measured: 1 s of
    error moves the sun ≤ 0.008° in azimuth, against a 15° glint tolerance. No leap second
    has been added since 2016-12-31. Revisit when pysolar ships a newer table.
  - Pyright found two real gaps in `src/`, both fixed:
    - `planner._pick_best_orientation` now guards `best_entry is None` explicitly.
    - `weather._http_get_json` could fall off its retry loop and return `None` when
      `NWS_MAX_RETRIES < 0`. The resulting `TypeError` escaped `get_weather`'s stub
      fallback and crashed the planner. It now raises `RequestException`, which
      `get_weather` catches.
  - **Re-run after any dependency bump, and before any change to what the entry point prints:**
    - the entry point under `-W error`;
    - `pytest -o addopts="" -W error`;
    - pyright over `src tests flight_plan_maker.py conftest.py`.

    Pyright isn't installed on this machine, so use a throwaway venv. Any new warning gets
    fixed, or filtered at its call site, never blanket-suppressed.
  - **The suite half is now permanent:** `pytest.ini` sets `filterwarnings = error`, so a new
    warning fails the suite. As of the 2026-09-22 cleanup, pyright also reports 0 errors
    over `tests/` (it had 6, all Optional operands in `test_4`, now narrowed with
    `assert ... is not None`).

- **Tests.** Tier 0 (primitives) and Tier 2 (derived math) are pure closed-form math
  (must never fail); Tier 1 pins the date/time resolver, sun-state, and weather-leaf wiring; Tiers 3–5 drive
  the real mission and assert structural invariants as *indicators* that the math is sound.
  **Tier 2 needed no rebasing for J-4** — those tests check `route_duration_min` in closed
  form rather than asserting the default mission's N, which is exactly what the tiering was
  for. The J-4/J-4.5 additions live in Tier 3 (`test_4_grid_assembly.py`: both budget
  assertions, the retry-convergence probe, the boat-launch science gain and bearing swing)
  and Tier 4 (`test_5_classification.py`: bearings reach the plan, are measured on the final
  route, and track the M1 reciprocal from shore). J-6 added the grid/transit split test to
  Tier 3. J-7 added the `.plan` half of Tier 5 (`test_6_outputs.py`, 20 tests, described
  under the J-5 writer bullet above). The 2026-09-30 round trip added two more: the camera
  items against `roundtrip_qgc.plan`, and the RPIC note in the summary. The camera rollout
  fast track added five Tier 2 tests (R-2) and five more across Tiers 3–5 (R-7), listed
  under the camera rollout bullet above: 104 in all. K-2 added four Tier 2 tests (the
  capture distance, `Vehicle`'s new fields, the S3 constants, `climb_waypoint`): 108.
  K-4 added seven (two Tier 2: climb/descent durations and the descent overrun; four Tier 3:
  phases paid for, slower climbs never give more lines, the climb point, the shortest leg;
  one Tier 5: the VTOL takeoff at the transition height), and rebased the Tier 3 split's
  transit line: 115. K-6 added four Tier 5 tests (a wind above the rating, never comparing
  a default, weather that isn't a forecast, and the summary's phases and notes): 119. K-7
  (2026-11-03) found four branches no test reached, each confirmed by a break that passed
  the suite. It added one Tier 5 test (the notes use the plan's own aircraft's rating) and
  extended three: `test_altitudes_by_class` now also checks a fixed wing, against
  `roundtrip_qgc.plan`'s 50 m climb-out (unpinned since K-3 made the default a VTOL); the
  VTOL takeoff test checks a vehicle's own transition height; and the summary test checks
  "from the pad". 120. F-1's WP-0 (2026-11-08) added six Tier 0 tests for the refusal
  contract (`Site`, `Reason`, `PlanRefused`): 126. WP-1 added `tests/test_1_settings.py`,
  14 Tier 1 tests of the settings: 140. WP-2 (2026-12-09) added `tests/test_1_profiles.py`,
  10 Tier 1 tests of the sites and aircraft profiles: 150. WP-3 replaced the four lenient
  resolver tests in `test_1_datetime_and_sun.py` with strict ones. WP-5 added one gust test
  to Tier 1's `test_3_weather.py`. The test audits added one profiles test and two resolver
  tests: 154. WP-4 added five tests across Tier 3's `test_4` and changed four in `test_4`
  and `test_5`: 159. The WP-4 test audit added two more, and WP-6 seven: 168. WP-7 added two
  Tier 5 tests to `test_6_outputs.py` (the run's stamp, the settings file) and rewrote the
  home test: 170. WP-8 retired the test of `_design_wind_ms` (WP-9 covers the flag), and
  the WP-6 audit added two: 171. The WP-7 audit added five to `test_6`, and WP-9 added
  `tests/test_7_entry_point.py`, 12 Tier 5 tests of the entry point: 188. The WP-9 audit
  added one and extended seven: 189. The DJI KMZ writer added nine to `test_6`: 198. F-2
  (2026-12-10) rebased every test that read the S3's constants, the old orbit rule or
  `waypoints[1:-1]` as the grid, and added 37: Tier 0–2 (`test_1_profiles`, `test_2`: the
  aircraft file, its checks, the provisional built-ins, the multirotor corner math, the
  descent's vertical tail), Tier 3–4 (the new `tests/test_5_phases.py`, 16 with its
  parametrized cases, and one in `test_4` for the top of descent a vehicle would skip) and
  Tier 5 (`test_6`: the VTOL and hexacopter items, acceptance radius 0, the PX4 notes;
  `test_7`: a profile by path and its re-run, the hexacopter's battery refusal, the
  summary's aircraft line): 235. F-2's test audit (an agent, 110 deliberate breaks) added 14
  more, 12 in `test_5_phases` and 2 in `test_7`: 249.
- **Known defects and deferred items:**
  - ✅ ~~The budget and the reported duration exclude the transit legs.~~ **Fixed in J-4.**
  - ✅ ~~Launch/land constants are stale.~~ **Fixed in J-1**, and the waypoint names followed
    in J-8 (`Terrace-Point-Launch` / `Terrace-Point-Land`, `e0630ff`).
  - ✅ ~~Along-track overlap does not exist.~~ **Built in J-2/J-3.** `Sensor` carries
    `cross_track_overlap` and `along_track_overlap` separately;
    `metrics["camera_trigger_distance_m"]` is **280.74 m** (561.48 m footprint × 50%) and
    reaches the plan. `ground_footprint_along_m` finally has a caller.
  - ✅ ~~`Vehicle` is never instantiated.~~ **Fixed.** `planner._BlackSwift_S3` is a
    `Vehicle` (the S2's `_Black_Swift` until K-3). Measured on the default plan:
    `vehicle_type 21`, `firmware_type 0`, `is_VTOL True`, `hover_speed_ms 1` (the S2 gave 1,
    12, False, 0) — all four fields the writer branches on are reachable. ✅ Asserted
    since J-7 by `test_plan_aircraft_is_a_vehicle`. The gap had survived three steps precisely
    because no test looked.
  - ✅ **The camera started before the S2 had rolled out of its turn. Fixed in code
    2026-10-18; its constants are provisional for the S3.** Found 2026-09-28 by flying V2's lines in
    uas_sim (PX4 SITL); a fast-track fix opened 2026-10-06 on its own branch
    (`rollout_hotfix`). `V1_COLLECTION_INSET_m` = 52 m was shorter than the S2's 57 m
    still-air turn radius, so each line's first image was taken banked (20–35° in SITL). That
    image was the only one covering the first ~54 m of the science box. Write-ups:
    `flight-plan_camera-rollout-issue.md` (the defect) and `S2 Rollout Calibration
    Results.md` (the 2026-10-08 sweep, 43 runs and 159 line entries).
    - **The calibrated model (2026-10-08 sweep).** D_level, the distance past the turn
      waypoint at which the aircraft is wings-level and on the line, is
      **2.5·R_g + 80 m** over every flight seen in the worst wind direction, with
      R_g = R·(1 + W/V)² at the design wind W at altitude. PX4 then starts the camera up to
      **71 m before** collect_start (about 2 s of ground speed), so the planning inset is
      **2.5·R_g + 150 m**: 293 m in still air, 495 m at 10 m/s, 629 m at the 15 m/s rating.
      The pre-sweep guess, 2·R_g + 50, was short at every wind, and a 326 m inset failed at
      8, 10 and 11 m/s.
    - **What sets D_level is the new line's own tailwind.** A line flown into the wind
      settles within ~35 m; a downwind one overshoots and S-turns for 230–510 m. Lines
      alternate direction, so every grid has downwind lines and a fixed inset must be sized
      on the worst case. Over all directions D_level has no relation to R_g (R² 0.003).
      Don't fit to the mean.
    - **Strat 1 stays for the turn onto line 1:** when the arrival angle θ > 90°, line 1's
      first turn waypoint moves back by R_g·(tan(θ/2) − 1). The sweep found it conservative
      by 9–103 m on the 117.7° default entry, and kept it. The Strat 2 loop is deferred to
      Step F.
    - **Decided:**
      - The design wind is a planning input the RPIC owns (2026-10-06). The engine reports the
        forecast beside it and never changes the geometry on the forecast by itself, per
        constraint 4.
      - The default is a **fixed value**, overridable per plan, and it must be derived from
        Monterey Bay wind data, not set arbitrarily (2026-10-09). Its value is **9 m/s at
        altitude** (2026-10-09): the 90th percentile of the 10:00 wind at 609.6 m over M1.
        For the S2 that gave R_g = 128.25 m, an inset of 470.6 m, 7 lines and a 22.7 min
        margin. For the S3 it gives R_g = 158.4 m, an inset of 601.9 m (with its 126 m early
        start), 9 lines and a 15.7 min margin.
      - `V1_COLLECTION_INSET_m` is **retired** (2026-10-09). It went in R-4, not R-3: R-3
        made the inset a parameter of `geo` with `planner` still passing 52 m, a pure
        refactor that left both test plans byte-identical, and R-4 removed the last reader.
      - The defect is in both warning boxes now, not at the fast track's close (2026-10-09).
    - **R-2 built 2026-10-09:** the rollout constants in `constants.py`, and
      `ground_turn_radius_m`, `rollout_inset_m` and `entry_pushback_m` in `aircraft_math.py`.
      Five closed-form Tier 2 tests took the suite to 99.
    - **R-3 to R-7 built 2026-10-18:** `geo` takes the inset as a parameter, `planner` sizes
      it from `MissionRequest.design_wind_aloft_ms` and applies Strat 1, `--design-wind`
      (`--design-wind-ms` since F-1's WP-8) reaches the summary with the forecast beside it, and five relationship tests take the
      suite to 104. How it works is in the camera rollout bullet under Current state.
    - **What still stands:**
      - The S2 loop sweep that was to check the geometry as built is cancelled (2026-10-18),
        because the S2 is end of life. Its prompt was never sent. The constants 2.5, 80 and
        70 are provisional S2/PX4 placeholders, and BlackSwift has declined to share S3
        model data (2026-10-27), so no source for S3 values is in sight.
      - The 70 m early-camera allowance is PX4's. BlackSwift is sending the minimum
        acceptance radius of the S3's flight management system.
      - A design wind below the day's real wind brings back banked first images on the
        downwind lines. The summary shows the forecast beside the design wind for that reason.
      - ✅ Strat 1 near a reversal (the boat case above) is capped at 120° since F-1's WP-4.
    - **Measured cost, with Strat 1, for the S3** (2026-11-03, K-4 phases paid for):
      - 9 lines hold up to a design wind of **14.1 m/s at altitude**. The margin falls from
        18.7 min at 0 m/s to 15.7 min at 9 m/s and 13.6 min at 14 m/s.
      - At the 15 m/s rating the grid drops to 7 lines (inset 776.1 m, 24.7 min margin).
    - **The same for the S2, kept as history** (it drove the F-4 argument):
      - 9 lines held only up to ~2.8 m/s (inset ~340 m). Above that the grid dropped to 7
        lines, with a 24.4 min margin at 3 m/s and 20.5 min at 15 m/s.
      - The 7-line grid has 56% of the 9-line area, because the grid is square. At 9 m/s, a
        7-line grid with 1.5 km longer lines covered 6.36 km² (against 6.29 km² for 9 lines)
        with a 12.9 min margin.
    - **Wind data for the default (2026-10-09, not in the repo).** Archived model winds over
      M1 for 2022–2025, at 10:00 local, interpolated to 609.6 m: mean 4.9 m/s, p90 8.8 m/s,
      ≤ 2.8 m/s on 26% of mornings. The wind at 609.6 m is only ~1.15× the 10 m wind on
      morning flights (0.84× in the afternoon), not the 1.79× of the simulator's 1/7 power
      law. **Never scale a 10 m forecast to altitude with the 1/7 law.** The M1 buoy (NDBC
      46092, 2015–2025, anemometer 4 m) agrees at the surface: 3.5 m/s mean at 10:00.
  - **Grid sizing is budget-derived, not requested.** `geo._initial_total_lines_from_budget`
    picks N from the endurance budget. `V1_DEFAULT_GRID_WIDTH_km`,
    `V1_DEFAULT_LINE_LENGTH_km` and `V1_DEFAULT_LINE_SPACING_km` are declared but never
    read. They were removal candidates; under **Step F they are reinstated** as the defaults
    behind user-settable dimensions. Do not delete them.
  - ✅ ~~Climb and descent are still unmodeled.~~ **Fixed in K-4 (2026-10-27).** The climb,
    the descent's overrun and the hand-offs are reserved before `geo` sizes the grid, and
    added to the duration. See Step K. History: through J-4 and the rollout fix the whole
    route was costed at cruise with zero vertical time, about 3 min of climb and 5.6 min of
    descent counted as zero.
  - **Parallax is reported, and only half-corrected.** The line extension is live; the
    crab-shear term is cancelled per constraint 4.

## V2 roadmap — what comes next

**Execution order as of 2026-11-06: `J` → `K` → `F` → `C-2 (re-scoped)` → `D`.** F took in
most of `G` and `E`'s legality checks on 2026-11-06, so neither has scope of its own left.
**J is complete (2026-09-30). K, S3 adoption, CLOSED on 2026-11-03 without K-5, the
BlackSwift writer. F is under way: its design was settled on 2026-11-06, and F-1 is complete
(2026-12-09).** Letters record the order
steps were *scoped*, not the order they are *built* — the same convention the `V1_`
constant prefixes follow.

The original through-line was "make the mission situation-aware, fold that into ranking,
then gate for legality." Constraint 4 retires the gating half of that: the aircraft
compensates for wind in flight, so the engine's job is to **describe** conditions
accurately, not to veto or re-steer on them. The new through-line is **make the engine
configurable and its output machine-usable, and report honestly.** Preserve dumb
unidirectionality throughout.

### J. JSON `.plan` output — COMPLETE (2026-09-30)
A `.plan` (JSON) writer, so a plan can be uploaded and flown instead of merely looked at.
`constants.EXTENSION_JSON` already exists and `outputs.write_kml`'s docstring already names
the intended helper (`write_qgc_plan`). Today's KML is **visualization only** in QGC — it
does not import as a flyable mission — which is the entire reason this jumped the queue.
**No other roadmap step may start until this ships.** ✅ Shipped 2026-09-30.

> **STATUS 2026-09-30 — STEP J IS COMPLETE. J-0 through J-8 are done, 94 tests green (also
> under `-W error`).** Every run writes a `.plan`, and the summary reports the grid/transit
> split, both bearings and the final-frame RPIC note (J-6). The 27 ad hoc J-5 checks are now
> permanent Tier 5 tests (J-7), 22 of them: key sets and per-class frames against QGC's
> exports, MAVLink commands, contiguous `doJumpId`, paired camera toggles, no
> `Source_Action` leak, a home that follows the takeoff, the VTOL and multirotor branches,
> and, since the round trip, the camera items against QGC's own re-export. **The QGC round
> trip is clean (2026-09-30):** after one camera value was matched, a fresh default plan has
> exactly the same values as `roundtrip_qgc.plan`. The S2/S3 takeoff question was then
> with BlackSwift (answered 2026-10-13); it blocked a flight test, not J. Everything below marked
> "settled" or "done" is history — read it for the reasoning, not as work to do.

**Scoping settled 2026-09-08:**
- **Two consumers.** QGroundControl driving **PX4** (custom rotorcraft), and BlackSwift's
  **FMS** taking BlackSwift vehicles as-is. Whether literal fields (`firmwareType`,
  `vehicleType`) matter to the FMS is unconfirmed — cross that bridge if reached.
- **Plain waypoint list (`SimpleItem`), never a survey/`ComplexItem`.** A survey block
  lets the GCS regenerate the lawnmower from its own parameters, which would **discard the
  sun-oriented geometry this engine exists to compute**. The waypoint list preserves
  exactly what was planned. This is the single most important format decision in J.
- **Camera control is automated into the file** — reduce RPIC workload. Use
  **distance-based triggering**, not time-based. Beyond the usual reason, distance
  triggering is **wind-immune**: ground spacing holds no matter what wind does to ground
  speed, so the along-track overlap survives conditions the engine deliberately no longer
  models (constraint 4). Time-based triggering would silently stretch and compress the
  overlap leg by leg.
- **Home position** = the plan's launch site, which is Terrace Point by default. It is
  derived by `outputs._qgc_home` rather than read from a constant (decided 2026-09-22).
  Until F-1's WP-7 it was the takeoff item's lat/lon at `TERRACE_POINT_AMSL_m`; since WP-7
  it is the launch site's latitude, longitude and elevation.

**The structural fact of J — waypoints expand 1→N.** Camera control is a *separate mission
item*, not an attribute of a waypoint, so one `Waypoint` can emit two items. Consequences:
- `doJumpId` must be assigned **while building the item list**, never taken from
  `Waypoint.waypoint_ID`. The existing `WP001` / `WP000` / `WP_END` scheme is for humans
  and KML and will not line up with item indices.
- Item count is roughly `5N + 2N + 2` (nav points, camera toggles, takeoff/land).

| waypoint action | items emitted |
|---|---|
| `launch` | takeoff item for the vehicle class |
| `turn`, `transit`, `line_label`, `m1_overflight` | nav waypoint |
| `collect_start` | nav waypoint **+** set trigger distance = *d* |
| `collect_stop` | nav waypoint **+** set trigger distance = 0 |
| `land` | land item for the vehicle class |

**Build once, serialize per dialect.** `_plan_items(plan)` produces a vehicle-neutral item
list — the engine's truth — and `_serialize_qgc(plan, items)` renders it. The plan comes
first, as in every other `outputs` function. A future
`_serialize_blackswift(...)` is then a sibling, not a rewrite. This split is what keeps the
two-consumer requirement from becoming a fork.

**Two slices of later steps were pulled forward, because J cannot emit a correct file
without them. Both are BUILT as of J-2/J-3:**
- ✅ *From G:* the **vehicle class**, built as `Vehicle(Aircraft)` rather than as a field on
  `Aircraft` — it carries `vehicle_type`, `firmware_type`, `is_VTOL` and `hover_speed_ms`.
  Same move `Sensor.mounting` already makes: record the assumption as data on the object
  instead of burying it in a formula. **At J, neither class in use needed a transition
  altitude** (the S2 was a pure fixed wing; custom vehicles are pure rotorcraft), and
  `TRANSITION_REL_m = 50` had no instance. Since K-3 the default S3 is a VTOL, and since
  2026-10-27 `TRANSITION_REL_m` is 10 and is its takeoff altitude. ✅ `planner._BlackSwift_S3`
  constructs a `Vehicle` (the S2's `_Black_Swift` until K-3).
- ✅ *From F:* the **along-track overlap** on `Sensor`, because distance triggering needs a
  spacing. `Sensor` now carries `cross_track_overlap` and `along_track_overlap` separately,
  and `geo.ground_footprint_along_m` finally has a caller. Measured: footprint **561.48 m**,
  spacing = footprint × (1 − overlap) = **280.74 m at 50%** = one frame every 13.4 s at the
  S3's 21 m/s (15.6 s at the S2's 18), carried as `metrics["camera_trigger_distance_m"]`.
  ⚠️ **`geo` takes both as parameters and reads neither from `constants`** — the same
  contract `cross_track_fov_deg` already had. Step F makes them user-settable, and a
  `Sensor` read inside `geo` would be silently ignored.

**Where the numbers come from — follow the existing metrics path.** `geo` already computes
`sensor_parallax_m` and `cross_track_swath_m` during grid assembly and they ride the metrics
dict into `set_grid_metrics`. Along-track footprint and trigger distance go the same way. No
new plumbing, and `outputs` stays a black box rendering what the plan carries — a third
sibling to `write_kml` / `write_png`, not a new decision layer.

**✅ THE TRANSIT FIX — SHIPPED IN J-4** (scoped 2026-09-08, built 2026-09-17). A `.plan` is
machine-consumed — unlike a KML that a human eyeballs, this file gets uploaded and flown —
so the engine may not ship its first flyable artifact on a budget that omits a third of the
flight. Implementation detail is in
[Current state](#current-state--what-the-engine-actually-does-context-for-future-work);
what follows is the measurement, kept because re-deriving it is expensive.

Measured from Terrace Point, for the S2 at J-4: **22,386 m to M1**, bearing 169.6°,
round-trip transit **44.8 km ≈ 41.5 min of a 90 min battery** at 18 m/s, barely varying with grid size (45,239 m at N=15
vs. 44,800 m at N=3) because M1 dominates. The old engine emitted **N=15 = 127,559 m =
120.4 min**, thirty minutes past the battery, and printed +11.4 min of margin. Now:

```
usable (15% reserve)      82,620 m
seed transit 2·d(L,M1)    44,773 m   ->  grid budget 37,847 m
geo picks                 N=9, grid 32,343 m
true transit (entry 21,952 + exit 23,001)  44,953 m   [seed error +180 m, +0.40%]
TOTAL FLIGHT              77,296 m  |  72.9 min  |  margin 17.1 min   FITS
```

- **A sizing correction, NOT a gate.** This is the distinction that keeps it consistent with
  constraint 4, and it is worth restating because the two look alike. Wind and RTH reason
  about *conditions* the aircraft compensates for in flight — hence cancelled. Transit
  distance is *geometry*, known exactly at plan time, and **no onboard sensor makes a route
  shorter**. J-4 changed which number `geo` is handed; it rejects nothing. The open Step E
  question (does endurance feasibility become a gate?) is separate and unprejudiced by it.
- **Tier 2 duration expectations did NOT shift** — the earlier prediction that they would
  was wrong. Those tests check `route_duration_min` in closed form rather than asserting the
  default mission's N, so the tiering absorbed the change.
- **"or a stationary boat" is the escape hatch, and it is now measurable.** A launch 2 km
  from M1 yields **N=13 instead of N=9**, pinned by a Tier 3 test. Transit is **54% of the
  battery** before a single science line is flown (47% of the S3's usable distance, which
  gets 13 lines from that boat against 9 from the shore since F-1's WP-4 capped Strat 1;
  11 before). That reframes Step F from partner
  convenience into the largest efficiency lever the engine has.

**✅ LAUNCH AND RECOVERY — SETTLED, AND SIMPLER THAN FEARED** (decided 2026-09-08, for the
S2; history). Since K-4 the default S3 takes off vertically to its 10 m transition height,
climbs in an orbit at the climb point, descends along the approach and lands vertically,
so the `.plan` carries `NAV_VTOL_TAKEOFF` (84) and `NAV_VTOL_LAND` (85). A fixed wing still
gets what follows. The S2 **launches from a stand** and **lands on its belly at a very low stall speed with
steep descent capability**, which is precisely why Terrace Point works as a single pad. So:
- **`geo` needs no approach geometry.** J-5 emits a plain land item at the pad coordinate.
  No landing pattern, no loiter-to-alt, no new geometry anywhere.
- **The approach direction is a RECOMMENDATION to the RPIC**, derived from the wind math and
  delivered in the pilot-notes PDF — never baked into the `.plan`. This is constraint 4
  applied to landing: the engine computes and advises, the pilot decides. **The RPIC can
  always take manual control of the landing, as with any QGC plan.**
- **⚠️ The `.plan` still encodes an approach direction implicitly**, and as of **J-4.5 the
  engine now computes and carries it** — `plan.approach_bearing_deg` = **344.6°**,
  `plan.departure_bearing_deg` = **174.8°** for the S2 at J-4.5 (343.3° and 176.3° for the
  S3). A *fact of the geometry*, not a wind decision,
  and the RPIC must be told it. This gives the pilot-notes document its **first genuinely
  operational customer**: compare the arrival bearing against the into-wind heading and
  state the headwind/crosswind/tailwind component the pilot will meet. A belly-landing
  airframe on a tailwind approach is exactly the case worth warning about. Details and
  caveats in [Current state](#current-state--what-the-engine-actually-does-context-for-future-work).
- The **launch item's altitude** is a climb-out altitude, not the 609.6 m mission altitude
  the launch waypoint carries. Set in J-1 as `TAKEOFF_REL_m = 50` (relative frame), with
  `LANDING_REL_m = 0` for the land item. Since K-4 a VTOL's takeoff item takes the plan's
  transition height instead (10 m for the S3).
- **✅ ANSWERED 2026-10-13, and moot: the S2 is end of life.** The S3 never flies back over
  home; it climbs in an orbit to a takeoff waypoint (see
  [BlackSwift response](#blackswift-response--2026-10-13-supersedes-the-s2-vehicle-facts)). The question as it stood, kept as history:
  **how the S2 behaves with its takeoff waypoint on the launch point** (recorded
  2026-09-22, when the user could not answer it; **asked BlackSwift 2026-09-30, for the S2 and
  the S3, reply pending**). Our `NAV_TAKEOFF` sits exactly on the pad
  (0.0 m from home). QGC's own fixed-wing export (`exp2.plan`) puts it **71.7 m out at
  64.1°**, as a climb-out target. The file cannot tell which of two things the S2 does
  during the climb to 50 m:
  - **(a)** it holds the launch heading from the stand to clearance altitude, then turns for
    the first grid waypoint. This is the intended behaviour, and it keeps the launch
    direction with the stand and the RPIC's read of the wind, per constraint 4.
  - **(b)** it treats the takeoff point as a position to reach, and loops back over the pad at
    low altitude before heading out.

  QGC's display cannot distinguish them. **Asked BlackSwift on 2026-09-30, for both the S2
  and the S3; the reply is pending.** The S3 half bears on the VTOL branch
  (`NAV_VTOL_TAKEOFF`, 84), which has no instance today. A PX4 SITL run shows what PX4 does,
  which answers it for the S2 only if the S2 runs PX4's takeoff logic: this file names
  BlackSwift's FMS as the S2's consumer (see "Two consumers" above), and `firmwareType 12`
  in our output is unconfirmed for it. It does not gate the close of J. If the answer is (a),
  no change is needed. Do **not** move the waypoint along
  `departure_bearing_deg` without that answer, because that would be the engine choosing a
  launch direction. The landing has no equivalent question: `NAV_LAND` approaches along the
  line from the last grid waypoint (344.6°).
- **✅ Speed is not commanded, by design (confirmed 2026-09-22).** The header `cruiseSpeed` is
  a QGC planning estimate only; a MAVLink mission upload carries items, not the header. The
  aircraft flies its autopilot's configured cruise speed. The user confirmed the S2's was
  18 m/s, the speed every budget assumed until K-3. Since K-3 the default is the S3 at
  **21 m/s = `BLACKSWIFT_S3_CRUISE_SPEED_ms`**, which the header carries. The S3 doesn't fly
  a QGC file at all (it flies BlackSwift's XML, which the engine does not write), so the
  header speaks only to a QGC-flown vehicle. So no `DO_CHANGE_SPEED` (178) was emitted. ✅ **F-2 (2026-12-10) emits one for a
  multirotor** after its takeoff, at the profile's cruise (PX4 otherwise flies its 5 m/s
  `MPC_XY_CRUISE`); a VTOL or fixed wing still gets none. The history: **Step G must revisit this:** once the
  aircraft is user-settable, the engine's cruise speed and the autopilot's can differ.
  Emitting a `DO_CHANGE_SPEED` after takeoff is then the fix (QGC's own "Flight speed"
  setting does exactly that).

**Step table:**

| Step | File | Work | State |
|---|---|---|---|
| J-0 | — | Pin schema against the field list; confirm takeoff/land commands per vehicle class | ✅ |
| J-1 | `constants.py` | Terrace Point coords (launch = land); along-track overlap; climb-out altitude (`TAKEOFF_REL_m`); per-command param constants in `[2,3,16,21,22,84,85,206]` order; schema literals | ✅ |
| J-2 | `objects.py` | `Vehicle(Aircraft)` with MAVLink identity; `Sensor` split into cross/along-track overlap; `CandidatePlan` trigger-distance + total-flight-distance fields | ✅ |
| J-3 | `geo.py` | Trigger distance into the metrics dict (along-track FOV/overlap passed as **parameters**, not read from `constants`); `total_route_distance_m` → `total_grid_distance_m` | ✅ |
| J-4 | `planner.py` | Reserve the transit before `geo` sizes anything; measure the true transit; bounded retry; duration from the total; `grid_budget_m` vs `usable_endurance_distance_m` split | ✅ |
| J-4.5 | `planner.py`, `objects.py` | Departure + approach bearings measured on the **final** route, reporting only | ✅ |
| J-5 | `outputs.py` | `_plan_items` → `_serialize_qgc` → `write_qgc_plan`; plain land item at the pad | ✅ built 2026-09-22; round trip clean 2026-09-30, after the camera-stop trigger was matched to QGC's |
| J-6 gate | `outputs.py`, `sun.py`, `planner.py`, `weather.py` | Clear every handleable warning before the entry point changes | ✅ 2026-09-22 |
| J-6 | `flight_plan_maker.py`, `planner.py`, `objects.py` | Emit and report the `.plan` path; print grid/transit split and bearings | ✅ 2026-09-25 — split computed in `planner` Step 9, pinned in Tier 3 |
| J-7 | `tests/test_6_outputs.py` | Item ordering, camera toggles paired, monotonic `doJumpId`, per-class frames, home position | ✅ 2026-09-25 — 20 tests, broken 15 ways to confirm each catches its defect; 22 since the 2026-09-30 round trip |
| J-8 | docs | Closeout: warning box narrowed, round trip recorded, stale `Seymour-*` waypoint names fixed (`Terrace-Point-*`, `e0630ff`), status lines | ✅ 2026-09-30 |

**✅ J-5's PREREQUISITE IS CLEARED — `Vehicle` is adopted.** At J, `BLACKSWIFT_VEHICLE_TYPE
= 1` (Fixed Wing) and `BLACKSWIFT_FIRMWARE_TYPE = 12` (PX4) were in `constants.py`, and
`planner._Black_Swift = Vehicle(...)` read them. K-3 deleted both with the S2; the S3 is
`BLACKSWIFT_S3_VEHICLE_TYPE = 21` and `BLACKSWIFT_S3_FIRMWARE_TYPE = 0` (both in
`blackswift_s3.json` since F-2). Measured on the
default plan at J:
`vehicle_type 1`, `firmware_type 12`, `is_VTOL False`, `hover_speed_ms 0` — all four fields
`_serialize_qgc` branches on are reachable. `Vehicle.__init__` **raises** on an invalid
vehicle type and **warns + defaults to PX4** on an invalid firmware type, so a typo fails
loudly rather than writing a bad file.

- ✅ **The default plan's aircraft is asserted to be a `Vehicle`** (J-7,
  `test_plan_aircraft_is_a_vehicle`). The gap survived three steps precisely because nothing
  checked.

**✅ Landing item — SETTLED as plain `NAV_LAND` (21)** for a fixed wing, which is what
`_qgc_params` builds; a VTOL gets `NAV_VTOL_LAND` (85), the default S3's since K-3.
`exp2.plan` expresses its fixed-wing landing as a **`ComplexItem` of
`complexItemType: "fwLandingPattern"`** — with `landingApproachCoordinate`,
`loiterRadius: 75`, `loiterClockwise`, `finalApproachSpeed` and `stopTakingPhotos` — not
as a `NAV_LAND` SimpleItem. Why not the pattern: the S2 belly-lands with steep descent
capability and needs no loiter pattern; `fwLandingPattern` would force the engine to invent an approach
coordinate and loiter geometry, which is exactly the work the roadmap settled it would not
do, and its `stopTakingPhotos` flag overlaps our explicit camera items. Note the "never a
`ComplexItem`" rule was aimed at **survey** blocks, which regenerate and therefore destroy
the sun-oriented grid — a landing pattern destroys nothing, so that rule does not by itself
bar this if a partner later requires it.

**Follows J, lower priority:** the **PDF pilot-notes document** from constraint 4 — the
wind / crab / return-time reporting, deliberately kept out of the machine-readable outputs.
Its first operational customer is already known and now computed: the **recommended landing
approach**, comparing `plan.approach_bearing_deg` against the into-wind heading. That is
also the first time any of C-2's wind math will have done real work for anybody. It also
inherits the **pilot notes** (`plan.pilot_notes`, K-6), which end with the final-frame
RPIC note and live in the terminal summary until the document exists.

### What `exp2.plan` settles

`exp2.plan` in the repo root is a **real QGroundControl export for this site** and the only
ground truth available for the format. Read it before writing the serializer. What it
resolves:

**Frames are NOT uniform, and this is the easiest thing in J-5 to get wrong:**

| item | `frame` | `AltitudeMode` | altitude |
|---|---|---|---|
| takeoff / land | 3 (relative) | 1 | `TAKEOFF_REL_m` 50 (a VTOL's transition height, 10, since K-4) / `LANDING_REL_m` 0 |
| cruise nav | 0 (AMSL) | 2 | 609.6 |
| DO camera | 2 (mission) | **omitted** | **omitted** (and so is `AMSLAltAboveTerrain`) |

An earlier revision of the planning notes said "every nav item carries frame 3". **That is
wrong.** Cruise waypoints are `frame 0` / `AltitudeMode 2`. This *is* the mixed-datum
decision expressed per item, and it is why `globalPlanAltitudeMode = 0` (Mixed).

The rest:

- **QGC writes keys alphabetically sorted with 4-space indent** —
  `json.dump(obj, f, indent=4, sort_keys=True)` reproduces it closely, which makes a diff
  against a QGC re-export readable.
- **Both `cruiseSpeed` and `hoverSpeed` are always present**, even on a fixed wing (15 and
  5). Write both; the vehicle class decides which the aircraft honours. Simpler than
  branching, and it matches what QGC produces.
- **`AMSLAltAboveTerrain` is `null` on every item**, and cruise `params[3]` (yaw) is `null`.
  Both confirmed, both required.
- **Two divergences from `constants.py`**, flagged not changed — these are QGC constants and
  therefore user territory:
  - QGC writes `0` for takeoff yaw where `TAKEOFF_YAW_deg = None` would emit `null`.
  - ~~QGC writes `0` for acceptance radius where `ACCEPTANCE_RADIUS_m = 28.5`.~~ **No longer a
    divergence since F-2 (2026-12-10):** `ACCEPTANCE_RADIUS_m` is 0, "use the vehicle
    default", the user's Q23 decision. History: 28.5 m was a deliberate override tied to the
    S2 turn radius.
  - **The 2026-09-30 round trip kept both of ours.** QGC writes these values when it builds
    a plan itself, and keeps ours when it loads our file.
- **No `DO_SET_CAM_TRIGG_DIST` items appear in it.** The camera reference is
  **`roundtrip_qgc.plan`** instead: our default plan after a QGC load and save on
  2026-09-30, and the first file in which QGC wrote camera items. QGC kept every value but
  one: it set `params[2]` ("trigger once immediately") to 1 on every camera-stop item, and
  ours now writes the same (see the final-frame bullet under the J-5 writer).
  **To repeat a round trip:** generate a fresh file and open a *copy* in QGC with no vehicle
  connected. QGC has no Save As, and its Save writes back to the file it opened. Save, then
  compare the two files with `python -m json.tool --sort-keys`. Anything QGC rewrites is
  something we got wrong.

**What `exp..plan` adds** (the repo's second QGC export, diffed against our output on
2026-09-22):

- **It is the first ground truth for a DO item.** Its opening `DO_CHANGE_SPEED` (178,
  frame 2) carries only `autoContinue`, `command`, `doJumpId`, `frame`, `params` and
  `type`. So QGC writes `Altitude`, `AltitudeMode` and `AMSLAltAboveTerrain` **only on items
  that have an altitude**. `_qgc_item` now omits all three on camera items, keyed on the
  `MISSION` row's `None`.
- **That `DO_CHANGE_SPEED` is QGC's optional Mission Start "Flight speed" setting**, not
  something the vehicle type requires: it has the same vehicle and firmware as `exp2.plan`,
  which has none. See "Speed is not commanded" above.
- It is an **all-relative** plan (`globalPlanAltitudeMode` 1, nav in frame 3), an older style.
  `exp2.plan`'s mixed datum (0) is the one we match.
- **Formatting-only differences** that do not affect loading: QGC writes empty arrays as a
  bracket on its own line, and we write `[]`. Both files end with a newline, as ours now
  does.

### K. S3 adoption (CLOSED 2026-11-03 — K-5 not built)
Decided 2026-10-18, from BlackSwift's answers (see [BlackSwift response](#blackswift-response--2026-10-13-supersedes-the-s2-vehicle-facts)):
retire the end-of-life S2 and make the S3 the default aircraft, before Step F, so F-1 builds
on the aircraft that will fly. The planning artifact's §K has the step cards and the reason
for each change. In outline:
- **S3 constants and identity** replace the S2's, under new names (split, don't redefine):
  the numbers in [BlackSwift response](#blackswift-response--2026-10-13-supersedes-the-s2-vehicle-facts).
  - ✅ **K-1 built 2026-10-27.** The `BLACKSWIFT_S3_*` block sits **beside** the S2 block,
    with `BLACKSWIFT_FMS_LOOKAHEAD_s` = 3.0, `CLIMB_ORBIT_RADIUS_m` = 500,
    `CLIMB_ORBIT_PAD_CLEARANCE_m` = 100, `OPERATOR_HANDOFF_RESERVE_min` = 1 and
    `EXTENSION_XML`. (F-2, 2026-12-10, retired the S3 block, the lookahead and
    `CLIMB_ORBIT_RADIUS_m` into `profiles/aircraft/blackswift_s3.json`.) The S2 block was **deleted in K-3**, with its last reader (the R-3/R-4
    pattern). The user's decisions: vehicle type **21 (`MAV_TYPE_VTOL_TILTROTOR`)**,
    firmware **0 (`MAV_AUTOPILOT_GENERIC`)**, and `BLACKSWIFT_S3_MAX_HOVER_SPEED_ms` =
    **1 m/s** (2026-10-27: the S3 was not designed to travel laterally in hover and almost
    never does). The user renamed the 70 m allowance to `PX4_CAMERA_EARLY_START_m`, and it
    is still `rollout_inset_m`'s default.
  - ✅ **K-2 built 2026-10-27.** `Vehicle` takes optional `transition_height_agl_m` (only a
    VTOL may have one; it raises otherwise) and `waypoint_lookahead_s`, with getters and no
    setters. `aircraft_math.waypoint_capture_distance_m(vehicle)` = 2 × cruise × lookahead,
    or `None` without one. `MissionRequest` takes an optional `climb_waypoint` (`climb_wp`).
    Nothing read any of it until K-3 and K-4, and K-2 left the default plan byte-identical.
  - **No "who flies it" field (decided 2026-10-27).** The planning difference between
    BlackSwift's flight management system and PX4 is already carried by the lookahead.
    Which files get written is an **output choice**, not a fact of the vehicle. DJI will
    mix XML and KML too, so tying output types to the flight controller would fight that.
    K-6 decides it as an explicit selection or as "write every format".
  - ✅ **K-3 built 2026-10-27. The S3 is the default aircraft.** `planner._BlackSwift_S3`
    and `_BlackSwift_S3_usable_endurance_m` replace `_Black_Swift` and its budget. The S2
    block in `constants.py` is gone, and nothing reads a `BLACKSWIFT_*` S2 name. Tier 5's
    checks of a fixed wing's commands fly `_fixed_wing_plan()`, a PX4 fixed wing built from
    literals, and `_plan_built_with` sizes each plan from its own aircraft's battery. Tier 3
    pins that the default plan's budget is its own aircraft's: handing it the S2's
    82,620 m passed every other test.
  - **Measured default plan after K-3** (2026-01-01, 9 m/s design wind):
    - **9 lines**, usable 96,390 m, grid budget 51,617 m.
    - Grid 41,234 m / 32.7 min, transit 45,206 m / 35.9 min, **68.6 min, 21.4 min margin**.
    - Inset 545.9 m, line 1 lead-in 109.6 m at a 118.8° entry.
    - Departure 176.2°, approach 343.4°.
    - **65 `.plan` items, commands 16×45, 206×18, 84×1, 85×1**: VTOL takeoff and land, so
      the QGC `TRANSITION_*` constants are in play. Header: vehicle 21, firmware 0,
      cruise 21, hover 1.
  - K-3 was an intermediate state; its numbers are superseded by K-4's below. At 77.6 m,
    2·R_g = 316.7 m at 9 m/s, more than the 313.4 m line spacing: the two turns between
    lines no longer fit (W* = 8.84 m/s). K-8 (2026-11-03) rewrote the S2-era default-plan
    figures elsewhere in this file. An S2 number that remains is labelled as the S2's or as
    history.
- **Takeoff and landing phases:** a hover takeoff, a transition at ~10–15 m AGL, an orbit
  climb to a takeoff waypoint, and the descent along the approach.
  - ✅ **Transition standardized 2026-10-27 (the user, with permission to edit these QGC
    constants):** `TRANSITION_REL_m` = **10** and `TRANSITION_AMSL_m` = 10 +
    `TERRACE_POINT_AMSL_m`, for every VTOL. The S3 takes `TRANSITION_REL_m`, and
    `BLACKSWIFT_S3_TRANSITION_AGL_m` is gone. Until then `TRANSITION_REL_m` had **no
    reader**: a QGC VTOL took off to `TAKEOFF_REL_m` (50 m), which is where it transitions.
    The plan now carries `transition_height_agl_m` (the vehicle's own, else
    `TRANSITION_REL_m`, else `None` for a vehicle that never transitions), and `_plan_items`
    gives a VTOL takeoff that altitude. A fixed wing or multirotor keeps `TAKEOFF_REL_m`.
    `TRANSITION_AMSL_m` still has no reader.
  - ✅ **K-4 built 2026-10-27.**
    - **Climb point:** `MissionRequest.climb_wp`, or by default the centre of an orbit on
      the departure bearing, `CLIMB_ORBIT_RADIUS_m` + `CLIMB_ORBIT_PAD_CLEARANCE_m` (600 m)
      out from the pad, in line with line 1's first waypoint. (Since F-2 the radius is the
      profile's, the centre max(r + 100, transition distance + r) out, 800 m for the S3, and
      the climb point is also a mission waypoint, the loiter-to-altitude item's.) It was a plan field
      (`climb_waypoint`, `climb_orbit_radius_m`), **not** a waypoint, so the `.plan` and the
      KML keep their shape. The outbound transit runs through it, the departure bearing
      points at it, and Strat 1 measures line 1's arrival from a given climb point.
    - **Phases:** the climb from the transition height over the pad to cruise altitude
      (583.6 m, 2.90 min), and 2 × `OPERATOR_HANDOFF_RESERVE_min`. The descent rides the
      approach leg: `descent_overrun_min` charges only what that leg can't hold. All are
      reserved, as cruise-distance equivalents, before `geo` sizes the grid and inside
      J-4's fit loop, and added to the duration. The transit remainder (J-6) carries them.
    - **Early camera start:** a vehicle with a lookahead starts early by its capture
      distance (126 m for the S3), so the default inset is 601.9 m.
    - **Shortest leg:** `_check_minimum_legs` raises if any leg is shorter than the capture
      distance. It's geometry, a sizing failure, not a gate.
    - **Applies to every vehicle:** there is no "who flies it" field, so a PX4 vehicle is
      also charged the orbit climb and the hand-offs. That's conservative. ✅ **Superseded
      in F-2 (2026-12-10):** the phases follow the vehicle's class (a multirotor climbs and
      lands vertically) and the hand-offs are the profile's count (none for a PX4 vehicle).
  - **Measured after K-4** (2026-01-01, 9 m/s): **9 lines, 74.3 min, 15.7 min margin**
    (grid 33.5 / transit 40.8 min, 87,460 m flown). Inset 601.9 m, lead-in 110.3 m at
    119.0°, departure 176.3°, approach 343.3°. The climb point is 600 m out on 176.3°. The
    shore approach is 22.8 km, against the 6.8 km the descent needs, so the overrun is 0.
    The `.plan` has 65 items, its VTOL takeoff at 10 m. **The K-3 prediction of 7 lines was
    wrong:** it charged the 5.4 min descent as extra time, which the descend-on-approach
    answer removes. The boat 2 km north of M1, at K-4: 11 lines, 59.7 min, a 3.6 km approach
    and a **2.5 min overrun**, arriving at 113.9° with an 85 m lead-in, not the S2's 178.2°.
    (History: since F-1's WP-4 capped Strat 1 at 120°, that boat's first 13-line grid fits.
    It arrives at 177.0° with a 115.9 m lead-in and the cap's pilot note: 13 lines,
    75.1 min, a 4.0 km approach and a 2.26 min overrun.)
- **K-1 to K-4 and K-6 were committed by the user** (`b3337b6`, `677f68a`, `afcb6f4`, `701794c`). The two
  decisions left open at the 2026-10-27 pause were settled on 2026-11-03:
  1. **Per-vehicle phase charging is left to Step G.** The default aircraft may change
     soon, so no more S3-only work is wanted until that is settled. ✅ Built in F-2
     (2026-12-10), which took in Step G.
  2. **K-6's summary half is built** (2026-11-03), with the user's addition: pilot notes for
     winds above the aircraft's wind rating and for weather that isn't a forecast. See the
     K-6 bullet under Current state. The S3-only belly-landing note was not built.
- ✅ **K-7 built 2026-11-03: the test audit.** Every test the K-7 card listed already
  existed from K-2 to K-4, except the BlackSwift XML tests, which went with K-5. Four
  branches had no test, and a break of each passed the suite: a fixed wing's takeoff
  altitude (unpinned since K-3 made the default a VTOL), a VTOL's own transition height,
  the pilot notes' choice of wind rating, and the summary's "from the pad". One new Tier 5
  test and three extended tests now catch all four: 120 tests.
- ✅ **K-8 built 2026-11-03: the docs.** CLAUDE.md's S2-era figures were re-measured on the
  S3 and rewritten, or labelled as the S2's history. README was already current.
- ❌ **K-5, the BlackSwift writer, was NOT built (the user, 2026-11-03).** The default
  aircraft may change, and the writer would be lost work if BlackSwift goes. It would write
  three XML files (takeoff, mission, landing) as a sibling of the QGC writer, from the same
  neutral item list, in the format of BlackSwift's example files (the format, not a
  template). Those files are local only and must never be committed: the repo is public,
  so a K-5 test could not read them from the repo as the J-7 tests read QGC's files.
  It needs BlackSwift's answers first: altitude units and datum, home, waypoint numbering,
  climbs a leg can't hold, how a vertical landing is written, camera control, orbit radius
  limits, and FLY_OVER. The planning artifact lists them as questions 1–9. **Revisit only
  if BlackSwift stays.** K-6's writer selection goes with it: which writers run stays an
  output selection, never inferred from the vehicle (see the K-2 decision above).
- ✅ **Tests** that read the S2 as the default aircraft were rebased in K-3, and the gap
  K-3 left (a fixed wing's takeoff altitude) was closed in K-7.

### F. Mission and aircraft configurability (UNDER WAY — F-1 COMPLETE 2026-12-09, F-2 COMPLETE 2026-12-10)
Per constraints 2 and 3 as amended on 2026-11-06. Step F's goal is **plans ready for a
real-world test on a PX4 VTOL and a hexacopter, both flown through QGC.** It takes in most
of Step G (aircraft profiles, the multirotor branch, per-vehicle phases) and Step E's
legality checks. The design was settled with the user in a 33-question session on
2026-11-06. **F-1 is complete: WP-0 and WP-1 landed on 2026-11-08, and WP-2 to WP-10 on
2026-12-09.** **F-2 is complete (2026-12-10):** grilled and agreed the same day (Q1–Q8), built
with its tests, 249 in all. The user wants to be closely involved in this phase, and
agreed F-1's functions item by item on 2026-11-06, before any code.

**▶ START HERE (2026-12-10): F-2 is complete. Next, the maps step (F-M).**
- **F-2:** decisions in [F-2, agreed](#f-2-agreed-2026-12-10), the build in
  [F-2, as built](#f-2-as-built-2026-12-10).
- **Git.** The branch is `custom-missions`, off `main` at `f2dab26` (PR #3's merge). The user
  committed F-1, the maps' docs and the DJI writer (through `f7bf78f`). F-2's changes and
  these doc edits were uncommitted on 2026-12-10. Git is the user's.
- F-1's functions, rules and work packages are in [F-1, agreed](#f-1-agreed-2026-11-06), and
  each package as built is under the package table there. The planning artifact's F-1 card
  holds the same packages in detail.
- **The user's process for the rest of F-1 (2026-12-09):** Claude builds WP-2 to WP-10 in
  dependency order (WP-5, independent of the rest, came before WP-4), testing along the way,
  and starts no package until the last one's changes pass the suite. For each package an agent audits the new test code, and after each package's docs
  and memory update a second agent checks them. When all is done, the planning artifact is
  brought fully up to date.
- **Done:** every package, its test audit and its doc check, and the artifact brought up
  to date. See "WP-10, as built" for the final audit and the S3 baseline.
- **The maps' design (2026-12-09):** the user settled Q1–Q17 in a grilling session, gave
  the exact standoff rule, and named the NROZ file to use, `Regulated zones.kmz` (Q14; an
  earlier `uavPlanning.kmz` was a colleague's mistake and holds no NROZ data). A
  three-member council mapped what the maps need: see "New requirements" and "What the
  maps need" below.
- **Next:**
  - the maps step's packages (M-0, M-1, M-3, M-2's FAA and CUSP data; F-2a, its F-2 slice,
    was built with F-2), in an order the user directs: all its design questions and the
    council's eight decisions are answered (Q15, Q18, Q19, Q20 on 2026-12-09; the eight
    decisions on 2026-12-10 — see "What the maps need");
  - the user's QGC round trips on both test aircraft (load a fresh `.plan` from each PX4
    profile into QGC, save a copy, and diff it, as in "What `exp2.plan` settles");
  - the hexacopter's corner behaviour checked in the simulator with a plan (the user's open
    item on Q7; the engine assumes a full stop);
  - the test airframes' real numbers, to replace the PROVISIONAL profiles with the user's
    own files;
  - the user bumps `ENGINE_VERSION` with the push that ends F-2 and starts the next step
    (decision 7; it still reads `"2.F-1"`). The F-2 aircraft fingerprints differ from F-1's,
    so an F-1 settings file's re-run is refused.

#### Decided 2026-11-06
- **Refusals.** No unflyable plan is ever written: the user is told why, and no files are
  written. Unflyable means a route longer than the battery, invalid input, geometry the
  vehicle can't fly, or a legality failure. A legality check refuses only when its data is
  available. With no data, the plan is made and a pilot note says what went unchecked
  ("trust the pilot", the user). Wind and weather minima stay reports (constraint 4). This
  closes Step E's endurance-gate question.
- **A requested grid too big for the battery** is refused, and the reason names the closest
  grid that fits. This replaces F-0's "report the closest and proceed".
- **Agents use the CLI.** `--json` prints the result, or the refusal reasons, as one object.
  Exit codes: 0 plan written, 1 refused, 2 engine error. A command lists every setting with
  its unit, default and range. No Python API or MCP server.
- **CLI ≡ config.** One schema defines each setting once, and the JSON config key and the
  CLI flag both come from it. The CLI overrides the file (`--mission FILE`), which
  overrides the defaults. The summary and the JSON mark each value as default or given,
  never as file or CLI, so a plan made either way writes identical files.
- **Resolved settings.** Every run writes its resolved settings as JSON beside the outputs,
  with each profile's name, a hash of its contents, and the engine version. Re-running that
  file refuses if a profile has changed since; a different engine version adds a note. The
  flight files never read the weather, so they reproduce exactly.
- **Aircraft** is a named profile, **required, with no default**. The S3 stays as a built-in
  profile and anchors the regression tests. Operator hand-offs become a profile field: 2 for
  the S3, 0 for PX4 vehicles, whose missions run straight through.
- **Profiles and sites are JSON.** The built-ins the tests need live in the repo. Users' own
  aircraft, authorization and site files stay on their machines, outside the repo, at a
  location the user gives: the engine assumes no user directory.
- **Camera.** Both test aircraft hard-mount it, with pitch compensated in the mount and the
  maximum pitch limited in software, so 30° off-nadir holds and the geometry is unchanged.
- **VTOL phases (PX4).** The takeoff item sits 300 m out on the departure bearing (QGC's
  default) at the transition height. A loiter-to-altitude item (MAV_CMD 31) at the climb
  point climbs to mission altitude. Its radius comes from the profile, and a mission can
  override the radius and the climb point. Homeward, a top-of-descent waypoint, then a low
  waypoint near the pad, make it descend along the approach before VTOL land.
- **Hexacopter phases (PX4).** It climbs vertically over the launch to mission altitude, and
  descends along the return leg to a low waypoint over the landing point. Any remainder is
  vertical, and budgeted. A speed item (MAV_CMD 178) sets its cruise speed. Its collection
  inset is the distance to accelerate from corner speed back to cruise, each corner's
  slow-down is turn time, and Strat 1 doesn't apply.
- **Acceptance radius** is written as 0 on every nav item, so each vehicle uses its own (the
  user's decision on the QGC constant `ACCEPTANCE_RADIUS_m`).
- **F-1.5 is option B.** Strat 1 is capped at **120°**, just past the 117.7° entry the PX4
  sweep validated, and above it an RPIC note says line 1's first image may be banked. It
  applies to vehicles that bank through turns.
- **Grid.** The centre is a location (default M1), and a plan can be made anywhere on earth.
  Any line count from **1** up. An "overfly the centre" flag, off by default, forces an odd
  count. A request is **line length + grid width**, both or neither, measured as the
  **imaged** box, with the line count rounded up. Area is reported, never requested.
- **More settings:** mission altitude, battery reserve % and which outputs to write. The
  glint target and tolerance stay constants.
- **Legality** compares the plan with a named authorization profile, required from F-6.
  Checks: ceiling, operating area, line-of-sight range, the daylight window, the
  sanctuary's overflight zones, FAA airspace classes and TFRs.
- **Time.** `--time` is takeoff, in a time-zone setting (default `America/Los_Angeles`), with
  UTC shown in the summary and notes. The grid is oriented for the sun at mid-grid: over M1
  the azimuth moves 4.5° in 20 min on a January morning and 19.8° on a June early
  afternoon, against the 15° glint tolerance.
- **Weather** comes from both the launch and the grid centre. The notes compare the stronger
  wind with the rating and say where. NWS covers M1 (gridpoint MTR 89,57).
- **The Monterey defaults stay:** centre M1, launch and land at Terrace Point (16 m), design
  wind 9 m/s, Pacific time.

#### The settings (the user's requirement 4)
F-1 settled the naming rule: a key carries its unit, and its flag is `--` plus the key with
`_` turned to `-`. F-1 builds the first eleven settings; the rest arrive with their steps.

| Mission setting (a JSON key and a CLI flag each) | Default |
|---|---|
| `name`, `out_dir`, `outputs` (kml, png, plan) | "V2 Plan", `./CALYPSO_OUTPUT`, all three. The resolved settings are always written. |
| `date`, `time` (takeoff), `timezone` | 2026-01-01, 10:00, `America/Los_Angeles` |
| `aircraft` | required: a built-in name (`blackswift_s3`, `px4_vtol_provisional`, `px4_hexacopter_provisional`) or a path to a profile file (live since F-2) |
| `authorization` | required from F-6: a built-in name or a path |
| `sites` | none: paths to the user's site-library files |
| `launch`, `land` | `terrace_point`. A site name or `"lat,lon,elevation_m"`; `land` defaults to `launch`. |
| `centre`, `overfly_centre` | M1, false |
| `line_length_m`, `grid_width_m` | none, which fills the battery with a square grid |
| `altitude_m` (AMSL), `design_wind_ms` (aloft), `battery_reserve_pct` | 609.6, 9, 15 |
| `cross_track_overlap_pct`, `along_track_overlap_pct` | 50, 50 |
| `off_nadir_deg`, `climb_point`, `climb_orbit_radius_m` | the profile's, or computed; a mission may override |

- **Aircraft profile:** MAVLink vehicle type (13 hexacopter, 21 or 22 VTOL) and firmware
  type; endurance, cruise speed, wind rating, climb and descent rates, operator hand-offs,
  and an optional waypoint lookahead. Fixed wing or VTOL: turn radius, turn penalty, stall
  speed. VTOL: transition height (10 m), takeoff transition distance (300 m), climb-orbit
  radius, hover speed. Multirotor: horizontal acceleration, hover speed. Payload: sensor
  name, both FOVs, mount, off-nadir angle (30°).
- **Authorization profile:** regime label; ceiling AGL; an operating-area polygon or none;
  BVLOS approved, or a line-of-sight range; twilight allowed; night allowed; sanctuary
  permit; authorized airspace classes.
- **Site:** name, lat, lon, elevation AMSL. Terrace Point is built in.
- **Constants, not settings:** glint 90° ± 15°; the rollout constants (2.5, 80, 70, still
  provisional); the Strat 1 cap (120°); the 1-line minimum; 1 min per hand-off; the QGC
  constants.

#### Slicing (all seven land before the flight test)
| Step | Builds |
|---|---|
| F-1 | Settings and places: see [F-1, agreed](#f-1-agreed-2026-11-06) |
| F-2 | ✅ 2026-12-10. Aircraft profiles (built-in S3, test VTOL, test hexacopter) and PX4-correct plans: per-class phases, the new `.plan` items (home already comes from the launch point, since F-1's WP-7), the multirotor grid branch, pilot notes (`TRIG_MODE=4`; hand-offs only when the profile has them), and `flown_path` (F-2a). Owed by the user: QGC round trips on both aircraft |
| F-3 | The remaining mission settings: altitude, reserve, overlaps, off-nadir, outputs, climb point and radius |
| F-4 | The grid model: centre as a location, any count ≥ 1, the overflight flag, the requested imaged box, imaged area. It also decides the fate of the three unread `V1_DEFAULT_*_km` constants, since no default request exists |
| F-5 | The sun at mid-grid, and forecasts at launch and grid centre |
| F-6 | Legality: authorization profiles and the seven checks |
| F-7 | Audit, docs, PR log |
| F-M | **Proposed by the council, 2026-12-09; agreed 2026-12-10** (all eight of its decisions answered): the maps step (permission-only layers, standoff, geofence, the route drawn as flown). Its prerequisites are F-2's route-geometry slice (F-2a) and F-3's climb slice (the mainland reading is settled). See [What the maps need](#what-the-maps-need-council-consensus-2026-12-09) |

**Regression baselines move on purpose.** Acceptance radius 0, the VTOL items and the
mid-grid sun all change the S3's `.plan` and orientation. Re-record the baselines once,
with the reason, and keep tests asserting relationships in N.

#### F-1, agreed 2026-11-06
The user agreed F-1 item by item on 2026-11-06, walking the 13-item agenda that stood
here. The jobs, modules and rules below are settled; a signature may shift in the build,
but a rule changes only with the user.

**Decisions:**
1. **Modules.** Two new leaves: `settings.py` (the schema, the flags, the mission file,
   precedence and validation) and `profiles.py` (sites and aircraft, built-in and the
   user's, and their fingerprints). `Site`, `Reason` and `PlanRefused` go in `objects.py`.
   `planner.plan_mission(settings)` is the hub's entry. `plan_default_mission` stays as a
   thin wrapper (the S3 and the defaults), so the suite doesn't churn.
2. **Keys carry units.** A flag is `--` plus the key with `_` turned to `-`:
   `design_wind_ms` → `--design-wind-ms`. `--design-wind` is retired, and using it is
   refused with "did you mean `--design-wind-ms`" (built in WP-8). This replaces F-0's "keep the existing
   flags".
3. **Precedence:** defaults < `--mission FILE` < CLI. `--mission`, `--json` and
   `--list-settings` are CLI-only. A JSON value must have its setting's JSON type, and a CLI
   string goes through the same per-kind parser, so both arrive as the same canonical
   value. An unknown key is refused, naming the closest key.
4. **Refusals.** Checking settings, sites and profiles collects every bad value, then
   refuses once. Planning stops at its first refusal, because later steps depend on earlier
   ones. A `Reason` holds a rule (`invalid_input`, `battery`, `geometry`, `legality`), the
   setting or none, a one-sentence message, and machine detail (F-4 adds the closest fit).
   A refusal exits 1 and writes nothing. argparse's own exit 2 on a bad flag is overridden,
   so a bad flag is a refusal too.
   - **Become refusals:** a grid budget at or below zero, which planner checks before it
     calls `geo`, and `geo`'s "too small for a grid" raise, which becomes a dedicated
     exception so planner never turns an arbitrary `ValueError` into a refusal (both
     `battery`); `_check_minimum_legs` and the climb-orbit check (`geometry`); a bad or
     unknown setting, site, profile, date or time (`invalid_input`).
   - **Stay engine errors (exit 2):** the fit loop not converging, an unknown item keyword
     in `outputs`, and anything uncaught.
5. **`--json`:** stdout carries one object and nothing else, and warnings go to stderr.
   `status` is `written`, `refused` or `error`. Each setting is
   `{"value": ..., "source": "default" | "given"}`, never "file" or "CLI". A written plan
   adds `plan` (every figure the summary prints), `files`, `pilot_notes` and
   `engine_version`. A refusal adds `reasons` and whatever settings resolved. An error adds
   `message`, with the traceback on stderr. The human summary gains a Settings block that
   marks defaults.
6. **Resolved settings.** `<name>_<stamp>.settings.json` is written with every plan, and
   it is itself a valid mission file. Its one reserved key, `resolved`, holds
   `engine_version`, `given`, the place names, and each profile's `ref`, `name` and
   `sha256` (of its canonical JSON). Places are written as `"lat,lon,elevation_m"`, so a
   later site-file edit can't change a re-run. The aircraft is written by reference, so a
   private profile's numbers never leave the user's machine. On a re-run, a changed hash
   refuses and a different engine version adds a pilot note. All of a run's files share
   one timestamp (since WP-7; until then `outputs._output_path` took a fresh one per file).
7. **Engine version:** `ENGINE_VERSION` in `constants.py`, `"2.F-1"` for F-1. The user's
   rule (2026-11-08): bump it with every push that ends one step and starts the next.
   Version 3 begins after Step F.
8. **Users' files: a name or a path.** `aircraft` (and `authorization`, from F-6) takes a
   built-in name or a path to a JSON file. `sites` takes paths to site-library files, and
   `launch`, `land` and `centre` can then use the names in them. Nothing is searched and no
   folder is assumed. A relative path resolves against the working directory, on the CLI
   and in a file alike, so the same text means the same file either way.
9. **Sites.** The built-ins live in `profiles/sites.json` (Terrace Point at 16 m, M1 at
   0 m), in the same format as a user's file:
   `{"sites": [{"name", "label", "lat", "lon", "elevation_m"}]}`. A name defined twice is
   refused, never shadowed. Every place takes one grammar: a site name, or
   `"lat,lon,elevation_m"`. `launch` defaults to `terrace_point`, `land` to the resolved
   launch, and `centre` to `m1`. `MissionRequest` takes three `Site`s in place of its three
   waypoints, and planner builds WP000 and WP_END from them.
   - **The elevations are used:** the climb floor is the launch's elevation, the descent
     floor the land's, and the QGC home is the launch's lat, lon and elevation.
   - `V1_LAUNCH_POINT_*`, `V1_LAND_POINT_*` and `M1_MOORING_*` retire with their last
     reader. `TERRACE_POINT_AMSL_m` stays, because the QGC block reads it.
10. **Aircraft before F-2** (history; F-2 made aircraft JSON files, with paths allowed):
    only `blackswift_s3`, built from the `BLACKSWIFT_S3_*`
    constants and fingerprinted from those values. A path is refused until F-2 designs the
    aircraft file format. The setting is required, so a bare run is refused with "aircraft
    is required (built-in: blackswift_s3)".
11. **Time.** `date` is exactly `YYYY-MM-DD` and `time` exactly `HH:MM`, 24 h. An offset
    such as `10:00Z` is refused, because the zone is `timezone`'s: an IANA name. A local
    time that doesn't exist, or happens twice, at a DST change is refused, and the reason
    suggests `--timezone UTC`. The summary shows the local time with the zone name, and UTC.
12. **Sun and weather** come from the plan's own launch point until F-5, and the clear-sky
    stub carries its coordinates.
13. **The item 11 fixes:**
    - The transit seed is `d(launch, centre) + d(centre, land)`.
    - The default climb point is placed after `_reorient_to_launch` and before Strat 1,
      r + 100 m from the pad toward line 1's first turn. Strat 1 measures the arrival from
      it.
    - A pad nearer line 1's first turn than 2r + 100 m (1,100 m for the S3) would put that
      turn inside the climb orbit, so it is refused (`geometry`). The reason says how far
      is needed, and that a climb point or a smaller radius (F-3) fixes it. **This is for
      now (the user):** later, a launch inside the grid or too close to it should have its
      plan modified instead of refused. That design is still to be discussed.
    - `_check_minimum_legs` walks the legs actually flown: climb point, WP001 … WP_END.
    - Strat 1 is capped by `STRAT1_MAX_ARRIVAL_deg = 120`. For a wider turn the pushback is
      computed at 120° (about 116 m for the S3 at 9 m/s), the plan keeps the true angle,
      and a pilot note says line 1's first images may be banked. `entry_pushback_m` stays
      the pure formula.
14. **Tests.** Weather is stubbed, so no test touches the network.
    - Tier 5: config ≡ CLI (byte-identical `.plan`, KML and settings file, and the PNG if
      matplotlib proves deterministic), the re-run, precedence, one refusal test per rule
      (exit 1, JSON reasons, no files written), an injected engine error, and
      `--list-settings`.
    - Tier 1: strict parsing and the DST cases.
    - Tier 3: the seed with launch ≠ land, the climb point, and the cap and its note.
    - **The S3 baseline is checked once, at the F-1 audit:** the default `.plan` is
      unchanged apart from the climb-point fix's small move. No golden file.
15. **The PR #3 leftovers, all four:**
    - ✅ The plan records `fit_passes`, and the re-seed test asserts that a launch at M1 takes
      2 or more (WP-4, 2026-12-09). Measured, only design winds of 13–15 m/s take 2 from M1,
      so the test asserts it for at least one wind across the range.
    - ✅ A `windGust` in an unknown unit joins `stale_fields` (WP-5, 2026-12-09).
    - ✅ The stray `test` line in `constants.py` is gone (WP-0, 2026-11-08).
    - ✅ `MissionRequest.grid_orientation_deg` is gone (WP-6). `require_m1_overflight` waits for F-4's
      `overfly_centre`.

**F-1's settings:** `name`, `out_dir`, `date`, `time`, `timezone`, `aircraft`, `sites`,
`launch`, `land`, `centre`, `design_wind_ms`. F-3, F-4 and F-6 add theirs.

**Work packages.** The planning artifact's F-1 card holds them in detail. The user directed
who built WP-0 and WP-1, and on 2026-12-09 handed Claude WP-2 to WP-10 (see START HERE).
WP-0 lands first, because the others build against it.

| WP | Builds | Files | Needs | State |
|---|---|---|---|---|
| 0 | The contract: `Site`, `Reason`, `PlanRefused`; `ENGINE_VERSION`, `STRAT1_MAX_ARRIVAL_deg` and the new note templates; the stray `test` line | `objects.py`, `constants.py` | — | ✅ 2026-11-08 |
| 1 | `settings.py` and its tests | `settings.py`, a new test file | 0 | ✅ 2026-11-08 |
| 2 | `profiles.py`, `profiles/sites.json` and their tests | `profiles.py`, `profiles/`, a new test file | 0 | ✅ 2026-12-09 |
| 3 | The strict `resolve_mission_datetime` | `sun.py`, `test_1` | 0 | ✅ 2026-12-09 |
| 4 | The item 11 fixes and `fit_passes`, inside `build_candidate_plan` | `planner.py`, `geo.py`, `objects.py`, `test_4`, `test_5` | 0 | ✅ 2026-12-09 |
| 5 | The gust leftover | `weather.py`, `test_3` | — | ✅ 2026-12-09 |
| 6 | `plan_mission`, `MissionRequest`'s sites, the wrapper | `planner.py`, `objects.py`, tests | 1–4 | ✅ 2026-12-09 |
| 7 | `_qgc_home` from the launch site, `write_resolved_settings`, one stamp per run | `outputs.py`, `constants.py` (`EXTENSION_SETTINGS`), `profiles.py` (`_canonical`), `test_6` | 1, 6 | ✅ 2026-12-09 |
| 8 | `main(argv) -> int`, `--json`, `--list-settings`, exit codes, the Settings block | `flight_plan_maker.py`, `objects.py` (`valid_time`) | 6, 7 | ✅ 2026-12-09 |
| 9 | The Tier 5 entry-point tests | a new test file | written after 0; green after 8 | ✅ 2026-12-09 |
| 10 | The audit and the docs | — | all | ✅ 2026-12-09 |

**WP-0, as built (2026-11-08).** The user built `Site`, `Reason`, `ENGINE_VERSION` and
`STRAT1_MAX_ARRIVAL_deg`, which sits in the rollout block beside the other Strat 1
constants. Claude built `PlanRefused`, the two note templates and the Tier 0 tests, then
audited.
- `Site(name, latitude, longitude, elevation_m, label=None)` is read-only, with `.point` in
  lon/lat order like `Waypoint`'s. It raises on a latitude outside ±90 or a longitude
  outside ±180, NaN included. It doesn't check elevation, so WP-1's place parser must refuse
  a non-finite one.
- `Reason(rule, message, setting=None, detail=None)` raises `ValueError` on a rule outside
  `objects.PLAN_REFUSAL_RULES`.
- `PlanRefused(*reasons)` subclasses `Exception`, deliberately not `ValueError`, so no
  `except ValueError` in the engine can swallow a refusal. It needs one or more `Reason`s,
  keeps them in order on `.reasons`, and its message joins theirs. Raise it as
  `PlanRefused(reason)` or `PlanRefused(*reasons)`; a list without the star is a `TypeError`.
- `PILOT_NOTE_STRAT1_CAPPED` (fields `arrival_deg`, `cap_deg`) and
  `PILOT_NOTE_ENGINE_VERSION_CHANGED` (`settings_version`, `engine_version`) follow
  `PILOT_NOTE_HANDOFF`. Nothing reads them or the cap until WP-4 and WP-6.
- Six Tier 0 tests, 126 in all. The four rule names are written out in the test, never read
  back from `objects`, because `--json` hands them to agents. All 18 breaks of the new
  classes, made in a scratch copy, were each caught by their own test. Pyright 0, the warning
  gate held on three dates, and the default `.plan` and KML are byte-identical to `3c0746f`.

**WP-1, as built (2026-11-08).** Claude built it, with the user approving each diff.
`src/settings.py` is a leaf that imports only `constants` and `objects`.
- **The schema.** `Setting` is a frozen, keyword-only dataclass (the codebase's first):
  `key`, `kind`, `unit`, `default`, `minimum`, `maximum`, `help`, and `.flag`. `SETTINGS`
  holds F-1's eleven in listing order. There are nine kinds: the card's eight, plus `path`
  for `out_dir`'s single path. A `default` is a value, `REQUIRED` (aircraft), or
  `Follows("launch")` (land).
- **One value either way.** Values are JSON-native. A number is always a float, so a file's
  `12` and the CLI's `"12"` both become `12.0`. `sites` is a tuple in the engine and a list in
  JSON. Coordinates lose the spaces around their numbers. Everything else is kept as written.
- **Flags** take text and have no argparse `type=`, so a bad value is collected with every
  other problem rather than stopping argparse. Each defaults to `None` (not given), and
  `cli_values(args)` picks them out of the Namespace.
- **The file and the checks are split.** `read_mission_file` checks only the file itself:
  readable, UTF-8, JSON, one object, and no key set twice (`json` would keep the last one
  without a word). `resolve()` checks the unknown keys together with the values, so
  decision 4's "collect every bad value" covers both. That moves the unknown-key check from
  where the card put it.
- **A refusal** is `SettingsRefused(PlanRefused)`. It lists unknown keys first, then the
  settings in listing order, and carries `.settings`, what did resolve, for decision 5's
  "whatever settings resolved". A reason's `detail` holds what was given, made safe for JSON:
  NaN becomes `"nan"`.
  - An unknown key's detail holds `key` and `suggestion`, from difflib (`design_wind` →
    `design_wind_ms`, `center` → `centre`).
  - A CLI-only key in a file (`mission`, `json`, `list_settings`) is refused by name.
- **Rules added in the build:**
  - `name` can't contain `/` or `\`. It starts every file name, and today `--name a/b`
    crashes the writer with a `FileNotFoundError`.
  - `timezone` must be an exact IANA name from `zoneinfo.available_timezones()`, because
    macOS's own lookup accepts `america/los_angeles`.
  - A site name can't contain a comma, because a comma means coordinates. WP-2 refuses a
    site file's name that has one.
  - A launch that fails its check leaves `land` unresolved, with one reason, not two.
- **`describe()`** gives `key`, `flag`, `kind`, `unit`, `required`, `default`, `follows`,
  `minimum`, `maximum` and `help`, all JSON-ready.
- **argparse on Python 3.14** reads `--launch -33.86,151.21,0` as a value but
  `--design-wind-ms -inf` as a flag. The `=` form (`--launch=-33.86,151.21,0`) always works.
- **Tests:** 14 Tier 1 tests, 140 in all, that drive a real argparse parser. All 34 breaks of
  `settings.py`, made in a scratch copy, were each caught by a named test. Pyright 0. The
  `maximum` check has no test, because no F-1 setting has a maximum; F-3's percentages bring
  the first.
- **Left for later:**
  - The aircraft hint names `blackswift_s3` literally. Since WP-2 a Tier 1 test checks that
    it names every built-in in `profiles.BUILT_IN_AIRCRAFT`.
  - **On a re-run,** the resolved-settings file sets every key, so every setting reads
    "given". Its `resolved.given` could restore the original marks. **Decided at WP-7
    (Claude, under the user's process; the user may revisit it):** left as is. The first
    run's settings file keeps the original marks in `resolved.given`, and a re-run makes
    the same `.plan` either way. The re-run's own settings file doesn't keep them: its
    `given` lists every key.

**WP-2, as built (2026-12-09).** Claude built it, under the user's process for the rest of
F-1. `src/profiles.py` is a leaf that imports only `constants` and `objects`.
- **Sites.** `profiles/sites.json` holds Terrace Point (36.94840, −122.06538, 16 m) and M1
  (36.750, −122.020, 0 m) as `{"sites": [{"name", "label", "lat", "lon", "elevation_m"}]}`.
  ⚠️ M1's coordinates move to MBARI's (36.7500, −122.0000) under council decision 6
  (2026-12-10) — not yet changed in the file; `CONST.M1_MOORING_LAT`/`_LONG` retire with it.
  `BUILT_IN_SITES_PATH` finds it beside `src/`, whatever the working directory.
  - `load_sites(paths=())` returns the built-ins, then each file's sites, in order. Every
    entry is checked: no keys beyond the five; a name with no comma; a label that is text;
    lat within ±90, lon within ±180 and a finite elevation, none of them JSON `true`. All
    problems are collected into one `PlanRefused` (`invalid_input`, setting `sites`). An
    unusable file (unreadable, not UTF-8 JSON, a key set twice, not exactly
    `{"sites": [...]}`) is one reason, and the other files are still checked.
  - **A name defined twice is refused, never shadowed:** inside one file, across files, or
    against a built-in. A repeat is found even when its first definition has a problem of
    its own, so one refusal names both. The reason names where each definition is.
  - `resolve_place(place, sites, setting)` looks a name up, or turns `"lat,lon,elevation_m"`
    into a `Site` whose `name` is `None`. An unknown name is refused under the setting that
    gave it, listing the names known. `Site`'s `name` annotation was widened to `str | None`
    for this.
- **Aircraft.** `load_aircraft(ref)` returns `(Vehicle, record)`. `BUILT_IN_AIRCRAFT` holds
  only `blackswift_s3`, a profile dict built from the `BLACKSWIFT_S3_*` constants, plus
  `TRANSITION_REL_m` and `BLACKSWIFT_FMS_LOOKAHEAD_s`. Its keys are a first draft of F-2's
  aircraft file. Each load builds a new `Vehicle`.
  - The record is `{"ref", "name", "sha256"}`, so a resolved-settings file keeps no numbers.
  - A ref with `/` or `\`, or ending `.json`, is refused as a path ("aircraft profile files
    arrive in F-2"). Any other unknown name is refused, listing the built-ins. Both use
    setting `aircraft`.
  - `fingerprint(profile)` is the sha256 of `json.dumps(sort_keys=True,
    separators=(",", ":"), allow_nan=False)`. Key order and whitespace don't change it; any
    value does, `21` against `21.0` included, which F-2's file format has to settle. A NaN
    raises `ValueError`.
- **Tests:** 11 Tier 1 tests in `tests/test_1_profiles.py`, also under `-W error`; pyright 0.
  - The built-in places are written out as literals. The S3 is compared with its constants
    field by field.
  - A profile with all 13 values distinct proves each lands in its own `Vehicle` field.
  - The fingerprint's exact form is pinned against a hand-written sha256.
- **The test audit (an agent, 2026-12-09)** made 40 deliberate breaks, and 20 survived the
  first suite. The tests were strengthened, and it found the code gap above (a repeat missed
  behind a flawed first definition). Re-run on the final code, all 40 are caught.

**WP-3, as built (2026-12-09).** `sun.resolve_mission_datetime(date_text, time_text,
timezone_name)` returns the UTC instant of a takeoff given on the zone's wall clock.
- **No defaults:** `settings.py` supplies them and checks the text.
  - Text that still doesn't parse (`strptime` on `%Y-%m-%d %H:%M`, which refuses `10:00Z`)
    raises `ValueError`.
  - A zone the tz database lacks raises `zoneinfo.ZoneInfoNotFoundError`.
  - Both are engine bugs, never refusals.
- **A clock change refuses** (`invalid_input`, setting `time`, detail `given`, `date` and
  `timezone`), with a message suggesting `--timezone UTC`:
  - a time the spring gap skips, detected because it comes back from UTC as another wall
    time (2026-03-08 02:30 Pacific);
  - a time the autumn repeat passes twice, detected because its two `fold`s have different
    offsets (2026-11-01 01:30).
- `DEFAULT_DATE_TEXT` and `DEFAULT_TIME_TEXT` are the V2 defaults as text, and
  `sun.mission_datetime` is built from them through the new resolver.
- **A stopgap in `flight_plan_maker.main`** filled in those defaults before the call, until
  WP-8 handed the flags to `settings.py` and retired it. While it stood, a refused time
  reached the terminal as a traceback, and the suggested `--timezone` flag didn't exist.
- **Tests:** four lenient tests were replaced by strict ones (another zone, the module
  default, unparseable text, the Pacific gap and repeat). The test audit (an agent) made 26
  deliberate breaks and 5 survived. It added London's gap and repeat, an unknown zone, and
  the refusal's detail on both cases. The breaks left surviving were one message-wording
  break and two in the stopgap, which WP-8 retired; WP-9's DST-gap refusal test covers the
  path that replaced it.

**WP-5, as built (2026-12-09).** In `weather.get_weather`, a `windGust` whose unit fails
conversion now joins `Weather.stale_fields`, as `windSpeed` and `windDirection` do. The
default gust is 0 m/s, so before the fix an unconvertible gust passed silently as calm. Now
the defaulted-fields pilot note names it. It is not half of the wind vector, so
`wind_is_measured` doesn't depend on it.
- **Tests:** one new test (a gust in a made-up unit, with and without a sustained wind, and
  the km/h control). The audit (an agent) found 3 surviving breaks of the gust path. They are
  now caught by assertions added to the out-of-coverage and bad-unit tests.

**WP-4, as built (2026-12-09).** The item 11 fixes, inside `planner.build_candidate_plan`.
- **The seed** is `d(launch, centre) + d(centre, land)`. A boat 2 km north of M1 that lands
  at Terrace Point now fits on its first pass, with `geo` handed exactly the battery less
  that seed and the phases. The old seed would have handed `geo` 20.4 km more.
- **`CandidatePlan.fit_passes`** records the passes the fit loop took (1 on the default
  plan).
- **The climb point comes first.** After `_reorient_to_launch`, the default climb point is
  placed r + 100 m from the pad toward line 1's first turn as `geo` placed it. Then Strat 1
  measures the arrival from the climb point (the request's, when it gives one). The
  departure bearing moved 0.25°, to 176.1°. Nothing else in the default plan moved at two
  decimals (θ 118.96°, lead-in 110.26 m, 74.3 min, 65 items, 34,257 bytes).
- **The climb-orbit check** (`_check_climb_orbit_clears_line_one`). A pad nearer line 1's
  first turn than 2r + 100 m (1,100 m for the S3) is refused (`geometry`, setting
  `launch`, detail `distance_m` and `needed_m`). The reason names both distances, and that a
  climb point or a smaller radius (F-3) would fix it.
  - It runs only for the default climb point. A climb point the request gives isn't checked
    yet: F-3 makes it a setting and should settle that check.
  - This is for now: the user wants such a plan modified instead, a design still to come.
- **Strat 1 is capped** at `min(θ, STRAT1_MAX_ARRIVAL_deg)`. The plan keeps the true θ, and
  above 120° `_pilot_notes` adds `PILOT_NOTE_STRAT1_CAPPED`, after the weather notes and
  before the hand-off note. `entry_pushback_m` is unchanged.
- **`_check_minimum_legs`** is handed the legs flown, `[climb point] + waypoints[1:]`. It
  refuses (`geometry`, detail `from`, `to`, `leg_m`, `capture_distance_m`) instead of
  raising `ValueError`.
- **Battery refusals** (`battery`, detail `usable_distance_m` and `grid_budget_m`):
  - a grid budget at or below zero is refused before `geo` is called;
  - `geo`'s "too small" raise became `geo.GridDoesNotFit(ValueError)`, and planner turns
    exactly that into a refusal. The fit loop not converging stays an engine error.
- **The 2 km test boat changed.** It used to re-seed down to 11 lines at 113.9°. With the
  cap its first 13-line grid fits: it arrives at 177.0° with a 115.9 m lead-in and the cap's
  pilot note (13 lines, 75.1 min, a 14.9 min margin, a 4.0 km approach at 301.0°, 93 `.plan`
  items).
- **Measured from the planner** (2026-12-09): a launch more than about 45 km from M1 leaves
  nothing for a grid (refused before `geo`). At 44 km about 2.2 km is left, too little for
  three lines (refused through `GridDoesNotFit`).
- **Tests:** five new and four changed across `test_4` and `test_5`, 159 in all.
  - The new ones: the landing leg in the seed; the legs handed to the check (monkeypatched,
    because a real pad that close to line 1 moves its own grid's corner away); the orbit
    check, at its boundary and through the planner; the cap and its note; both battery
    refusals and the `GridDoesNotFit` class.
  - Two `test_5` checks now measure the departure and the turn onto line 1 from the climb
    point.
- **The test audit (an agent)** made 44 deliberate breaks, and 34 were caught. Six real gaps
  were closed, giving 161 tests:
  - two new tests: the orbit check is handed `geo`'s turn, once per pass (a spy), and
    `geo`'s other `ValueError`s stay engine errors;
  - extensions: a given climb point skips the orbit check; the seed ignores a given climb
    point; and the cap note starts only past 120°, tested on `_pilot_notes` directly at
    119°, 120° and 120.5°.
  - Note matching now uses the templates, not their wording.
  - Four survivors remain that no plan the engine makes can tell from correct code (exact
    float boundaries, and `fit_passes` never above 2 on any reachable plan).

**WP-6, as built (2026-12-09).** `plan_mission`, and sites on the request.
- **`MissionRequest`** takes `launch_site`, `land_site` and `centre_site` (`Site`s) in place
  of its three waypoints, and has getters for them, plus `launch_point` and `land_point`.
  - `grid_orientation_deg` is gone. So are `included_target_waypoints` and `target_point`,
    which held only the old M1 waypoint and had no reader.
  - `require_m1_overflight` stays for F-4.
- **planner builds the waypoints.** `_site_waypoints` builds WP000 (mission altitude), WP_END
  (`V1_DEFAULT_LAND_ALTITUDE_m`) and the centre marker WP_M1 from the sites, inside
  `build_candidate_plan`. The plan carries them (`launch_waypoint`, `land_waypoint`,
  `centre_waypoint`), and the outputs draw the plan's own through `outputs._site_waypoints`,
  which raises `ValueError` for a plan without them. The KML is unchanged.
  - Their names come from the site's name: `terrace_point` gives `Terrace-Point-Launch`.
    An unnamed coordinate site gives `Launch` and `Land`.
- **The vertical height splits, by elevation:**
  - `plan.climb_height_m` = altitude − (launch elevation + transition height), which the
    climb uses;
  - `plan.descent_height_m` = altitude − (land elevation + transition height), which the
    descent and its overrun use;
  - so `TERRACE_POINT_AMSL_m` no longer floors the phases (reach-in 4 is gone).
- **`_build_dated_objects`** takes the three sites (by default `_BUILT_IN_SITES`' Terrace
  Point for launch and land, and M1). The sun, the weather fetch and the clear-sky stub all
  use the launch site (reach-ins 1 and 2 are gone). `Weather` gained `latitude` and
  `longitude` getters.
- **`plan_mission(settings)`**:
  - It loads the sites, resolves the launch, the land and the centre, loads the aircraft,
    and resolves the time, collecting every refusal before raising one `PlanRefused`. A land
    whose source is "default" (it followed the launch) is the launch's site, so a bad launch
    gives one reason, not two.
  - **On a re-run** (`settings.resolved` set), `_resolved_reasons` refuses a block without
    a string `engine_version` and `profiles.aircraft.sha256` (detail `{"key": "resolved"}`).
    It refuses a changed aircraft fingerprint (setting `aircraft`, detail `recorded_sha256`
    and `sha256`). A different engine version adds `PILOT_NOTE_ENGINE_VERSION_CHANGED`
    through the new `extra_notes` parameter of `build_candidate_plan`, after the Strat 1
    note and before the hand-offs.
  - **The resolved block's shape** comes from decision 6:
    `{"engine_version", "given", "places", "profiles": {"aircraft": {"ref", "name", "sha256"}}}`.
    `plan_mission` checks only `engine_version` and `profiles.aircraft.sha256`, and WP-7's
    `outputs.resolved_settings` writes the whole block. The shape is checked even when the
    aircraft doesn't load, so every problem is collected (fixed after the WP-6 test audit).
  - The plan carries `settings` and `profiles` (`{"aircraft": record}`). Both are `None` on
    `plan_default_mission`'s plans.
- **`_BlackSwift_S3`** comes from `profiles.load_aircraft("blackswift_s3")`, with
  `_BlackSwift_S3_record` beside it. The `_Launch_Waypoint`, `_Land_Waypoint` and
  `_M1_Waypoint` singletons are gone.
- **Unchanged:** the default plan's `.plan` and KML are byte-identical to WP-4's. Compared
  with the last commit (WP-1), only WP001 differs, by about 1.5 mm: the climb-point fix.
- **Tests:** seven new Tier 3 tests, 168 in all:
  - default settings give the default plan;
  - the waypoints and the outputs' markers come from the sites;
  - a 2 m boat landing at Terrace Point climbs from 2 m and descends to 16 m;
  - the sun and the weather come from the launch;
  - a user's site file, with land following launch;
  - every bad input in one refusal;
  - the re-run checks.

  The test helpers and three older tests were moved onto `Site`s. Their pads keep Terrace
  Point's 16 m, so the plans they compare don't change.
- **The test audit (an agent)** made 45 deliberate breaks, and 15 survived. The fixes add two
  tests and extend four, giving 171:
  - a centre other than M1 moves the grid and the seed;
  - the name, the date, the time in its zone and the design wind reach the plan;
  - the reverse trip, landing on a 2 m boat, charges an overrun on the descent's own height;
  - the engine-version note's exact place;
  - a given land's and a centre's refusals;
  - a block missing the aircraft's sha256;
  - the waypoints' altitudes.

  It also found a code gap: a malformed `resolved` block went unreported when the aircraft
  didn't load. That is fixed. `MissionRequest.land_point`, which had no reader, was dropped.
  The survivors left are the endurance taken from the S3 singleton (it can't be told apart
  until F-2 brings a second aircraft) and the outputs' guard, which WP-7's test covers.

**WP-7, as built (2026-12-09).** The outputs: home, the settings file, one stamp.
- **`_qgc_home(plan)`** returns the launch site's `[latitude, longitude, elevation_m]`. The
  default plan's home is unchanged (`[36.9484, -122.06538, 16]`). A 2 m boat deck's home
  says 2 m. Reach-in 3 is gone.
- **One stamp per run.** `run_stamp()` gives `YYYYMMDD-HHMMSS`. `_output_path(plan_name,
  extension, out_dir, stamp=None)` uses the given stamp or now. `write_kml`, `write_png`,
  `write_qgc_plan` and `write_resolved_settings` all take an optional `stamp`. The entry
  point passes one from WP-8.
- **`resolved_settings(plan)` / `write_resolved_settings(plan, out_dir, stamp)`** write
  `<name>_<stamp>.settings.json` (`CONST.EXTENSION_SETTINGS`), a valid mission file:
  - every setting's value in the listing's order, then the reserved `resolved` block;
  - the places as `"lat,lon,elevation_m"` from the sites the plan used, each number in
    `profiles._canonical`'s form (a whole number as an `int`, else a `float`), so a re-run
    writes the same text (`36.768,-122.02,2`, never `2.0`);
  - **`sites` written as `[]`**, because the places no longer need any site file. A site
    file edited or deleted later can't change or break a re-run;
  - `resolved` holds `engine_version`, `given`, `places` (the places as named) and
    `profiles` (`{"aircraft": {"ref", "name", "sha256"}}`), so no aircraft numbers leave
    the machine;
  - indented four spaces, unsorted, `allow_nan=False`, with a final newline;
  - a plan with no settings (`plan_default_mission`'s) raises `ValueError`.
- **On a re-run** the file makes the same `.plan`, KML, PNG and notes, even with the site
  file deleted, and writes the same setting values again. Only the `resolved` block
  changes: `given` lists every key, because a file gives every key (the decision under
  WP-1's "Left for later"), and `places` holds the coordinates, not the original names.
  `test_6`'s re-run test compares the values and leaves the `resolved` block out.
- **Tests:** two new Tier 5 tests (the shared stamp; the settings file read back, re-run and
  rewritten), the home test rewritten around a 2 m deck, and the outputs' guards for a plan
  `planner` didn't build: 170 in all.
- **The test audit (an agent)** made 34 deliberate breaks, and 13 survived. It found two
  code defects, both now fixed, and five tests were added from its proposals:
  - **A re-run didn't write the same `.plan`.** A site file's elevation `16` came back as
    `16.0` from the coordinate text, so the home altitude's text changed even on the
    default plan. Now `profiles._canonical` keeps every site number in one form (a whole
    number as an `int`, else a `float`), whether it came from a site file or from
    coordinates. `_place_text` writes `36.768,-122.02,2`, not `2.0`, and the default
    `.plan` is unchanged.
  - **A failed write left an empty file.** Both JSON writers now build their text before
    opening the file, so a plan without settings, or a NaN, leaves nothing behind.
  - The new tests:
    - the home is the launch, not the land, on a 2.5 m deck;
    - a fixed stamp is used, and with none each writer names its file by now;
    - the settings file's exact text and its engine version;
    - a failed write leaves no file;
    - a re-run writes the same `.plan` byte for byte.
  - Two survivors remain that no plan can show yet: home from the takeoff item, which is the
    same point until F-2 moves it, and a guard checking `profiles` alone, which is always
    set with `settings`.

**WP-8, as built (2026-12-09).** The entry point, `flight_plan_maker.py`.
- **The parser.** `_RefusingParser(argparse.ArgumentParser)` overrides `error()` to raise
  `PlanRefused` (`invalid_input`, with `detail` `argparse` and `suggestions`), so a bad
  flag is a refusal (exit 1), never argparse's exit 2. An unknown flag gets difflib's
  nearest flag. It is built with `allow_abbrev=False`, so `--design-wind 4` is refused with
  "did you mean `--design-wind-ms`?" and isn't taken as an abbreviation.
- **Flags:** `settings.add_flags` gives one per setting. The CLI-only flags are
  `--mission FILE`, `--json` and `--list-settings`.
- **`main(argv=None) -> int`** parses, reads the mission file, resolves the settings, plans
  (`planner.plan_mission`), then writes the four files under one `outputs.run_stamp()`. It
  returns 0 written, 1 refused (`PlanRefused`, raised before anything is written), or 2 on
  any other exception, with the traceback on stderr. The script ends `sys.exit(main())`.
- **`--json`:** standard output is one object, indented two spaces, `allow_nan=False`.
  - Written: `status` (`written`), `engine_version`, `settings` (each `{value, source}`),
    `plan` (every figure the summary prints), `files` and `pilot_notes`.
  - Refused: `reasons` (rule, setting, message and detail each), and `settings`, with what
    resolved (a `SettingsRefused`'s partial settings, all of them when planning refused,
    or `{}` when nothing resolved: a bad flag, or a mission file that can't be read).
  - Error: `message` (`Type: text`).
  - `--list-settings --json` gives `status` `settings` and the `describe()` list.
- **The human summary** opens with "Settings (* = default):", one line per setting with its
  JSON value. The When line names the zone: `2026-01-01 10:00 America/Los_Angeles
  (2026-01-01 18:00 UTC)`. A `SETTINGS ->` path follows the other three paths, before the
  RPIC notes. A refusal prints "Refused: no
  plan was written." and each reason. `--list-settings` prints each flag, unit, default and
  range, and its help.
- **A run writes all four files or none.** The writers run in a loop, and if one raises
  (an engine error, exit 2), the files already written are removed before the error goes on
  (added after the WP-9 audit).
- **Only an unrecognized flag gets a suggestion.** "`--name`: expected one argument" no
  longer suggests `--name` itself. `--list-settings` writes a range with only a minimum as
  `range 0.0 and up` (it printed `0.0 to None`). Both followed the WP-9 audit.
- **Not JSON, by design for now:** `--help --json` prints argparse's help and exits 0, and
  `--json=1` is refused in plain text, because `main` decides JSON mode before parsing, by
  looking for the exact word `--json`; `--help` exits inside argparse.
- **Retired:** `_parse_args`, `_design_wind_ms` and WP-3's defaults stopgap (`settings.py`
  supplies the defaults). `objects.MissionRequest` gained a `valid_time` getter for the
  summary and the JSON. A bare `python flight_plan_maker.py` is now refused: `aircraft` is
  required.

**WP-9, as built (2026-12-09).** `tests/test_7_entry_point.py`, 12 Tier 5 tests (13 after its
audit) through
`main(argv)`, with the weather stubbed:
- **Config ≡ CLI.** The same settings as flags and as a `--mission` file write
  byte-identical `.plan`, KML, PNG and settings files (each run in its own folder with the
  same relative `out_dir`), and `--json` shows the same `{value, source}` marks.
- **Precedence:** a flag beats the file.
- **`--json`:** its shape, one stamp, and the figures against the written `.plan`.
- **The human summary:** the Settings block and the When line.
- **`--list-settings`**, both ways.
- **The re-run:** a settings file re-makes the `.plan` byte for byte, and an edited
  fingerprint is refused with nothing written.
- **The refusals,** each checking exit 1 and an empty output folder, and all but the
  human-text test the JSON reasons:
  - `invalid_input`: a bad date, a DST gap, an unknown site, no aircraft, an aircraft path,
    an unknown key with its suggestion, a duplicate site, `--design-wind` with its
    suggestion, a negative design wind, and a flag missing its value;
  - `geometry`: a pad beside line 1's corner, and a short leg, from an aircraft lent to
    `profiles` with a 10 s lookahead;
  - `battery`: a launch 60 km out;
  - the human refusal text.
- **An injected exception** exits 2 with the traceback on stderr and writes nothing.
- **What writing these tests found, all fixed:**
  - **The re-run `.plan` differed** (`16` against `16.0`), found here and by the WP-7
    audit at the same time: the canonical site numbers under WP-7.
  - **The KML from flags and from a file differed** when made in one Python process,
    because simplekml numbers elements from a process-wide counter. `write_kml` now
    restarts it (`Kmlable._globalid = 0`), so the KML is a function of the plan alone.
    Separate processes were always identical, and the PNG is deterministic.
- **The test audit (an agent)** made 41 deliberate breaks of the entry point and its
  writers, and 15 survived. Its proposals, all applied, catch every one (42, counting one
  re-targeted break):
  - the `--json` figures are compared with `plan_mission` run on the same settings (margin,
    the transit and grid split, both bearings, the inset, the climb point, every pilot
    note);
  - the one-stamp check gives every `run_stamp()` call a new second, so a writer not handed
    the stamp shows;
  - the zone checks use `Asia/Tokyo`, where the local time and UTC differ by date;
  - a planner refusal reports the settings; a missing mission file is refused; settings
    from another engine version plan, with the note; a refusal never makes `out_dir`;
  - the human `--list-settings` shows each default and range, and the human engine-error
    line is exact;
  - a new test: an engine error while writing (the `.plan` writer meeting an unknown
    keyword after the KML and PNG are written) exits 2 and leaves no files;
  - `test_6`'s failed-write test now covers the `.plan` writer too.

  It found two code gaps, both fixed in WP-8's code above: files left behind by an engine
  error mid-write, and a suggestion pointing at a known flag. 189 tests.

**WP-10, as built (2026-12-09).** The audit and the docs.
- **The suite:** 189 tests, also under `-W error`; pyright 0 over `src`, `tests`,
  `flight_plan_maker.py` and `conftest.py`. The warning gate held: the entry point (with
  `--aircraft blackswift_s3`) exited 0 with nothing on stderr on 2026-01-01, 2026-12-11 and
  2027-02-15, and in `--json` mode.
- **Deliberate breaks:** every package's new test code was audited by an agent breaking the
  code in a scratch copy: 40 breaks for WP-2, 26 for WP-3, 44 for WP-4, the gust path for
  WP-5, 45 for WP-6, 34 for WP-7 and 41 for WP-8 and WP-9. The survivors that matter were
  closed with new or stronger tests. The few left are listed under each package, and no
  plan the engine makes today can tell them from correct code.
- **The S3 baseline, checked once through the entry point.** `main` at `f2dab26` (from
  `git archive`, run in the scratchpad) against F-1 with `--aircraft blackswift_s3`, both
  on 2026-01-01 at 10:00 with the 9 m/s design wind and no forecast:
  - **`.plan`:** 65 items and 34,257 bytes each, with the same header, home, geofence and
    rally points. **One item differs:** WP001, line 1's first turn, moved **1.48 mm**, the
    climb-point fix (the arrival is now measured from the climb point).
  - **KML:** the same line, the one coordinate. **PNG:** byte-identical.
  - **Summary:** the departure bearing 176.33° → 176.08°, the climb point about 3 m
    (36.94300, −122.06495 → 36.94301, −122.06492) and the transit 45,218.87 → 45,218.88 m.
    Everything else matches, apart from the new Settings block, the When line naming the
    zone, and the `SETTINGS ->` path.
  - **Main's run showed the defect WP-7 fixed:** its KML and PNG were stamped `194232` and
    its `.plan` `194233`.
  - No golden file is committed.
- **Docs:** CLAUDE.md, README, the memory notes and the planning artifact, each checked by
  an agent after its update.

**Code touchpoints (checked 2026-11-06):**
- ✅ `flight_plan_maker.py`: `_parse_args` held five flags; `_design_wind_ms` accepted
  `nan` and `inf`; `main` had no error handling, so a `ValueError` reached the user as a
  traceback. WP-8 replaced all three.
- ✅ `sun.resolve_mission_datetime` fell back to the defaults on bad input, silently, and
  read `V2_MISSION_INPUT_TIMEZONE`. It is strict since WP-3. `sun.create_sun_state` still
  defaults to the launch constants, though every caller passes coordinates.
- ✅ `planner`'s module singletons `_BlackSwift_S3`, `_BlackSwift_S3_usable_endurance_m`,
  `_Calypso_payload`, `_Launch_Waypoint`, `_Land_Waypoint` and `_M1_Waypoint` fed only
  `plan_default_mission` and `_build_dated_objects`. WP-6 removed the three waypoints, and
  `_BlackSwift_S3` now comes from `profiles`.
- **The four Terrace Point reach-ins:**
  1. ✅ `_build_dated_objects` built the sun state at `CONST.V1_LAUNCH_POINT_*`; since
     WP-6 it uses the launch site.
  2. ✅ It fetched the weather there too, and the clear-sky stub carried those
     coordinates; since WP-6 both use the launch site.
  3. ✅ `outputs._qgc_home` gave every home `TERRACE_POINT_AMSL_m` (16 m), even a boat
     deck; since WP-7 it is the launch site's elevation.
  4. ✅ `build_candidate_plan` Step 2 floored the climb and the descent at
     `TERRACE_POINT_AMSL_m`; since WP-6 each uses its own pad's elevation.
- ✅ **The transit seed** `2·d(launch, M1)` became `d(launch, centre) + d(centre, land)` in
  WP-4. For the S2, a boat launch landing at Terrace Point seeded 4.0 km where 24.4 km was
  right, and cost a wasted pass.
- ✅ **The two PR #3 bugs** (`claude_prompts/pull_requests.md`), both fixed in WP-4:
  - `_default_climb_waypoint` always sat 600 m from the pad toward WP001, and
    `_apply_entry_pushback` measured the arrival from the pad. A pad within 600 m of line 1
    put the climb point past or beside WP001, the recorded arrival was up to 180° wrong, and
    the orbit overlapped line 1. Measured 2026-11-06: line 1's first turn is 22.3 km from
    Terrace Point and 3.6–4.4 km from boats near M1, so no plan made today is that close.
  - `_check_minimum_legs` walked `plan.waypoints`, so it checked pad→WP001, which isn't
    flown, and never climb point→WP001, which is.
- ✅ `aircraft_math.entry_pushback_m` raises at 180°; the 120° cap has sat in front of it
  since WP-4. A boat 1 km north of M1 arrived at 162.8° and was pushed back 891 m; now
  115.9 m.
- ✅ `geo` raises "usable_distance_m must be positive" on a budget at or below zero, before
  its "too small" raise is reached (worded "too small for a grid of three lines at this
  altitude and inset" since WP-4). Since WP-4 planner refuses that budget
  first, and the "too small" raise is `GridDoesNotFit`.
- ✅ `outputs._output_path` stamped each file with its own `datetime.now()`, so one run's
  files could straddle a second; since WP-7 every writer takes the run's stamp.
- `objects.MissionRequest` stores `require_m1_overflight`, which nothing reads yet (F-4).
  `grid_orientation_deg` went in WP-6. `Waypoint` has no elevation; the sites carry it.
- **PR #3 small items:** the stray `test` line in `constants.py`'s docstring (removed in
  WP-0); the
  re-seed test that proved nothing since K-4 (fixed in WP-4, which counts `fit_passes`); a
  `windGust` in an unknown unit wasn't marked stale (fixed in WP-5).
- `geo` keeps its signature through F-1: it already takes the centre as a parameter and
  never learns where launch is.

**Facts (the user, 2026-11-06):**
- **The Calypso Project holds a sanctuary permit**, which is why a Terrace Point launch is
  possible at all. F-6's zone check passes when the authorization profile says the permit
  is held.
- **Authority.** Operations inside Part 107 fly under Part 107 as normal. Flights beyond it
  fly under a COA, which comes from NOAA and the FAA. Launching from UCSC needs UCSC's own
  separate authorization, which the project holds.

**Still needed (none blocks F-1):** the real numbers for both test airframes, for the
user's own profiles, and the COA's terms for F-6's authorization profile. A hexacopter
can't reach M1 from Terrace Point, so its test plan needs a boat launch.

#### F-2, agreed 2026-12-10
The user asked for F-2 to be built on 2026-12-10, before the test airframes' numbers
arrived. A grilling session the same day (Q1–Q8 below) settled what the 2026-11-06 design
left open, and the user confirmed the result before any code. These sit on top of
"Decided 2026-11-06" (VTOL and hexacopter phases, acceptance radius 0, hand-offs as a
profile field, Strat 1 for banking vehicles only).

1. **Q1, provisional built-ins.** The repo ships two built-in profiles labelled
   PROVISIONAL, so the PX4 branches can be flown and tested before the real numbers arrive.
   The user's real profiles replace them, on the user's machine. A plan made with a
   provisional profile gets a pilot note saying so.
   - `px4_vtol_provisional`: MAVLink 22 (standard VTOL), PX4 (12), flying the retired S2's
     PX4-SITL-flown numbers, the ones the rollout constants were calibrated on: 90 min,
     18 m/s cruise, 12 m/s stall, 15 m/s wind rating, climb 3.35 and descent 1.80 m/s,
     57 m turn radius, 10 s turn penalty. Transition 10 m, takeoff transition distance
     300 m, climb orbit 80 m (PX4's `NAV_LOITER_RAD` default), hover 5 m/s
     (`MPC_XY_CRUISE` default), no hand-offs.
   - `px4_hexacopter_provisional`: MAVLink 13, PX4 (12), PX4 defaults where they exist:
     30 min, 10 m/s cruise and hover, 10 m/s wind rating, climb 3 m/s
     (`MPC_Z_V_AUTO_UP`), descent 1.5 m/s (`MPC_Z_V_AUTO_DN`), horizontal acceleration
     3 m/s² (`MPC_ACC_HOR`), no hand-offs.
   - Both carry the Calypso payload (48° and 36.8° FOV, 30° off-nadir, along-track).
2. **Q2, the aircraft file.** One aircraft per file, a flat JSON object. The built-ins are
   files in `profiles/aircraft/<name>.json`, read by the same loader as a user's file, and
   `--aircraft` takes a built-in name or a path. The `BLACKSWIFT_S3_*` numbers move into
   `blackswift_s3.json` and the constants retire, their provenance kept in the file's
   `notes` and here. Keys are required per vehicle class, unknown keys are refused, and
   every problem is collected into one refusal. Numbers are canonicalised before hashing,
   so `21` and `21.0` fingerprint alike. The profile carries the payload (sensor name, both
   FOVs, mounting, off-nadir) and the operator hand-off count.
3. **Q3, the QGC block (the user's permission, 2026-12-10).** Claude may add
   `MAV_CMD_NAV_LOITER_TO_ALT` (31) and `MAV_CMD_DO_CHANGE_SPEED` (178), with their param
   constants, to the QGC block, and sets `ACCEPTANCE_RADIUS_m` to 0 (Q23 of 2026-11-06).
4. **Q4, the climb orbit.** Its centre sits max(r + 100 m, transition distance + r) from
   the pad on the departure bearing, so a VTOL finishes its transition at or before the
   orbit's near edge and then joins it. The S3's centre moves from 600 m to 800 m. The
   "orbit holds line 1's first turn" refusal uses the orbit's far edge (centre + r).
5. **Q5, the orbit and the standoff.** The user's condition on Q4, that the orbit mustn't
   break "the minimum distance rule", means the 0.25 nmi standoff. F-2 has no shoreline or
   NROZ data, so it can't check it; the maps step's standoff check (M-3/M-4) covers the
   climb orbit along with everything else flown.
6. **Q6, the low waypoint.** For both classes it sits 10 m (`TRANSITION_REL_m`) above the
   land site. A VTOL's is the profile's transition distance (300 m) out on the approach,
   mirroring the takeoff item; a hexacopter's is directly over the land point. A
   top-of-descent waypoint, at cruise altitude, sits one descent distance (descent time at
   cruise speed) before it. When the approach is too short there's no top-of-descent
   waypoint, and K-4's overrun is charged as before.
7. **Q7, the hexacopter's corners: a full stop, for now.** The inset is V²/2a (16.7 m at
   10 m/s and 3 m/s²), and each corner costs V/a, two corners per line change.
   ⚠️ **Open item (the user):** check the corner behaviour in the simulator with a plan.
8. **Q8, `plan.flown_path`.** F-2 builds the route as flown in 3D: (lon, lat, AMSL)
   points through the vertical climbs, the orbit as a helix and the descent ramp. It's
   data, and it's tested. The maps step (M-0) draws it.

**Still owed by the user:** QGC round trips on both test aircraft (Claude can't run QGC),
and the real airframe numbers.

#### F-2, as built (2026-12-10)
Claude built F-2 on 2026-12-10, after the grilling above, with the tests written before the
suite was run: two forks rebased and extended Tiers 0–2 and 3–4, and Claude did Tier 5.
- **The profiles (`profiles.py`, `profiles/aircraft/`).** The three built-ins are JSON files
  whose stems are their names. `BUILT_IN_AIRCRAFT` maps each name to its parsed file (a
  built-in that doesn't parse is an engine bug and raises at import). `load_aircraft(ref)`
  takes a built-in's name or a path (anything with `/`, `\` or ending `.json`), taken from
  the working directory, and returns `LoadedAircraft(vehicle, record, payload,
  provisional)`.
  - **The checks** collect every problem into one `PlanRefused` (`invalid_input`, setting
    `aircraft`, detail `{"given": ref}`):
    - keys per class: common keys plus fixed wing (turn radius, turn penalty, stall speed,
      climb-orbit radius), VTOL (those, plus hover speed, transition height and takeoff
      transition distance) or multirotor (hover speed and horizontal acceleration); a key
      outside the class's set is refused, and so is a missing one;
    - MAVLink vehicle and firmware types from `objects`' valid sets, each number's sign,
      stall below cruise, hand-offs a whole number ≥ 0, `provisional` a bool and `notes` text
      or a list of text;
    - the payload: its five keys, FOVs between 0 and 180°, off-nadir from 0 up to 90°, and
      the along-track mount, the only one `geo` is written for;
    - an unreadable file, invalid JSON, a repeated key or non-UTF-8 text.
  - `fingerprint` hashes the canonical JSON, every whole number as an integer, so `21.0`
    and `21` match (decision 2). Every built-in's fingerprint changed from F-1's, so an F-1
    resolved-settings file's re-run is refused for its aircraft.
- **`objects.py`.** `Vehicle` takes `takeoff_transition_distance_m` (a VTOL's only, ≥ 0),
  `climb_orbit_radius_m` (never a multirotor's, > 0), `horizontal_acceleration_ms2` (a
  multirotor's, required, > 0) and `operator_handoffs` (an int ≥ 0), each with a getter, plus
  `is_multirotor`. `CandidatePlan` gains `grid_waypoints`, `takeoff_waypoint`,
  `top_of_descent_waypoint`, `low_waypoint`, `flown_path` and `aircraft_provisional`.
  `plan.waypoints` is now every positional mission item in flight order: [takeoff point,
  climb point (an orbiting vehicle's), grid…, top of descent (if any), low waypoint (a VTOL's
  or multirotor's), land].
- **`aircraft_math.py`.** `multirotor_inset_m` (V²/2a), `multirotor_corner_penalty_s` (V/a)
  and `line_change_penalty_s` (2V/a for a multirotor, else the turn penalty), which
  `route_duration_min` now uses. `descent_overrun_min` takes `vertical_m`, the part no
  approach holds, always charged.
- **`planner.py`.**
  - The payload is the profile's (`_payload_sensor`, the overlaps still constants until F-3).
  - The inset is a multirotor's V²/2a, or the rollout inset as before.
  - The orbit's centre comes from `_climb_orbit_centre_distance_m`, and the refusal fires
    inside the centre plus r: 1,300 m for the S3, 460 m for the PX4 VTOL.
  - A multirotor has no climb point, no Strat 1 (its arrival angle is still reported) and no
    cap note; it departs straight for line 1.
  - `_takeoff_waypoint`, `_homeward_waypoints` and `_flown_path` place the phases.
  - The return transit is summed along the homeward waypoints, and the approach bearing is
    measured into the land point from the last waypoint not over it (`_approach_origin`).
  - The descent is checked against the leg to the low waypoint.
  - The capture-distance check walks every mission waypoint but the pad.
  - `plan_mission` passes the provisional profile's name for its note.
- **`outputs.py`.** `_plan_items` writes the loiter (31) and a multirotor's speed item (178),
  and sets the takeoff altitude per class. The QGC command table gained both. The KMZ
  treats the loiter as a placemark, and the speed item writes nothing.
- **`constants.py`.** Retired: the `BLACKSWIFT_S3_*` block, `BLACKSWIFT_FMS_LOOKAHEAD_s`,
  `CLIMB_ORBIT_RADIUS_m`, the payload's FOV, off-nadir, name and mounting constants
  (`V2_SENSOR_MOUNTING`). New:
  - `PX4_FIRMWARE_TYPE` and `FLOWN_PATH_ORBIT_STEP_deg` (10°);
  - the two actions (`top_of_descent`, `low_approach`) and the notes
    `PILOT_NOTE_PROVISIONAL_AIRCRAFT` and `PILOT_NOTE_TRIG_MODE`;
  - `PILOT_NOTE_HANDOFF` takes the count;
  - in the QGC block, with the user's permission (Q3): `_QGC_CMD_NAV_LOITER_TO_ALT`,
    `_QGC_CMD_DO_CHANGE_SPEED`, the loiter and speed params, and `ACCEPTANCE_RADIUS_m` = 0.
- **The entry point.** The summary gains an `Aircraft:` line (name, MAVLink class and type,
  marked PROVISIONAL when the name doesn't already say so), and the climb-orbit line reads
  "none: it climbs vertically over the pad" for a multirotor. `--json`'s `plan` gains
  `aircraft` (`name`, `vehicle_type`, `provisional`), and its `climb_orbit` is `null` for a
  multirotor. The `aircraft` setting's hint names all three built-ins.
- **Measured (2026-12-10, 2026-01-01 10:00, 9 m/s design wind, no forecast):**

  | Plan | Lines | Duration / margin (min) | Other |
  |---|---|---|---|
  | S3 from Terrace Point | 9 | 74.3 / 15.7 | flight 87,460 m (grid 42,242, transit 45,219), departure 176.08°, approach 343.24° (from the low waypoint), climb centre 800 m out (600 before F-2), 68 `.plan` items, 35,806 bytes; the duration, margin, flight and departure match F-1's |
  | PX4 VTOL from Terrace Point | 7 | 70.2 / 19.8 | inset 470.62 m, lead-in 83.36 m at 117.56°, centre 380 m, 54 items: the S2's numbers flown by PX4, the S2-era 7 lines and inset |
  | PX4 hexacopter from the boat (`36.768,-122.02,2`) | 3 | 21.6 / 8.4 | inset 16.67 m, no pushback, arrival 78.6°, descent overrun 3.03 min, 25 items |
  | PX4 hexacopter from Terrace Point | — | refused (`battery`) | 46,818 m needed of 15,300 m usable |
  | S3 from the boat (16 m deck) | 13 | 75.3 / 14.7 | no top of descent (the approach is too short), overrun 2.49 min (2.26 at F-1's WP-4, when the approach ran to the pad), 95 items |
  | PX4 VTOL from the boat (2 m deck) | 11 | 65.4 / 24.6 | 2 fit passes |

- **Found and fixed while building:**
  - **A top of descent the S3 would skip** (found by the Tier 3–4 fork). It sits one
    descent distance before the low waypoint, and with a very fast descent (100 m/s) that is
    ~123 m, inside the S3's 126 m capture distance, so the leg check refused a flyable plan.
    `_homeward_waypoints` now leaves the top of descent out when either of its legs is
    shorter than the capture distance, and the descent starts at the last grid waypoint
    instead. Pinned by `test_a_top_of_descent_the_vehicle_would_skip_is_left_out`.
  - **The summary's aircraft line** said "PROVISIONAL" twice for a profile whose name already
    says it.
- **The review output (2026-12-10):** a plan for each aircraft, through the entry point, in
  `CALYPSO_OUTPUT/F2_review/` (git-ignored), and `F2 flown paths 3D preview.kml`, the three
  plans' `flown_path` drawn at true altitude by a throwaway scratchpad script. That KML is
  **not engine output**: drawing the flown path is M-0's job.
- **Tests:** 249 (198 before F-2), also under `-W error`; pyright 0 over `src`, `tests`,
  `flight_plan_maker.py` and `conftest.py`. The warning gate held: the entry point exited 0
  with nothing on stderr for the S3 on 2026-01-01, 2026-12-11 and 2027-02-15 and in
  `--json`, for `px4_vtol_provisional` (also on 2026-12-11 with `--json`), and for the boat
  hexacopter. Per file: `test_0` 18, `test_1_datetime_and_sun` 11, `test_1_profiles` 18,
  `test_1_settings` 14, `test_2` 33, `test_3` 14, `test_4` 30, `test_5_classification` 10,
  `test_5_phases` 28, `test_6` 55, `test_7` 18.
- **The test audit (an agent, 2026-12-10)** made 110 deliberate breaks of F-2's code in a
  scratch copy, and 94 were caught. Its verified tests for 14 of the 16 survivors were added
  (235 → 249): the VTOL refusal for a last line inside its 300 m transition distance; the
  helix's direction, entry edge and tangent exit; a short return's vertical drop at the low
  waypoint; the level run from the low waypoint to the land point; a hexacopter's approach
  bearing; Strat 1 never moving a multirotor's line 1 (defensive: a multirotor's turn radius
  is 0 from its profile); the hand-off note's count; the first pass's reserve for a
  multirotor's vertical landing; the plan flying its profile's payload; a user's provisional
  profile marked in the summary and `--json`; and the summary's "climbs vertically" line.
  The two survivors left can't be told from correct code (the homeward waypoints lie on the
  straight line to the land point, and `descent_overrun_min`'s guard repeats one inside
  `descent_duration_min`). It found no source defect.
- **Left open:**
  - the hexacopter's corners, checked in the simulator with a plan (the user, Q7);
  - QGC round trips on both test aircraft (the user's);
  - the real airframe numbers, to replace the provisional profiles;
  - a check for a climb point the request gives (still F-3's, as since WP-4);
  - a fixed wing still has no top of descent or low waypoint (no fixed wing is in the test);
  - the vertical seconds of a VTOL's takeoff to and landing from its transition height are
    not budgeted (a multirotor's last 10 m are);
  - `flown_path`'s approximations: the orbit's distance isn't in the budget (K-4's rule), the
    exit from the orbit is drawn as the tangent toward line 1, and an overrun is drawn as a
    vertical drop at the low waypoint;
  - the 0.25 nmi standoff on the climb orbit (Q5), for the maps step.

#### New requirements (the user's organization, 2026-12-09) — designed 2026-12-09, not built
The user's organization added three requirements on 2026-12-09:
1. **Permission-only areas on the maps.** Every plan shows the areas that are illegal to
   fly without permission, on top of everything it shows today: restricted areas, NOAA NROZ
   areas, California State Parks areas, and any other airspace that needs permission. They
   are shown by default, whether or not the user holds the permission.
2. **A 0.25 nmi standoff.** First given as "stay .25 nautical miles from the shore and
   islands … the closest a generated plan can get to land is .25 nautical miles". **The
   exact rule (the user, 2026-12-09, later the same day), which supersedes that wording:**
   "Within an NROZ, MBNMS rules state that flights will not be operated within 0.25
   nautical miles of large off-shore rocks and islands that are exposed above mean high
   tide." Read literally, it applies only inside an NROZ, and only to large offshore rocks
   and islands; the mainland shore is not named. **Answered 2026-12-09: "large" (Q15) =
   any rock/island that still visibly pokes out of the water at average high-tide; the
   mainland shore inside an NROZ does get the standoff (Q18, the distance-from-wildlife
   requirement); and "within an NROZ" (Q19) = the airspace below 1,000 ft within the
   zone's physical bounds while under 1,000 ft AGL.** No public source for it was found on
   2026-12-09 (NOAA's pages state the zones' 1,000 ft rule only), so cite it once the user
   has the document; it may be an MBNMS permit condition.
3. **A geofence around the survey area** of every plan.

F-1 came first, at the user's request. The user then settled the design in a grilling
session on 2026-12-09 (questions Q1–Q17 below). The terms are in [`GLOSSARY.md`](GLOSSARY.md):
pad leg, standoff, geofence, permission-only area, Restricted Area, NROZ, controlled
airspace. What has to be built, and in what order against F-2 to F-7, is the council's
consensus in [What the maps need](#what-the-maps-need-council-consensus-2026-12-09).

**Decided (the user, 2026-12-09):**
- **Q1, outputs.** The KML and the PNG both draw the layers, the geofence and the standoff
  line. In the KML each layer is its own toggleable folder. The user reviews every plan as
  KML in Google Earth, and the organization asked for the PNG.
- **Q2, the standoff's scope.** The grid, the transit to and from the grid, the climb orbit
  and the approach keep 463 m. Takeoff, landing and the **pad legs** (the short flights
  between the pad and the start or end of the transit) are exempt, because the aircraft has
  to get out past 0.25 nmi first. ⚠️ **Decided against the first wording.** Under the exact
  rule (requirement 2) the standoff is kept inside NROZs, from large offshore rocks and
  islands. Q18 is answered (2026-12-09): the mainland **is** included, so today's default
  climb orbit, which comes within ~100 m of Terrace Point's shore, must move out (centre
  about 1 km offshore), and the pad-leg exemption matters mainly for a pad on an island.
- **Q3, the geofence's job.** It is written into the `.plan`'s `geoFence` section, which
  QGC uploads and PX4 enforces, and drawn on the maps. (BlackSwift's S3 doesn't fly
  `.plan` files.)
- **Q4, the layers.** FAA Restricted Areas, the NROZs and California State Parks (the
  organization's three), plus **controlled airspace**: Class B, C, D and surface Class E,
  where flight needs ATC authorization, with the FAA's UAS Facility Map ceilings. Not TFRs,
  and not National Parks or wildlife refuges.
- **Q5, the geofence's extent.** It hugs everything flown: the pads, the climb orbit, a
  corridor along the transit, and the grid. Not one big hull, which would take in miles of
  coast, and not the grid alone, which PX4 would count as breached at takeoff.
- **Q6, a standoff breach.** The engine places its own default climb orbit outside the
  standoff. A grid, a transit or a given climb point that breaks it refuses the plan,
  naming where and by how much. Reshaping (trimming the grid, routing around headlands) is
  not wanted. (Q18 answered: the mainland is included, so the default-orbit move applies.)
- **Q7, altitude in the KML.** Each area is a translucent 3D volume from its floor to its
  ceiling, so Google Earth shows the route passing over an NROZ at 2,000 ft and through
  Monterey's Class C shelf. The PNG is flat, with the limits in labels.
- **Q8, entering an area.** When the route passes through a permission-only area, a pilot
  note names the area and the altitude, in the summary and `--json`. Nothing is refused for
  it until F-6's authorization check. Every Terrace Point plan climbs below 1,000 ft inside
  NROZ Zone 1.
- **Q9, the geofence margin.** One fixed margin, **250 m**, for every aircraft. (Claude
  recommended a margin derived from each aircraft's ground turn radius; the user chose the
  constant. It covers the S3 up to its wind rating: 228 m at 15 m/s.)
- **Q10, the standoff distance.** A fixed constant, 463 m, like the glint target: nobody
  can switch the organization's rule off from the CLI. It can move into F-6's authorization
  profile if another organization's rule differs.
- **Q11, the standoff line.** Drawn on the maps, dashed, 463 m around whatever the
  standoff is kept from (Q15 and Q18 answered: offshore rocks and islands that still
  visibly poke out of the water at average high-tide, and the mainland shore, inside the
  NROZs), in its own KML folder.
- **Q12, the refusal's rule.** `legality`, with the check named in the detail
  (`standoff`). No new rule: the four-rule contract stands.
- **Q13, where the public layers come from.** A **bundled Monterey Bay snapshot**,
  committed: the FAA layers and NOAA's CUSP shoreline clipped and simplified to the bay's
  box, each stamped with its edition date, plus a script that refreshes them each 56-day
  FAA cycle. Runs stay offline and reproducible. Outside the snapshot's box, a pilot note
  says the layers and the standoff went unchecked (Step F's "no data, say so" rule).
- **Q14, the NROZ polygons (decided later on 2026-12-09).** The NROZs come from
  **`Regulated zones.kmz`** (repo root, untracked), "the actual NROZ file we are to use"
  (the user). Its zones are labelled "Based on https://montereybay.noaa.gov/intro/mp/regs.html#appendixB
  - APPROXIMATE", so the maps carry that label. What it holds (read 2026-12-09):
  - Three valid, closed polygons, ~2.3 KB in all, flat (clamped to the ground; the floor
    and ceiling come from the rule, surface to 1,000 ft AGL), plus a "Monterey Airport"
    polygon.
  - ⚠️ **Its numbering differs from the regulation's.** 15 CFR 922 Appendix B numbers the
    zones (1) Point Santa Cruz to Pescadero, (2) Carmel River to Cambria, (3) the 5 nmi arc
    at Moss Landing and (4) Elkhorn Slough. The file's names map as follows:

    | The file's name | Appendix B zone | Points | Area |
    |---|---|---|---|
    | "Regulated zone 1" | Zone 3, the Moss Landing arc (all within 4.77 nmi of the pier end, inside the regulation's 5 nmi) | 39 | 81.5 km² |
    | "Regulated zone 2" | Zone 1, Point Santa Cruz to Pescadero | 23 | 181.5 km² |
    | "Regulated zone 3" | Zone 2, Carmel River to Cambria | 51 | 720.0 km² |
    | none | **Zone 4, Elkhorn Slough, is missing** (a point east of the Highway 1 bridge is 2.9 km from every polygon) | — | — |

    These docs use Appendix B's numbers. Name a zone by its Appendix B number and place,
    never by the file's own name.
  - **Where things fall** (measured 2026-12-09):
    - Terrace Point's pad is 1 m outside the Santa Cruz zone's edge (the edge runs along
      the shore).
    - Today's default climb orbit (500 m around 36.94301 N, 122.06492 W) lies **wholly
      inside** the Santa Cruz zone, so every Terrace Point plan climbs below 1,000 ft
      inside an NROZ (Q8's note).
    - M1 (the engine's, and the KMZ's) and the test boat 2 km north of M1 are outside every
      zone, 13.4 km and 12.8 km from the Moss Landing zone.
  - **"Monterey Airport"** is a Class C polygon described "Class C: Must notify ATC when
    operating in this area". It is not an NROZ, so it is not used:
    - Its 262.8 km² is roughly the 5 nm core, and M1 is 16.8 km from it, while the FAA's
      Class C shelf (1,500–4,200 ft) reaches the bay 2.98 nm (5.5 km) from M1.
    - Controlled airspace comes from the FAA snapshot (Q13).
    - Under Part 107, Class C needs ATC authorization (LAANC), not notice.
  - **The repo is public:** the user decided (2026-12-10) to commit this file — it was
    made from the public regulation, and it is a colleague's work made with that in mind.
  - **`uavPlanning.kmz`** (also untracked) was a colleague's mistake: "CANON study regions"
    (the Dorado diamond, Canyon Head, Bloom area and Upwelling shadow polygons; the MBARI,
    C1, M1 and M2 moorings; State Beach points; Terrace Point; Davenport Landing). It is not
    used as NROZ data. Its M1 (36.7500 N, 122.0000 W) is about 1.78 km from the engine's
    (36.750 N, 122.020 W); **the user decided (2026-12-10, council decision 6) that M1
    takes MBARI's numbers — 36.7500 N, 122.0000 W — retiring `CONST.M1_MOORING_LAT`/`_LONG`**
    so M1 has one source. One of its polygons credits MBARI, so it is git-ignored and stays
    out of the public repo; its points may go into the user's own site files.
- **Q16, Warning Areas.** Not shown: the maps show permission-only areas only.
- **Q17, State Parks.** **Fetched at plan time** from California State Parks' own service,
  drawn with CSP's attribution, and never committed, because CSP's licence ("all rights
  reserved; may not be altered") leaves a committed copy in doubt. Offline, a pilot note
  says State Parks weren't drawn.

**Answered 2026-12-09:**
- **Q15, rocks.** A large offshore rock counts as any rock/island that still visibly pokes out of the water at average high-tide. The size threshold is visibility above mean high tide, not a dimensional cutoff.
- **Q18, the mainland.** The mainland does get the 0.25 nmi standoff because of distance from wildlife requirements. The standoff applies inside NROZs to the mainland shore as well as to large offshore rocks/islands.
- **Q19, "within an NROZ".** Both — the standoff applies in the airspace below 1,000 feet and within the physical bounds of the NROZ (i.e., while under 1,000 ft AGL).
- **Q20, Elkhorn Slough.** Leave it out. `Regulated zones.kmz` has no Zone 4; it will not be added from the regulation text. No plan today goes near it.

**The council's eight decisions were also answered 2026-12-10** — see "Decisions the
council raised for the user" under [What the maps need](#what-the-maps-need-council-consensus-2026-12-09):
the fence hole is one exterior ring; the QGC fence constant's change is permitted;
a re-run on a different snapshot edition **refuses** (the old plan may be illegal on the
new geometry, and the refusal tells the pilot why); the Q7 refinements are confirmed;
the test sites are Terrace Point and Sandholdt Beach, Moss Landing (ceiling 400 ft AGL
under Part 107, floor 60 m over land and water); M1 takes MBARI's KMZ coordinates;
`Regulated zones.kmz` is committed and `uavPlanning.kmz` git-ignored; the snapshot lives
in a folder beside `src/` (the empty `data/` scaffold was deleted).

**Facts found for the design (2026-12-09, primary sources and live queries; box
36.4–37.1 N, 122.6–121.7 W):**
- **PX4's geofence** (v1.15.4, v1.16.2 and v1.17.0 source):
  - Several inclusion polygons are ANDed (`geofence.cpp`, `checksPass &=`): the vehicle
    must be inside **every** one. So Q5's fence must be **one polygon**.
  - A polygon that doesn't contain home is dropped ("Geofence invalid, doesn't contain Home
    position").
  - At most **64 fence items**, counting every vertex, circle and the return point
    (`DM_KEY_FENCE_POINTS_MAX`), so the polygon has at most ~63 vertices.
  - `GF_ACTION` defaults to 2, Hold (0 none, 1 warning, 3 Return, 4 Terminate, 5 Land).
  - A loaded fence blocks arming outside it, and fails a mission upload if any waypoint is
    outside it.
  - `MAV_CMD_DO_FENCE_ENABLE` (207) isn't supported in missions. Polygon floors and
    ceilings come only from an SD-card file, never from the `.plan`; `GF_MAX_VER_DIST` is
    measured from home.
- **QGC's `geoFence` format** (v5.1.5 source): `{"version": 2, "polygons": [{"version": 1,
  "inclusion": true, "polygon": [[lat, lon], ...]}], "circles": [], "breachReturn": ...}`
  (`breachReturn` optional). The online docs say polygon version 2; the source writes and
  accepts 1. Winding isn't enforced on load.
- **FAA layers** (ArcGIS FeatureServers under `services6.arcgis.com/ssFJjBXIUyZDrSYZ`, no
  key, bounding-box queries, a US government work, 56-day cycle):
  - `Special_Use_Airspace`: in the box only Warning Areas W-285A/B/C (Q16: not shown). No
    Restricted, Prohibited, MOA or Alert Area; the nearest are R-2531 and Hunter Liggett.
  - `Class_Airspace`: **Monterey (MRY) Class C** in three pieces (surface–4,200 ft MSL;
    a 1,500–4,200 ft shelf reaching the bay, 2.98 nm from M1; a 2,500–4,200 ft shelf),
    MRY's surface E2 and E3, and Salinas's Class D (surface–2,500 ft) just east of the box.
    Watsonville and Marina have no Class D or surface E. Terrace Point lies in Santa Cruz's
    E5 (700 ft AGL), M1 under Monterey's E5 (1,200 ft AGL): Class E above the surface needs
    no authorization. The B, C, D and E2–E4 pieces are ~11 KB once simplified. E5/E6 floors
    are AGL; the −9998 upper value on Class E is undocumented.
  - `FAA_UAS_FacilityMap_Data`: 446 cells in the box (440 MRY, 6 Salinas), ceilings 0–400
    ft **AGL**, ~188 KB. None near M1, Terrace Point or the transit.
- **The NROZs** (15 CFR 922.132(a)(6) and Appendix B to subpart M; eCFR text unchanged
  since 2024 apart from capitals):
  - The floor is **1,000 ft above ground level**, not MSL (the rule and NOAA's pages).
  - **No GIS is published:** NOAA offers a JPG and a chart-excerpt PDF
    (`sanctuaries.noaa.gov/flight/mb_chart.pdf`); its GIS page has the sanctuary boundary
    only.
  - Zone 1: MHW to 3 nmi offshore, between a 220° true line from Point Santa Cruz and a
    240° line from 2.0 nmi north of Pescadero Point. It covers Terrace Point's shore.
  - Zone 2: MHW to 3 nmi, from a 270° line off the Carmel River mouth south to 35.55488 N.
  - Zone 3: within a 5 nmi seaward arc of 36.80129 N, 121.79034 W (the Moss Landing pier
    end). Fully specified. M1 is 6.5 nmi outside it.
  - Zone 4: Elkhorn Slough east of the Highway 1 bridge.
  - Zones 1 and 2 give no coordinates for their named points, nor how "3 nmi offshore" is
    measured. Q14 settled the source: `Regulated zones.kmz` (above), labelled approximate.
- **California State Parks** (`services2.arcgis.com/AhxrK3F6WM8ECvDi/.../ParkBoundaries`,
  no key, bounding-box queries, monthly):
  - Licence: "all rights reserved … may not be sold or altered … must be attributed to
    CSP … free … for personal or public sector use; commercial uses … approved by CSP in
    advance (geodata@parks.ca.gov)". data.gov reportedly tags it CC-BY, a conflict nobody
    has resolved. A simplified layer, "not for legal boundary determination".
  - 51 features in the box (2.85 MB; Wilder Ranch alone has 47k vertices). Natural Bridges
    State Beach is 565 m from Terrace Point, which is in no unit.
  - 14 CCR §4351 (no landing or hovering in natural preserves; no flight under 2,000 ft
    AGL in wilderness), §4304 (no takeoff or landing in a unit unless designated). The
    Santa Cruz District's Posted Order 715-001-22 (2022) closes its units to UAS launch,
    landing and operation, except permitted research.
- **Shoreline:** under the exact rule it supplies the large offshore rocks and islands
  (its closed rings), and still the coastline the PNG draws. NOAA **CUSP** (public domain,
  3.14 m accuracy on most mean-high-water lines, 2010 lidar): 5,262 lines and 4,583 closed rings (rocks) in the box, 10.9 MB as
  GeoJSON, from 5° tiles with no area query. OSM's coastline is ODbL: committing an extract
  would make the repo carry ODbL obligations, so it was not chosen. Seal Rock off
  Lighthouse Point is in neither as a polygon (it is ~75 m from the mainland, inside the
  standoff anyway).
- **A lead, not verified:** the California Coastal National Monument (BLM) covers
  California's offshore rocks and islands, and a 2026-12-09 search reported drone limits
  near them. It may be another permission-only area, or the origin of the rocks rule.
- **KML** has no volume type. A floor-to-ceiling block is built from Polygon faces (top,
  bottom and one wall per edge) in a MultiGeometry; `extrude` only draws walls down to the
  ground. `absolute` altitude is metres above the EGM96 geoid (MSL); AGL limits suit
  `relativeToGround`.

#### What the maps need (council consensus, 2026-12-09)
The user asked how much of the rest of Step F has to be built before the maps (route,
geofence, NROZs and the other permission-only areas, viewable in Google Earth) are
properly built. Three council members worked independently on the code and these docs:
**architecture**, **operator and Google Earth reviewer**, and **risk**. The risk and
operator members worked from the standoff's first wording ("from the shore and islands");
the architecture member's addendum covers the exact rule. Where a reading of the rule
changes the answer, it says so. Nothing here is built or decided by the user beyond
Q1–Q17.

**Today's maps can't carry the layers as they are** (all three, measured on the default
plan):
- The KML draws the route at 0 m `relativeToGround`, because `_segment_builder` keeps only
  (lon, lat) (`outputs.py:78`). Under 3D volumes it would look as if every transit flies
  inside NROZ Zone 1 and under Monterey's Class C shelf.
- The climb orbit isn't drawn at all; it is a plan field, not a waypoint. The pad→WP001
  line is not flown, and WP000 sits at 609.6 m over the pad.
- There are no folders or labels: 19 anonymous lines, an unlabelled description, and no
  pilot notes.
- The PNG has no coastline. Its aspect is fixed at `CONST.M1_MOORING_LAT`
  (`outputs.py:427`), and the boat plan's x axis prints offsets.
- The `.plan`'s `geoFence` is empty.
- Both maps draw `plan.waypoints`, a route neither PX4 test aircraft will fly.

**Step by step:**

| Step | For building the maps | For the first test flight's map | Agreement |
|---|---|---|---|
| F-2 | **Partly: its route-geometry slice ("F-2a").** The per-class flown path and phase items (VTOL takeoff item 300 m out at the transition height, loiter-to-altitude at the climb point, top-of-descent and low waypoints; the hexacopter's vertical climb and descent), a `flown_path` the maps and the fence draw from, and the orbit radius from the profile, with provisional profiles. Without it the 3D route is invented and the fence misses F-2's takeoff item (300 m out, beyond the 250 m margin), so PX4 refuses the upload. | **Required in full:** on 2026-12-09 `--aircraft` accepted only `blackswift_s3`, so no map of either test aircraft existed (history: F-2 built the PX4 profiles, provisional, on 2026-12-10). The real airframe numbers and the vehicles' PX4 parameters (`NAV_LOITER_RAD`, `VT_B_DEC_MSS`, `MPC_XY_CRUISE`, `MPC_ACC_HOR`, `GF_ACTION`, `GF_MAX_VER_DIST`) set the route. | Unanimous on F-2a first |
| F-3 | **Partly, depending on Q18:** the climb point and orbit radius. Under a mainland reading the default Terrace Point orbit (~100 m from shore) breaks the standoff, so the orbit placement, F-3's `climb_point` and `climb_orbit_radius_m` and F-2's profile radius all edit `_default_climb_waypoint` and `_check_climb_orbit_clears_line_one` (`planner.py:398-446`) and should be built once, together. Under the literal reading they reduce to routing the radius through one variable. | The operator adds `altitude_m` (a Part 107 test at or below 400 ft changes the grid and puts the Terrace Point transit inside Zone 1's 1,000 ft floor) and `battery_reserve_pct` (a conservative first flight). | Split, per Q18 |
| F-4 | **Not required.** The fence and standoff use the grid's geometry, not its line count. But the "outside the snapshot's box" note is needed now, because F-1 already allows any centre and launch. | The operator wants a requested box or line count, so the first test grid is small, not a battery-filling 13 lines. | 2 of 3 |
| F-5 | **Not required.** The maps follow whatever orientation it gives. | Not required. | Unanimous |
| F-6 | **Not required, and it should come after the maps,** reusing their area model and validator; built first, it would grow its own airspace path. Under the literal rule the standoff is an NROZ rule, perhaps a permit condition, so its long-term home may be F-6's authorization profile rather than Q10's constant. | Not required: the layers show regardless of permission, and Q8 notes crossings. | Unanimous |
| F-7 | **Partly:** a QGC round trip of a plan carrying a fence, and a PX4 SITL upload and arm inside it, are the only proof PX4 accepts the fence. The rest audits as usual. | Required, on both aircraft, plus a by-eye check of the KML against QGC's plan view. | Unanimous |

**The new work, outside F: a maps step (working name F-M).** Most of the work is new:
- a leaf;
- metric geometry;
- the validator's first code;
- the writers;
- the data and its refresh script;
- the tests.

**No new runtime dependency is needed:** shapely 2.1.2 and pyproj 3.7.2 are pinned and
already used by `geo.py`. A shapefile reader for CUSP, if needed, stays a vetted
script-only dependency.

| WP | Builds | Needs | Waits on |
|---|---|---|---|
| M-0 | **The maps' backbone, with no new data.** The route drawn from the plan's flown path at true altitudes (`absolute`, MSL, as the `.plan`'s frame 0), with the climb orbit as a ring or helix. KML folders, each waypoint labelled with its QGC item number, a labelled description, and the pilot notes in the KML balloon and on the PNG. PNG fixes: aspect from the plan's own latitude, plain longitude ticks, a scale bar, a readable title. | — | — |
| F-2a | ✅ **Built with F-2, 2026-12-10.** Per-class flown geometry and phase items, and `plan.flown_path`, split from `waypoints`, which stays the source of the mission items. Provisional PX4 VTOL and hexacopter profiles, labelled PROVISIONAL; the orbit radius from the profile. | M-0 | Not the real numbers |
| M-1 | **The contract.** A read-only `PermissionArea`: kind, the permission it needs, floor and ceiling each with its datum (MSL, AGL or surface), polygon, source and edition. Plan fields: `flown_path`, `geofence`, `map_layers` and the standoff result. Constants `STANDOFF_m` = 463 and `GEOFENCE_MARGIN_m` = 250, and the note templates. The `.plan`'s fence comes from the QGC constant `_QGC_GEOFENCE` (`constants.py:537-542`); the user granted permission to change it and to add QGC's polygon version 1, 2026-12-10). | — | — |
| M-2 | **The data and `src/layers.py`,** a leaf importing `constants`, `objects`, shapely and requests. A bundled snapshot beside `src/` with an `editions.json` (dates, sources, box, sha256): FAA Class B, C, D and E2–E4, the UAS Facility Map cells, the NROZs from `Regulated zones.kmz` (Q14), and CUSP-derived polygons. The refresh script (`scripts/`, never imported) queries, clips, simplifies and stamps editions, commits only small precomputed results (not CUSP's 10.9 MB), and refreshes only on a content change. Staleness is judged against the flight date, not the run date. The outside-the-box note. State Parks fetched live with a `None` fallback, like `weather.py`. | M-1 | — (Q15, Q18, Q20 answered) |
| M-3 | **Geometry and the validator.** Metric helpers in `geo` (a local azimuthal-equidistant projection; buffers and distances in metres, never degrees). The fence builder: the union of the pads, orbit, transit corridors and grid buffered by 250 m, simplified outward only, written as one exterior ring of at most 63 vertices counting the breach-return point, then re-checked for home and every item. `validator.py`'s first code: `standoff_breaches(flown_parts, scope, targets, distance_m)`, with the scope (NROZs or the whole box) and the targets (large rocks and islands, with or without the mainland) as data, so Q18 never changes its code; and the area-crossing report against each area's floor, ceiling and datum. The validator re-derives its answers; it never reads back what planner stored. | M-1 | — |
| M-4 | **planner's wiring.** The standoff check (refusing at once, rule `legality`), the fence, the crossing, coverage and staleness notes in `_pilot_notes`'s fixed order, and the layer editions in the `resolved` block. Under a mainland reading, also the standoff-aware default orbit, placed inside the fit loop (it moves the transit, the departure bearing and Strat 1's arrival), together with F-3's climb point and orbit radius. | M-2, M-3, F-2a | — (Q18 answered) |
| M-5 | **The writers.** KML: one folder per layer (an empty layer is still a folder, e.g. "Restricted Areas: none in the snapshot box"), with edition dates in the folder names and "EXPIRED" when stale. Volumes by datum: NROZ to 1,000 ft AGL as `relativeToGround`; Class C, D and E pieces as MSL `absolute`, using `extrude` for surface floors and explicit walls for shelves. The standoff line dashed, and the fence as a translucent wall with no ceiling (PX4 enforces none from the `.plan`). A legend with CSP's attribution, "not for legal boundary determination", and a "NOT SHOWN: TFRs, NOTAMs, Warning Areas, National Parks, refuges — check before flight" line. PNG: coastline, filled areas, standoff line, fence and limit labels. The `.plan`'s `geoFence` from `plan.geofence`, as `[lat, lon]` (shapely is x=lon). | M-4 | — |
| M-6 | **Tests and acceptance.** Synthetic land and NROZ scopes, so Q15, Q18 and Q20 don't move the tests. Fence properties over a sweep (default, boats 2 km and 1 km north of M1, a launch at M1, winds 0–15 m/s): one polygon, valid on the written ring, at most 63 vertices, home and every item inside by the margin. The literal 64 from PX4's source, never a constant. Tier 5 against a QGC-written fence (a new reference file and `.gitignore` exception, per the J-7 rule). State Parks stubbed, never a fixture copied from CSP. CLI ≡ config kept, and a test that the staleness note fires. QGC round trip with the fence, PX4 SITL upload and arm, and the S3 baseline re-recorded once. | M-5 | — (Q15, Q18 settled; M1 = KMZ coordinates, decision 6) |

- **Can start now, in parallel:** M-0, F-2a (✅ built with F-2, 2026-12-10), M-1 (QGC-constant permission granted
  2026-12-10), M-3, and M-2's FAA, CUSP and NROZ parts.
- **After F-M:** the rest of F-2 (real profiles), the rest of F-3, then F-4, F-5, F-6
  (consuming M-1 and M-3) and F-7.
- **Ordering by test site (the operator):**
  - The two requested map test sites (the user, 2026-12-10): Terrace Point (already in
    `sites.json`) and Sandholdt Beach, Moss Landing (36.79968 N, 121.78981 W). Ceiling is
    Part 107 — 400 ft AGL from the takeoff location; floor is 60 m everywhere, over land
    and water. Sandholdt Beach sits inside the Zone 3 (Moss Landing) arc.
  - A hexacopter from a boat near M1 needs the route, the fence, the Class C folder and
    Zone 3 shown clear. M1, its grid and the boat are outside all four NROZs.
  - A VTOL from Terrace Point needs Zone 1 (it climbs below 1,000 ft there), the shoreline,
    State Parks (Natural Bridges is 565 m away and the Santa Cruz District order closes its
    units to drones) and Santa Cruz's Class E.

**Risks to design for:**
- **The fence encloses a hole.** On the default plan the outbound and inbound transit
  corridors enclose a 39.9 km² triangle, and QGC polygons have no holes. A second
  inclusion polygon is ANDed by PX4, which would put the aircraft in breach at once.
  Writing the exterior ring alone is safe but fills the triangle (decision 1 below).
- **Simplification cuts inside the margin.** The union has 237 vertices. Plain
  Douglas-Peucker to 52 vertices leaves the nearest waypoint 245 m from the edge, and to 8
  vertices only 72 m. So simplify outward (buffer by the margin plus the tolerance), then
  assert the margin on the written ring.
- **The fence must hold home.** A boat drifting 300 m before arming is outside a 250 m pad
  buffer: PX4 drops the fence or blocks arming.
- **The 250 m margin is unproven** for the aircraft that will fly the `.plan`. It was
  sized on the S3, which doesn't fly `.plan` files. When the PX4 VTOL's numbers arrive,
  compare its ground turn radius at its wind rating with 250 m: a breach mid-grid means
  Hold. An RPIC's habitual `GF_MAX_VER_DIST` of 120 m would breach during the climb.
- **Degrees, not metres:** 463 m buffered in degrees is 370 m east–west at 36.95° N.
- **Lines, not polygons:** under a mainland reading, a distance-to-CUSP-lines check passes
  a grid 5 km inland. Land must be polygons, the lines closed against the box edge.
- **Staleness:** the current FAA cycle ends 2026-12-24. A naive window check fires on
  every plan for the default date (2026-01-01, before any current edition), so judge it
  against the flight date, deliberately.
- **Datum mixing:** the route's AMSL heights drawn `relativeToGround` are wrong beside
  `absolute` volumes once a pad is inland.
- **State Parks data:**
  - its polygons are often invalid, and shapely's RuntimeWarnings would fail pytest
    (`filterwarnings = error`) and the warning gate;
  - Wilder Ranch alone has 47k vertices: draw parks flat, using the service's own
    `maxAllowableOffset`;
  - the live fetch must never feed the fence, the standoff or the `.plan`;
  - record its edit date in `resolved`.
- **Repo bloat:** commit precomputed results, not raw CUSP, and refresh only on a change.
- **Naming hazard:** "land" already means landing (`land_site`, `land_wp`, the `land`
  setting). Never call shoreline geometry bare `land`.

**Decisions the council raised for the user — all answered (2026-12-10):**
1. **The fence's hole: yes, the council's recommendation.** One exterior ring, filling the
   area between the outbound and inbound transits.
2. **The QGC fence constant: permission granted (2026-12-10).** The user allows changing
   `_QGC_GEOFENCE` in their QGC block, and adding QGC's polygon version (1).
3. **A re-run with a different snapshot edition: refuse.** The old plan may be illegal on
   the new geometry, so the re-run refuses and tells the pilot why like any other refusal
   (the user, 2026-12-10; option 2, the aircraft-profile behaviour, not the engine-version
   note). The default orbit's place can depend on the snapshot, so the `.plan` can change.
4. **Refinements to Q7: confirmed.** State Parks draw flat, not as volumes (47k vertices;
   the licence); surface-E volumes are deferred; the 446 UAS Facility Map cells are built
   late (none near any route).
5. **Test sites and altitude (2026-12-10):** two requested sites for the maps — Terrace
   Point (already in `sites.json`) and Moss Landing, CA (Sandholdt Beach), 36.79968 N,
   121.78981 W. The ceiling is Part 107: 400 ft AGL from the takeoff location. The floor
   is 60 m everywhere, over land and water.
6. **M1's coordinates: MBARI's numbers from the KMZ (36.7500 N, 122.0000 W,**
   **`uavPlanning.kmz`**); the user trusts them over their own. Retire
   `CONST.M1_MOORING_LAT`/`_LONG` (`constants.py:26-27`; read by `outputs.py:427` and Tier 3
   tests) so M1 has one source.
7. **The two KMZs and the public repo: yes on both.** Commit `Regulated zones.kmz` (the NROZ
   source, a colleague's work from the public regulation); git-ignore `uavPlanning.kmz`
   (third-party). Its points can go into one of the user's own site files, outside the repo.
8. **Where the snapshot lives: the council's choice** — a folder beside `src/`. The empty,
   untracked `data/` scaffold had no purpose and no code references; deleted 2026-12-10.

**Open questions added by the council — answered:**
- **Q19, "within an NROZ": both** (the user, 2026-12-09): the standoff applies in the
  airspace below 1,000 ft and within the physical bounds of the NROZ while under 1,000 ft
  AGL. The check therefore needs each part's height, which comes from F-2a.
- **Q18: reading C, mainland included inside NROZs** (the user, 2026-12-09): the mainland
  does get the standoff because of the distance-from-wildlife requirement. With the volume
  reading, the council's column-C consequences stand: Terrace Point's default orbit moves
  (~1 km out; Zone 1 covers that shore), F-2a is needed for the standoff, and F-3's climb
  slice is pulled forward. The CUSP mainland lines stay in the data work for the PNG's
  coastline and for the standoff. (History: before Q14 was settled, the council advised
  shipping the check with Zones 3 and 4 only and not drawing an approximate Zone 1 or 2,
  because it would read as authoritative. The user then chose `Regulated zones.kmz`, which
  is approximate and labelled so, and the maps carry that label.)

  The readings, side by side, for the record (the architecture member):

  | | A. Literal: inside NROZs, large rocks and islands | B. First wording: mainland and islands, everywhere | C. Inside NROZs, mainland included |
  |---|---|---|---|
  | The standoff waits on | Q15 (Q14 is settled) | Q15 | Q15 |
  | Terrace Point's default orbit | Fine | Moves ~1 km out | Moves (Zone 1 covers that shore) |
  | F-2a for the standoff | Only if Q19 is the volume | Needed | Needed |
  | F-3's climb slice | A refactor only | Pulled forward | Pulled forward |

  The CUSP mainland lines stay in the data work for the PNG's coastline, and for the
  standoff under a mainland reading. (History: before Q14 was settled, the council advised
  shipping the check with Zones 3 and 4 only and not drawing an approximate Zone 1 or 2,
  because it would read as authoritative. The user then chose `Regulated zones.kmz`, which
  is approximate and labelled so, and the maps carry that label.)

**Verdict.**
- **Prerequisites from F:** only F-2's route-geometry slice, which is needed for the fence
  and the 3D route under every reading, and, under a mainland reading, F-3's climb-point
  and orbit-radius slice.
- **Not needed first:** F-4, F-5, F-6 and most of F-7. F-6 should follow and reuse the
  maps' area model.
- **The test-flight map** additionally needs all of F-2 (real airframe numbers and PX4
  parameters), and F-3's altitude and reserve.
- **Start now:** M-0, F-2a (✅ built with F-2, 2026-12-10), M-1, M-3 and M-2's unblocked data.
- **Q15, Q18, Q19 and Q20 are answered** (2026-12-09/10), so the standoff's real answers
  and the baselines are no longer held back. (Q14 was settled after the council:
  `Regulated zones.kmz`.)

#### Research behind the decisions (2026-11-06, primary sources, nothing flown)
**PX4** (source v1.16.2, the same logic in v1.17.0; QGC v5.1.5). Where docs.px4.io and the
source disagree, the source is right.
- VTOL takeoff (84): PX4 reads only param4 (yaw). It climbs vertically to param7, yaws
  toward the item's own lat/lon (the mission fails past `MIS_YAW_TMT`), transitions, flies
  there, and goes on without loitering. With the item on the pad, that heading is GPS noise.
- A fixed-wing waypoint counts as reached only within `NAV_FW_ALT_RAD` (10 m) of its
  altitude; below it the aircraft orbits at `NAV_LOITER_RAD` (80 m) until it climbs.
- Loiter-to-altitude (31): param2 is the radius (its sign sets the direction; 0 uses
  `NAV_LOITER_RAD`). param1 = 1 leaves heading for the next waypoint, param4 = 1 leaves on
  a tangent. QGC writes it as a SimpleItem.
- VTOL land (85): it flies at the previous waypoint's altitude, back-transitions
  v²/(2·`VT_B_DEC_MSS`) short of the point (~110 m at 21 m/s), then descends at
  `MPC_Z_V_AUTO_DN` (1.5 m/s). Params 1, 3 and 7 are unused.
- Multicopter: takeoff (22) climbs vertically to param7. param2 acceptance is honoured only
  on multicopters. A 90° corner is flown at √(`MPC_XY_TRAJ_P`·`MPC_ACC_HOR`·R·tan(α/2)):
  1.7 m/s at R = 2 m, 6.5 m/s at 28.5 m. Speed is `MPC_XY_CRUISE` (5 m/s) unless a 178
  sets it, and a VTOL transition resets it. `MPC_YAW_MODE` 0 points the nose along the
  track. Vertical speed is held to 3 m/s up and 1.5 m/s down by slowing the whole leg.
- The camera trigger (206) works on multicopters and on VTOLs in either mode, with
  `TRIG_MODE=4` set on the vehicle.
- MAVLink types: hexarotor 13, tilt-rotor VTOL 21, standard VTOL 22; PX4 firmware 12.
  Missions hold 500 items by default, and the geofence is off by default.
- A multicopter flying forward pitches nose-down, which tips a forward-pitched camera toward
  nadir (30° − θ, not + θ). The user's mounts compensate for it.

**Airspace and the sanctuary** (eCFR current 2026-11-04; FAA chart cycle 2026-10-29 to
2026-12-24):
- 15 CFR 922.132(a)(6) bars motorized aircraft below 1,000 ft over four Monterey Bay
  sanctuary zones, and NOAA says it covers drones. Zone 1 runs from mean high water to
  3 nmi offshore, between 220° true off Point Santa Cruz and 240° true off 2 nmi north of
  Pescadero Point, so it begins at the shore below Terrace Point. A climb or descent below
  1,000 ft there needs a sanctuary permit (§922.133); an FAA authorization doesn't replace
  it. M1, the grid and a boat near M1 are outside all four zones. NOAA publishes no zone
  data, so build it from Appendix B's text. The sanctuary boundary is at
  `sanctuaries.noaa.gov/library/imast/mbnms_py2.zip`.
- The pad and the first ~8.3 km of the route sit under Class E from 700 ft. At 2,000 ft the
  cruise is in Class E. Monterey's Class C shelf (1,500–4,200 ft) is 3.0 nm southeast of
  M1. No special-use airspace is near, and M1 is inside the 12 nm territorial sea.
- Part 107: 400 ft AGL (§107.51) and visual line of sight (§107.31). Outside Alaska, civil
  twilight is the 30 min before official sunrise and after official sunset (§107.29(c)),
  flown with an anti-collision light. Under a public COA, BVLOS needs a concept of
  operations sent to AFS-750, and flight above 400 ft needs CAPS (Notice N JO 7200.21).
- Data with no key needed: the FAA ArcGIS `Class_Airspace` and `Special_Use_Airspace`
  FeatureServers (8-week cycle), UAS Facility Maps, the TFR list at `tfr.faa.gov`
  (undocumented), and NOAA's 12 nm line KMZ.

#### History (scoping before 2026-11-06)
- **F-0, decided 2026-10-09:** F-1 first; a mission config file, keeping the existing flags;
  both sizing modes, with "fill my endurance" the default. Its fourth decision, "report the
  closest grid and proceed", was replaced on 2026-11-06 by refusing and naming the closest.
  "Keeping the existing flags" was replaced the same day: keys carry units, so
  `--design-wind` became `--design-wind-ms`.
- ✅ **Along-track overlap already exists:** J-3 pulled it forward. `Sensor` carries both
  overlaps, and `geo` takes both as parameters.
- **The launch point is the highest-value knob.** Transit is 54% of the battery from Terrace
  Point (47% of the S3's usable distance). For the S3, a boat 2 km north of M1 gets 13
  lines against the shore's 9 (11 before F-1's WP-4 capped Strat 1). With the S2 that boat arrived at 178.2° and spent 7,990 m on
  Strat 1's lead-in, the case the 120° cap now bounds.
- **F-4 also undid most of the rollout fix's cost for the S2** (history: for the S3 the
  default holds 9 lines up to a 14.1 m/s design wind, so F-4's case now rests on
  configurability alone). For the S2 the camera-rollout inset dropped the default grid from
  9 lines to 7 at any design wind above ~2.8 m/s, and the square-grid rule
  (side = offset × (N − 1)) then shrinks the lines too, to 56% of the area. With line length
  independent of N, the freed margin buys longer lines. Measured 2026-10-09 at a 9 m/s
  design wind: 7 lines, 1.5 km longer, 6.36 km² against today's 6.29 km², with a 12.9 min
  margin. The box is 1.9 × 3.4 km instead of 2.5 × 2.5 km, which is a science call.
- **The Strat 2 loop (noted 2026-10-06; not built, because F-1.5 chose option B, the 120°
  cap, on 2026-11-06).** The camera-rollout fast track (see Known
  defects) fixes each line's entry with a longer collection inset, plus **Strat 1** for the
  turn from the transit onto line 1: line 1's first turn waypoint moves back along the line,
  with no new waypoints. Strat 1's cost grows with tan(θ/2) of the arrival angle θ, and it
  passes the loop's cost at about 118° at every wind speed. Shore launches arrive at
  1°–126° (S3, 2026-11-03), but a launch point F makes settable (a boat) can arrive near
  180°.
  - **The Strat 2 loop:** keep the outbound heading, turn onto a leg running opposite to
    line 1 and offset from it by 2·R_g, then make a 180° turn onto line 1 with a straight
    run-in before the camera starts.
  - The same loop replaces the two 90° turns **between lines** once the design wind passes
    `W*`, where 2·R_g is wider than the 313.4 m line spacing. For the S3, W* ≈ **8.84 m/s**,
    under the 9 m/s default design wind (11.8 m/s for the S2).
  - Size the offset from R_g at the design wind, never from the still-air radius (77.6 m
    for the S3). For the S2 at 15 m/s, a 114 m offset overshot line 1 by up to ~270 m.
  - **The 2026-10-08 sweep makes the case for the loop stronger.** Most of D_level is not
    the turn but the overshoot and S-turn after a downwind 90° fly-by onto the line, which
    PX4 did even in still air (the S2 in SITL: D_level 180–188 m against a 57 m radius). A loop or lead-in
    that joins the line's axis outside the grid is designed to remove exactly that. It
    needs its own sim sweep before it is built, because waypoint-following is not
    arc-following. **That sweep was requested 2026-10-09** (the user's choice: now, in
    parallel with building Strat 1). It also validates Strat 1 at the 9 m/s default, tests
    turns flown through waypoints on an arc, and compares the loop with Strat 1 onto line 1
    at a 160° arrival. Results go to `~/Desktop/S2 Strat 2 Loop Sweep Results.md`.
    **Cancelled 2026-10-18; the prompt was never sent, so it was never flown.** It was
    written for the S2, which is end of life. A loop sweep for the S3 needs an S3 model, and
    BlackSwift declined to share theirs or its numbers on IP grounds (2026-10-27).
  - The turn onto line 1 depends on the launch point, so its loop lives in `planner`, and
    `geo` still never learns where launch is. The loop between lines is grid geometry and can
    live in `geo`, with R_g passed in as a parameter.
  - **Measured 2026-10-18 for the S2, once Strat 1 was built:** the Tier 3/5 boat launch
    2 km north of M1 arrived at 178.2°, and Strat 1 pushed line 1's first waypoint back
    **7,990 m**. With the S3 at K-4 that boat flew 11 lines and arrived at 113.9°. Since
    F-1's WP-4 its 13-line grid fits, and it arrives at 177.0°, the case the 120° cap now
    bounds (a 115.9 m lead-in and a pilot note). A
    near-reversal fly-by is not what the formula models, and with the S2 sweep cancelled no
    simulation shows what the S3 would fly instead. F-1 makes this reachable from the CLI, so F-1.5,
    or a cap on Strat 1 the user chooses, has to land with or before F-1. **Decided
    2026-11-06:** the 120° cap, which lands with F-1.

### G. Aircraft configurability (TAKEN INTO STEP F, 2026-11-06; BUILT IN F-2, 2026-12-10)
**✅ Built in F-2 (2026-12-10):** named aircraft profiles (JSON files, built-in or the user's
own by path), the multirotor branch and per-vehicle phases, for a PX4 VTOL and a hexacopter,
whose built-in profiles are PROVISIONAL until their real numbers arrive. See
[F-2, as built](#f-2-as-built-2026-12-10). What follows is the scoping it came from, kept as history.
Per constraint 3. Fixed-wing, quadcopter, or hexacopter, with every fixed-wing performance
constant user-settable rather than hard-coded to the BlackSwift S3 (the S2 until K-3).
- `objects.Aircraft` is already a general constructor — the hard-coding lives in
  `planner._BlackSwift_S3`, a module-level singleton built from `BLACKSWIFT_S3_*` constants (the S2's `_Black_Swift` until K-3;
  since F-2, from `profiles/aircraft/blackswift_s3.json`, and only `plan_default_mission` uses it).
  That singleton is what has to go. J-4 already removed the *reach-ins* to it from inside
  `build_candidate_plan`, so the function now works from its parameters — deleting the
  singleton is a smaller job than it was.
- ✅ **Step J pulled the vehicle *class* forward** as `Vehicle(Aircraft)` (fixed wing /
  multirotor / VTOL), because takeoff and land commands differ per class. G inherits the
  rest: the performance numbers.
- Multirotor is **not** just different numbers. `aircraft_math` assumes forward flight
  (cruise speed, turn penalty, turn radius); a multirotor hovers, turns in place, and has a
  materially different endurance-vs-speed curve. `geo`'s turn geometry and
  `route_duration_min`'s turn-penalty model both need a multirotor branch. Scope after the
  fixed-wing config lands, per the user.
- **Climb and descent: modelled in K-4 (2026-10-27), for every vehicle alike.** Every
  vehicle is charged an orbit climb from its transition height and two operator hand-offs,
  and descends along its approach. G makes that per vehicle (left to G by the user,
  2026-11-03): a fixed wing that climbs on its way out is over-counted today, and a
  multirotor hovers its whole climb. The rates are
  still the S2's provisional 3.35 and 1.80 m/s.
- **Vehicle facts (updated 2026-10-13):** the S2, a pure fixed wing, is **end of life**. The
  tri-motor VTOL **S3 is the default and only non-copter aircraft**, and Step K adopts it
  ahead of G. Custom partner vehicles are essentially always **rotorcraft** on PX4/QGC.
  Nothing is ever hand-launched.

### A. Selectable mission date/time ✅ DONE
`flight_plan_maker` exposes `--date YYYY-MM-DD` / `--time HH:MM`, each optional, on the
wall clock of the `timezone` setting (default `America/Los_Angeles`, Monterey local, since
F-1's WP-8). `settings.py` supplies the defaults (2026-01-01, 10:00), and
`planner.plan_mission` passes the three to `sun.resolve_mission_datetime`, which converts
them to a tz-aware UTC instant. (History: from WP-3 until WP-8, `flight_plan_maker.main`
filled a missing half from `sun.DEFAULT_DATE_TEXT` / `DEFAULT_TIME_TEXT` and passed
`V2_MISSION_INPUT_TIMEZONE`, a stopgap.) Module-level `sun.mission_datetime` is now only the default of
`planner.plan_default_mission(name, mission_datetime=None)` and of `sun.create_sun_state`; a bare entry-point
run is refused, because `aircraft` is required. `_build_dated_objects` builds the sun
state / mission request / weather per run, so sun azimuth (and glint) track the chosen
time.
- The old latent bug is fixed: `create_sun_state` now stores `CurrentSunState`'s
  day/hour/minute from the passed `date`, not the constants.
- History: input handling was **lenient** until F-1's WP-3 (2026-12-09). Unparseable
  `--date`/`--time` silently fell back to the defaults. The resolver is strict now: see the
  Selectable date/time bullet under Current state.

### B. Weather integration ✅ DONE
`weather.py` is a **leaf** the hub orchestrates: `weather.get_weather(lat, lon, when)` returns
a `Weather` populated from live NWS data, or `None` (out of forecast horizon, or any
network/parse failure); `planner._build_dated_objects` falls back to the clear-sky /
zero-wind stub on `None`, so a plan is always produced. The leaf never reaches back into the hub.
- **NWS (no API key; `User-Agent` required — `constants.NWS_USER_AGENT`).** Two-call flow:
  `GET /points/{lat},{lon}` → `properties.forecastGridData` URL (launch point = office **MTR**,
  grid **91,52** when written, **90,66** when re-checked on 2026-11-06, so never hard-code
  it), then `GET` that gridpoint doc. Fields are time-series with a `uom`:
  `skyCover` (percent), `windSpeed`/`windGust` (**km/h — `_to_ms` ÷3.6 → m/s**),
  `windDirection` (deg). `visibility` (metres) is **sometimes absent** → `get_weather` fills
  `DEFAULT_VISIBILITY_m`. `_value_at_time` picks the latest interval whose `validTime` start ≤ T
  (no duration parsing).
- `_within_forecast_horizon` short-circuits any datetime outside `[now, now+7d]` to the stub
  **with no network call** (forecasts cover ~7 days from *now*).
- `_condition_from_skycover` maps `skyCover` → `"clear"` / `"partly cloudy"` / `"overcast"`
  via `CLEAR_SKY_THRESHOLD_PERCENTAGE` / `OVERCAST_SKY_THRESHOLD_PERCENTAGE`.
- Tests: `tests/test_3_weather.py` (offline; fetch monkeypatched) + a Tier 4 check that the
  planner uses the leaf's populated result.

### C-1. Along-track payload mount ✅ DONE
The SST camera was remounted: **yawed to face forward under the nose and pitched to 30°
off-nadir**, replacing the cross-track roll at 40°. See the C-1 bullet in
[Current state](#current-state--what-the-engine-actually-does-context-for-future-work)
for what that changed and why the two FOV formulas traded places.
- Target relative azimuth moved 135° → **90°** (`SCIENCE_RELATIVE_AZIMUTH_deg`), tolerance
  **held at 15°**. Also raised in the same pass: altitude → 609.6 m (2000 ft), overlap → 50%.
- Both leg directions now collect, which made the old **SCIENCE/TRANSIT OFFSET CORRECTION**
  block in `geo.py` obsolete — its premise (only alternate lines collect) is dead, so
  `offset_m` as computed is already correct. It was **deleted**, not deferred.
- `geo.sensor_parallax_m` added; `Sensor.mounting` added and guarded in `planner`.

### C-2. Boresight + wind REPORTING ⏳ RE-SCOPED 2026-09-08 (SIDELINED)

> **What changed.** C-2 was scoped as *boresight referencing + an RTH safety gate*.
> Constraint 4 cancels the gate. Onboard wind sensing plus in-flight compensation is now
> assumed on every aircraft, so the engine must **never** reject a plan or rotate a grid
> because of wind. C-2 is reduced to **math + reporting**, and what it reports goes into a
> **separate pilot-notes document**, not into the `.kml` / `.png` / `.json`.
>
> This is a cancellation, not a deferral. Do not resurrect `_rth_safe_budget`,
> `_evaluate_boresight` as a gate, or the wind-derived reserve loop.

**Step status — steps 1–4 built, and now that is most of what C-2 needs.**

| Step | What | State |
|---|---|---|
| 1 | `constants.py` — six RTH constants; `V1_EMERGENCY_RESERVE_FRACTION` retired to a seed | ✅ done (several now unused — see below) |
| 2 | `objects.py` / `weather.py` — `wind_direction`/`visibility` getters, `wind_is_measured`, `stale_fields`, C-2 plan setters | ✅ done |
| 3 | `aircraft_math.py` — wind triangle, `return_time_min`, derived reserve | ✅ done + tested |
| 3.5 | `weather.py` — `_value_at_time` honours interval duration; per-field staleness | ✅ done + tested |
| 4 | `geo.py` — parallax line extension, `furthest_point_distance_m` | ✅ done |
| ~~5~~ | ~~`planner._rth_safe_budget`, `_evaluate_boresight`, budget wiring~~ | ❌ **CANCELLED — plan-altering** |
| ~~6~~ | ~~`validator.py` RTH / crosswind gate~~ | ❌ **CANCELLED — gating** |
| **5′** | **pilot-notes document: crab, boresight error, ground speeds, worst-case return, crosswind headroom** | ❌ not started |
| 6′ | `planner` calls the wind math for **reporting only** and populates the C-2 setters | ❌ not started |
| 7 | Tier 4+ tests that the reported numbers reach the notes document | ❌ not started |
| 8 | docs | ⏳ this section |

**What is LIVE vs INERT.** Step 4's parallax extension is inside
`make_lawnmower_grid_through_m1`, so it changes every plan today (+1,908 m per line for the
S3 at the 9 m/s default since the rollout fix; +808 m per line, grid distance 82,320 m, when
this was written). **Everything else built in C-2 has zero callers**:
`wind_correction_angle_deg`, `ground_speed_ms`, `effective_lawnmower_speed_ms`,
`return_time_min`, `required_reserve_time_min`, `wind_aware_usable_distance_m`,
`max_crosswind_tolerance_ms`, `cross_wind_component_ms`, `head_wind_component_ms`,
`furthest_point_distance_m`. `Weather.wind_is_measured` and `.stale_fields` are read by
the summary's forecast line and, since K-6, by the pilot notes. `route_duration_min` accepts `weather`/`axis_deg` but `planner` calls
it with three arguments, so duration is still-air.

**None of that math is wasted — its destination changed.** It was built to *decide*; it
now exists to *inform the RPIC*. The functions themselves are correct and stay. What dies
is the branch that would have shrunk a grid or refused a plan.

**Constants left stranded by the re-scope.** `RTH_SAFETY_FACTOR`, `RTH_TERMINAL_ALLOWANCE_min`,
`MANUAL_RTH_MAX_CROSSWIND_ms`, `RTH_INCLUDES_GLIDE`, `RTH_SEED_RESERVE_FRACTION` and
`RTH_MAX_ITERATIONS` were sized for the cancelled gate. `RTH_SEED_RESERVE_FRACTION` is
still read (it is the reserve the budget uses); the rest are now reporting inputs at best.
Decide their fate when C-2 resumes — **do not delete them before then**, the reasoning
behind each is recorded in `constants.py` and in the 2026-08-19 log entry.

**The boresight geometry still holds and is still worth reporting.** The 90° ± 15 is
measured on the camera **boresight** — the fuselage heading, not the ground track — so
crab moves the imaged geometry even though it no longer moves the plan.
- **The closed form:** flying ground track χ, the outbound heading is χ+δ and the return is
  χ−δ (**not** reciprocal — they differ from reciprocal by 2δ). Putting the grid axis exactly
  on the target lands the two directions at **+δ and −δ**, so worst-case error is exactly δ.
  Rotating the axis to chase a smaller δ **provably never helps** (|dδ/dα| ≤ w/V < 1), so
  α = 0 is always optimal. Under constraint 4 this stops being an argument for *not
  rotating* and becomes simply the *reported* error.
- `|δ| ≤ 15°` ⟺ crosswind across the science axis ≤ `V·sin(15°)` ≈ **5.44 m/s** at the
  S3's 21 m/s cruise (4.66 m/s at the S2's 18). Report it as **science-quality headroom** for the RPIC, never as a gate.
- `cross_track_strip_offset_m = parallax · sin(crab)` — report, do not correct.

### D. Fold weather into scoring (SIDELINED, NARROWED)
`planner._score_glint` is still the **only** ranking metric. Constraint 4 removes wind from
this step entirely — wind is neither a preference nor a gate — so D narrows to
**sun-and-data-quality** factors:
- Date/time (A) already varies the sun azimuth feeding glint.
- Cloud cover is the surviving weather input: overcast diffuses sunlight, so glint matters
  less. That is a genuine data-quality signal and belongs in ranking.
- **Removed from D:** the wind-rating feasibility gate and any wind term in ranking.
  Visibility/VLOS moves to E (legality), where it always belonged.
- `aircraft_math.route_duration_min` still uses cruise **airspeed** for the whole route.
  Wind-aware duration is now a **reporting** improvement, not a planning one — the wind
  path in that function already exists and is unused.

### E. `validator.py` — legality/feasibility gating (SIDELINED AND NARROWED)
**Taken into Step F on 2026-11-06 (F-6),** with the endurance question below decided.
`validator.py` holds only a docstring, and that docstring describes the **cancelled** RTH
gate — read it as history. What remains for E:
- **Legality** — Part 107 and friends: **altitude ceiling** (the default is 609.6 m /
  2000 ft; COA authorization is in progress with partners and may go **higher**, so gate on
  the ceiling the mission is *authorized* for, never a hard-coded 400 ft);
  **daylight / civil twilight** (use `CurrentSunState.elevation`); **VLOS**; **airspace
  authorization**; **over-water operations**.
- **✅ Decided 2026-11-06: an unflyable plan is refused, with its reasons.** A route longer
  than the battery, invalid input, geometry the vehicle can't fly and a legality failure all
  refuse; a requested grid too big is refused, naming the closest that fits. The question
  as it stood, kept as history:
- **⚠️ OPEN DECISION — does battery/endurance feasibility stay a gate?** Constraint 4
  removes *weather-driven* gating, and the user's stated priority is that "legality and
  safety are still our priority." A route longer than the battery is not a weather problem
  and no onboard sensor fixes it. Until this is decided, treat endurance feasibility as
  **unresolved**, not as cancelled.
- **J-4 narrowed this question without answering it.** The engine now *sizes* the grid so
  the route fits the battery, which removes the everyday case E would have caught. What is
  left for E is the case sizing cannot reach: a **user-requested** grid under Step F that
  does not fit, where the engine must either refuse or report-and-proceed. That is a
  genuinely different decision from the one that was open before, and a smaller one.
- Wiring, if E stays a gate: `planner` builds a candidate → `validator` gates it → only
  valid plans reach `outputs`. Keep `validator` a leaf. `CandidatePlan` already carries
  `_is_legal`, `_is_aircraft_feasible`, `_validation_messages`, `_passes_over_m1`.
- The **re-derive rule** in the existing docstring survives any re-scope: a validator that
  reads back what the planner stored is checking the builder's arithmetic against itself.

## Notes

- Target Python 3.12+ (developed/tested on 3.14.4). `itertools.batched` (used in
  `planner._classify_waypoints`) requires 3.12.
- V1 was a proof-of-engine build (fixed aircraft, clear skies, fixed date/time, assumed
  legal-to-fly, glint-only ranking). V2 replaces those one at a time: **Steps A (date/time),
  B (live NWS weather), C-1 (along-track mount) and J (JSON `.plan` output, completed
  2026-09-30) and K (S3 adoption, closed 2026-11-03 without the BlackSwift writer) are
  done**. Remaining, in execution order: **F** (mission and aircraft configurability, with
  E's legality checks; design settled 2026-11-06), **C-2 re-scoped** (wind reporting),
  **D** (sun/cloud ranking).
- Many constants still carry `V1_` prefixes but hold V2 values (e.g.
  `V1_DEFAULT_AIRCRAFT_ALTITUDE_m` is 609.6, the V2C altitude). The prefix records where the
  constant was introduced, not which version's value it holds — don't infer currency from it.
  **Roadmap letters work the same way** — they record scoping order, not build order.
- **When a doc and a measurement disagree, measure.** Several numbers in these docs
  (route distance, margin, N) were verified by instrumenting the engine on 2026-09-08 and
  re-verified on 2026-09-17, and one long-standing claim — that `total_route_distance_m` is
  the route — turned out to be false. Re-measure before trusting a figure that predates a
  geometry change. Two 2026-09-17 examples of this rule paying off, both of which would have
  been baked into tests otherwise:
  - The approach bearing was briefly recorded as 354.8°. That was measured on the raw grid
    endpoint **before** `_reorient_to_launch`; on the final route it is 344.6°, and the older
    docs were right.
  - The planning notes said "every nav item carries frame 3". `exp2.plan` shows cruise
    waypoints at `frame 0` / `AltitudeMode 2`.
- **A quiet success deserves the same note as a defect.** The prediction that J-4 would force
  every Tier 2 duration expectation to be rebased was **wrong** — those tests assert
  closed-form math rather than the default mission's N, so the change passed straight
  through. That is the tiered harness doing exactly what it was designed for; preserve the
  property when adding tests (**assert relationships in N, not literals**).
