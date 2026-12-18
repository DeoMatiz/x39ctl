"""PySide6 graphical interface for :mod:`x39ctl`.

The GUI is an optional extra: ``pip install 'x39ctl[gui]'``. Importing this
package is cheap; PySide6 is only imported when :func:`main` is called.
"""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the graphical interface."""
    from .app import main as _main

    return _main(argv)
