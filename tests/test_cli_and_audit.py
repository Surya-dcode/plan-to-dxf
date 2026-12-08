import ezdxf
import pytest
from ezdxf import recover

from plan_to_dxf.cli import main

from .helpers import SAMPLE


def test_sample_passes_ezdxf_audit(sample_doc):
    auditor = sample_doc.audit()
    assert not auditor.has_errors, [str(e) for e in auditor.errors]
    assert not auditor.has_fixes


def test_cli_writes_a_file_that_recovers_cleanly(tmp_path, capsys):
    out = tmp_path / "house.dxf"
    assert main([str(SAMPLE), str(out)]) == 0
    printed = capsys.readouterr().out
    assert "11 centrelines -> 12 outlines" in printed
    doc, auditor = recover.readfile(out)
    assert not auditor.has_errors
    assert doc.header["$INSUNITS"] == 1


def test_cli_preview(tmp_path):
    pytest.importorskip("matplotlib")
    out, png = tmp_path / "house.dxf", tmp_path / "house.png"
    assert main([str(SAMPLE), str(out), "--preview", str(png), "-q"]) == 0
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_cli_reports_bad_input(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text('{"walls": []}')
    assert main([str(bad), str(tmp_path / "x.dxf")]) == 1
    assert "no walls" in capsys.readouterr().err


def test_no_hatch_and_no_dims(tmp_path):
    out = tmp_path / "plain.dxf"
    assert main([str(SAMPLE), str(out), "--no-hatch", "--no-dims", "-q"]) == 0
    msp = ezdxf.readfile(out).modelspace()
    assert not msp.query("HATCH")
    assert not msp.query("DIMENSION")


def test_output_is_deterministic(tmp_path):
    a, b = tmp_path / "a.dxf", tmp_path / "b.dxf"
    main([str(SAMPLE), str(a), "-q"])
    main([str(SAMPLE), str(b), "-q"])
    entities = [
        [(e.dxftype(), e.dxf.layer) for e in ezdxf.readfile(p).modelspace()] for p in (a, b)
    ]
    assert entities[0] == entities[1]
