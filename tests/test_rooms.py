import pytest
from shapely.geometry import Point, Polygon

from plan_to_dxf import from_dict
from plan_to_dxf.geometry import room_areas

from .helpers import roundtrip, tagged


def ring_walls(points, t):
    n = len(points)
    return [
        {"id": f"w{i}", "a": list(points[i]), "b": list(points[(i + 1) % n]), "thickness": t}
        for i in range(n)
    ]


def label_texts(doc, room_id):
    name = tagged(doc, room_id, "name", "TEXT")[0]
    area = tagged(doc, room_id, "area", "TEXT")[0]
    return name, area


def test_rectangle_area_is_measured_from_the_inside_faces(tmp_path):
    # Centrelines 130 x 110 with 6" walls: inside faces 124 x 104 = 12,896 sq in.
    corners = [(0, 0), (130, 0), (130, 110), (0, 110)]
    data = {
        "walls": ring_walls(corners, 6),
        "rooms": [{"id": "r", "name": "Den", "polygon": [list(p) for p in corners]}],
    }
    _, doc = roundtrip(data, tmp_path)
    name, area = label_texts(doc, "r")
    assert name.dxf.text == "DEN"
    assert area.dxf.text == "89.6 SQ FT"  # 12896 / 144 = 89.56
    assert name.dxf.layer == area.dxf.layer == "A-AREA-IDEN"


def test_l_shaped_room_area_and_label_point(tmp_path):
    # Arms 48" wide on centrelines, 4" walls. Inside faces:
    # (2,2) (238,2) (238,46) (46,46) (46,238) (2,238)
    # area = 236 * 44 + 44 * 192 = 18,832 sq in = 130.78 sq ft
    corners = [(0, 0), (240, 0), (240, 48), (48, 48), (48, 240), (0, 240)]
    data = {
        "walls": ring_walls(corners, 4),
        "rooms": [{"id": "r", "name": "Gallery", "polygon": [list(p) for p in corners]}],
    }
    plan, doc = roundtrip(data, tmp_path)
    _, area = label_texts(doc, "r")
    assert area.dxf.text == "130.8 SQ FT"

    inside = Polygon([(2, 2), (238, 2), (238, 46), (46, 46), (46, 238), (2, 238)])
    assert not inside.contains(inside.centroid)  # why the centroid is not used
    for text in label_texts(doc, "r"):
        assert inside.contains(Point(text.dxf.align_point.vec2))
    ra = room_areas(plan)[0]
    assert ra.net.equals(inside)


def test_traced_on_inside_faces_gives_the_same_area(tmp_path):
    walls = ring_walls([(0, 0), (130, 0), (130, 110), (0, 110)], 6)
    faces = [[3, 3], [127, 3], [127, 107], [3, 107]]
    plan = from_dict({"walls": walls, "rooms": [{"id": "r", "polygon": faces}]})
    assert room_areas(plan)[0].area(plan) == pytest.approx(12896 / 144)


def test_doorways_do_not_add_area(tmp_path):
    corners = [(0, 0), (130, 0), (130, 110), (0, 110)]
    data = {
        "walls": ring_walls(corners, 6),
        "openings": [{"id": "d", "wall": "w0", "type": "door", "offset": 65, "width": 32}],
        "rooms": [{"id": "r", "name": "Den", "polygon": [list(p) for p in corners]}],
    }
    _, doc = roundtrip(data, tmp_path)
    assert label_texts(doc, "r")[1].dxf.text == "89.6 SQ FT"


def test_sample_labels_sit_inside_their_rooms(sample_plan, sample_doc):
    for ra in room_areas(sample_plan):
        for text in label_texts(sample_doc, ra.room.id):
            assert ra.net.contains(Point(text.dxf.align_point.vec2)), ra.room.name


def test_sample_rooms_tile_the_house(sample_plan):
    traced = sum(Polygon(r.polygon).area for r in sample_plan.rooms)
    assert traced == pytest.approx(480 * 336)


def test_area_boundary_polylines(sample_plan, sample_doc):
    for ra in room_areas(sample_plan):
        (pl,) = tagged(sample_doc, ra.room.id, "boundary", "LWPOLYLINE")
        assert pl.dxf.layer == "A-AREA"
        assert Polygon([p[:2] for p in pl.get_points()]).area == pytest.approx(ra.net.area)
