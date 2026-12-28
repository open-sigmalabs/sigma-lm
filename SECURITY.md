# Security Policy

## Supported Versions

Only the latest published release receives security fixes.

| Version | Supported |
|---|---|
| 0.0.6 (latest release) | Yes |
| Older than 0.0.6 | No |

## Reporting a Vulnerability

**Do not open a public issue for a security vulnerability.**

Report it privately through GitHub:

1. Open the **Security** tab: https://github.com/open-sigmalabs/sigma-lm/security
2. Click **Report a vulnerability**.
3. Describe the problem in the private form.

Direct link: https://github.com/open-sigmalabs/sigma-lm/security/advisories/new

### What to Include

A useful report contains:

- the Sigma version, the Python version, and the Windows version;
- the steps to reproduce the problem;
- the expected result and the actual result;
- the potential impact (data leak, code execution, etc.);
- a proof of concept or code sample, if possible;
- a suggested fix, if you have one.

### Response Timeline

Sigma is maintained by one person, with no dedicated security team and no bug bounty program.

- **Acknowledgement:** within 7 working days.
- **Fix:** no deadline is guaranteed.

### Coordinated Disclosure

Please do not publish details until a fix or a mitigated version is available. The report and the fix are discussed in the private security advisory. The reporter is credited in the published advisory unless they ask otherwise.

## Scope

### In Scope

- Storage of the NVIDIA API key and its envelope (`securite.py`).
- The personal data filter (`filtre_sensible.py`, `filtre_pii.py`) and any bypass that sends personal data to an online service.
- The MCP client (`mcp.py`): local process launch, remote HTTPS servers, host allowlist, redirects, TLS certificate checks, mandatory consent, tool allowlist, and token-free logging.
- Attached documents (`documents.py`): text extraction (`.txt`, `.md`, `.pdf`, `.docx`), size limits, malicious DOCX archives, isolation of untrusted content in the prompt, no action triggered by a document, and exclusion of history and `Memoire/`.
- Local skills (`skills.py`): a skill must never bypass the filter, MCP consent, the online send confirmation, or the system rules.
- Data sent to a cloud provider or to web search outside the mode and settings chosen by the user.
- Automatic updates (`mise_a_jour.py`): allowed hosts, paths, archives, SHA-256 verification, and file replacement.
- Execution of local code or commands (calculations, application control, screenshots, clipboard).
- Display of untrusted content (Markdown, web answers), including HTML and command injection.
- Access to local notes (`Memoire/`) and files on the machine.

### Out of Scope

- The quality or accuracy of model answers, unless they cause a security problem.
- Local access that already assumes an open Windows session or administrator rights.
- Flaws in third-party services and software (llama.cpp, LM Studio, NVIDIA, DuckDuckGo, Wikipedia) and dependencies. Report these to their vendors.
- Data that the user chooses to send to an online model after confirmation.

## Expected Behavior

The following points are deliberate design choices, not vulnerabilities:

- **Automatic mode:** a request is pseudonymised and then sent to an NVIDIA model. Detection is heuristic and can miss data (for example a lone surname without the PiiLy model).
- **No-key provider:** without an NVIDIA key, automatic mode sends the pseudonymised request to OVHcloud AI Endpoints (anonymous tier), then to Kilo Gateway if OVHcloud is saturated. Providers behind Kilo may log prompts. Each service can be turned off in Settings, or use *Never* mode.
- **Tor (off by default):** hides the IP address from OVHcloud only. One Tor process, a new circuit for each prompt (stream isolation); Sigma itself keeps to 2 requests per minute and per model, so a new circuit does not raise the limit; if Tor is not connected nothing is sent. OVHcloud still receives the pseudonymised text. `tor/tor.exe` is not part of the source tree: get the Tor Expert Bundle from torproject.org and check its signature.
- **NVIDIA trial:** NVIDIA keeps the messages sent to it. *Never* mode and `/local` keep all processing on the machine.
- **Verified setup download:** `Sigma-Setup-<version>.exe` checks the SHA-256 of the downloaded `Sigma.exe` (from `SIGMA_SETUP_SHA256` or the release `SHA256SUMS` file) before installing it, and both release executables are Authenticode signed and published with their CycloneDX and SPDX SBOMs.
- **Signed updates:** the GitHub zipball is checked against an Ed25519 signature (public key `CLE_PUBLIQUE_MAJ` in `mise_a_jour.py`) and a SHA-256 hash before extraction. The Windows executable attached to each release is signed the same way in the release notes (`Sigma.exe SHA256:` and `Sigma.exe SIGNATURE:`). If the maintainer's private key leaks, an attacker can sign a fake update: the key must stay secret and be replaced if it leaks.

