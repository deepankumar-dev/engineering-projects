"""Screen capture module for vision-based input."""

import base64
from io import BytesIO
from typing import Optional

try:
    import mss
    MSS_AVAILABLE = True
except ImportError:
    MSS_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class ScreenCaptureError(Exception):
    """Raised when screen capture fails."""
    pass


class ScreenCapture:
    """
    Captures the primary display and encodes it as base64-encoded PNG.

    Independent of OllamaClient and main.py—purely handles capture and encoding.
    Raises ScreenCaptureError if capture/encoding fails.

    Platform notes:
    - Linux: Requires X11 or Wayland display server. May need DISPLAY env var.
    - macOS: May require accessibility permissions (System Preferences > Security & Privacy).
    - Windows: Works out of the box on modern Windows.
    - Multi-monitor: Captures the primary display only (monitor 1 in mss).
    """

    def __init__(self) -> None:
        """
        Initialize ScreenCapture.

        Raises:
            ScreenCaptureError: If required dependencies (mss, Pillow) are not installed.
        """
        if not MSS_AVAILABLE:
            raise ScreenCaptureError(
                "mss is not installed. Install it with: pip install mss"
            )
        if not PIL_AVAILABLE:
            raise ScreenCaptureError(
                "Pillow is not installed. Install it with: pip install Pillow"
            )

    def capture(self) -> str:
        """
        Capture the primary display and return as base64-encoded PNG.

        Returns:
            Base64-encoded PNG string of the screen capture.

        Raises:
            ScreenCaptureError: If capture or encoding fails.
        """
        try:
            with mss.mss() as sct:
                monitor = sct.monitors[1]
                screenshot = sct.grab(monitor)

                img = Image.frombytes("RGB", screenshot.size, screenshot.rgb)

                buffer = BytesIO()
                img.save(buffer, format="PNG")
                buffer.seek(0)

                image_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
                return image_base64

        except Exception as e:
            raise ScreenCaptureError(
                f"Failed to capture screen: {type(e).__name__}: {e}"
            )

    def capture_to_file(self, file_path: str) -> None:
        """
        Capture screen and save to a PNG file (for testing/debugging).

        Args:
            file_path: Path where the PNG should be saved.

        Raises:
            ScreenCaptureError: If capture or file write fails.
        """
        try:
            with mss.mss() as sct:
                monitor = sct.monitors[1]
                screenshot = sct.grab(monitor)
                img = Image.frombytes("RGB", screenshot.size, screenshot.rgb)
                img.save(file_path)
        except Exception as e:
            raise ScreenCaptureError(
                f"Failed to save screen capture to file: {type(e).__name__}: {e}"
            )
