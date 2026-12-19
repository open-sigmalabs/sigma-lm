# Security Policy

## Supported Versions

Only the latest published version receives security fixes.

| Version | Supported |
|---|---|
| 5.7.x (latest release) | Yes |
| Older than 5.7 | No |

## Reporting a Vulnerability

**Do not open a public issue for a security flaw.**

Use GitHub private reporting:

1. Open the **Security** tab of the repository: https://github.com/open-sigmalabs/sigma-lm/security
2. Click **Report a vulnerability**.
3. Describe the problem in the private form.

Direct link: https://github.com/open-sigmalabs/sigma-lm/security/advisories/new

A useful report contains:

- the Sigma version, the Python version, and the Windows version;
- the steps to reproduce the problem;
- the result you got and the result you expected;
- the possible impact (data leak, code execution, etc.);
- a proof or a code sample, if possible;
- an idea for a fix, if you have one.

**Timing.** The repository is maintained by one person, with no security team
and no bug bounty program. Goal: acknowledgement within 7 working days.
No fix deadline is guaranteed.

**Coordinated disclosure.** Please do not publish the details before a fix or
a mitigated version is available. The report and the fix are discussed in the
private security advisory. The reporter's name is credited in the published
advisory, unless you ask otherwise.

## Scope

In scope:

- storing the NVIDIA API key (`securite.py`) and its envelope;
- the personal data filter (`filtre_sensible.py`, `filtre_pii.py`) and any
  bypass that sends personal data to an online service;
- the MCP client (`mcp.py`): local commands started, remote HTTPS servers, host
  allowlist, redirects, TLS certificates, mandatory consent, tool allowlist, log
  without tokens;
- attached documents (`documents.py`): text extraction (.txt, .md, .pdf, .docx),
  size limits, booby-trapped DOCX archives, isolation of untrusted content in
  the prompt, no action triggered by a document, exclusion of history and `Memoire/`;
- local skills (`skills.py`): a skill must never lift the filter, the MCP consent,
  the online send confirmation, or the system rules;
- data sent to NVIDIA or web search without a user action;
- automatic update (`mise_a_jour.py`): allowed hosts, paths, archives, SHA-256
  hash, file replacement;
- execution of local code or commands (calculations, application control,
  screenshot, clipboard);
- display of untrusted content (Markdown, web answers) and HTML or command
  injection;
- access to local notes (`Memoire/`) and files on the machine.

Out of scope:

- the quality or accuracy of the model's answers, unless they cause a security
  problem;
- local access that already assumes an open Windows session or administrator rights;
- flaws in third-party services (LM Studio, NVIDIA, DuckDuckGo, Wikipedia) and
  dependencies: report them to their vendor;
- data the user chooses to send to an online model after confirmation.

## Expected Product Behavior

These points are design choices, not flaws:

- In *Automatic* mode, a question without detected personal data goes to an
  NVIDIA model. The filter is heuristic: it can miss data.
- NVIDIA (trial) keeps the messages sent to it. *Never* mode and `/local` keep
  everything local.
- Updates are not signed: a SHA-256 hash read in the release is checked before
  extraction, but trust relies on the `open-sigmalabs` GitHub account.
- The local model `piily-small` is heuristic: it can miss data or flag a public
  name. If it is absent, the regex layer stays alone.
- Local MCP calls start a process chosen by the user, after explicit confirmation.
  Remote MCP calls send the tool and its arguments, after explicit confirmation,
  only to an HTTPS host in `hotes_autorises`. Tokens read from environment
  variables are never logged or displayed. The user is responsible for the
  servers they configure in `mcp.json`.
- An attached document stays untrusted data: the model can still be influenced in
  its answer by a booby-trapped sentence (isolation reduces this risk, it does not
  remove it), but Sigma starts no command, no MCP tool, and no web search because
  of it. Sending a document online always requires a confirmation, even in
  *Automatic* mode. Skills are written by the user; they are not a way to run
  anything.
