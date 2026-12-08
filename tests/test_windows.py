import math

import pytest

from .helpers import box_walls, roundtrip, tagged


def mullion_lines(doc, wall_thickness, span):
    """A-GLAZ lines that cross the full wall thickness inside the opening span."""
    lo, hi = span
    out = []
    for line in doc.modelspace().query("LINE"):
        if line.dxf.layer != "A-GLAZ":
            continue
        (x0, y0, _), (x1, y1, _) = line.dxf.start, line.dxf.end
        across = math.isclose(x0, x1) and math.isclose(abs(y1 - y0), wall_thickness)
        if across and lo < x0 < hi:
            out.append(x0)
    return sorted(out)


@pytest.mark.parametrize(
    ("units", "mullions_at"),
    [
        ([48], []),
        ([30, 30], [60]),
        ([24, 36, 24], [42, 78]),
        ([20, 20, 20, 20], [40, 60, 80]),
    ],
)
def test_combination_window_mullions(tmp_path, units, mullions_at):
    window = {"id": "w", "wall": "x0", "type": "window", "offset": 60, "units": units}
    _, doc = roundtrip({"walls": box_walls(120, 96), "openings": [window]}, tmp_path)
    lo = 60 - sum(units) / 2
    assert mullion_lines(doc, 6, (lo, lo + sum(units))) == pytest.approx(mullions_at)
    assert len(tagged(doc, "w", "mullion", "LINE")) == len(units) - 1
    # Each unit gets its own pair of glass lines and pair of sill lines.
    assert len(tagged(doc, "w", "glass", "LINE")) == 2 * len(units)
    assert len(tagged(doc, "w", "sill", "LINE")) == 2 * len(units)


def test_plain_window_symbol(tmp_path):
    window = {"id": "w", "wall": "x0", "type": "window", "offset": 60, "width": 36}
    _, doc = roundtrip({"walls": box_walls(120, 96), "openings": [window]}, tmp_path)
    sills = tagged(doc, "w", "sill", "LINE")
    assert sorted(line.dxf.start[1] for line in sills) == pytest.approx([-3, 3])
    glass = tagged(doc, "w", "glass", "LINE")
    assert all(-3 < line.dxf.start[1] < 3 for line in glass)
    assert all(line.dxf.layer == "A-GLAZ" for line in sills + glass)


def test_sample_combination_units(sample_doc):
    assert len(tagged(sample_doc, "living-front", "mullion")) == 2  # 30 + 48 + 30
    assert len(tagged(sample_doc, "bed1-rear", "mullion")) == 1  # 30 + 30
    assert len(tagged(sample_doc, "kitchen-rear", "mullion")) == 0
