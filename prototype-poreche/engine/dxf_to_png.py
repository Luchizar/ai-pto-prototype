"""
Рендер DXF-файла в PNG для предпросмотра в браузере.
Использует ezdxf.addons.drawing + matplotlib backend.
"""
import sys
from pathlib import Path

import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy
import matplotlib.pyplot as plt


def render_dxf_to_png(dxf_path: Path, png_path: Path, dpi: int = 220):
    doc = ezdxf.readfile(str(dxf_path))
    msp = doc.modelspace()

    fig, ax = plt.subplots(figsize=(20, 14), facecolor="white")
    ax.set_facecolor("white")
    ctx = RenderContext(doc)
    config = Configuration(background_policy=BackgroundPolicy.WHITE)
    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend, config=config).draw_layout(msp, finalize=True)

    fig.savefig(str(png_path), dpi=dpi, bbox_inches="tight", facecolor="white", edgecolor="none")
    plt.close(fig)
    print(f"PNG сохранён: {png_path} ({png_path.stat().st_size} байт)")


if __name__ == "__main__":
    here = Path(__file__).parent.parent
    render_dxf_to_png(
        here / "output" / "04-scheme-1floor.dxf",
        here / "output" / "04-scheme-1floor.png",
    )
