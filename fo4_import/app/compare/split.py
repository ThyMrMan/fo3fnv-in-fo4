"""Two versions of an object in one view, one on each side of a divider, turned and lit together.

See: docs/fork/fo4_model_compare.md#run
"""

import moderngl
from PySide6.QtCore import Signal

from fo4_import.app.compare.measure import PITCH, ZOOM
from fo4_import.app.preview.render import BACKGROUND, Camera, Renderer
from fo4_import.app.preview.scene import bounds
from fo4_import.app.preview.viewer import PreviewWidget

#: How near the divider a drag moves it, in pixels; its color and width.
GRAB, LINE, WIDTH = 12, (0.95, 0.75, 0.2, 1.0), 2


def draw_split(fbo, sides: tuple, camera, at: float) -> None:
    """Draw `sides` (the left and right Renderer, None for an empty one) with the divider at share `at` of `fbo`."""
    edge, (width, height) = round(fbo.width * at), fbo.size
    for side, box in zip(sides, ((0, 0, edge, height), (edge, 0, width - edge, height))):
        if box[2] <= 0:
            continue
        fbo.scissor = box
        if side is None:
            fbo.clear(*BACKGROUND, viewport=box)
        else:
            side.draw(fbo, camera)
    fbo.scissor = None
    if 0 < edge < width:
        fbo.clear(*LINE, viewport=(edge - WIDTH // 2, 0, WIDTH, height))


class SplitView(PreviewWidget):
    """A preview of two versions with a divider to drag."""

    #: The divider moved to this share of the width.
    moved = Signal(float)

    def __init__(self, parent=None):
        """An empty view, divided in the middle."""
        super().__init__(parent)
        self.camera = Camera(pitch=PITCH, zoom=ZOOM)
        self.at, self.sides, self.waiting, self.dividing = 0.5, None, (None, None), False

    def show_pair(self, left, right) -> None:
        """Draw two trial.Shown (None for an empty side), the view about the left one, else the right."""
        self.waiting = left, right
        known = left or right
        self.camera.about = bounds(known.parts) if known else None
        if self.ctx is not None:
            self.makeCurrent()
            self._upload()
            self.doneCurrent()
        self.update()

    def divide(self, at: float) -> None:
        """Put the divider at share `at` of the width."""
        self.at = max(0.0, min(1.0, at))
        self.moved.emit(self.at)
        self.update()

    def initializeGL(self) -> None:
        """Make the moderngl context on Qt's and the two renderers."""
        self.ctx = moderngl.create_context()
        self.sides = Renderer(self.ctx), Renderer(self.ctx)
        self._upload()

    def _upload(self) -> None:
        """Hand each renderer its version."""
        for side, version in zip(self.sides, self.waiting):
            side.release()
            if version:
                side.upload(version.parts, version.surfaces)

    def paintGL(self) -> None:
        """Draw both into Qt's framebuffer."""
        sides = tuple(side if version else None for side, version in zip(self.sides, self.waiting))
        draw_split(self.ctx.detect_framebuffer(self.defaultFramebufferObject()), sides, self.camera, self.at)

    def mousePressEvent(self, event) -> None:
        """Start a drag: the divider's when it is near, else the camera's."""
        self.dividing = abs(event.position().x() - self.at * self.width()) <= GRAB
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Move the divider, or orbit."""
        if self.dividing:
            self.divide(event.position().x() / max(self.width(), 1))
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """End a drag."""
        self.dividing = False
        super().mouseReleaseEvent(event)
