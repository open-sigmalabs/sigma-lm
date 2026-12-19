# Changelog

All notable changes to Sigma.

The versions before 0.0.1 are the Gemma history. They are kept in the archive:
[`archive/CHANGELOG-Gemma.md`](archive/CHANGELOG-Gemma.md).

## [0.0.1] — 2026-12-19

First Sigma release. Sigma starts from Gemma 5.8, the last Gemma version.

### Added

- New repository `open-sigmalabs/sigma-lm`.
- English `README.md`, adapted from the Gemma README.
- Sigma logos: `logo.svg`, `logo.png`, `logo.ico` (multi-size), and `logo_barre.png` (star logo for the send bar only).
- Licenses: MIT (`LICENSE`), Apache 2.0 for the PiiLy model (`LICENSE-PIILY.txt`),
  PiiLy notices (`NOTICE-PIILY.txt`), and the SIL Open Font License for the
  bundled font (`fonts/OFL.txt`).
- Security policy (`SECURITY.md`), adapted for Sigma.
- Contribution guide (`CONTRIBUTING.md`).
- Screenshots of the interface in `screenshots/`, shown in the README.
- Signed updates: each release zipball is signed with Ed25519 and verified against the public key in `mise_a_jour.py` before extraction, in addition to SHA-256.
- Local model requests merge same-role messages so the Gemma chat template accepts them (user / assistant alternate).
- PowerShell installer (`installer.ps1`) that works from a single command (`irm .../installer.ps1 | iex`): it downloads Sigma into `%LOCALAPPDATA%\Sigma`, installs it, and creates the Desktop shortcut. A copyable command block is at the top of the README. It replaces `installer.bat`.

### Changed

- **Name:** Gemma becomes Sigma. The name changed because of legal reasons linked
  to Google.
- **Logo:** a new Sigma logo replaces the Gemma logo.
- **Version numbering:** Gemma 5.8 is the base of Sigma 0.0.1.
- Project name: Gemma becomes Sigma in the documentation.
