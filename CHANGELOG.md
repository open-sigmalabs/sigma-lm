# Changelog

All notable changes to Sigma.

The versions before 0.0.1 are the Gemma history. They are kept in the archive:
[`archive/CHANGELOG-Gemma.md`](archive/CHANGELOG-Gemma.md).

## [0.0.2] — 2026-12-19

Three-way routing and local pseudonymisation before any online send. This is the work
that was planned as Gemma "5.8" (the old 5.8 roadmap item, signed updates, already
shipped in 0.0.1).

### Added

- `pseudonymisation.py`: pure module (no Qt, no network, no disk). Each sensitive value
  is replaced by a stable, typed token: `[PERSONNE_n]`, `[SECRET_n]`, `[CHEMIN_n]`,
  `[MONTANT_n]` (amounts tied to a person: salary, pay), and the same style for email,
  phone, IBAN, bank card, address, date and private words. Same value, same token;
  a different value gets the next number.
- The correspondence table lives in RAM only. It is emptied in a `finally` after the
  full display, on error and on cancel. It is never written to `Memoire/`, history,
  journals, MCP files, quota files or disk.
- Streamed answers get the real values back locally, including tokens split across two
  chunks. A token that stays unknown or incomplete is never shown.
- `filtre_sensible.detecter_residuel` (second check after masking) and
  `spans_mots_prives`.
- `Nemotron Ultra 550B` (`nvidia/nemotron-3-ultra-550b-a55b`) as the "profond" model.
  The id comes from the NVIDIA API reference page; it was not verified against
  `/v1/models`. It can be changed with the `SIGMA_MODELE_550B` environment variable. On an
  HTTP 404 Sigma retries once with the generalist model.
- Corpus lines in `tests_corpus.tsv` and new tests (pseudonymisation, arbitration,
  the three rules, streaming reinjection, table purge, 404 fallback).

### Changed

- **Three routes.** 1) exact local tools, first and unchanged; 2) local Gemma 3 1B for
  simple questions, offline, *Never* mode, `/local`, a strict enterprise policy, a
  masking rate that is too high, or any fallback; 3) NVIDIA 550B on a pseudonymised
  text for every other online request. The router no longer picks the fast or the code
  model; the settings are kept. Vision keeps its own flow and model: an image always asks
  for confirmation and is never pseudonymised.
- A personal datum no longer forbids an online send: it is pseudonymised first.
- Three rules: (1) the masking rate is the number of original non-blank characters
  replaced divided by the non-blank characters of the whole text that would leave
  (base instruction included); **strictly above 30 %** the request stays local, and if the
  detection still finds sensitive data after masking it stays local too; (2) in *Ask each
  time* mode the exact transformed text is shown before sending, and "View sent content"
  shows the same text; (3) the table never leaves RAM.
- The status bar shows the engine: the 550B model name (and "pseudonymisé"), or the short
  reason of a local fallback.
- Fallback to local, without using quota, when the key is missing, on HTTP 429 or an
  unavailable service, when the quota is reached, in *Never* mode, with `/local`, when the
  enterprise policy forbids sending, above the masking threshold, or when sensitive data
  remains.
- Web search is skipped for an online send whose text was masked. The agent's web search
  also refuses a query that contains anything the pseudonymiser would mask.
- Four existing tests encoded the old rule "personal data means local". They now assert
  the new invariant: the real value never appears in the sent messages nor in the preview.

### Limits

- Without the optional PiiLy model, a lone surname is recognised only after a first name,
  a civility or a cue such as "je m'appelle".
- A cue whose value cannot be masked (health, family, legal) keeps the request local.
- Not tested for real: the 550B model and real NVIDIA calls.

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
