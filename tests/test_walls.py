import itertools

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from plan_to_dxf import from_dict
from plan_to_dxf.geometry import solid_walls, wall_outlines, wall_rectangles

from .helpers import box_walls, polyline_polygon, roundtrip, tagged


def wall_polylines(doc):
    return [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == "A-WALL"]


def test_closed_box_is_one_outline_and_one_hole_with_square_corners(tmp_path):
    _, doc = roundtrip({"walls": box_walls(120, 96)}, tmp_path)
    plines = wall_polylines(doc)
    assert len(plines) == 2
    outer, inner = sorted(plines, key=lambda e: -polyline_polygon(e).area)
    # Four corners each: the overlapping wall ends merged instead of leaving extra vertices.
    assert len(outer) == 4 and len(inner) == 4
    assert polyline_polygon(outer).bounds == (-3, -3, 123, 99)
    assert polyline_polygon(inner).bounds == (3, 3, 117, 93)


def test_t_junction_merges_without_a_line_across_the_joint(tmp_path):
    walls = box_walls(240, 120)
    walls.append({"id": "mid", "a": [120, 0], "b": [120, 120], "thickness": 4})
    _, doc = roundtrip({"walls": walls}, tmp_path)
    plines = wall_polylines(doc)
    assert len(plines) == 3  # the outer face and one hole per room
    outer = max((polyline_polygon(e) for e in plines), key=lambda p: p.area)
    assert len(outer.exterior.coords) - 1 == 4


def test_openings_split_the_outline_and_close_the_jambs(tmp_path):
    data = {
        "walls": box_walls(120, 96),
        "openings": [
            {"id": "d1", "wall": "x0", "type": "door", "offset": 60, "width": 30},
            {"id": "d2", "wall": "x2", "type": "door", "offset": 60, "width": 30},
        ],
    }
    _, doc = roundtrip(data, tmp_path)
    plines = wall_polylines(doc)
    assert len(plines) == 2  # two C shapes, no holes left
    for e in plines:
        poly = polyline_polygon(e)
        assert poly.is_valid
        # Each C shape has 8 corners; the jambs are edges of the polygon itself.
        assert len(poly.exterior.coords) - 1 == 8


def test_sample_outline_count(sample_plan, sample_doc):
    outlines = wall_outlines(sample_plan)
    rings = sum(1 + len(p.interiors) for p in outlines)
    assert len(wall_polylines(sample_doc)) == rings
    assert len(tagged(sample_doc, role="outline")) == len(outlines) == 12


def test_sample_wall_outlines_do_not_overlap(sample_doc):
    rings = [
        LineString(list(polyline_polygon(e).exterior.coords)) for e in wall_polylines(sample_doc)
    ]
    for a, b in itertools.combinations(rings, 2):
        shared = a.intersection(b)
        assert shared.length == 0, "two wall outlines share a segment"
        assert not a.crosses(b)


def test_outline_area_matches_walls_minus_openings(sample_plan, sample_doc):
    outlines = [p for p in wall_outlines(sample_plan)]
    total = sum(p.area for p in outlines)
    # The polylines read back describe the same area.
    read = 0.0
    for e in tagged(sample_doc, role="outline"):
        read += polyline_polygon(e).area
    for e in tagged(sample_doc, role="hole"):
        read -= polyline_polygon(e).area
    assert abs(read - total) < 1e-3


def test_naive_rectangles_overlap_and_the_union_removes_it(sample_plan):
    rects = wall_rectangles(sample_plan)
    overlap = sum(r.area for r in rects) - unary_union(rects).area
    assert overlap > 0
    merged = solid_walls(sample_plan)
    assert merged.is_valid
    assert abs(sum(r.area for r in rects) - overlap - merged.area) < 1e-3


def test_free_wall_end_is_not_extended():
    plan = from_dict({"walls": [{"id": "w", "a": [0, 0], "b": [100, 0], "thickness": 6}]})
    assert solid_walls(plan).bounds == (0, -3, 100, 3)
    assert isinstance(solid_walls(plan), Polygon)
