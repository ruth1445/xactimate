# Phase 3 (branch `phase-3-sketch`): floor plan sketcher

New app: `sketcher`, a browser-based 2D floor plan editor at `/projects/<id>/sketch/` (button **Floor plan** on the project page).

The sketcher **owns no persistence and no authoritative geometry**. Rooms are stored by the `measurements` app (owned by the `phase-3-geometry` work), which serves the shared contract below. Until that app is installed, the editor talks to a development-only mock.

## Features

- Add, select, move, resize (8 handles) and delete rectangular rooms; grid snapping (off / 1″ / 3″ / 6″ / 1′), zoom (buttons, wheel, trackpad or touch pinch), pan (drag empty space, middle mouse or Space + drag), fit to view.
- Dimension lines on the selected room; name, size, area and ceiling height on every room.
- Side panel: room name, width (E–W), length (N–S), ceiling height and position; doors and windows with type, wall, offset, width and height. Length fields accept `12' 6"`, `12'6`, `12ft 6in`, `150`, `150"` and tablet "smart" quotes.
- Drag doors and windows along their wall. Openings keep their position in the room when the west or north edge is resized, and are clamped to fit the wall.
- Undo/redo (150 steps), explicit **Save**, status indicator, browser warning on leaving with unsaved changes, client-side validation that mirrors the contract, readable error messages for 400/403/404/409/413/5xx, timeouts and network failures. Unsaved work stays on the page after a failed save.
- Quantities per room and plan totals. The saved values come from the API. While a room has unsaved edits, the editor shows a browser **Preview** with a badge, and the API values replace it after saving.
- **Print plan**: landscape sheet with the drawing fitted to the page, overall dimensions, a north arrow and a room schedule. **Download SVG**: the same drawing as a file, generated in the browser.
- Desktop and tablet: the side panel moves below the canvas under 1024 px, there are larger touch targets on coarse pointers, and touch editing uses pointer events.
- Keyboard: `R` add room, arrows nudge (Shift = ×4), `Delete`/`Backspace` delete, `Esc` deselect, `Ctrl/⌘ Z` undo, `Ctrl/⌘ Shift Z` or `Ctrl Y` redo, `Ctrl/⌘ S` save, `+`/`-`/`0` zoom/fit. A room list in the side panel lets keyboard users select rooms.

## Privacy and security

- The editor view and mock API use `estimates.views.get_project`, so a project you don't own gives 404. Both require login.
- `PUT` goes through Django's `CsrfViewMiddleware`. The page embeds a token from `get_token()`, sends it as `X-CSRFToken`, and retries once with the `csrftoken` cookie value if it rotated (for example after signing in again in another tab).
- No third-party scripts, fonts, CDNs or network calls. The JS and CSS are inlined from `sketcher/static/sketcher/`, so no static hosting is needed. The only network traffic is to the project's own API URL. Print and SVG export are generated entirely in the browser.
- `fetch` uses `redirect: "manual"`, so an expired session is reported as "sign in again" and is not mistaken for a broken response.

## Shared API contract (consumed, not implemented here)

```
GET  /projects/<id>/measurements/api/
PUT  /projects/<id>/measurements/api/
{"rooms":[{"id":"UUID","name":"Kitchen","x":0,"y":0,"width":180,"length":144,"height":96,
  "openings":[{"id":"UUID","type":"door","wall":"north","offset":12,"width":36,"height":80}]}]}
```

The response is the rooms array plus `"quantities": {"<room id>": {...}}`. All values are inches.

Assumptions the editor makes. **The measurements owner should confirm these or tell us where they differ:**

