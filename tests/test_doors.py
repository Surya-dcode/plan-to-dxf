import math

import pytest
from shapely.geometry import Point

from .helpers import box_walls, polyline_polygon, roundtrip, tagged


def one_door(tmp_path, **door):
    opening = {"id": "d", "wall": "x0", "type": "door", "offset": 60, "width": 30, **door}
    return roundtrip({"walls": box_walls(120, 96), "openings": [opening]}, tmp_path)


def arc_midpoint(arc):
    sweep = (arc.dxf.end_angle - arc.dxf.start_angle) % 360
    mid = math.radians(arc.dxf.start_angle + sweep / 2)
    cx, cy, _ = arc.dxf.center
    return cx + arc.dxf.radius * math.cos(mid), cy + arc.dxf.radius * math.sin(mid)


# Wall x0 runs from (0, 0) to (120, 0); its left side (+y) is inside the box.
# The opening spans x = 45 to 75 and the wall faces are at y = -3 and y = +3.
@pytest.mark.parametrize(
    ("swing", "hinge", "hinge_xy"),
    [
        ("in", "left", (75, 3)),  # inside, facing south: left hand is east
        ("in", "right", (45, 3)),
        ("out", "left", (45, -3)),  # outside, facing north: left hand is west
        ("out", "right", (75, -3)),
    ],
)
def test_swing_arc_hinge_side_and_direction(tmp_path, swing, hinge, hinge_xy):
    _, doc = one_door(tmp_path, swing=swing, hinge=hinge)
    arcs = tagged(doc, "d", "swing", "ARC")
    assert len(arcs) == 1
    arc = arcs[0]
    assert arc.dxf.layer == "A-DOOR"
    assert arc.dxf.radius == pytest.approx(30)
    assert tuple(arc.dxf.center)[:2] == pytest.approx(hinge_xy)
    assert (arc.dxf.end_angle - arc.dxf.start_angle) % 360 == pytest.approx(90)

    # The arc sweeps on the swing side and ends at the latch jamb on that face.
    mx, my = arc_midpoint(arc)
    assert (my > 3) if swing == "in" else (my < -3)
    latch = (45 if hinge_xy[0] == 75 else 75, hinge_xy[1])
    ends = [tuple(arc.start_point)[:2], tuple(arc.end_point)[:2]]
    assert any(p == pytest.approx(latch) for p in ends)

    # The open leaf starts at the hinge and is as long as the door is wide.
    leaf = polyline_polygon(tagged(doc, "d", "leaf", "LWPOLYLINE")[0])
    assert leaf.exterior.distance(Point(hinge_xy)) < 1e-9
    x0, y0, x1, y1 = leaf.bounds
    assert y1 - y0 == pytest.approx(30)
    assert x1 - x0 == pytest.approx(1.5)


def test_every_sample_door_has_one_arc_with_its_width(sample_plan, sample_doc):
    doors = [o for o in sample_plan.openings if o.type == "door"]
    assert len(doors) == 5
    for o in doors:
        arcs = tagged(sample_doc, o.id, "swing", "ARC")
        assert len(arcs) == 1, o.id
        assert arcs[0].dxf.layer == "A-DOOR"
        assert arcs[0].dxf.radius == pytest.approx(o.width)


def test_entry_sidelight_sits_beside_the_door_with_a_post(sample_doc):
    # Entry: 36" door plus a 14" sidelight on wall ext-s, unit centred at x = 330.
    # Standing inside facing the door (south), "left" is east, so the glass is at 341-355.
    arc = tagged(sample_doc, "entry", "swing", "ARC")[0]
    assert tuple(arc.dxf.center)[:2] == pytest.approx((305, 3))  # hinge "right" = west end
    glass = tagged(sample_doc, "entry", "sidelight", "LINE")
    assert len(glass) == 2
    for line in glass:
        assert line.dxf.layer == "A-GLAZ"
        xs = sorted([line.dxf.start[0], line.dxf.end[0]])
        assert xs == pytest.approx([341, 355])
    posts = tagged(sample_doc, "entry", "post", "LINE")
    assert len(posts) == 1
    assert posts[0].dxf.start[0] == pytest.approx(341)
    assert abs(posts[0].dxf.end[1] - posts[0].dxf.start[1]) == pytest.approx(6)


def test_slider_is_two_overlapping_panels_in_separate_tracks(sample_doc):
    panels = [polyline_polygon(e) for e in tagged(sample_doc, "patio", "panel")]
    assert len(panels) == 2
    a, b = panels
    assert all(e.dxf.layer == "A-DOOR" for e in tagged(sample_doc, "patio", "panel"))
    # Patio slider: 72" wide on the rear wall, centred at x = 426.
    x0 = min(p.bounds[0] for p in panels)
    x1 = max(p.bounds[2] for p in panels)
    assert (x0, x1) == pytest.approx((390, 462))
    overlap = min(a.bounds[2], b.bounds[2]) - max(a.bounds[0], b.bounds[0])
    assert overlap == pytest.approx(2)
    assert a.intersection(b).area == pytest.approx(0)  # different tracks
    assert not tagged(sample_doc, "patio", "swing")
