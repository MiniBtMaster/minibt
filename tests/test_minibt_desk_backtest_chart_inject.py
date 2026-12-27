"""Regression test: _inject_driver must not inject into embedded bundle literals."""
from __future__ import annotations

from minibt.desk.miniqt_backtest_chart import _inject_driver


def test_inject_driver_uses_last_body_close():
    # bundle JS may contain literal '</body>' strings; the driver must be
    # inserted before the real, last closing tag.
    html = (
        "<!DOCTYPE html><html><head></head><body>"
        "<script>var tpl = '<div></body>'; var ok = 'legend-swatch';</script>"
        "</body></html>"
    )
    out = _inject_driver(html, True)
    driver_pos = out.find('desk-sl-driver')
    embedded_pos = out.find("var tpl")
    real_close = out.rfind('</body>')
    assert driver_pos > embedded_pos
    assert driver_pos < real_close
    # the fake '</body>' inside the script must stay untouched
    assert "tpl = '<div></body>'" in out