- Guided setup makes no network call, and local mode stays the default choice.
- The local model and notes stay on the machine; `Memoire/` and `.env` are never
  committed.

## Existing Measures

- Personal data filter at three points of the flow, history cleanup before sending
  (`filtre_sensible.epurer`): regex, then optional local ONNX model (`piily-small`,
  pinned revision, SHA-256 checked by `installer_filtre.py`).
- API key stored encrypted: ML-KEM-1024 (FIPS 203), HKDF-SHA256, AES-256-GCM,
  ML-KEM key sealed by DPAPI, prefix `pq:`.
- Update limited to HTTPS on GitHub hosts, archive rejected without `gemma.pyw` or
  without a valid SHA-256 hash, backup in `.sauvegarde/`.
- Local MCP over stdio and remote MCP over HTTPS: no server started at launch,
  explicit consent before each call, per-server tool allowlist, host allowlist and
  controlled redirects, TLS certificates checked, response capped at 200 KB, token
  never logged, local log `mcp_journal.jsonl`.
- Documents: 10 MB and 20,000 characters max, encrypted or corrupted files rejected,
  DOCX archive read without extraction to disk (only `word/document.xml` is read,
  decompressed size and compression ratio capped, DTDs and XML entities rejected),
  PDF read by QtPdf, text isolated by random-token tags, personal data filter
  applied to the extracted text.
- Modes: the personal data filter, the local/online rule, the online send
  confirmation, and the MCP consent stay mandatory in all modes. A mode change asks
  for confirmation and is logged in `mode_journal.jsonl` (date and mode names, no
  conversation text).
- Coding mode: path resolved then checked inside the chosen folder (`..`, outside
  absolute path, outgoing symbolic links and junctions rejected); list, read
  (200 KB), and create or modify only, never a command or a deletion; each write
  shows the diff and asks for confirmation; the old content is saved in
  `.sauvegarde_coding/` (not committed); this backup folder cannot be read by the
  mode.
- Bounded agent: limited steps and duration, local tools only, never a command or
  an installation, unchanged MCP allowlist, click for web search and MCP calls,
  tool outputs treated as untrusted, local model only.
- Learning: no lesson written without validation on the exact content; lessons are
  untrusted, never run, and filtered before any online send.
- Enterprise file: `C:\ProgramData\Gemma\entreprise.json`, read once, never modified
  by Sigma; rejected if Windows rights (`icacls`) let a non-administrator write it,
  or in case of doubt; capped size and schema, invalid value = file rejected (the
  rest of Sigma works), unknown keys ignored with a warning. The rights check has
  not been tried on a real Windows machine in the test suite.
- Online sends: last barrier in `filtre_sensible.epurer`; any system message added
  after the base prompt (skill, lesson, note) that contains personal data is removed
  before sending. Web results and documents are masked then isolated by
  random-token tags and marked "untrusted". `en_ligne: false` in the enterprise
  file forbids sending to online models and the agent's web search; ordinary web
  search follows the "Web" setting.
- Coding mode, Windows: device names (`CON`, `NUL`, `COM1`…), names ending with a
  dot or a space, and network paths are rejected.
- Calculations in a separate process, 15 s cap.
- `.gitignore` excludes `.env`, `Memoire/`, `.venv/`, `.sauvegarde/`, `modele_pii/`,
  `mcp.json`, `mcp_journal.jsonl`, `skills/`, `entreprise.json`,
  `mode_journal.jsonl`, `.sauvegarde_coding/`, and logs.
- Test suite (257 tests) run by GitHub CI on every push to `main`.

## Best Practices for Users

- Do not put personal data in a question sent online.
- Keep *Never* or *Ask each time* mode for sensitive use.
- Do not share the `Memoire/` folder, the `.env` file, or a screenshot that
  contains them.
- Update to the latest published version.
