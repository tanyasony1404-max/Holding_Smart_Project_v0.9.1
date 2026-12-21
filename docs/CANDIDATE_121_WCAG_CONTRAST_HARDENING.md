# Candidate 121 — WCAG 2.2 AA shared color-token hardening

Date: 2026-12-22
Parent: Candidate 120, `4feb314fe54858fbcf7d36f66cc2127a4d27386f`
Candidate 121 code/test head: `6b23e365aa60712e706fe1b7876818b310c0dde8`
GitHub Actions run: #1292 / ID `50904965959`
PR: #136, Draft/open, stacked on Candidate 120; not merged.

## Finding and code changes

A static audit of shared CSS found several normal-text and non-text control indicators below WCAG 2.2 AA contrast thresholds. The old muted token `#687984` measured 4.08:1 on `#f1f4f6`; secondary labels `#71828c` measured 3.60:1; sidebar note `#667780` measured 4.28:1. The old input focus outline `#a7c9c4` measured only 1.73:1 on `#fbfcfc`. Default button/input borders measured about 1.4:1 on white/light input surfaces.

Changes on `app/static/styles.css`:
- Set shared muted text token to `#5f707a`; applied it to navigation captions/eyebrows, sidebar note and table header text.
- Added `--control-border:#70838d`; applied to default buttons, form inputs/textareas, company selector and password-change inputs.
- Added `--focus-outline:#4e8984`; applied to focused form controls and keyboard focus indicators.
- Added visible keyboard focus styles for buttons, navigation buttons, password-change summary and company selector.
- Preserved the calm palette; no high-glare backgrounds or large saturated surfaces were introduced.
- No product logic or schema migration changed.

## Exact contrast measurements

| Pair | Ratio | Target |
| --- | ---: | ---: |
| muted `#5f707a` / body `#f1f4f6` | 4.65:1 | 4.5:1 |
| muted `#5f707a` / sidebar note `#f3f6f7` | 4.73:1 | 4.5:1 |
| muted `#5f707a` / table header `#f8fafb` | 4.91:1 | 4.5:1 |
| muted `#5f707a` / input `#fbfcfc` | 5.00:1 | 4.5:1 |
| control border `#70838d` / input `#fbfcfc` | 3.84:1 | 3:1 |
| focus `#4e8984` / input `#fbfcfc` | 3.90:1 | 3:1 |
| hover border `#6b9995` / white button | 3.17:1 | 3:1 |
| password summary border `#71818b` / header `#182b3a` | 3.61:1 | 3:1 |

## Test coverage

New `tests/test_accessibility_tokens.py` calculates WCAG relative luminance and contrast ratios from the shared CSS values, checking:
- Muted text >= 4.5:1 across body, sidebar, table and form surfaces.
- Default component borders >= 3:1.
- Focus outline >= 3:1 on form/white surfaces.
- Hover button and dark-header password summary control borders >= 3:1.
- CSS selectors actually consume the accessible design tokens.

The first Candidate 121 CI attempt (#1291) exposed a defect in the new test code only: over-escaped regular expressions did not match the hover CSS selector; application code was not implicated. The two expressions were corrected in commit `6b23e365aa60712e706fe1b7876818b310c0dde8`; the full suite passed on the rerun below.

## Exact-head CI result

Run #1292 / ID `50904965959` on `6b23e365aa60712e706fe1b7876818b310c0dde8` completed with conclusion=success:
- Linux/SQLite test: 21/21 workflow steps successful; full pytest completed successfully.
- PostgreSQL 16 integration: 15/15.
- Chromium browser E2E: 10/10.
- Windows smoke: 15/15, including Windows SQLite tests, launcher/local API verification, Portable build and smoke test of the executable outside the source checkout.

No failed jobs on this exact head.

## Artifact identity and integrity

All three artifacts below are from run #1292 and were downloaded and verified:
- Source Bundle `HoldingSmart_Candidate121_Source_Bundle_CI1292.zip`, artifact ID `17482274991`, 625,225 bytes; outer SHA-256 `add33d2c8f9a88b479b7031f5df6d8cba2fb69c849ae1d7089104417accdbaaa`.
- Source Manifest `HoldingSmart_Candidate121_Source_Manifest_CI1292.zip`, artifact ID `17483545628`, 9,536 bytes; outer SHA-256 `07748f7ab16c9688dc1344664bfb118311037522107ec83a019c14f57215716c`.
- Windows Portable `HoldingSmart_Candidate121_Windows_Portable_CI1292.zip`, artifact ID `17481989070`, 44,505,153 bytes; outer SHA-256 `acd505c9452b3b3e056248cac82e2821dc3fe27d839686fc17da557c1570066a`.

Nested source `holding-smart-source.zip` SHA-256: `705a5ad2b67e23f83b706323a8bbee80307a616a968ec3419c980c2072dee3ca`. Nested Windows Portable SHA-256: `42b468a3e33e628a3636e3aa73ffe2c65c9934b60d32c31a48f0dfcdce65a239`. Manifest SHA-256 content: `c99db85319af410200c14af6f871c52e9b672d2efa53b00154f401cff1d6971f`.

Integrity checks:
- Each outer ZIP CRC: OK.
- Nested source ZIP: 199 entries, CRC OK.
- Source manifest: 186 records, all matched; missing=0, mismatch=0.
- Nested Windows Portable: 1,518 entries, CRC OK.
- CI separately built the package and smoke-tested the Portable EXE outside the source checkout.

## Local test package boundary

The portable bundle is self-contained for local Windows development/demo, uses SQLite and binds only to loopback `127.0.0.1`. Run `Provision-First-User.ps1` once to provision a local senior_manager account, then `Start-HoldingSmart.ps1`; Windows allocates a free port and prints exact Dashboard/API-doc URLs. Data, documents and secrets are under `%LOCALAPPDATA%\\HoldingSmart\\`.

It is not PostgreSQL multi-user production, LAN-facing, a Windows service, TLS/SSO/MFA configuration, backup/DR validation, or approved for confidential live company data.

## Acceptance boundary and remaining work

This is a tested software candidate; PR #136 remains Draft/open and is not merged. These automated token checks are not a complete manual WCAG 2.2 AA audit or certification. Full-page component/state review, keyboard-only human review and screen-reader testing remain open.

Production remains NO-GO pending independent security assessment, SSO/MFA, externally protected immutable audit, backup/restore and DR drill, monitoring/runbooks, load/soak for 20+ companies and 500+ users, owner/legal/privacy decisions, and business UAT for the contracts and commercial journeys.

Official criteria:
- WCAG 2.2 SC 1.4.3 Contrast (Minimum): https://www.w3.org/TR/WCAG22/#contrast-minimum
- WCAG 2.2 SC 1.4.11 Non-text Contrast: https://www.w3.org/TR/WCAG22/#non-text-contrast
