# Contributing to Sigma

Thank you for your interest in Sigma. This file explains how to report a
problem, propose a change, and run the tests.

Sigma is a Windows desktop assistant. It is maintained by one person, so
contributions should stay small and focused.

## Before you start

- Read the [README](README.md) to understand what Sigma does and does not do.
- Read the [SECURITY.md](SECURITY.md). **Do not open a public issue for a
  security vulnerability.** Use the private report form described there.
- Check the [existing issues](https://github.com/open-sigmalabs/sigma-lm/issues)
  to see if the problem is already known.

## Report a bug

Open an issue and include:

- the Sigma version (shown in the window title and in `config.py`);
- the Windows version and the Python version;
- the local model files (`llama/`, `modeles/`) and the llama.cpp version, if the problem is with the local model;
- the steps to reproduce the problem;
- the expected result and the actual result;
- a screenshot or the error message, if possible.

**Do not include personal data** in an issue: no API key, no name, no address,
no content of your `Memoire/` notes, no `entreprise.json` content.

## Propose a change

1. Open an issue first for a large change, so we can agree on the direction.
2. Fork the repository and create a branch from `main`.
3. Make your change and add or update the tests.
4. Run the checks below.
5. Open a pull request. Explain **why** you made the change and what it does.

Small typo fixes can go directly in a pull request without an issue.

## Development setup

Requirements: Windows 10 or 11, Python 3.12, and Git. The installer asks which
GGUF model to download (`gemma-3-1b-it` is recommended by default) and downloads
llama.cpp, so no separate app is needed.

Option A, automatic:

```powershell
powershell -ExecutionPolicy Bypass -File .\installer.ps1
```

It creates `.venv`, installs the dependencies, checks the imports, downloads
llama.cpp and the local model, and puts a **Sigma** shortcut on the Desktop.

Option B, manual:

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\pythonw.exe sigma.pyw
```

The optional personal data filter model is installed with:

```bat
.venv\Scripts\python.exe installer_filtre.py
```

The tests do not need the local model or an API key.

To build the single-file executable (Python inside, no install needed):

```powershell
.\build_exe.ps1
```

It writes `dist\Sigma.exe` (about 270 MB). Data (`Memoire\`, `modeles\`, `llama\`,
`.env`, `mcp.json`) stays next to the exe.

## Run the checks

```bat
.venv\Scripts\python.exe -m compileall -q .
.venv\Scripts\python.exe -m unittest tests_assistant -v
```

On a machine without a desktop, set `QT_QPA_PLATFORM=offscreen` before running
the tests. The GitHub CI runs the same test suite on `windows-latest`.

Rules:

- the test suite must pass;
- a bug fix comes with a test that fails before the fix;
- do not weaken or delete a test to make it pass.

## Code conventions

- Python 3.12, standard library first. Add a dependency only if it is really
  needed, and add it to `requirements.txt`.
- Pure logic goes in modules without Qt (`outils.py`, `modes.py`, `routage.py`,
  `securite.py`, `mise_a_jour.py`, etc.). UI code stays in `sigma.pyw` and the
  `fenetre_*.py` files.
- Dependencies are frozen in `requirements.lock`; run `python sbom.py --check` after changing `requirements.txt` (also `python sbom.py --cyclonedx` and `python sbom.py --spdx` for the SBOMs). To update the lock, run pip `--dry-run --report` (Windows x64, CPython 3.12) and copy the versions and SHA-256 hashes.
- User-facing source strings are in French; English translations are in `langue.py` (English is the default interface language). Comments and docstrings may be in French.
- `README.md`, `SECURITY.md`, `CHANGELOG.md` and this file are in English.
- Keep the style of the existing code: short functions, clear names.
- Never commit secrets or personal data. `.env`, `Memoire/`, `mcp.json`,
  `entreprise.json`, `skills/`, `modele_pii/`, `mode.jsonl` and the
  `.sauvegarde*` folders are ignored: keep it that way.
- Security rules are not optional: the personal data filter, the online send
  confirmation, MCP consent, and the update signature check must not be bypassed.

## Commit and pull request

- One subject per commit. Explain what changes and why.
- If the change is visible to users, add a line to `CHANGELOG.md` under the
  current version.
- Do not commit build output, archives, or generated files.

## Maintainer: publish a release

1. Update `VERSION` in `config.py`, add the release notes in `CHANGELOG.md`, and put the new version in `assets/badges/version.svg` (and `ci.svg` if the CI status changes).
2. Commit and push to `main`.
3. Create and push the tag (for example `v0.0.3`).
4. The `Release Windows` workflow (`.github/workflows/release.yml`) builds and signs `Sigma.exe`
   and `Sigma-Setup-<version>.exe`, generates `Sigma.cdx.json` (CycloneDX 1.5) and
   `Sigma.spdx.json` (SPDX 2.3) with `sbom.py`, writes `SHA256SUMS` and attaches the assets to the
   release. The secrets `SIGMA_SIGNING_PFX_BASE64` and `SIGMA_SIGNING_PFX_PASSWORD` hold the
   code-signing certificate. For a manual build, run `build_exe.ps1 -Repro -RequireSign` and
   `build_setup.ps1 -RequireSign`; the unsigned build must keep the same SHA-256 on two runs
   (`SOURCE_DATE_EPOCH` is set from the git commit timestamp).
5. Download the zipball GitHub creates for that tag and compute its SHA-256:

   ```bat
   certutil -hashfile archive.zip SHA256
   ```

6. Sign the zipball and `Sigma.exe` with the Ed25519 private key (kept outside the repository):

   ```bat
   .venv\Scripts\python.exe -c "import base64,sys; from cryptography.hazmat.primitives import serialization; k=serialization.load_pem_private_key(open('cle_privee_maj.pem','rb').read(), password=None); print(base64.b64encode(k.sign(open(sys.argv[1],'rb').read())).decode())" archive.zip
   ```

   Run the same command on `dist\Sigma.exe`.

7. Create the GitHub release on the tag. The release text must contain these
   two lines, on their own (for the zipball used by the automatic update):

   ```text
   SHA256: <64 hexadecimal characters>
   SIGNATURE: <base64 signature>
   ```

Sigma checks both lines before extracting an update. Without them, or if one
does not match, the update is refused. Add the executable lines too (the prefix
keeps them separate from the update check):

   ```text
   Sigma.exe SHA256: <64 hexadecimal characters>
   Sigma.exe SIGNATURE: <base64 signature>
   ```

Keep the private key secret and backed up. If the key is lost, a new key must
be put in `CLE_PUBLIQUE_MAJ` in `mise_a_jour.py` and released. If the key
leaks, publish a new key immediately.

## License

By contributing, you agree that your contribution is released under the
[MIT License](LICENSE), the same license as the project.

## Behavior

Be respectful and keep discussions focused on the project. Harassment and
personal attacks are not welcome.