| Topic | Editor assumption |
|---|---|
| Axes | `x` grows east, `y` grows south (screen-style). `width` runs along x (E–W), `length` along y (N–S). North is at the top. |
| Walls | `north` = edge at `y`, `south` = `y + length`, `west` = `x`, `east` = `x + width`. |
| Offset | From the **west** end of north/south walls and from the **north** end of east/west walls, to the near edge of the opening. Valid when `0 ≤ offset` and `offset + width ≤ wall length`. |
| Opening height | `0 < height ≤ room height`. No sill height in the contract. |
| IDs | UUIDs generated in the browser (`crypto.randomUUID`) for new rooms and openings. They must be kept by the server. |
| PUT semantics | Full replacement of the project's rooms. The response's `rooms` are adopted as the new saved baseline, so the server may normalize values. |
| Quantities | Any numeric keys are displayed. Known labels are `floor_area_sqft`, `ceiling_area_sqft`, `perimeter_lf`, `wall_area_sqft`, `opening_area_sqft`, `net_wall_area_sqft` and `volume_cuft`. Unknown keys are humanized, and the unit is inferred from suffixes `_sqft`/`_sf`, `_lf`, `_cuft`/`_cf`. Numbers or numeric strings (for example serialized `Decimal`) are both fine. The print schedule uses `floor_area_sqft`, `perimeter_lf`, `wall_area_sqft` and `net_wall_area_sqft` when present. |
| Errors | Status 400 or 422 with a JSON body. The editor lists messages from `errors`, `detail`, `error` or `message`, whether given as a string, a list, or a dict of lists (DRF/Django-form style). |
| Auth | Unauthenticated requests may 302 to login or return 401. Both are shown as "sign in again". A non-owner should get 404. |
| Limits mirrored client-side | 200 rooms, 40 openings per room, spans 12″–12,000″, ceiling ≤ 600″, names ≤ 80 characters. If the server's limits differ, adjust `LIMITS` in `editor.js`. |

## Connecting the real measurements API

1. Merge the `measurements` app and add it to `INSTALLED_APPS`. With the default `SKETCHER_API_MODE=auto`, the editor switches to `/projects/<id>/measurements/api/` and the mock is disabled. No sketcher change is needed.
2. Alternatively, force a mode with the environment variable `SKETCHER_API_MODE=measurements` (or `mock`).
3. Make sure the real view enforces CSRF on `PUT` (don't use `csrf_exempt`), is owner-scoped, and returns JSON (not HTML) for 400 errors.
4. Check the assumptions table, then run `python manage.py test sketcher`. `test_measurements_mode_points_at_shared_contract_url` covers the URL wiring.
5. Manually check: load, save, reload, a validation error from the server, and signing out in another tab followed by Save.

## Development mock

`/projects/<id>/sketch/mock-api/` (`sketcher/mock.py`) implements the contract with validation and *illustrative* quantities. It is enabled only when the mode resolves to `mock` **and** `DEBUG` is on, or `SKETCHER_ALLOW_MOCK_API=True`. **Never enable it in production.** It stores the plan in the user's session only: no models and no migrations. Data is cleared at sign-out and expires with the session. A banner on the page says the mock is in use. Outside DEBUG without the measurements app, the editor loads and shows "measurements service is not available".

## Shared-file changes (all additive)

| File | Change |
|---|---|
| `config/settings.py` | `"sketcher"` appended to `INSTALLED_APPS`; `SKETCHER_API_MODE` from env (default `auto`). |
| `config/urls.py` | `path("", include("sketcher.urls"))` after the Phase 2 includes. URL names `sketcher:editor`, `sketcher:mock_api`; paths are under `/projects/<id>/sketch/` and don't touch `/measurements/`. |
| `templates/project.html` | "Floor plan" button in the header action row. |

No models, migrations, or dependency changes.

## Tests

`python manage.py test sketcher`: login and owner checks, CSRF enforcement on PUT, the mock's round trip and validation, DEBUG gating, URL wiring in measurements mode, config escaping (XSS), and no external resources in the page. The browser behaviour (drag, resize, undo/redo, save, error alerts, print, tablet layout, unsaved warning) was checked manually with headless Chrome. There's no JS test runner in this repository.

## Known limitations

- Rectangular rooms only, no rotation, and rooms may overlap. Walls between adjacent rooms are drawn twice.
- No sill height for windows or swing direction for doors (not in the contract). Doors are drawn hinged at the offset end, swinging inward.
- Concurrent editing in two tabs is last-write-wins unless the measurements API returns 409.
