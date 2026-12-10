# ADR 0002: Pitch coordinate system (`pitch_centre_v1`)

**Status:** proposed (task P0-2, awaiting Matas's approval) · **Date:** 10 Dec 2026

## Context
Pitch positions come from calibration (P1-6) and from two ground-truth datasets with their own conventions (SoccerNet GSR, SoccerTrack v2). Analytics needs one fixed system. It also needs to know which way each team attacks, because teams swap ends at half-time.

## Options considered
1. Origin at a corner flag, all coordinates positive (common in event data such as StatsBomb/Opta, but those also rescale to 120x80 or 100x100).
2. **Origin at the centre spot, metres, signed coordinates.** Symmetric, and independent of the pitch size. As far as we know, SoccerNet GSR also uses a centre origin in metres, so the pro golden set should need the fewest changes. P0-6 must verify this.
3. Coordinates normalised so the analysed team always attacks one way. Loses the raw geometry and has to be redone whenever the "analysed team" changes.

## Decision
Option 2, named `pitch_centre_v1` and recorded in `TrackingMeta.coordinate_system`.

- **Units:** metres. Pitch size is per match in `TrackingMeta.pitch` (default 105 x 68 m).
- **Origin:** centre spot.
- **x axis:** along the touchlines (pitch length), from -length/2 (left goal line) to +length/2 (right goal line). Left and right are as seen from the main camera.
- **y axis:** along the halfway line (pitch width), from -width/2 to +width/2. +y points away from the main camera, towards the far touchline. Seen from above with the main camera at the bottom, this is the usual maths orientation: x to the right, y up.
- **Fixed to the video, not to the teams:** a goal is always at x = -52.5 or +52.5 (on a 105 m pitch), whichever team attacks it.
- **Off-pitch values are allowed:** a player near the touchline or a ball out of play can lie outside the pitch. Rows do not clamp them.
- **Missing calibration:** `pitch_x_m` and `pitch_y_m` are both null when calibration is missing or low-confidence (P1-6 decides the threshold). `pitch_conf` holds the calibration confidence.
- **Attacking direction:**
  - `TrackingMeta.periods` lists each period (half, extra time) with half-open frame ranges `[start_frame, end_frame)`.
  - Each period has `team_a_attacks`: `positive_x` (team A attacks the goal at +x) or `negative_x`. It is null if unknown; analytics must then infer it (e.g. from goalkeeper positions) or refuse.
- **Facts use an attack-normalised frame:** `FactScope.zone` rectangles are in the same axes, but flipped (x → -x and y → -y) whenever needed so the scoped team attacks towards +x. A zone like "zone_14" then means the same area in both halves.
- **Image boxes** are in source-video pixels, origin top-left, `bbox_x`/`bbox_y` = top-left corner, `bbox_w`/`bbox_h` = size (the MOT convention SoccerNet uses).

## Consequences
- P0-6 converters must map each dataset's convention into this one, and test it on a known landmark, e.g. the penalty spot at (±41.5, 0) on a 105 m pitch. Both datasets' conventions (axis direction, origin) need checking during P0-6. If it uses a corner origin, the conversion is a shift by (length/2, width/2) plus a possible y flip.
- Any change to these rules is a **major** version bump (ADR 0001), and the name changes to `pitch_centre_v2`.
