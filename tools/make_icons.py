"""Rebuild icon.png and icon.ico from icon.svg (needs Pillow)."""

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).parents[1] / "email_extractor" / "assets"
image = QImage(512, 512, QImage.Format_ARGB32)
image.fill(Qt.transparent)
painter = QPainter(image)
QSvgRenderer(str(ASSETS / "icon.svg")).render(painter)
painter.end()
image.save(str(ASSETS / "icon.png"))
Image.open(ASSETS / "icon.png").save(
    ASSETS / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
