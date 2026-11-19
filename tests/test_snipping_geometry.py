"""Unit tests for snipping geometry and crop logic."""

from PIL import Image
from PyQt6.QtCore import QPoint, QRect
import pytest

from ortho.ui.selection_box import Handle, SelectionBox
from ortho.capture.screen_grabber import ScreenGrabber


def test_selection_box_initialization():
    box = SelectionBox()
    assert box.is_valid() is False


def test_selection_box_set_points():
    box = SelectionBox()
    # Inverted points (dragged bottom-right to top-left)
    box.set_points(QPoint(500, 400), QPoint(100, 100))
    assert box.is_valid() is True
    norm = box.normalized()
    assert norm.left() == 100
    assert norm.top() == 100
    assert norm.width() == 400
    assert norm.height() == 300
    assert box.dimension_text() == "400 × 300 px"


def test_selection_box_handles():
    box = SelectionBox()
    box.set_points(QPoint(100, 100), QPoint(300, 300))
    handles = box.get_handles()
    assert len(handles) == 8
    assert Handle.TOP_LEFT in handles
    assert Handle.BOTTOM_RIGHT in handles

    # Hit test top left
    tl_center = handles[Handle.TOP_LEFT].center()
    assert box.hit_test(tl_center) == Handle.TOP_LEFT

    # Hit test inside
    assert box.hit_test(QPoint(200, 200)) == Handle.INSIDE

    # Hit test outside
    assert box.hit_test(QPoint(10, 10)) == Handle.NONE


def test_selection_box_resize():
    box = SelectionBox()
    box.set_points(QPoint(100, 100), QPoint(300, 300))

    # Resize right edge by +50px
    box.resize_by(Handle.RIGHT, 50, 0)
    norm = box.normalized()
    assert norm.x() + norm.width() == 350
    assert norm.left() == 100
    assert norm.width() == 250


def test_selection_box_move_with_bounds():
    box = SelectionBox()
    box.set_points(QPoint(100, 100), QPoint(200, 200))
    screen_bounds = QRect(0, 0, 500, 500)

    # Move beyond left edge
    box.move_by(-200, 0, max_bounds=screen_bounds)
    norm = box.normalized()
    assert norm.left() == 0
    assert norm.width() == 100


def test_screen_grabber_crop_clamping():
    grabber = ScreenGrabber()
    # 500x500 test image
    img = Image.new("RGB", (500, 500), color="blue")

    # Box exceeding image bounds
    cropped = grabber.crop_region(img, (-50, -50, 600, 300))
    # Should clamp to 500x300
    assert cropped.size == (500, 300)

    # Inverted box
    cropped_inv = grabber.crop_region(img, (200, 200, 100, 100))
    assert cropped_inv.size == (100, 100)


def test_snipping_canvas_physical_box_scaling():
    from ortho.ui.snipping_canvas import SnippingCanvas
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    # Simulate a high-DPI image (2048 x 1280) on a logical window (1707 x 1067)
    img = Image.new("RGB", (2048, 1280), color="red")
    canvas = SnippingCanvas(img)
    canvas.resize(1707, 1067)

    # Select logical box (0, 0, 1707, 1067) -> should map to full (0, 0, 2048, 1280)
    canvas.selection.set_points(QPoint(0, 0), QPoint(1707, 1067))
    phys_box = canvas.get_physical_box()
    assert phys_box == (0, 0, 2048, 1280)

    # Select sub-region (100, 100, 500, 400)
    canvas.selection.set_points(QPoint(100, 100), QPoint(500, 400))
    scale_x = 2048 / 1707
    scale_y = 1280 / 1067
    expected = (
        int(round(100 * scale_x)),
        int(round(100 * scale_y)),
        int(round(500 * scale_x)),
        int(round(400 * scale_y)),
    )
    assert canvas.get_physical_box() == expected
    canvas.close()
