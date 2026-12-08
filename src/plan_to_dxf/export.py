"""Build the DXF document: layers, header, walls, openings, room labels, dimensions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import ezdxf
from ezdxf import bbox, zoom
from ezdxf.document import Drawing
from ezdxf.enums import TextEntityAlignment
from ezdxf.layouts import Modelspace
from shapely.geometry import Polygon

from . import geometry, symbols
from .plan import Plan

APPID = "PLAN_TO_DXF"


@dataclass(frozen=True)
class LayerSpec:
    name: str
    color: int  # AutoCAD Color Index
    lineweight: int  # hundredths of a millimetre
    description: str
    plot: bool = True
    on: bool = True


# Names follow the US National CAD Standard: discipline A, major group, minor group.
LAYERS = (
    LayerSpec("A-WALL", 7, 50, "Walls: outline of the merged wall footprint"),
    LayerSpec("A-WALL-PATT", 253, 9, "Walls: solid poche fill"),
    LayerSpec("A-DOOR", 3, 25, "Doors: leaves, swings, slider panels, sidelight posts"),
    LayerSpec("A-GLAZ", 5, 18, "Glazing: window and sidelight symbols, mullions"),
    LayerSpec("A-AREA", 6, 13, "Area boundaries at the inside wall faces", plot=False, on=False),
    LayerSpec("A-AREA-IDEN", 7, 18, "Room names and areas"),
    LayerSpec("A-ANNO-DIMS", 1, 18, "Overall dimensions"),
)

# Annotation sizes in inches, converted to plan units.
NAME_HEIGHT_IN = 7.0
AREA_HEIGHT_IN = 5.0
DIM_TEXT_IN = 6.0
DIM_OFFSET_IN = 48.0


@dataclass
class Summary:
    walls: int
    outlines: int
    openings: dict[str, int]
    rooms: list[tuple[str, float, float, str]]  # name, traced area, net area, label text


def _tag(entity, owner: str, role: str) -> None:
    entity.set_xdata(APPID, [(1000, owner), (1000, role)])


def _setup(plan: Plan) -> Drawing:
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = plan.insunits
    doc.header["$MEASUREMENT"] = 1 if plan.metric else 0
    doc.header["$LUNITS"] = 2 if plan.metric else 4  # decimal, or architectural
    doc.header["$LWDISPLAY"] = 1
    doc.appids.add(APPID)
    for spec in LAYERS:
        layer = doc.layers.add(spec.name, color=spec.color)
        layer.dxf.lineweight = spec.lineweight
        layer.dxf.plot = 1 if spec.plot else 0
        layer.description = spec.description
        if not spec.on:
            layer.off()
    return doc


def _ring(poly_coords) -> list[tuple[float, float]]:
    pts = [(float(x), float(y)) for x, y in poly_coords]
    return pts[:-1] if pts and pts[0] == pts[-1] else pts


def _walls(msp: Modelspace, outlines: list[Polygon], hatch: bool) -> None:
    if hatch:
        for poly in outlines:
            h = msp.add_hatch(dxfattribs={"layer": "A-WALL-PATT", "color": 256})
            h.set_solid_fill(color=256)
            h.paths.add_polyline_path(
                _ring(poly.exterior.coords),
                is_closed=True,
                flags=ezdxf.const.BOUNDARY_PATH_EXTERNAL,
            )
            for hole in poly.interiors:
                h.paths.add_polyline_path(_ring(hole.coords), is_closed=True)
            _tag(h, "walls", "poche")
    for i, poly in enumerate(outlines):
        rings = [("outline", poly.exterior)] + [("hole", r) for r in poly.interiors]
        for role, ring in rings:
            pl = msp.add_lwpolyline(_ring(ring.coords), close=True, dxfattribs={"layer": "A-WALL"})
            _tag(pl, f"walls/{i}", role)


def _symbols(msp: Modelspace, prims: list[symbols.Primitive]) -> None:
    for p in prims:
        attribs = {"layer": p.layer}
        if isinstance(p, symbols.Line):
            e = msp.add_line(p.start, p.end, dxfattribs=attribs)
        elif isinstance(p, symbols.Arc):
            e = msp.add_arc(p.center, p.radius, p.start_angle, p.end_angle, dxfattribs=attribs)
        else:
            e = msp.add_lwpolyline(p.points, close=True, dxfattribs=attribs)
        _tag(e, p.owner, p.role)


def _rooms(msp: Modelspace, plan: Plan, areas: list[geometry.RoomArea]) -> list:
    inch = 1 / plan.inches_per_unit
    name_h, area_h = NAME_HEIGHT_IN * inch, AREA_HEIGHT_IN * inch
    rows = []
    for ra in areas:
        boundary = msp.add_lwpolyline(
            _ring(ra.net.exterior.coords), close=True, dxfattribs={"layer": "A-AREA"}
        )
        _tag(boundary, ra.room.id, "boundary")
        x, y = ra.label_at
        label = geometry.area_label(ra.area(plan), plan)
        name = msp.add_text(
            ra.room.name.upper(), height=name_h, dxfattribs={"layer": "A-AREA-IDEN"}
        )
        name.set_placement((x, y + 0.7 * name_h), align=TextEntityAlignment.MIDDLE_CENTER)
        _tag(name, ra.room.id, "name")
        text = msp.add_text(label, height=area_h, dxfattribs={"layer": "A-AREA-IDEN"})
        text.set_placement((x, y - 0.7 * area_h), align=TextEntityAlignment.MIDDLE_CENTER)
        _tag(text, ra.room.id, "area")
        traced = geometry.to_display_area(ra.traced.area, plan)
        rows.append((ra.room.name, traced, ra.area(plan), label))
    return rows


def feet_inches(length_in: float) -> str:
    """Format a length in inches the way US plans do, to the nearest 1/2 inch: 40'-6 1/2"."""
    halves = round(length_in * 2)
    feet, rem = divmod(halves, 24)
    inches, half = divmod(rem, 2)
    return f"{feet}'-{inches}{' 1/2' if half else ''}\""


