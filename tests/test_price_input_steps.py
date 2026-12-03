"""€/kWh user inputs use 0.0001 step and box mode on number entities."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EUR_KWH_STEP = "0.0001"


def _eur_kwh_number_blocks() -> list[str]:
    text = (ROOT / "custom_components" / "e3dc_maestro" / "number.py").read_text(encoding="utf-8")
    parts = text.split("MaestroNumberDescription(")
    return [p for p in parts if 'native_unit_of_measurement="€/kWh"' in p]


def test_number_py_eur_kwh_step_and_box():
    blocks = _eur_kwh_number_blocks()
    assert blocks, "no €/kWh MaestroNumberDescription blocks found"
    for block in blocks:
        assert f"step_value={EUR_KWH_STEP}" in block
        assert "mode=NumberMode.SLIDER" not in block


def test_config_flow_eur_kwh_selectors_use_fine_step():
    text = (ROOT / "custom_components" / "e3dc_maestro" / "config_flow.py").read_text(encoding="utf-8")
    for match in re.finditer(r"_number_selector\([^)]*\"€/kWh\"\)", text):
        chunk = match.group(0)
        assert EUR_KWH_STEP in chunk, chunk