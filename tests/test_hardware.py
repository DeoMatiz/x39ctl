"""Read-only smoke tests against a physical mouse.

Skipped unless ``X39CTL_HARDWARE_TESTS=1`` is set.
"""

from __future__ import annotations

import os

import pytest

from x39ctl import Mouse

pytestmark = [
    pytest.mark.hardware,
    pytest.mark.skipif(
        os.environ.get("X39CTL_HARDWARE_TESTS") != "1",
        reason="set X39CTL_HARDWARE_TESTS=1 to run tests against a real mouse",
    ),
]


def test_info() -> None:
    with Mouse() as mouse:
        assert mouse.info.vendor_id == 0x36B7
        assert mouse.info.product_id == 0xFD13
        assert 0 <= mouse.active_profile < 5


def test_dpi_and_led_are_readable() -> None:
    with Mouse() as mouse:
        dpi = mouse.dpi.get_all()
        assert len(dpi.stages) == 5
        assert all(stage.x_dpi >= 0 and stage.y_dpi >= 0 for stage in dpi.stages)

        led = mouse.led.get_all()
        assert len(led.states) == 5
        assert all(len(state.raw) == 7 for state in led.states)


def test_dpi_roundtrip_is_lossless() -> None:
    with Mouse() as mouse:
        original = mouse.dpi.read_block()
        mouse.dpi.restore(original)
        assert mouse.dpi.read_block().raw == original.raw