## Rotating the update signing key

Key revocation and rotation are handled by `cles_maj.py` and `mise_a_jour.py`.

1. Get the short id of a public key: `python cles_maj.py id <base64 public key>` (first 8 hex digits of SHA-256 of the 32 key bytes).
2. Publish the new key id in the release notes with `SIGNATURE: <id>:<base64>`; old bare `SIGNATURE: <base64>` still means the active key.
3. To rotate: generate a new Ed25519 key pair, put the new public key in `CLE_PUBLIQUE_MAJ`, add the old key to `ANCIENNES_CLES` (optionally with `fin="AAAA-MM-JJ"`), and sign new releases with the new private key. Keep the old private key secret.
4. To revoke a leaked or retired key: add its id to `CLES_REVOQUEES` in `mise_a_jour.py` (reason text shown to the user) and/or add a line `REVOKED: <id>[, <id>...]` in the release notes. A revoked key is refused even if it is still in the key ring. The revocation list only grows.
5. Optional: set `VERSION_PLANCHER = "x.y.z"` to refuse releases older than that version (anti-rollback).

Never commit private keys (`*.pem`, `*.key` are ignored by git).
- **PII model:** `piily-small` is heuristic and can miss data or flag a public name. If it is absent, only the regex layer is active.
- **MCP calls:**
  - Local calls start a process chosen by the user, after explicit confirmation.
  - Remote calls send the tool name and its arguments, after explicit confirmation, only to an HTTPS host listed in `hotes_autorises`.
  - Tokens read from environment variables are never logged or displayed.
  - The user is responsible for the servers configured in `mcp.json`.
