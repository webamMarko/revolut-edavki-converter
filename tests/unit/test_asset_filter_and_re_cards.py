"""SAA-1203: All/class filter buttons and per-property real estate cards (static template checks)."""

from pathlib import Path

ASSETS = Path(__file__).parent.parent.parent / "src" / "templates"


def _read(rel):
    return (ASSETS / rel).read_text(encoding="utf-8")


def test_filter_has_all_button_and_realestate_default_active():
    js = _read("assets/filter.js")
    assert "toggle-all-btn" in js
    assert "t('class.all')" in js
    assert "defaultInactive" not in js, "real estate must be part of 'All' by default"
    assert "let activeClasses = new Set(classKeys)" in js


def test_filter_offers_realestate_button_for_property_managers():
    js = _read("assets/filter.js")
    assert "keys.add('realestate')" in js
    assert "'premium', 'admin', 'cofounder'" in js


def test_real_estate_totals_recombined_when_properties_exist():
    js = _read("assets/filter.js")
    assert "reContributes" in js
    assert "activeClasses.has('realestate') && !!perClass['realestate']" in js


def test_real_estate_tab_has_per_property_cards():
    html = _read("sections/real_estate.html.j2")
    js = _read("assets/sections/real_estate.js")
    assert 'data-role="rePropertyCards"' in html
    for needle in ("Current value", "Purchase:", "Gain:"):
        assert needle in js


def test_real_estate_empty_state_hides_placeholders():
    js = _read("assets/sections/real_estate.js")
    empty_branch = js[js.index("RealEstateEmptyState"):]
    for needle in (".chart-wrap", ".property-details-accordion", "rePropertyCards"):
        assert needle in empty_branch
