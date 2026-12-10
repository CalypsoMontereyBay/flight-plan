# Calypso Flight Engine

A sun-aware planner for uncrewed survey flights over the ocean. It turns a mission request
into a route, the maps that show it, and a mission file an autopilot can fly.

## Language

### The route

**Pad**:
The ground or deck spot an aircraft takes off from or lands on.
_Avoid_: Launch point (for the spot itself), home

**Grid**:
The set of parallel science lines the aircraft flies to image the sea surface.
_Avoid_: Lawnmower, survey pattern

**Climb orbit**:
The circle the aircraft climbs in, from its transition height to mission altitude, before
the transit begins.
_Avoid_: Takeoff loiter, climb-out (for the circle)

**Transit**:
The flight between the climb orbit and the grid, and from the grid back toward the landing
pad.
_Avoid_: Commute, ferry

**Approach**:
The descending end of the return transit, toward the landing pad.

**Pad leg**:
The short flight between a pad and the nearest point of the route that keeps the standoff,
including the takeoff and the landing themselves.
_Avoid_: Shore crossing, exempt leg

### Keeping clear

**Offshore rock or island**:
A rock or island off the coast that still visibly pokes out of the water at average
high tide. Any such rock or island counts, whatever its size.
_Avoid_: Land (for these alone), islet

**Standoff**:
The least horizontal distance, inside an NROZ and in the airspace below 1,000 ft AGL,
that the grid, the transit, the climb orbit and the approach keep from every offshore rock
or island and from the mainland shore: 0.25 nautical miles (463 m). Pad legs are exempt.
_Avoid_: Buffer, setback, shore standoff

**Geofence**:
The boundary the aircraft must stay inside: it hugs everything the plan flies (the pads, the
climb orbit, a corridor along the transit, and the grid) with a margin. It is written into
the mission file for the autopilot to enforce, and drawn on the maps.
_Avoid_: Fence, boundary (alone), survey area (for the fence's extent)

**Permission-only area**:
Any area where the flight needs someone's permission: an FAA authorization, a sanctuary
permit or a park's consent. Shown on the maps whether or not the permission is held.
_Avoid_: Restricted airspace, no-fly zone

**Restricted Area**:
The FAA's own kind of special use airspace, numbered R-xxxx. One kind of permission-only
area, never the umbrella term.

**NOAA Regulated Overflight Zone (NROZ)**:
One of the four Monterey Bay National Marine Sanctuary zones where motorized flight lower
than 1,000 ft above ground level needs a sanctuary permit. A zone is named by its number in
the regulation's Appendix B and its place: Zone 1, Point Santa Cruz to Pescadero; Zone 2,
Carmel River to Cambria; Zone 3, the Moss Landing arc; Zone 4, Elkhorn Slough.
_Avoid_: Sanctuary zone, NOAA no-fly zone, a data file's own zone numbers

**Controlled airspace**:
Class B, C and D airspace and surface Class E, where flight needs ATC authorization.

### The files a run writes

**Route file (KMZ)**:
A run's DJI WPML artifact: a ZIP named `.kmz` holding `wpmz/template.kml` and
`wpmz/waylines.wpml`, readable by DJI Pilot 2, FlightHub 2 and the Cloud API. One of the
five artifacts a run writes, or none.
_Avoid_: DJI plan (for our file), waypoint file (alone)

## Relationships

- A plan's route runs: **Pad leg** out, **Climb orbit**, **Transit**, **Grid**, **Approach**,
  **Pad leg** in
- Inside an **NROZ**, in the airspace below 1,000 ft AGL, every part of the route except
  the two **Pad legs** keeps the **Standoff** from every **Offshore rock or island** and
  from the mainland shore
- **Restricted Areas**, **NROZs**, **Controlled airspace** and California State Parks are
  kinds of **Permission-only area**
