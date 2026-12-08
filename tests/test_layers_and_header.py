import ezdxf
import pytest

from plan_to_dxf import LAYERS

from .helpers import box_walls, roundtrip


def test_file_is_r2010(sample_doc):
    assert sample_doc.dxfversion == ezdxf.const.DXF2010


@pytest.mark.parametrize("spec", LAYERS, ids=lambda s: s.name)
def test_layers_exist_with_colour_lineweight_and_plot_flag(sample_doc, spec):
    layer = sample_doc.layers.get(spec.name)
    assert layer.color == spec.color
    assert layer.dxf.lineweight == spec.lineweight
    assert layer.dxf.plot == (1 if spec.plot else 0)
    assert layer.is_on() == spec.on


def test_every_entity_is_on_a_ncs_layer(sample_doc):
    names = {spec.name for spec in LAYERS}
    used = {e.dxf.layer for e in sample_doc.modelspace()}
    assert used <= names
    assert used == names  # and every layer gets something in the sample


def test_inch_plan_header(sample_doc):
    assert sample_doc.header["$INSUNITS"] == 1
    assert sample_doc.header["$MEASUREMENT"] == 0
    assert sample_doc.header["$LUNITS"] == 4


def test_millimetre_plan_header_and_area_label(tmp_path):
    data = {
        "units": "mm",
        "walls": box_walls(4000, 3000, t=200),
        "rooms": [{"id": "r", "name": "Room", "polygon": [[0, 0], [4000, 0], [4000, 3000]]}],
    }
    data["rooms"][0]["polygon"].append([0, 3000])
    _, doc = roundtrip(data, tmp_path)
    assert doc.header["$INSUNITS"] == 4
    assert doc.header["$MEASUREMENT"] == 1
    # Inside faces: 3.8 m x 2.8 m.
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    assert "10.6 m2" in texts


def test_extents_cover_the_drawing(sample_doc):
    lo, hi = sample_doc.header["$EXTMIN"], sample_doc.header["$EXTMAX"]
    assert lo[0] < -3 and lo[1] < -3  # outside face of the exterior walls, plus dimensions
    assert hi[0] >= 483 and hi[1] >= 339
