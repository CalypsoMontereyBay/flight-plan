# Research: DJI WPML route files (KMZ output) — 2026-12-10

**The ask (the user, verbatim):** "the flight engine needs to output KMZ files with full
support for DJI's WPML... then build the feature."

**What WPML is.** Way Point Markup Language: DJI's route-file standard, a KML 2.2
extension. A route file is a ZIP archive named `.kmz`. DJI Pilot 2, FlightHub 2 and the
Cloud API read it; DJI's own tools generate it, nothing in the wild forbids generating it
ourselves. Sources (all primary, checked 2026-12-10):

- Overview: https://developer.dji.com/doc/cloud-api-tutorial/en/api-reference/dji-wpml/overview.html
- `waylines.wpml`: https://developer.dji.com/doc/cloud-api-tutorial/en/api-reference/dji-wpml/waylines-wpml.html
- `template.kml`: https://developer.dji.com/doc/cloud-api-tutorial/en/api-reference/dji-wpml/template-kml.html
- Common elements (actionGroup, droneInfo): https://developer.dji.com/doc/cloud-api-tutorial/en/api-reference/dji-wpml/common-element.html
- Drone/payload enum table: https://developer.dji.com/doc/cloud-api-tutorial/en/overview/product-support.html
- DJI's own markdown spec: https://github.com/dji-sdk/Cloud-API-Doc
- A known-working third-party file for structure comparison: OpenDroneKit's
  `example-grid.kmz` (downloaded to the session scratchpad, **not** committed — the repo is
  public and third-party files never go in).

## Findings

1. **Archive structure is mandatory and exact.** A standard route file unzips to
   `wpmz/template.kml`, `wpmz/waylines.wpml`, and an optional `res/` folder for auxiliary
   files. DJI: "Please follow this specification for the naming of each file or folder in
   the route file, otherwise the route file may fail to be read." We need no `res/`.
2. **Namespaces.** Both files are KML with the WPML extension:
   `xmlns="http://www.opengis.net/kml/2.2"` and `xmlns:wpml="http://www.dji.com/wpmz/1.0.2"`.
   ⚠️ Discrepancy worth knowing: the developer.dji.com HTML pages have at times shown the
   non-`www.` form (`http://dji.com/wpmz/1.0.2`), and both forms appear in the wild. DJI's
   own `dji-sdk/Cloud-API-Doc` repo, the current Cloud API pages, and the working example
   KMZ all use the `www.` forms. **We use the `www.` forms.**
3. **The two files divide the work.** `template.kml` carries business attributes
   (`wpml:author`, `wpml:createTime`, `wpml:updateTime`, `wpml:templateType` = `waypoint`)
   plus the same mission config and placemarks; `waylines.wpml` is the execution file
   (`wpml:waylineId`, `wpml:executeHeightMode`, per-waypoint execution values). Both carry
   `wpml:missionConfig` and a `Folder` of `Placemark`s. `templateId` links the two files and
   should start at 0.
4. **missionConfig required elements** (waylines page): `flyToWaylineMode`, `finishAction`,
   `exitOnRCLost` (+ `executeRCLostAction` when it is `executeLostAction`),
   `takeOffSecurityHeight`, `globalTransitionalSpeed`, `globalRTHHeight`, `droneInfo`,
   `payloadInfo`.
5. **Waypoints.** Each `Placemark` needs `Point/coordinates` (lon,lat), `wpml:index`
   ("monotonously and continuously increasing from 0"), `wpml:executeHeight` (referent
   declared by `wpml:executeHeightMode`: `WGS84`, `relativeToStartPoint`, or
   `realTimeFollowSurface`), `wpml:waypointSpeed`, `wpml:waypointHeadingParam`,
   `wpml:waypointTurnParam`. `wpml:useStraightLine` is required when the turn mode is a
   `...WithContinuityCurvature` mode. Heading modes include `followWayline`; turn modes
   include `toPointAndPassWithContinuityCurvature` (+ `waypointTurnDampingDist`).
