# plan-to-dxf

Export a floor plan from a browser editor the quick way, with a line or rectangle per wall and a gap per door, and the architect who opens the DXF has to redraw most of it. plan-to-dxf produces a file they can open in AutoCAD, BricsCAD or LibreCAD and keep drawing on.

It reads a floor plan stored as JSON, the kind a web floor plan editor keeps. Walls come out as one clean outline at their real thickness, doors have leaves and swing arcs, windows use the usual plan symbol, rooms are labelled with an area measured from the inside wall faces, and everything sits on layers named after the US National CAD Standard. It is a small Python library and command line tool built on ezdxf and shapely.

![Preview of the sample house, rendered from the exported DXF](docs/sample_house.png)

## The problem

A browser editor stores a wall as a centreline with a thickness, a door as an offset along a wall, and a room as a polygon. The quick way to export that is to write what is stored: a line per wall centreline, or a rectangle per wall, a gap where each door goes, and the room name at the polygon's centroid.

An architect who opens that file has to redraw most of it. A centreline runs down the middle of a wall, where a plan has no line at all. Rectangles overlap at every corner and T-junction, so lines run through the middle of walls and hatches double up. In the sample house in this repo, drawing each wall as its own rectangle puts 392 inches of rectangle edge on top of or inside another wall, and the rectangles overlap by 368 square inches.

Doors and rooms have their own problems. A door drawn as a gap says nothing about which way it swings. A room polygon traced on the wall centrelines gives a larger area than the floor the editor showed: the sample's living and dining area is 468.0 sq ft on centrelines and 449.0 sq ft between the wall faces. The centroid of an L-shaped room can even land outside the room.

## The design

The code is in `src/plan_to_dxf/`: `plan.py` reads and checks the JSON, `geometry.py` works out wall outlines and room areas with shapely, `symbols.py` draws doors and windows as plain lines, arcs and outlines, and `export.py` writes the DXF with ezdxf.

### Walls

1. Each wall becomes a rectangle at its full thickness. A wall end that lies inside another wall is extended by half that wall's thickness, so it reaches the far face and the corner fills square. A free end, such as a partition that stops in the middle of a room, is left where it is.
2. All rectangles are merged with `shapely.ops.unary_union`. The result has one boundary, with no line where two walls meet.
3. A rectangle the width of each opening, slightly deeper than the wall, is cut out of the merged shape. The edges of the cut become the jamb lines, so the wall outline itself closes every opening on both sides.
4. Coordinates are snapped to a 1/1000 inch grid, collinear vertices left over from the union are removed, and each resulting polygon is written as a closed polyline on `A-WALL`, with its holes as further closed polylines. A solid poché hatch with the same boundary goes on `A-WALL-PATT` (turn it off with `--no-hatch`).

The sample house has 11 wall centrelines. After the union and the 16 opening cuts they become 12 separate outlines.

### Doors, sliders and windows

- Door: the leaf is drawn open at 90 degrees as a 1.5 inch thick rectangle from the hinge jamb, with a quarter-circle swing arc (radius equal to the door width) from the leaf tip back to the latch jamb. Both sit on the face of the wall the door swings towards.
- Sidelights: an entry door can have narrow fixed glass panels on either side. The rough opening is the door plus its sidelights. Each sidelight gets the window symbol and a post line across the wall where it meets the door.
- Slider: two 1.5 inch panels in separate tracks, each a little over half the opening, overlapping by 2 inches in the middle.
- Window: a sill line on each wall face across the opening and a double glass line in the middle. A combination unit (`"units": [30, 48, 30]`) is drawn as separate windows with a mullion line across the wall between each pair.

Hinge and swing are given relative to the wall's direction from `a` to `b`:

- `"swing": "in"` opens to the left of that direction and `"out"` to the right. If exterior walls are listed counter-clockwise, as in the sample, the left side is the inside of the house.
- `"hinge": "left"` or `"right"` is the hand the hinge is on for a person standing on the side the door swings into, facing the door. Sidelight `side` uses the same point of view.

### Rooms

The room polygon can be traced on the wall centrelines or on the inside faces. Either way the solid wall footprint (before openings are cut) is subtracted, so the area is the floor between the inside faces and a doorway does not add a strip of floor. The area is printed to one decimal in square feet, or square metres for metric plans.

