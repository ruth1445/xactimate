# Phase 3 (branch `phase-3-geometry`): room measurements

New app: `measurements`. It stores rectangular rooms with doors and windows for each project, calculates quantities with `Decimal`, and turns a quantity into an estimate line only after the owner explicitly confirms it. `estimates/calculations.py` and the estimate models are unchanged.

## API contract for the sketch editor

`GET` and `PUT` `/projects/<id>/measurements/api/` (URL name `measurements:api`)

```json
{"rooms": [{"id": "UUID", "name": "Kitchen", "x": 0, "y": 0, "width": 180, "length": 144, "height": 96,
  "openings": [{"id": "UUID", "type": "door", "wall": "north", "offset": 12, "width": 36, "height": 80}]}]}
```

Both methods respond with:

```json
{"rooms": [ ...the same rooms, in the order they were sent... ],
 "quantities": {"<room id>": {"floor_area_sq_ft": 180, "ceiling_area_sq_ft": 180,
   "wall_area_gross_sq_ft": 432, "wall_area_net_sq_ft": 412, "perimeter_lin_ft": 54, "baseboard_net_lin_ft": 51}},
 "waste_pct": 10}
```

- **Units.** All dimensions and coordinates are inches. Quantities are square feet and linear feet, rounded half-up to 0.001. `waste_pct` is the project's default waste percentage, for display only; quantities never include waste.
- **Geometry.** `width` runs along x (west to east) and `length` along y (north to south, so y increases downward as on screen). North and south walls are `width` long; east and west walls are `length` long. `offset` is measured from the west end of the north and south walls and from the north end of the east and west walls. Ceilings are flat (ceiling area = floor area). Net wall area deducts all openings. Net baseboard deducts door widths only.
- **PUT replaces every room for the project.** A room left out of the payload is deleted. The client generates the UUIDs, and the server keeps them. The same UUID may appear in different projects. The rest of the top level of the payload is ignored, so you can send a GET response back unchanged.
- **Numbers** must be JSON numbers (not strings or booleans) and are rounded half-up to 4 decimal places (1/10,000 in). They come back as integers when whole.
- **Validation** (`400`, `{"errors": [{"path": "rooms[0].openings[1].width", "message": "..."}]}`). A request with any error changes nothing.
  - `width`, `length`, `height` > 0; width and length ≤ 12,000; height ≤ 1,200; `x`/`y` within ±120,000.
  - Openings: `type` is `door` or `window`; `wall` is `north`, `east`, `south` or `west`; `offset` ≥ 0; `width` and `height` > 0; `offset + width` ≤ wall length; `height` ≤ room height.
  - Openings on the same wall may not overlap along the wall. Openings that only touch are allowed. There is no sill height, so a window directly above a door counts as an overlap.
  - Names are 1–80 characters after trimming. IDs must be UUID strings and unique within the payload. Unknown room or opening fields are rejected.
  - Maximum 100 rooms, 40 openings per room and 256 KB of body.
- **Other statuses:** `401` when not signed in (JSON, no redirect). `404` when the project doesn't exist or belongs to someone else. `405` for other methods. `413` when the payload is too large. `415` when Content-Type isn't `application/json`.
- **CSRF:** PUT goes through Django's CSRF middleware. Send the token in an `X-CSRFToken` header, either from the `csrftoken` cookie or from `{% csrf_token %}` on the editor page.
- **Concurrency:** the last write wins. There's no version check.

## Measurements → estimate lines

- `/projects/<id>/measurements/lines/new/`: choose a room, a quantity, a price library item with the matching unit and a waste % (prefilled from the project default). A preview shows the quantity and amount. The line is created only when the owner confirms. If the measurement changed after the preview, the confirmation is rejected and a new preview is shown. Prices are copied from the library the same way as "+ From library".
- `MeasuredLine` links each line to its source room by UUID, not by foreign key. Replacing or deleting rooms therefore never cascades into the estimate.
- `/projects/<id>/measurements/lines/`: lists measured lines with their current and recalculated quantities and a status (`up to date`, `changed`, `room removed`, `measurement is zero`). The owner ticks lines and confirms. Only `quantity` is updated, and only if the recalculated value still matches the value they reviewed. Unit prices are never touched. The owner can also unlink a line here, which keeps the line.
- A changed default waste % never affects existing lines, because each link keeps its own waste %.

## Manual fallback

`/projects/<id>/measurements/` lists rooms, per-room and total quantities, and the default waste setting. Room add/edit pages use an inline formset for doors and windows and run the same `geometry.opening_errors` checks as the API. Manually added rooms are placed 24 in to the right of existing rooms so they don't stack in the sketch.

## Shared-file changes (all additive)

| File | Change |
|---|---|
| `config/settings.py` | `"measurements"` appended to `INSTALLED_APPS`. |
| `config/urls.py` | `path("", include("measurements.urls"))` after `revisions.urls`. |
| `templates/project.html` | "Measurements" button added to the header action row. |

URL names use the `measurements:` namespace. There are no changes to `estimates` models or migrations.

## Limitations

- Rectangular rooms and flat ceilings only. No sill heights, wall thickness, closets or irregular shapes.
- Overlap between rooms isn't checked.
- Measured lines aren't included in revisions as links. A revision snapshot stores only the line values.