def _dimensions(doc: Drawing, msp: Modelspace, plan: Plan, solid) -> None:
    inch = 1 / plan.inches_per_unit
    style = doc.dimstyles.new("PLAN")
    style.dxf.dimtxt = DIM_TEXT_IN * inch
    style.dxf.dimasz = 4 * inch
    style.dxf.dimtsz = 3 * inch  # architectural ticks instead of arrows
    style.dxf.dimexo = 4 * inch
    style.dxf.dimexe = 3 * inch
    style.dxf.dimgap = 2 * inch
    style.dxf.dimtad = 1  # text above the dimension line
    style.dxf.dimlunit = 2 if plan.metric else 4
    style.dxf.dimdec = 0

    x0, y0, x1, y1 = solid.bounds
    off = DIM_OFFSET_IN * inch
    width, depth = x1 - x0, y1 - y0

    def text(length: float) -> str:
        return "<>" if plan.metric else feet_inches(length * plan.inches_per_unit)

    attribs = {"layer": "A-ANNO-DIMS"}
    horizontal = msp.add_linear_dim(
        base=(x0, y0 - off),
        p1=(x0, y0),
        p2=(x1, y0),
        angle=0,
        text=text(width),
        dimstyle="PLAN",
        dxfattribs=attribs,
    )
    vertical = msp.add_linear_dim(
        base=(x0 - off, y0),
        p1=(x0, y0),
        p2=(x0, y1),
        angle=90,
        text=text(depth),
        dimstyle="PLAN",
        dxfattribs=attribs,
    )
    for dim, role in ((horizontal, "overall-width"), (vertical, "overall-depth")):
        dim.render()
        _tag(dim.dimension, "plan", role)


def build(plan: Plan, hatch: bool = True, dims: bool = True) -> tuple[Drawing, Summary]:
    doc = _setup(plan)
    msp = doc.modelspace()

    solid = geometry.solid_walls(plan)
    outlines = geometry.wall_outlines(plan)
    _walls(msp, outlines, hatch)
    _symbols(msp, symbols.opening_symbols(plan))
    rows = _rooms(msp, plan, geometry.room_areas(plan, solid))
    if dims:
        _dimensions(doc, msp, plan, solid)

    extents = bbox.extents(msp)
    if extents.has_data:
        # ezdxf copies the modelspace layout's extents into the header when it saves.
        msp.reset_extents(extents.extmin, extents.extmax)
        zoom.extents(msp, factor=1.05)

    counts: dict[str, int] = {}
    for o in plan.openings:
        counts[o.type] = counts.get(o.type, 0) + 1
    return doc, Summary(len(plan.walls), len(outlines), counts, rows)


def export(
    plan: Plan, path: str | Path, hatch: bool = True, dims: bool = True
) -> tuple[Drawing, Summary]:
    doc, summary = build(plan, hatch=hatch, dims=dims)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(path)
    return doc, summary
