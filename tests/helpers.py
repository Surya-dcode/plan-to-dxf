"""Small plans for tests and helpers to read the exported DXF back."""

from __future__ import annotations

from pathlib import Path

import ezdxf
from shapely.geometry import Polygon

from plan_to_dxf import export, from_dict
from plan_to_dxf.export import APPID

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sample_house.json"


def box_walls(w: float, h: float, t: float = 6, prefix: str = "x") -> list[dict]:
    """Four walls around (0, 0)-(w, h), counter-clockwise so 'in' means inside."""
    pts = [(0, 0), (w, 0), (w, h), (0, h)]
    return [
        {"id": f"{prefix}{i}", "a": list(pts[i]), "b": list(pts[(i + 1) % 4]), "thickness": t}
        for i in range(4)
    ]


def roundtrip(data: dict, tmp_path: Path, **kwargs):
    """Export a plan dict to a file and read it back with ezdxf."""
    plan = from_dict(data)
    path = tmp_path / "plan.dxf"
    export(plan, path, **kwargs)
    return plan, ezdxf.readfile(path)


def tag(entity) -> tuple[str, str] | None:
    if not entity.has_xdata(APPID):
        return None
    owner, role = (t.value for t in entity.get_xdata(APPID))
    return owner, role


def tagged(doc, owner: str | None = None, role: str | None = None, kind: str = "*"):
    out = []
    for e in doc.modelspace().query(kind):
        t = tag(e)
        if t and (owner is None or t[0] == owner) and (role is None or t[1] == role):
            out.append(e)
    return out


def polyline_polygon(e) -> Polygon:
    return Polygon([(x, y) for x, y, *_ in e.get_points()])
