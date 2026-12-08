"""Wall outlines and room areas, computed with shapely."""

from __future__ import annotations

import math
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import polylabel, unary_union

from .plan import Opening, Plan, Room, Wall

Vec = tuple[float, float]


@dataclass(frozen=True)
class Frame:
    """A wall's local axes: `along` runs from a to b, `across` is positive to the left."""

    origin: Vec
    u: Vec
    n: Vec

    @classmethod
    def of(cls, wall: Wall) -> Frame:
        dx, dy = wall.b[0] - wall.a[0], wall.b[1] - wall.a[1]
        length = math.hypot(dx, dy)
        u = (dx / length, dy / length)
        return cls(origin=wall.a, u=u, n=(-u[1], u[0]))

    def at(self, along: float, across: float) -> Vec:
        return (
            self.origin[0] + self.u[0] * along + self.n[0] * across,
            self.origin[1] + self.u[1] * along + self.n[1] * across,
        )

    def rect(self, a0: float, a1: float, c0: float, c1: float) -> list[Vec]:
        return [self.at(a0, c0), self.at(a1, c0), self.at(a1, c1), self.at(a0, c1)]


def grid(plan: Plan) -> float:
    """Coordinate grid that outlines are snapped to: 1/1000 inch."""
    return 0.001 / plan.inches_per_unit


def _end_extension(wall: Wall, end: Vec, walls: list[Wall]) -> float:
    """How far to push a wall end so it fills the corner or T it meets.

    An end that lies inside another wall's body is pushed by half that wall's thickness,
    which reaches the other wall's far face. A free end is left where it is.
    """
    p = Point(end)
    ext = 0.0
    for other in walls:
        if other.id == wall.id:
            continue
        if LineString([other.a, other.b]).distance(p) <= other.thickness / 2 + 1e-9:
            ext = max(ext, other.thickness / 2)
    return ext


def wall_rectangles(plan: Plan) -> list[Polygon]:
    """One rectangle per wall, at full thickness, with ends extended into joints."""
    rects = []
    for wall in plan.walls:
        f = Frame.of(wall)
        a_ext = _end_extension(wall, wall.a, plan.walls)
        b_ext = _end_extension(wall, wall.b, plan.walls)
        half = wall.thickness / 2
        rects.append(Polygon(f.rect(-a_ext, wall.length + b_ext, -half, half)))
    return rects


def solid_walls(plan: Plan) -> Polygon | MultiPolygon:
    """All walls merged into one footprint, before any openings are cut."""
    merged = unary_union(wall_rectangles(plan))
    return shapely.set_precision(merged, grid(plan))


def opening_cut(opening: Opening, wall: Wall) -> Polygon:
    f = Frame.of(wall)
    half = opening.total_width / 2
    depth = wall.thickness / 2 * 1.02
    return Polygon(f.rect(opening.offset - half, opening.offset + half, -depth, depth))


def wall_outlines(plan: Plan) -> list[Polygon]:
    """The merged walls with every opening cut out, as separate polygons.

    Each polygon's boundary is the line an architect would draw: wall faces, closed
    jambs at every opening, and no line where two walls meet.
    """
    cuts = [opening_cut(o, plan.wall(o.wall)) for o in plan.openings]
    geom = solid_walls(plan).difference(unary_union(cuts)) if cuts else solid_walls(plan)
    geom = shapely.set_precision(geom, grid(plan))
    polys = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    # Drop collinear vertices left over from the union, then order the result so the
    # output file does not change from run to run.
    polys = [p.simplify(0) for p in polys if p.area > 0]
    polys = [shapely.normalize(p) for p in polys]
    return sorted(polys, key=lambda p: (round(p.bounds[0], 6), round(p.bounds[1], 6)))


@dataclass(frozen=True)
class RoomArea:
    room: Room
    traced: Polygon  # the polygon as given in the plan
    net: Polygon  # the part not covered by walls: the floor between the inside faces
    label_at: Vec

    def area(self, plan: Plan) -> float:
        """Net floor area in square feet, or square metres for metric plans."""
        return to_display_area(self.net.area, plan)


def to_display_area(area_units: float, plan: Plan) -> float:
    if plan.metric:
        metres_per_unit = plan.inches_per_unit * 0.0254
        return area_units * metres_per_unit**2
    return area_units * plan.inches_per_unit**2 / 144.0


def area_label(area: float, plan: Plan) -> str:
    return f"{area:.1f} m2" if plan.metric else f"{area:.1f} SQ FT"


def room_areas(plan: Plan, walls: Polygon | MultiPolygon | None = None) -> list[RoomArea]:
    """Net area and label point for each room.

    The room polygon may be traced on the wall centrelines or on the inside faces. Either
    way the wall footprint is subtracted, so the area is the floor inside the wall faces.
    Door openings do not add area: the solid walls are used, before openings are cut.
    """
    walls = solid_walls(plan) if walls is None else walls
    out = []
    for room in plan.rooms:
        traced = shapely.make_valid(Polygon(room.polygon))
        net = traced.difference(walls)
        pieces = [g for g in getattr(net, "geoms", [net]) if isinstance(g, Polygon) and g.area]
        if not pieces:
            raise ValueError(f"room {room.id}: nothing is left after removing the walls")
        largest = max(pieces, key=lambda g: g.area)
        out.append(RoomArea(room, Polygon(room.polygon), largest, label_point(largest, plan)))
    return out


def label_point(poly: Polygon, plan: Plan) -> Vec:
    """A point well inside the room for its name and area.

    The pole of inaccessibility (the point farthest from every edge) always lies inside,
    even for an L or U shape whose centroid falls in the wall or outside. For a plain
    rectangle there is a whole line of such points, so the centroid is used instead when
    it is inside and nearly as far from the edges, which keeps labels centred.
    """
    pole = polylabel(poly, tolerance=0.25 / plan.inches_per_unit)
    room_edge = poly.boundary
    centroid = poly.centroid
    if poly.contains(centroid) and room_edge.distance(centroid) >= 0.9 * room_edge.distance(pole):
        return (centroid.x, centroid.y)
    return (pole.x, pole.y)