The label goes at the pole of inaccessibility (shapely's `polylabel`): the point inside the polygon farthest from its edges, which is inside the room even for an L or U shape. In a rectangle, every point along the middle line is equally far from the long edges, so the pole alone does not keep the label centred. When the centroid is inside the room and at least 90% as far from the edges as the pole, the label goes at the centroid instead. The floor boundary itself is written on `A-AREA`, which is switched off and set not to plot; it is there for anyone who wants to check an area in CAD.

### Layers, units and extended data

| Layer | Colour (ACI) | Lineweight | Contents |
|---|---|---|---|
| `A-WALL` | 7 | 0.50 mm | Wall outlines |
| `A-WALL-PATT` | 253 | 0.09 mm | Solid poché fill |
| `A-DOOR` | 3 | 0.25 mm | Leaves, swing arcs, slider panels, sidelight posts |
| `A-GLAZ` | 5 | 0.18 mm | Window and sidelight symbols, mullions |
| `A-AREA` | 6 | 0.13 mm | Floor boundary at the inside faces (off, not plotted) |
| `A-AREA-IDEN` | 7 | 0.18 mm | Room names and areas |
| `A-ANNO-DIMS` | 1 | 0.18 mm | Overall exterior dimensions |

The file is DXF R2010. `$INSUNITS` is set from the plan's units (1 for inches) so the drawing inserts at the right scale, `$MEASUREMENT` is 0 for imperial and 1 for metric, `$LUNITS` is architectural for imperial plans, and `$LWDISPLAY` is on. The extents are written to the header and the initial view is zoomed to fit.

Every entity carries extended data under the application name `PLAN_TO_DXF`: the id of the wall group, opening or room it came from, and its role (`outline`, `leaf`, `swing`, `mullion`, `area` and so on). CAD programs keep it without showing it. The tests use it to find the entities for one door or one room when they read the file back.

## Quick start

Requires Python 3.11 or newer.

```bash
pip install -e ".[preview]"
plan-to-dxf examples/sample_house.json out/sample_house.dxf --preview docs/sample_house.png
```

```
wrote out/sample_house.dxf
  walls: 11 centrelines -> 12 outlines
  openings: 5 doors, 1 slider, 10 windows
  room             traced  net (sq ft)
  Living / Dining   468.0   449.0
  Kitchen           176.0   169.5
  Bedroom 1         156.0   145.8
  Bedroom 2         156.0   145.8
  Bath               84.0    77.2
  Hall               48.0    43.9
  Closet             32.0    27.8
  preview: docs/sample_house.png
```

"traced" is the area of the polygon as stored in the JSON and "net" is the area written on the label. Other options are `--no-hatch`, `--no-dims` and `-q`. `--preview` renders the DXF it just wrote with ezdxf's drawing add-on and matplotlib, which is an optional dependency (`pip install "plan-to-dxf[preview]"`).

From Python:

```python
from plan_to_dxf import export, load

plan = load("examples/sample_house.json")
doc, summary = export(plan, "house.dxf")  # doc is an ezdxf Drawing
```

To check a file with ezdxf's auditor:

```bash
ezdxf audit out/sample_house.dxf
```

```
auditing file: out/sample_house.dxf
No errors found.
```

The overlap figures in "The problem" come from the wall rectangles before the union:

```python
from shapely.ops import unary_union
from plan_to_dxf import load
from plan_to_dxf.geometry import wall_rectangles

rects = wall_rectangles(load("examples/sample_house.json"))
print(sum(r.area for r in rects) - unary_union(rects).area)  # 368.0
others = [unary_union([q for q in rects if q is not r]) for r in rects]
print(sum(r.boundary.intersection(o).length for r, o in zip(rects, others, strict=True)))  # 392.0
```

## Input format

```json
{
  "units": "in",
  "walls": [{ "id": "ext-s", "a": [0, 0], "b": [480, 0], "thickness": 6 }],
  "openings": [
    { "id": "entry", "wall": "ext-s", "type": "door", "offset": 330, "width": 36,
      "hinge": "right", "swing": "in", "sidelights": [{ "side": "left", "width": 14 }] },
    { "id": "living-front", "wall": "ext-s", "type": "window", "offset": 222,
      "units": [30, 48, 30] }
  ],
  "rooms": [{ "id": "kitchen", "name": "Kitchen",
              "polygon": [[240, 144], [372, 144], [372, 336], [240, 336]] }]
}
```

| Field | Meaning |
|---|---|
| `units` | `in` (default), `ft`, `mm`, `cm` or `m`. All coordinates and sizes use it. |
| `walls[].a`, `b`, `thickness` | Centreline end points and full thickness. |
| `openings[].type` | `door`, `window` or `slider`. |
| `openings[].offset` | Distance along the wall from `a` to the centre of the whole unit, sidelights included. |
| `openings[].width` | Door leaf, slider or window width, without sidelights. For a window with `units` it defaults to their sum. |
| `openings[].hinge`, `swing` | Doors only. See the conventions above. Defaults are `left` and `in`. |
| `openings[].sidelights` | Doors only. `[{ "side": "left", "width": 14 }]`. Sidelights listed first sit next to the door. |
| `openings[].units` | Windows only. Widths of the mulled units in order from `a` to `b`, as numbers or `{ "width": n }`. |
| `rooms[].polygon` | Room outline, traced on centrelines or on inside faces. |

Loading raises a `PlanError` that names the problem if an opening points at a missing wall, runs past the end of its wall, overlaps another opening on the same wall, or has unit widths that do not add up to its width. Duplicate ids and unknown units raise it too.

The sample in `examples/sample_house.json` is a made-up single-storey house, 40 by 28 feet on the centrelines, with two bedrooms, a bath, a closet, a hall, a kitchen and an L-shaped living and dining room.

## Running the tests

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest
```

The 57 tests run in about a second. Most of them export a plan, read the DXF back with ezdxf and check what is in the file:

- `test_layers_and_header.py`: each layer's colour, lineweight, plot flag and on/off state; `$INSUNITS`, `$MEASUREMENT` and `$LUNITS` for inch and millimetre plans; header extents.
- `test_walls.py`: a closed box gives one outline and one hole with four corners each; a T-junction leaves no line across the joint; two doors split a box into two C shapes whose jambs are polygon edges; the sample's 12 outlines share no segment and do not cross; outline area equals the merged walls minus the openings.
- `test_doors.py`: for all four hinge and swing combinations, the arc is on `A-DOOR`, has a radius equal to the door width, is centred on the expected hinge jamb, sweeps 90 degrees on the swing side and ends at the latch jamb. Every door in the sample has exactly one arc. The entry sidelight sits on the expected side with a post, and the slider's two panels overlap by 2 inches in separate tracks.
- `test_windows.py`: combination units of 1 to 4 windows produce 0 to 3 mullion lines at the unit boundaries, found by geometry as well as by tag.
- `test_rooms.py`: a rectangle traced on 130 by 110 inch centrelines with 6 inch walls is labelled `89.6 SQ FT` (124 by 104 inches inside). An L-shape with 48 inch arms and 4 inch walls is labelled `130.8 SQ FT` (18,832 sq in); its centroid is outside the room and both label lines are inside. Tracing on the inside faces gives the same area, a doorway does not change it, and every sample label lies inside its room.
- `test_cli_and_audit.py`: `doc.audit()` reports no errors and no fixes, `ezdxf.recover` reads the file without errors, the preview is a PNG, bad input exits with status 1, and two runs give the same entities in the same order.
- `test_plan.py`: the validation errors listed above.

On Python 3.11 and 3.12, CI runs `ruff check`, `ruff format --check` and `pytest`, then exports the sample and runs `ezdxf audit` on it (`.github/workflows/ci.yml`).

## Limits

- Only ezdxf has read these files in testing. They use plain R2010 entities (LINE, ARC, LWPOLYLINE, HATCH, TEXT, DIMENSION), but they have not been opened in AutoCAD, BricsCAD or LibreCAD as part of this repo.
- Each file holds one storey, all in model space, with no title block, paper space layouts or viewports.
- Walls are straight. Curved walls, and walls that cross each other without ending at a junction, are not handled.
- A wall end counts as joined when it lies inside another wall's thickness. Two walls that nearly meet with a small gap stay apart.
- Each opening is cut only through its own wall, a little past its faces. An opening placed over a wall junction is not detected.
- Door leaves are always drawn open at 90 degrees. Double doors, pocket doors and bifolds are not supported.
- Labels are placed without looking at door swings or other labels, so a small room with a large door can get a label that overlaps the arc.
- Dimensions are overall exterior only, rounded to the nearest half inch for imperial plans.
- Room areas use the largest piece of floor left after removing the walls. A room polygon drawn across a wall loses whatever is on the far side.

## License

MIT. See [LICENSE](LICENSE).