6. **Actions.** A `Placemark` may carry `wpml:actionGroup`s: id, start/end index, mode
   (`sequence`), `actionTrigger` (`reachPoint`), and `action`s with `actionActuatorFunc`
   — e.g. `takePhoto` with params `payloadPositionIndex` and `fileSuffix`, or
   `gimbalRotate`. `takePhoto` is a single-shot trigger; the format has **no "stop photo"
   counterpart**, which matters for our cam_on/cam_off pair.
7. **There are no takeoff/land waypoints.** A wayline starts at the first Placemark; the
   aircraft takes off to `takeOffSecurityHeight` per `flyToWaylineMode` and ends per
   `finishAction` (`goHome` / `autoLand` / ...). Our neutral items do carry takeoff/land,
   so the mapping below decides what to do with them.
8. **Drone/payload enums** (product-support page): M3E = droneEnumValue 77 (sub 0) with its
   camera at payloadEnumValue 66 (66-0-0); M30 = 67; M300 RTK = 60; M350 RTK = 89. The
   enums matter to Pilot 2's UI and Cloud API validation, not to the geometry.

## Design decisions for our writer (mine, 2026-12-10 — for the user to revisit)

- **A fifth always-written artifact**, `<name>_<stamp>.kmz`, beside the KML, PNG, `.plan`
  and settings file, with no new setting: the run writes all five files or none.
- **The writer consumes `_plan_items`' neutral item list** — the same translation layer the
  QGC dialect consumes — so the KMZ can never drift from the `.plan` about what the mission
  is. One `Placemark` per positional item (takeoff/nav/land) in flight order; `wpml:index`
  from 0.
- **Heights:** `heightMode` = `relativeToStartPoint` (altitude above the takeoff point, the
  same contract as the `.plan`'s relative altitudes). `executeHeight` = the item's AMSL
  altitude minus the launch site's elevation for nav items; takeoff/land items are already
  relative and pass through.
- **Heading:** `followWayline` at every waypoint — the camera is hard-mounted and the yaw
  follows the track, the same convention as the `.plan`'s null `WP_YAW_deg`.
- **Turns:** `toPointAndPassWithContinuityCurvature` with `useStraightLine` = 1 and 0.2 m
  damping — the grid-style pass-through from the working example, closest to how the survey
  lines are actually flown.
- **Speeds:** `autoFlightSpeed`, `globalTransitionalSpeed` and every `waypointSpeed` come
  from the plan's own aircraft cruise speed, so the KMZ says what the `.plan` says.
- **Camera items:** each `cam_on` becomes an `actionGroup` on the Placemark before it
  (`reachPoint` trigger, one `takePhoto` action, `fileSuffix` naming the shot); `cam_off`
  writes no action — WPML has no stop-photo action, and our camera fires per trigger
  distance, so there is nothing to stop.
- **takeoff/land items become Placemarks** at heights 0/relative as written, and
  `finishAction` = `goHome`: the plan lands on its pad, which is home. (An alternative was
  to drop them and rely on missionConfig; keeping them makes the KMZ a 1:1 picture of the
  `.plan`'s items, which is easier to audit.)
- **`globalRTHHeight`** = the mission's flight altitude: RTH clears the grid it just flew.
- **Drone/payload enums are placeholders** — M3E's 77/0 and 66/0 from DJI's table — because
  the engine's aircraft are PX4 vehicles, not DJI's. ⚠️ **Open for the user:** which DJI
  airframe (if any) these plans will be flown on decides these two numbers; they are
  constants, one edit to change.
- **Determinism and the write discipline:** the two XML documents and the ZIP bytes are
  built in memory before any file is opened (WP-7's lesson), the ZIP entries carry a fixed
  timestamp so a re-run is byte-identical, and template `createTime`/`updateTime` are 0.
  Namespaces are registered once at import (ElementTree's registry is global; nothing else
  in the engine uses ElementTree).