- **Documents:** an attached document remains untrusted data. A booby-trapped sentence can still influence the model's answer; isolation reduces this risk but does not eliminate it. Sigma does not start any command, MCP tool, or web search because of a document. Sending a document online always requires confirmation, even in *Automatic* mode.
- **Skills:** skills are written by the user. They are not a mechanism for running code.
- **Guided setup:** makes no network call, and local mode is the default choice.
- **Local data:** the local model and notes stay on the machine. `Memoire/` and `.env` are never committed.
- **Cloud voice:** without a key, dictation opens Windows voice typing (audio goes to Microsoft's online speech service) and reading aloud uses the offline Windows voice. With a Gemini key, sentences go to `gemini-3.5-transcribe` and answers to `gemini-3.8-flash-tts`. No dictation starts when the company policy forbids online use or the network is cut. Answers with detected personal data are read with the Windows voice only. Spoken audio cannot be filtered. Google's terms require Paid Services for apps offered to users in the EEA, Switzerland or the UK.

## Existing Security Measures

### Personal Data Protection

- **Three-point filter:** personal data is checked at three points in the flow. History is cleaned before any send (`filtre_sensible.epurer`) using a regex layer and an optional local ONNX model (`piily-small`, pinned revision, SHA-256 verified by `installer_filtre.py`).
- **Online send barrier:** `filtre_sensible.epurer` is a last check before any online request. Any system message added after the base prompt (skill, lesson, note) that contains personal data is removed.

### Pseudonymisation (before any online send)

- **What leaves:** the request, the retained history, isolated documents, skills, lessons and authorised notes, after `pseudonymisation.preparer` replaced names, emails, phones, IBANs, cards, addresses, dates, paths, secrets and amounts tied to a person with tokens (`[PERSONNE_n]`, `[SECRET_n]`, `[CHEMIN_n]`, `[MONTANT_n]`…). The base system prompt and the tokens themselves are sent.
- **What stays:** the real values, the token table, images (never pseudonymised, always confirmed), and every request that is local by rule (*Never* mode, `/local`, strict enterprise policy, offline).
- **Two checks:** the masking rate is the non-blank characters replaced divided by the non-blank characters of the whole text that would leave. Strictly above 30 %, the request stays local. After masking, detection runs again; if sensitive data remains, the request stays local. Cues that cannot be masked (health, family, legal) stay local.
- **Table purge:** the token table exists in RAM only. It is emptied in a `finally` after the full display, on error and on cancel, and when a confirmation is refused. It is never written to `Memoire/`, history, journals, MCP files, quota files or disk. The local history may keep real values; every new send is pseudonymised again with a new table.
- **Display:** real values are restored locally in the streamed answer. A token that is unknown or incomplete is never shown.
- **Agent web search:** still refused when the query contains sensitive data; web search is skipped when an online send was masked.
- **Limits:** heuristic detection; a document or a model answer can still carry information the heuristics do not recognise.

### Key Storage

- The API key is encrypted with ML-KEM-1024 (FIPS 203), HKDF-SHA256, and AES-256-GCM. The ML-KEM key is sealed with DPAPI. The stored value uses the prefix `pq:`.
- No OAuth client secret is kept in the source code. Sigma reads the Google Colab client secret from the `SIGMA_COLAB_CLIENT_SECRET` environment variable, or from the encrypted local vault (`.colab.json`, ML-KEM + DPAPI via `securite.py`). If no secret is found, sign-in stops with a clear message and asks for a personal OAuth client in Settings → Colab.
- A secret scan (`gitleaks`, config `.gitleaks.toml`) runs in CI on the full git history and on the working tree. Any real secret found blocks the check.

### Updates

- Downloads are limited to HTTPS on GitHub hosts.
- Archives are rejected if they do not contain `sigma.pyw`, if their Ed25519 signature does not match the public key, or if their SHA-256 hash is invalid.
- The previous version is kept in `.sauvegarde/`.
- Updates never modify local user folders: `skills/`, `modele_pii/`, `modeles/` and `llama/` are protected like `Memoire/` and `.git`.

### MCP

- No MCP server starts at launch.
- Explicit consent is required before each call.
- Each server has its own tool allowlist.
- Hosts are restricted by allowlist, and redirects are controlled.
- TLS certificates are verified.
- Responses are capped at 200 KB.
- Tokens are never logged. Calls are recorded in the local `mcp_journal.jsonl` file.

### Documents

- Limits: 10 MB and 20,000 characters.
- Encrypted or corrupted files are rejected.
- DOCX files are read in memory without extraction to disk. Only `word/document.xml` is read. Decompressed size and compression ratio are capped, and DTDs and XML entities are rejected.
- PDFs are read with QtPdf.
- Extracted text is isolated with random-token tags and passed through the personal data filter.

### Modes

- The personal data filter, the local/online rule, the online send confirmation, and MCP consent remain mandatory in every mode.
- A mode change requires confirmation and is logged in `mode_journal.jsonl` (date and mode names only, no conversation text).

### Coding Mode

- Paths are resolved and checked to stay inside the selected folder. Parent references (`..`), absolute paths outside the folder, and outgoing symbolic links or junctions are rejected.
- Permitted operations: list, read (up to 200 KB), and create or modify files. Commands and deletions are not allowed.
- Each write shows a diff and requires confirmation.
- Previous content is saved in `.sauvegarde_coding/`, which is not committed and cannot be read by this mode.
- On Windows, reserved device names (`CON`, `NUL`, `COM1`, etc.), names ending in a dot or space, and network paths are rejected.

### Agent and Learning

- **Agent:** limited steps and duration, local tools only, no commands or installations, the same MCP allowlist, click confirmation for web search and MCP calls, tool outputs treated as untrusted, local model only.
- **Learning:** no lesson is saved without validation of the exact content. Lessons are untrusted, never executed, and filtered before any online send.

### Enterprise Policy

- The file `C:\ProgramData\Sigma\entreprise.json` is read once and never modified by Sigma.
- It is rejected if Windows permissions (`icacls`) allow a non-administrator to write it, or when in doubt.
- Size and schema are capped. An invalid value rejects the file, but the rest of Sigma keeps working. Unknown keys are ignored with a warning.
- The permission check has not been tested on a real Windows machine in the test suite.
- `en_ligne: false` prevents any send to online models and disables the agent's web search. Standard web search follows the *Web* setting.

### Other Measures

- Calculations run in a separate process with a 15-second limit.
- `.gitignore` excludes `.env`, `Memoire/`, `.venv/`, `.sauvegarde/`, `modele_pii/`, `mcp.json`, `mcp_journal.jsonl`, `skills/`, `entreprise.json`, `mode_journal.jsonl`, `.sauvegarde_coding/`, and log files.
- The test suite (281 tests) runs in GitHub CI on every push to `main`.

## Best Practices for Users

- Do not include personal data in questions sent online.
- Use *Never* or *Ask each time* mode for sensitive work.
- Do not share the `Memoire/` folder, the `.env` file, or screenshots containing them.
- Update to the latest published version.
