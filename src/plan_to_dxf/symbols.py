"""Plan symbols for doors, sliders and windows as plain lines, arcs and outlines.

Nothing here knows about DXF. Every primitive carries the layer it belongs on, the id of
the opening it was drawn for, and a role ("leaf", "swing", "glass", "mullion", ...) that
the writer stores as extended data so the file can be read back and checked.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import Frame, Vec
from .plan import Opening, Plan, Wall

DOOR = "A-DOOR"
GLAZ = "A-GLAZ"

# Real-world sizes in inches; converted to plan units before use.
LEAF_THICKNESS_IN = 1.5
PANEL_THICKNESS_IN = 1.5
PANEL_OVERLAP_IN = 2.0
GLASS_GAP_IN = 1.0


@dataclass(frozen=True)
class Line:
    start: Vec
    end: Vec
    layer: str
    owner: str
    role: str


@dataclass(frozen=True)
class Arc:
    center: Vec
    radius: float
    start_angle: float  # degrees, counter-clockwise to end_angle, as in DXF
    end_angle: float
    layer: str
    owner: str
    role: str


@dataclass(frozen=True)
class Outline:
    points: tuple[Vec, ...]  # closed
    layer: str
    owner: str
    role: str


Primitive = Line | Arc | Outline


def _angle(v: Vec) -> float:
    return math.degrees(math.atan2(v[1], v[0])) % 360.0


def _sides(opening: Opening) -> tuple[int, int]:
    """Return (swing_sign, right_sign).

    swing_sign is +1 if the door opens towards the wall's left (`across` > 0).
    right_sign is the `along` direction that is on the right hand of a person standing
    on the swing side and facing the door.
    """
    swing = 1 if opening.swing == "in" else -1
    # Facing the wall from the swing side means looking along -swing * n. Turning that
    # direction 90 degrees clockwise gives the right hand, which works out to -swing * u.
    return swing, -swing


def door_layout(opening: Opening) -> tuple[float, float, list[tuple[float, float, str]]]:
    """Split a door's rough opening along the wall into the leaf and its sidelights.

    Returns (door_start, door_end, sidelights) with sidelights as (start, end, side).
    All values are distances along the wall from wall.a.
    """
    _, right = _sides(opening)
    low_side = "right" if right < 0 else "left"
    lo = opening.offset - opening.total_width / 2
    low = [s for s in opening.sidelights if s.side == low_side]
    high = [s for s in opening.sidelights if s.side != low_side]
    pieces = []
    pos = lo
    # Sidelights listed first sit next to the door, so the low end is filled outside-in.
    for s in reversed(low):
        pieces.append((pos, pos + s.width, s.side))
        pos += s.width
    door_start = pos
    door_end = pos + opening.width
    pos = door_end
    for s in high:
        pieces.append((pos, pos + s.width, s.side))
        pos += s.width
    return door_start, door_end, pieces


def door(opening: Opening, wall: Wall, plan: Plan) -> list[Primitive]:
    f = Frame.of(wall)
    swing, right = _sides(opening)
    half_t = wall.thickness / 2
    width = opening.width
    d0, d1, sidelights = door_layout(opening)

    # The hinge jamb is at whichever end of the leaf is on the hinge hand.
    hinge_at_high = (opening.hinge == "right") == (right > 0)
    hinge_along, toward_free = (d1, -1.0) if hinge_at_high else (d0, 1.0)
    hinge = f.at(hinge_along, swing * half_t)
    s = (f.n[0] * swing, f.n[1] * swing)  # unit vector into the swing side
    d = (f.u[0] * toward_free, f.u[1] * toward_free)  # from hinge towards the latch

    leaf_t = min(LEAF_THICKNESS_IN / plan.inches_per_unit, width / 10)
    tip = (hinge[0] + s[0] * width, hinge[1] + s[1] * width)
    leaf = (
        hinge,
        tip,
        (tip[0] + d[0] * leaf_t, tip[1] + d[1] * leaf_t),
        (hinge[0] + d[0] * leaf_t, hinge[1] + d[1] * leaf_t),
    )

    # Swing arc from the open leaf back to the latch jamb, a quarter circle.
    cross = s[0] * d[1] - s[1] * d[0]
    a_start, a_end = (_angle(s), _angle(d)) if cross > 0 else (_angle(d), _angle(s))

    out: list[Primitive] = [
        Outline(leaf, DOOR, opening.id, "leaf"),
        Arc(hinge, width, a_start, a_end, DOOR, opening.id, "swing"),
    ]
    for start, end, _side in sidelights:
        out += _glazing(f, wall, start, end, opening.id, plan, role="sidelight")
        # A post between the leaf and the sidelight; the wall outline closes the outer jambs.
        post_at = d0 if abs(end - d0) < 1e-9 else (d1 if abs(start - d1) < 1e-9 else None)
        if post_at is not None:
            out.append(
                Line(f.at(post_at, -half_t), f.at(post_at, half_t), DOOR, opening.id, "post")
            )
    # Mullions between two sidelights side by side.
    ordered = sorted(sidelights)
    for (_, end, _a), (start, _, _b) in zip(ordered, ordered[1:], strict=False):
        if abs(end - start) < 1e-9:
            out.append(Line(f.at(end, -half_t), f.at(end, half_t), GLAZ, opening.id, "mullion"))
    return out


def slider(opening: Opening, wall: Wall, plan: Plan) -> list[Primitive]:
    """Two panels in separate tracks that overlap in the middle."""
    f = Frame.of(wall)
    lo = opening.offset - opening.width / 2
    hi = opening.offset + opening.width / 2
    pt = min(PANEL_THICKNESS_IN / plan.inches_per_unit, wall.thickness / 4)
    ov = min(PANEL_OVERLAP_IN / plan.inches_per_unit, opening.width / 4) / 2
    mid = opening.offset
    return [
        Outline(tuple(f.rect(lo, mid + ov, 0, pt)), DOOR, opening.id, "panel"),
        Outline(tuple(f.rect(mid - ov, hi, -pt, 0)), DOOR, opening.id, "panel"),
    ]


def _glazing(
    f: Frame, wall: Wall, start: float, end: float, owner: str, plan: Plan, role: str = "glass"
) -> list[Primitive]:
    """Sill lines on both wall faces and a double glass line in the middle."""
    half_t = wall.thickness / 2
    gap = min(GLASS_GAP_IN / plan.inches_per_unit, wall.thickness / 4) / 2
    return [
        Line(f.at(start, half_t), f.at(end, half_t), GLAZ, owner, "sill"),
        Line(f.at(start, -half_t), f.at(end, -half_t), GLAZ, owner, "sill"),
        Line(f.at(start, gap), f.at(end, gap), GLAZ, owner, role),
        Line(f.at(start, -gap), f.at(end, -gap), GLAZ, owner, role),
    ]


def window(opening: Opening, wall: Wall, plan: Plan) -> list[Primitive]:
    """A window, or a combination unit drawn as separate windows with mullions between."""
    f = Frame.of(wall)
    half_t = wall.thickness / 2
    widths = opening.units or (opening.width,)
    pos = opening.offset - opening.width / 2
    out: list[Primitive] = []
    for i, w in enumerate(widths):
        out += _glazing(f, wall, pos, pos + w, opening.id, plan)
        pos += w
        if i < len(widths) - 1:
            out.append(Line(f.at(pos, -half_t), f.at(pos, half_t), GLAZ, opening.id, "mullion"))
    return out


def opening_symbols(plan: Plan) -> list[Primitive]:
    drawers = {"door": door, "slider": slider, "window": window}
    out: list[Primitive] = []
    for o in plan.openings:
        out += drawers[o.type](o, plan.wall(o.wall), plan)
    return out
