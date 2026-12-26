"""Application entry point for the x39ctl GUI."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .._version import __version__


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="x39ctl-gui",
        description="Graphical interface for the Redragon / E-YOOSO X-39 PRO gaming mouse.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="read the mouse but simulate configuration writes",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the PySide6 application and block until the window closes."""
    args = _build_parser().parse_args(list(argv) if argv is not None else None)

    # Imported lazily so the core package stays free of Qt.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from .main_window import MainWindow
    from .service import DeviceService
    from .theme import apply_theme

    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([sys.argv[0] if sys.argv else "x39ctl"])
    app.setApplicationName("x39ctl")
    app.setApplicationDisplayName("x39ctl")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("x39ctl")
    apply_theme(app)

    service = DeviceService(dry_run=args.dry_run)
    window = MainWindow(service, dry_run=args.dry_run)
    window.navigate(1)
    window.show()
    window.sensor_page.apply_button.clearFocus()
    central = window.centralWidget()
    if central is not None:
        central.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        central.setFocus()
    try:
        return int(app.exec())
    finally:
        service.shutdown()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
