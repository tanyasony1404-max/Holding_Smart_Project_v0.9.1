# Candidate 121 — WCAG 2.2 AA shared color-token hardening

Date: 2026-12-22
Parent: Candidate 120, `4feb314fe54858fbcf7d36f66cc2127a4d27386f`
Branch: `feature/candidate-121-wcag-contrast-fix-2026-12-22`

## Finding

A static audit of shared CSS found several normal-text and non-text control indicators below WCAG 2.2 AA contrast thresholds. The previously-used muted text token `#687984` measured 4.08:1 on `#f1f4f6`; secondary labels `#71828c` measured 3.60:1; sidebar note `#667780` measured 4.28:1. The input focus outline `#a7c9c4` measured only 1.73:1 on `#fbfcfc`. Default button/input borders were about 1.4:1 on white/light input surfaces.

## Changes

- Set shared muted text token to `#5f707a`; applied it to navigation captions/eyebrows, sidebar note and table header text. The token measures at least 4.65:1 across the normal light product surfaces checked, including `#f1f4f6`, `#f3f6f7`, `#f8fafb`, `#fbfcfc` and white.
- Added `--control-border:#70838d`; applied it to default buttons, form inputs/textareas, company selector and password-change inputs. It measures 3.84:1 on `#fbfcfc` and 3.95:1 on white.
- Added `--focus-outline:#4e8984`; focus outline measures 3.90:1 on `#fbfcfc`.
- Added visible keyboard focus styles for buttons, navigation buttons, password-change summary and company selector.
- Preserved the calm color palette; no high-glare background or large saturated areas were introduced.
- No schema or business logic change.

## Automated tests

New `tests/test_accessibility_tokens.py` calculates WCAG relative luminance/contrast directly and asserts:
- Normal muted text >= 4.5:1 on each tested surface.
- Default input/button borders >= 3:1 on light surfaces.
- Focus outline >= 3:1 on input and white surfaces.
- Hover button border and password summary border each >= 3:1 on their adjacent backgrounds.
- Shared text/control CSS rules actually consume the accessibility tokens.

The tests use the standard WCAG contrast formula and are included in the full pytest suite. These are token-level regression checks, not a complete manual WCAG audit of every component/state or a formal accessibility conformance assessment.

## Exact measurements after change

| Pair | Ratio | Target |
| --- | ---: | ---: |
| muted `#5f707a` / body `#f1f4f6` | 4.65:1 | 4.5:1 |
| muted `#5f707a` / sidebar note `#f3f6f7` | 4.73:1 | 4.5:1 |
| muted `#5f707a` / table header `#f8fafb` | 4.91:1 | 4.5:1 |
| muted `#5f707a` / input `#fbfcfc` | 5.00:1 | 4.5:1 |
| control border `#70838d` / input `#fbfcfc` | 3.84:1 | 3:1 |
| focus `#4e8984` / input `#fbfcfc` | 3.90:1 | 3:1 |
| hover border `#6b9995` / button white | 3.17:1 | 3:1 |
| password summary border `#71818b` / header `#182b3a` | 3.61:1 | 3:1 |

## Acceptance boundary

Candidate 121 must pass the exact-head Linux/SQLite, PostgreSQL 16, Chromium E2E and Windows smoke gates. This token-level repair does not constitute a whole-page WCAG 2.2 AA assessment, assistive-technology test, or certification. Manual keyboard and screen-reader testing and a complete component/state review remain necessary before formal accessibility acceptance.

Official criteria:
- WCAG 2.2 SC 1.4.3 Contrast (Minimum): https://www.w3.org/TR/WCAG22/#contrast-minimum
- WCAG 2.2 SC 1.4.11 Non-text Contrast: https://www.w3.org/TR/WCAG22/#non-text-contrast
