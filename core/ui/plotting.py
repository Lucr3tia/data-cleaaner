import pyqtgraph as pg
from pyqtgraph import BarGraphItem

from ..styles import PLOT_STYLE, THEME


class HoverScatterPlotItem(pg.ScatterPlotItem):
    def __init__(self, hover_callback=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.hover_callback = hover_callback

    def hoverEvent(self, event):
        if self.hover_callback is None:
            super().hoverEvent(event)
            return

        if event.isExit():
            self.hover_callback(None)
            super().hoverEvent(event)
            return

        try:
            points = self.pointsAt(event.pos())
            self.hover_callback(points[0] if points is not None and len(points) > 0 else None)
        except Exception:
            self.hover_callback(None)

        super().hoverEvent(event)


class HoverBarGraphItem(BarGraphItem):
    pass


def apply_plot_widget_theme(plot_widget):
    if plot_widget is None:
        return

    background = PLOT_STYLE["background"]
    plot_widget.setBackground(background)
    plot_item = plot_widget.getPlotItem()
    if plot_item is None:
        return

    try:
        plot_item.getViewBox().setBackgroundColor(background)
    except Exception:
        pass

    axis_pen = pg.mkPen(THEME["border"], width=1)
    text_pen = pg.mkPen(PLOT_STYLE["label_color"])
    for axis_name in ("left", "bottom"):
        axis = plot_item.getAxis(axis_name)
        if axis is not None:
            axis.setPen(axis_pen)
            axis.setTextPen(text_pen)
