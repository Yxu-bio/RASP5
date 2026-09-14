"""Optional PNG composition using the current renderer and global legend colors."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QPoint, Qt, QSaveFile, QIODevice
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
from PyQt5.QtWidgets import QWidget

from gui.widgets.node_info_panel import SegmentedColorSwatch


def render_legend(entries, title="State legend", height=680):
    if not entries:
        raise ValueError("No global state legend is available for this tree.")
    font = QFont("Segoe UI")
    font.setPixelSize(28)
    metrics = QFontMetrics(font)
    row_height = max(34, metrics.height() + 8)
    per_column = max(1, (max(height, 400) - 96) // row_height)
    columns = (len(entries) + per_column - 1) // per_column
    column_width = max(180, max(metrics.horizontalAdvance(str(label)) for label, _ in entries) + 90)
    legend_width = max(columns * column_width, metrics.horizontalAdvance(title) + 48)
    image = QImage(legend_width + 48, min(len(entries), per_column) * row_height + 96, QImage.Format_ARGB32)
    if image.isNull():
        raise ValueError("Not enough memory to render the legend at this size.")
    image.fill(Qt.white)
    painter = QPainter(image)
    try:
        painter.setFont(font)
        painter.setPen(QColor("#202124"))
        left = 24
        painter.drawText(left, 18, legend_width, 44, Qt.AlignLeft | Qt.AlignVCenter, title)
        for index, (label, colors) in enumerate(entries):
            column, row = divmod(index, per_column)
            x, y = left + column * column_width, 72 + row * row_height
            swatch = SegmentedColorSwatch(colors)
            swatch.resize(56, row_height - 4)
            swatch.render(painter, QPoint(x, y), flags=QWidget.DrawChildren)
            painter.drawText(x + 68, y, column_width - 72, row_height, Qt.AlignLeft | Qt.AlignVCenter, str(label))
    finally:
        painter.end()
    return image


def save_legend_png(image, file_path):
    output = QSaveFile(str(file_path))
    if not output.open(QIODevice.WriteOnly):
        raise OSError(output.errorString())
    if not image.save(output, "PNG"):
        output.cancelWriting()
        raise OSError("Could not write the PNG image.")
    if not output.commit():
        raise OSError(output.errorString())


def export_png_with_legend(renderer, file_path, entries, title="State legend"):
    if not entries:
        raise ValueError("No global state legend is available for this tree.")
    with TemporaryDirectory(prefix="rasp_tree_export_") as directory:
        tree_path = str(Path(directory) / "tree.png")
        renderer.export_tree_png(tree_path)
        tree = QImage(tree_path)
        if tree.isNull():
            raise ValueError("The tree renderer did not produce a readable PNG.")
    legend = render_legend(entries, title, height=tree.height())
    image = QImage(tree.width() + legend.width(), max(tree.height(), legend.height()), QImage.Format_ARGB32)
    if image.isNull():
        raise ValueError("Not enough memory to render the tree and legend at this size.")
    image.fill(Qt.white)
    painter = QPainter(image)
    try:
        painter.drawImage(0, 0, tree)
        painter.drawImage(tree.width(), 0, legend)
    finally:
        painter.end()
    save_legend_png(image, file_path)
