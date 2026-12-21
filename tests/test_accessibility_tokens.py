"""WCAG 2.2 AA regression checks for shared UI color tokens."""
from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
STYLES = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")


def _relative_luminance(color: str) -> float:
    match = re.fullmatch(r"#([0-9a-fA-F]{6})", color)
    assert match, f"Expected a six-digit CSS color, got {color!r}"
    channels = [
        int(match.group(1)[offset : offset + 2], 16) / 255
        for offset in (0, 2, 4)
    ]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(foreground: str, background: str) -> float:
    lighter, darker = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)),
        reverse=True,
    )
    return (lighter + 0.05) / (darker + 0.05)


def _root_tokens() -> dict[str, str]:
    root = re.search(r":root\s*\{([^}]*)\}", STYLES)
    assert root, "The shared :root design tokens are missing"
    return dict(
        re.findall(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})", root.group(1))
    )


def test_muted_text_token_meets_normal_text_contrast_on_product_surfaces():
    muted = _root_tokens()["muted"]
    for background in ("#f1f4f6", "#f3f6f7", "#f8fafb", "#fbfcfc", "#ffffff"):
        assert _contrast_ratio(muted, background) >= 4.5, (
            f"Muted text {muted} on {background} is below WCAG AA 4.5:1"
        )


def test_default_control_border_meets_non_text_contrast_on_light_surfaces():
    border = _root_tokens()["control-border"]
    for background in ("#ffffff", "#fbfcfc"):
        assert _contrast_ratio(border, background) >= 3.0, (
            f"Control border {border} on {background} is below 3:1"
        )


def test_keyboard_focus_indicator_meets_non_text_contrast():
    focus = _root_tokens()["focus-outline"]
    assert _contrast_ratio(focus, "#fbfcfc") >= 3.0
    assert _contrast_ratio(focus, "#ffffff") >= 3.0


def test_shared_text_and_control_rules_use_the_accessible_tokens():
    assert ".nav-caption,.eyebrow{" in STYLES
    assert ".nav-caption,.eyebrow{font-size:11px;color:var(--muted);" in STYLES
    assert ".sidebar-note{margin-top:auto;padding:12px;background:#f3f6f7;border-radius:9px;color:var(--muted);" in STYLES
    assert "button{font:inherit;cursor:pointer;border:1px solid var(--control-border);" in STYLES
    assert ".form-grid input,.form-grid textarea{width:100%;border:1px solid var(--control-border);" in STYLES
    assert ".context-bar select{min-width:min(100%,260px);border:1px solid var(--control-border);" in STYLES
    assert ".password-change form input{width:100%;min-height:40px;padding:10px;border:1px solid var(--control-border);" in STYLES
    assert "button:focus-visible,.nav-item:focus-visible,.password-change summary:focus-visible,.context-bar select:focus-visible{outline:2px solid var(--focus-outline);" in STYLES

def test_hover_and_dark_header_control_borders_meet_non_text_contrast():
    hover = re.search(r"button:hover\\s*\\{[^}]*border-color\\s*:\\s*(#[0-9a-fA-F]{6})", STYLES)
    assert hover, "The button hover border color is missing"
    assert _contrast_ratio(hover.group(1), "#ffffff") >= 3.0

    summary = re.search(
        r"\\.password-change summary\\s*\\{[^}]*border\\s*:\\s*1px solid (#[0-9a-fA-F]{6})",
        STYLES,
    )
    assert summary, "The password-change summary control border is missing"
    assert _contrast_ratio(summary.group(1), "#182b3a") >= 3.0
