"""Render a DXF document to PNG with ezdxf's drawing add-on and matplotlib."""

from __future__ import annotations

from pathlib import Path

from ezdxf.document import Drawing


def render_png(doc: Drawing, path: str | Path, dpi: int = 150, size_in: float = 12.0) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise SystemExit("--preview needs matplotlib: pip install 'plan-to-dxf[preview]'") from exc
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration, LineweightPolicy
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    fig = plt.figure(figsize=(size_in, size_in * 0.75))
    ax = fig.add_axes((0, 0, 1, 1))
    ctx = RenderContext(doc)
    ctx.set_current_layout(doc.modelspace())
    # White paper, so colour 7 (white on a dark screen) prints black as it would on a plot.
    config = Configuration(
        background_policy=BackgroundPolicy.WHITE,
        lineweight_policy=LineweightPolicy.ABSOLUTE,
        lineweight_scaling=1.0,
    )
    Frontend(ctx, MatplotlibBackend(ax), config=config).draw_layout(doc.modelspace(), finalize=True)
    ax.set_facecolor("white")
    fig.patch.set_facecolor("white")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
