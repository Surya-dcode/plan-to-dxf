"""The plan JSON schema: load it, check it, and turn it into plain dataclasses."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# DXF $INSUNITS code and inches per drawing unit for each supported unit.
UNITS = {
    "in": (1, 1.0),
    "ft": (2, 12.0),
    "mm": (4, 1 / 25.4),
    "cm": (5, 1 / 2.54),
    "m": (6, 1 / 0.0254),
}

OPENING_TYPES = ("door", "window", "slider")


class PlanError(ValueError):
    """The plan JSON is missing something or contradicts itself."""


@dataclass(frozen=True)
class Wall:
    id: str
    a: tuple[float, float]
    b: tuple[float, float]
    thickness: float

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


@dataclass(frozen=True)
class Sidelight:
    side: str  # "left" or "right", seen the same way as the hinge
    width: float


@dataclass(frozen=True)
class Opening:
    id: str
    wall: str
    type: str
    offset: float  # distance along the wall from wall.a to the centre of the whole unit
    width: float  # door leaf, slider or window width, sidelights not included
    # Standing on the side the door swings into, facing the door: is the hinge on your
    # left or your right?
    hinge: str = "left"
    # "in" swings to the left of the wall's a-to-b direction, "out" to the right. Exterior
    # walls drawn counter-clockwise have the inside of the building on their left.
    swing: str = "in"
    sidelights: tuple[Sidelight, ...] = ()
    units: tuple[float, ...] = ()  # widths of mulled window units, left to right from wall.a

    @property
    def total_width(self) -> float:
        """Width of the rough opening cut into the wall."""
        return self.width + sum(s.width for s in self.sidelights)


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    polygon: tuple[tuple[float, float], ...]


@dataclass
class Plan:
    units: str
    walls: list[Wall]
    openings: list[Opening] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)

    @property
    def insunits(self) -> int:
        return UNITS[self.units][0]

    @property
    def inches_per_unit(self) -> float:
        return UNITS[self.units][1]

    @property
    def metric(self) -> bool:
        return self.units in ("mm", "cm", "m")

    def wall(self, wall_id: str) -> Wall:
        for w in self.walls:
            if w.id == wall_id:
                return w
        raise PlanError(f"no wall with id {wall_id!r}")


def load(path: str | Path) -> Plan:
    with open(path, encoding="utf-8") as f:
        return from_dict(json.load(f))


def _point(value: Any, where: str) -> tuple[float, float]:
    if not (isinstance(value, list | tuple) and len(value) == 2):
        raise PlanError(f"{where}: expected [x, y], got {value!r}")
    return (float(value[0]), float(value[1]))


def _choice(raw: dict, key: str, allowed: tuple[str, ...], default: str, where: str) -> str:
    value = raw.get(key, default)
    if value not in allowed:
        raise PlanError(f"{where}: {key} must be one of {allowed}, got {value!r}")
    return value


def from_dict(data: dict) -> Plan:
    units = data.get("units", "in")
    if units not in UNITS:
        raise PlanError(f"units must be one of {tuple(UNITS)}, got {units!r}")

    walls: list[Wall] = []
    for i, raw in enumerate(data.get("walls", [])):
        where = f"walls[{i}]"
        wall = Wall(
            id=str(raw["id"]),
            a=_point(raw["a"], f"{where}.a"),
            b=_point(raw["b"], f"{where}.b"),
            thickness=float(raw["thickness"]),
        )
        if wall.thickness <= 0:
            raise PlanError(f"wall {wall.id}: thickness must be positive")
        if wall.length == 0:
            raise PlanError(f"wall {wall.id}: a and b are the same point")
        walls.append(wall)
    if not walls:
        raise PlanError("the plan has no walls")
    _unique([w.id for w in walls], "wall")

    openings: list[Opening] = []
    for i, raw in enumerate(data.get("openings", [])):
        where = f"openings[{i}]"
        kind = _choice(raw, "type", OPENING_TYPES, "door", where)
        sidelights = tuple(
            Sidelight(
                side=_choice(s, "side", ("left", "right"), "left", f"{where}.sidelights"),
                width=float(s["width"]),
            )
            for s in raw.get("sidelights", [])
        )
        units_raw = raw.get("units", [])
        units_w = tuple(float(u["width"] if isinstance(u, dict) else u) for u in units_raw)
        width = float(raw["width"]) if "width" in raw else sum(units_w)
        if units_w and abs(sum(units_w) - width) > 1e-6:
            raise PlanError(
                f"opening {raw['id']}: unit widths add up to {sum(units_w)}, width is {width}"
            )
        if sidelights and kind != "door":
            raise PlanError(f"opening {raw['id']}: only doors can have sidelights")
        if units_w and kind != "window":
            raise PlanError(f"opening {raw['id']}: only windows can have units")
        openings.append(
            Opening(
                id=str(raw["id"]),
                wall=str(raw["wall"]),
                type=kind,
                offset=float(raw["offset"]),
                width=width,
                hinge=_choice(raw, "hinge", ("left", "right"), "left", where),
                swing=_choice(raw, "swing", ("in", "out"), "in", where),
                sidelights=sidelights,
                units=units_w,
            )
        )
    _unique([o.id for o in openings], "opening")

    rooms: list[Room] = []
    for i, raw in enumerate(data.get("rooms", [])):
        poly = tuple(_point(p, f"rooms[{i}].polygon") for p in raw["polygon"])
        if len(poly) < 3:
            raise PlanError(f"room {raw['id']}: polygon needs at least 3 points")
        rooms.append(Room(id=str(raw["id"]), name=str(raw.get("name", "")), polygon=poly))
    _unique([r.id for r in rooms], "room")

    plan = Plan(units=units, walls=walls, openings=openings, rooms=rooms)
    _check_openings(plan)
    return plan


def _unique(ids: list[str], what: str) -> None:
    seen = set()
    for i in ids:
        if i in seen:
            raise PlanError(f"duplicate {what} id {i!r}")
        seen.add(i)


def _check_openings(plan: Plan) -> None:
    by_wall: dict[str, list[Opening]] = {}
    for o in plan.openings:
        wall = plan.wall(o.wall)
        if o.width <= 0:
            raise PlanError(f"opening {o.id}: width must be positive")
        lo, hi = o.offset - o.total_width / 2, o.offset + o.total_width / 2
        if lo < -1e-6 or hi > wall.length + 1e-6:
            raise PlanError(
                f"opening {o.id}: spans {lo:g} to {hi:g} along wall {wall.id}, "
                f"which is {wall.length:g} long"
            )
        by_wall.setdefault(o.wall, []).append(o)
    for wall_id, items in by_wall.items():
        items.sort(key=lambda o: o.offset)
        for left, right in zip(items, items[1:], strict=False):
            if left.offset + left.total_width / 2 > right.offset - right.total_width / 2 + 1e-6:
                raise PlanError(f"openings {left.id} and {right.id} overlap on wall {wall_id}")
