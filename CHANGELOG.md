# Changelog

All notable changes to Sigma.

The versions before 0.0.1 are the Gemma history. They are kept in the archive:
[`archive/CHANGELOG-Gemma.md`](archive/CHANGELOG-Gemma.md).

## [0.0.6] — 2026-12-27

### Added

- Free online models with no key or account (`routeur_libre.py`): OVHcloud AI Endpoints (Europe, anonymous tier, 2 requests per minute per IP and per model). When a model answers "too many requests", Sigma moves to the next model in the list. Same filters as NVIDIA: *Never* mode, enterprise file, personal data pseudonymisation.
- Kilo Gateway (anonymous, free models only) as a fallback after OVHcloud, with its own setting. Providers behind Kilo may log prompts.
- A Sigma name for each free model, shown with the answer.
- `sigma.pyw` split: `generation_en_ligne.py` and `lancement.py`.
- Optional Tor routing (off by default) to hide the IP address from OVHcloud, with a new circuit for each prompt and a local 2 requests per minute limit (`routeur_tor.py`, `dialogue_tor.py`).
- The update check now runs at every start and can no longer be turned off.
- Menu: the screen capture entry (the `Ctrl+Shift+S` shortcut stays), *Show the bar* and the startup update switch are removed.
- Update window (`dialogue_maj.py`): one window shows the update check with an animated ring, then the result: up to date, update available with the release notes and an install button, refused update with the reason, or failure with a retry button. With the `.exe` version, the manual check offers the GitHub releases page.
- Tests for the free model router (`tests/test_routeur_libre.py`).

### Changed

- Download bar (`barre_telechargement.py`): Google style — four-arc spinner while downloading, green check when done, red cross on error, bold percentage, multicolour progress bar with a moving highlight.
- Lightweight installer (`installateur.cs`, `installer.ps1`): single dark window, plain step output, compiles with the .NET Framework C# 5 compiler.
- Update check (`fenetre_maj.py`) rebuilt around the new window; refusal reasons (missing hash, missing signature) are explained in the window.
- Documentation (README, SECURITY, ARCHITECTURE) updated for the free provider and the update window.

## Unreleased

- Colab : questions et réponses chiffrées entre le PC et la machine Colab (X25519 + AES-256-GCM). Le code envoyé, les sorties et les fichiers de la machine ne contiennent plus de texte en clair. Google héberge la machine et le modèle y lit le texte en mémoire : ce n'est pas une protection contre l'hébergeur.

- Colab : le démarrage affiche ses 7 étapes, l'étape en cours et le temps écoulé.

- Création d'image : nouvelle animation d'attente et apparition en fondu.

- File d'attente locale : plus aucune écriture en clair, sur aucune plateforme. Sans DPAPI, elle reste en mémoire et l'erreur est affichée dans la fenêtre de statut. Une migration n'est réussie qu'après relecture du fichier chiffré ; si elle échoue, l'ancien fichier en clair est supprimé. Les entrées expirées ou sans date sont retirées du disque.

- Refreshed screenshots: `screenshots/*-v005-3.png` show the current interface (bar, answer, Settings with titled cards, shortcuts help). `README.md` and `tests/test_colab.py` point to the new files.

- Colab : quand la session n'est pas démarrée et que le compte et le projet sont déjà configurés, un bouton « Démarrer la session Colab » apparaît sous le message.

- Voice now runs in the cloud (Gemini API): dictation uses `gemini-3.5-transcribe`, reading aloud uses `gemini-3.8-flash-tts`. The local voice pack (Whisper, Piper, MOSS) is removed. Without a key, Windows voice typing and the Windows voice are used instead.
- Settings pages are grouped in titled cards and scroll.

## Unreleased

- Coverage report and CI floor (SIG-05): `.coveragerc` measures the application code and omits `tests/*`, `tests_*.py`, `evals/*`, `llama/*`, `archive/*`, `build/*`, `dist/*` and the synthetic PySide6 modules (`shibokensupport*`, `pyscript`, `signature_bootstrap.py`), so `coverage report` no longer stops with `No source for code`. The CI tests job installs `coverage==7.18.0`, runs the test suite under `python -m coverage run`, prints the readable report with `python -m coverage report --show-missing` in the logs and fails under the floor (`--fail-under=65`). `tests/test_release_pipeline.py` checks the omit list and the CI steps.
- Dependency audit and lock hashes (SIG-04): `requirements.lock` now uses valid pip line continuations (` \` before each `--hash=sha256:` line), so `pip install --require-hashes -r requirements.lock` really checks every wheel hash. The CI adds an `audit` job on Windows that installs `pip-audit==2.10.1` and runs `python -m pip_audit -r requirements.lock --require-hashes --strict --progress-spinner off` (no `--no-deps`), auditing all locked transitive dependencies with their hashes. The build and release workflows also install the lock with `--require-hashes`. `tests/test_release_pipeline.py` checks the audit job and the lock format.
- Strict typing for sensitive modules (SIG-03): `pyproject.toml` now includes `filtre_sensible.py` in the strict mypy set alongside `securite.py`, `filtre_pii.py`, `mcp.py` and `agent.py` (13 modules checked in CI). `filtre_sensible.py` gets full annotations (`Iterable`, `list[dict[str, Any]]`, return types), the unnecessary `type: ignore` in `mcp.py` is removed by typing the redirect whitelist as `Iterable[str] | None`, and the remaining `type: ignore` in `filtre_pii.py` is justified. `tests/test_typage.py` checks the module list and that every `type: ignore` in these five modules has a justification.
- Version consistency (SIG-02): `SECURITY.md` now lists `0.0.5` as the latest supported release, aligned with `README.md`, `config.py` and the release artifacts. `verifier_version.py` treats `config.VERSION` as the single source of truth and checks the README badge and setup name, the `SECURITY.md` supported-versions table and `dist/build-manifest.json`; the `Release Windows` workflow runs this check before signing and publishing.
- Silent exception handling (SIG-01): all 57 `except: pass` / `except: ...` blocks in application modules (maths, voice, language, network, MCP, UI) are replaced by a structured `journal.exception(<context>, exc)` call that records the error type and stack trace without secrets or user content. `tests_architecture.py` adds an AST guard that fails when a silent `except/pass` block appears again in any module or test file.
- Windows release pipeline (P3-3): `.github/workflows/release.yml` builds `Sigma.exe` and `Sigma-Setup-<version>.exe` on Windows, generates CycloneDX 1.5 and SPDX 2.3 SBOMs from the frozen lock file (`python sbom.py --cyclonedx|--spdx [file]`), writes `SHA256SUMS` and `.sha256` files, signs both executables with Authenticode SHA-256 from the `SIGMA_SIGNING_PFX_BASE64` repository secret, verifies the signatures and attaches the artifacts to the GitHub release. `build_exe.ps1` fixes `SOURCE_DATE_EPOCH` (git commit timestamp), `PYTHONHASHSEED=0` and `TZ=UTC`, supports `-Repro` (two unsigned builds must give the same SHA-256) and `-RequireSign`, and writes `dist/build-manifest.json`; `build_setup.ps1` also supports `-RequireSign` and writes its hash. The CI workflow runs the Windows build, SBOM generation and SHA-256 calculation on every push. `installateur.cs` now verifies the SHA-256 of the downloaded `Sigma.exe` against `SHA256SUMS` or `SIGMA_SETUP_SHA256` before installing it.
- Degraded mode and network resilience (P3-2): `reseau.py` adds an API timeout circuit-breaker (3 consecutive timeouts open the circuit for 60 s, then a half-open trial) and a persistent local JSON queue of pending requests (`file_attente.json`, bounded to 20 entries, atomic writes). When the circuit is open, the network is cut, or an online call times out, `en_ligne.py` and the send/response flow transparently fall back to the local `serveur_local` model, enqueue the failed request, and show an explicit degraded-mode status in the bar and in the “Quota et statut NVIDIA” dialog (circuit state, offline state, pending queue count).
- Sandboxing MCP and skills (P3-1): `permissions.py` implements an explicit permission manifest (file read/write paths or patterns, network host whitelist, mandatory user confirmation). MCP servers declare `permissions` in `mcp.json` (or inherit top-level defaults); tool calls with file or network arguments are refused unless the manifest grants the target path or host, remote hosts must also be whitelisted, and execution tools are blocked. Skill Markdown files may start with a `---` frontmatter manifest (JSON or `key: value` lines); without one they get no file or network rights, and a skill that mentions an undeclared URL or file path is rejected. Application control uses an explicit read-only system manifest and requires user confirmation before real open/close actions. Any forbidden action is refused before it runs.
- Hybrid memory search (P2-3): the local Obsidian memory now ranks notes with BM25 (term frequencies and document lengths stored in SQLite) combined with dense local embeddings through Reciprocal Rank Fusion (`memoire_recherche.py`). When the local embedding server is unavailable, a deterministic local dense embedding (hashed roots, prefixes and character n-grams) provides the semantic ranking without network. The embedding matrix is loaded lazily and its RAM cache is capped by `config.MEMOIRE_RAM_MAX_MB` or `SIGMA_MEMOIRE_RAM_MB`; `config.MEMOIRE_HYBRIDE`, `MEMOIRE_BM25_K1`, `MEMOIRE_BM25_B`, `MEMOIRE_RRF_K`, `MEMOIRE_SEUIL_DENSE` and `MEMOIRE_LAZY_LOADING` tune the cascade. `evals/eval_runner.py` measures Recall@5 on `evals/memoire_rag_eval.json`: hybrid search reaches 100 % versus 25 % for simple exact-word search.
- Evaluation harness (P2-1): `tests_corpus.tsv` grows from 163 to 500 balanced routing cases (carte, modele, maths, commande, devise, outils, app, probleme, refus). `evals/eval_runner.py` measures routing exactness on `tests_corpus.tsv`, exact match (EM) on 90 maths cases via `maths_numworks`/`calcul.py` (`evals/maths_eval.tsv`), and F1 on 106 PII cases (`evals/pii_eval.tsv`) through `filtre_sensible.py` (and `filtre_pii.py` when the local model is available). `evals/baseline.json` stores the reference metrics; `--check-regression` exits with code 3 when a metric drops by more than 2 percentage points. The nightly workflow `.github/workflows/eval.yml` runs the benchmark, publishes the JSON/Markdown report and opens a GitHub issue on regression; the CI tests job also runs the regression check. `tests/test_eval.py` checks corpus sizes, metrics, baseline and the 2-point alert.
- Progressive static typing (P1-5): `pyproject.toml` now configures mypy in strict mode for the core modules (`agent.py`, `routage.py`, `routeur_gemini.py`, `routeur_nim.py`, `mcp.py`, `securite.py`, `filtre_pii.py`), with `ignore_missing_imports` and silent following for modules not yet typed. Core modules get explicit annotations (JSON `dict[str, Any]`, MCP session types, `Literal[False]` context-manager exits, ML-KEM return type, PII model type). The lint CI job installs `mypy==1.20.2` and runs `python -m mypy`; `tests/test_typage.py` checks the strict config and the CI step.
- Observability and JSON logs (P1-4): `journal.py` writes one JSON object per line with `timestamp`, `trace_id`, `module`, `latence_ms`, `provider`, `modele`, `tokens_in`, `tokens_out` and `erreur` (plus `niveau`, `evenement` and sanitized context fields). `journal.nouveau_trace()` opens a trace id per request and `sigma.pyw` logs each generation with provider, model, latency, estimated tokens and error type. `journal.console()` keeps CLI stdout output while logging a structured `console` event. The 17 `print()` calls in `cles_maj.py`, `diagnostic.py`, `ia.py`, `sbom.py` and `verif_windows.py` are replaced by `journal.console()`; `tests/test_observabilite.py` checks the JSON fields, exception privacy, trace ids and that no `print()` call remains in application or script code.
- i18n externalisation (P1-3): all translatable strings are stored in `locales/fr.json` and `locales/en.json` (texts, dynamic fragments, message prefixes). `langue.py` only loads these files; `langue_textes.py` is removed. `tests/test_i18n.py` checks FR/EN key parity and that no translatable string stays in `langue.py`. The CI runs this parity test, and `build_exe.ps1` bundles the `locales/` folder in `Sigma.exe`.
- Monolith split (P1-2): `colab_sigma.py` is split into `colab_oauth.py` (OAuth Google and Cloud/Drive configuration), `colab_mcp.py` (MCP transport) and `colab_moteur.py` (runtime, execution and streaming), with `colab_sigma.py` as a compatibility facade. `markdown_vue.py` is split into `markdown_parser.py`, `markdown_styles.py`, `markdown_blocs.py` and `markdown_renderer.py`, with `markdown_vue.py` as a facade. The other files over 800 lines are split too: `langue_textes.py`, `maths_arith.py`, `maths_etude.py`, `memoire_texte.py`, `barre_envoi_pieces.py`, `dialogue_extras.py` and `sigma_demande.py`. No logic file is over 800 lines; `tests_architecture.py` checks this limit and the import contract is updated.
- Test suite split (P1-1): `tests_assistant.py` (6 089 lines) is split into themed modules in `tests/`: `test_maths.py`, `test_routage.py`, `test_outils.py`, `test_securite.py`, `test_ui.py`, `test_documents.py`, `test_modes.py` and `test_divers.py`, with shared imports and helpers in `tests/commun.py`. `tests_v005.py` (2 044 lines) is split too (`test_design_v005.py`, `test_voix.py`, `test_maj_v005.py`, `test_colab.py`). `tests_assistant.py` and `tests_v005.py` stay as compatibility entry points. No test file is over 1 000 lines; `tests_architecture.py` checks this limit.
- Architecture contract: `ARCHITECTURE.md` now has 328 lines. It adds a full sequence diagram (input → `filtre_pii.py` / `filtre_sensible.py` → `routage.py` → `routeur_gemini.py` / `routeur_nim.py` / `serveur_local.py` → `outils.py` / `mcp.py` → `markdown_vue.py`), the mandatory check points and a table of the real imports of every module. `tests_architecture.py` checks the import table against the code with `ast` and fails when a module or an import changes without the document.
- Repository history rewritten: all archived Gemma ZIPs and the old OAuth client secret are removed from every commit. `main` and all tags were force-pushed. The repository pack dropped from 11 MB to 6.6 MB; the tracked files dropped from 7.9 MB to 2.4 MB.
- CI/CD: the workflow now has three required jobs. `Lint (ruff + AST)` runs `ruff check` and `ruff format --check` and parses every Python file with `ast`. `Scan des secrets (gitleaks)` scans the full git history. `Tests (Windows, Python 3.12)` runs `tests_assistant`, `tests_architecture`, `tests_audit` and `tests_entreprise`. The whole code base is formatted with `ruff format` (line length 100).
- Repository hygiene: the eight archived Gemma ZIP files (`archive/*.zip`, about 5.5 MB) are removed from the repository and published as release assets of `v0.0.5`. `archive/CHANGELOG-Gemma.md` points to the download links. `.gitignore` is stricter: Python caches, Qt caches, PyInstaller build folders, logs, archives and keys are ignored.
- Security (P0-1): the Google OAuth client secret is removed from the source code. Sigma reads it from the `SIGMA_COLAB_CLIENT_SECRET` environment variable, or from the local encrypted vault (`.colab.json`, ML-KEM + DPAPI via `securite.py`). If it is absent, sign-in shows a clear error message and asks for a personal OAuth client in Settings → Colab. Secret scan (gitleaks) now runs in CI on the full git history.
- `/reseau` shows what left the machine: host, time and size of each external request, never the content. The log is hash-chained.
- Local log with rotation and crash capture. It never contains questions, answers, error messages or keys.
- Settings → System → Export the support report (installation check and log, user name and keys masked).
- Model choice moved to a tested pure function; settings dialogs split into modules; `ruff` runs on the whole repository in CI.
- Command palette: type `/` to list the commands; arrows to move, Tab or Enter to complete, Escape to close.
- Calmer interface: one blue accent, neutral shadows, focus ring on the input bar; the animated halo only shows while Sigma answers or listens.
- Main window split into focused modules (see ARCHITECTURE.md); shared shadows and radii in `design.py`.
- Model selector (bar button and menu → Modèle Sigma): choose **Auto** or a named Sigma model: **Sigma Nano 3** (Local), **Sigma Flex 4** (Colab), **Sigma Lite 3.5** (Nvidia), **Sigma Super 3.5** (Nvidia), or **Sigma Ultra 3** (Nvidia). The selector shows only the engine (Local, Nvidia, Colab), not the official model names. A named model is used for the next questions until you choose another one or Auto.
- System prompts (local and online, French and English) now give each model its own name and editor (Sigma Nano 3 for Ling-3.0-tiny local, Sigma Flex 4 for Gemma 4 26B on Colab, Sigma Lite 3.5 for Nemotron Lite, Sigma Super 3.5 for Nemotron Super, Sigma Ultra 3 for Nemotron Ultra 550B, and Sigma for any other model). The assistant presents itself as a large language model trained by open-sigmalabs, and keeps the language, length and Markdown rules.
- Local models: `serveur_local.py` now starts `llama-server.exe` with Swap-MoE expert streaming (`--expert-streaming --expert-prefetch`) when the installed binary supports these options (checked with `--help`). Routed expert weights stay on disk and are paged on demand, so large MoE models such as Ling-3.0-tiny use much less RAM while other applications run; older binaries still start as before. `Ling-3.0-tiny Q4_K_M` (about 4.8 GB, SHA-256 checked) is added to the model catalogue, the installer (`-Model ling-3.0-tiny` or `-Model 5`) and the README.
- Colab answers now stream progressively: the llama-server request runs in a background process in Colab, and Sigma reads new text every 0.35 s.
- Colab: llama-server now uses port 8642 because port 8080 is already taken on Colab machines.
- Colab: sign-in now follows Google's official `google-colab-cli` flow (code to paste, all permissions at once). Fixed: Drive cache requested `appDataFolder` without the matching permission and blocked every automatic start; retrying after a failure reused the same session ID; automatic setup created a new Cloud project on each click; an interrupted model download could not be resumed safely. Drive cache is now optional and off by default. Added download progress, cancel, bounded chat history, disabled model reasoning, and a redesigned Colab window.

## [0.0.5] — 2026-12-21

### Added

- Optional packs (`packs.py`): the base is only `Sigma.exe` + the regex PII filter (0 MB) + SymPy; Colab T4 (Gemma 4 26B) and NVIDIA NIM work immediately. Optional packs are downloaded only on demand, with progress in the status bar and SHA-256 checks: **offline pack** (~850 MB: llama.cpp `b13523` + chosen GGUF model, default `gemma-3-1b-it`) only when the user enables **Mode hors-ligne**, clicks **Installer le secours local**, or installs a local model in Settings; **privacy pack** (~107 MB: piily-small ONNX) only in **Réglages → Confidentialité** (advanced settings, removed from the guided welcome flow); **voice pack** (~300 MB: Piper + faster-whisper tiny + pinned Python wheels extracted to `modeles/voix_py/`) only on the first click on **Lire** or the microphone button (Windows voice remains the read-aloud fallback). `servreur_local.demarrer_en_fond()` now runs at startup only if the offline pack is installed, and `installer.ps1` no longer downloads llama.cpp or a model unless `-Model` is given. Free Colab model (`colab_sigma.py`, menu **Modèle Colab (gratuit)…**, new Settings page link): Sigma can create and control a free Google Colab T4 session with the official Colab API and MCP endpoint (after Google OAuth consent and one-time Google Cloud project setup). It installs llama.cpp `b13627` (CUDA 12.8) and Gemma 4 26B A4B (`UD-IQ3_XXS`, 11.4 GB) inside Colab, then sends each question over HTTPS through the authenticated MCP `execute_code` tool to a local-only llama-server (127.0.0.1:8642, because port 8080 is already used on Colab machines). No public tunnel and no model on the PC; the OAuth refresh token is stored encrypted (DPAPI/ML-KEM) in `.colab.json`. Does not work offline; free Colab limits apply (quota, 12 h max, idle stop). Local responses use Colab automatically while the session is ready; Piper, Windows voice and NVIDIA options are unchanged. The **Tout configurer et démarrer (automatique)** button creates the Google Cloud project, enables the Colab API, signs in and starts the session (manual fields kept as fallback). The **Sauvegarder le modèle sur mon Google Drive** checkbox caches the GGUF in the private Drive `appDataFolder` (OAuth scope `drive.file`) to speed up later starts. When a Colab session expires, Sigma does not call NVIDIA automatically: the sensitive-data filter prepares the pseudonymized preview and shows the consent dialog first.
- Local voice (`voix.py`): dictation with the microphone (QtMultimedia, 16 kHz mono) and a local speech model (`faster-whisper` tiny in `modeles/whisper-tiny`, `installer_voix.py`), plus read-aloud with a local neural voice (Piper `fr_FR-siwis-medium` in `modeles/piper/`, installed by `installer_voix.py`; offline Windows voice as fallback). Audio stays in memory (no file) and never goes online, even when online mode is on. Microphone button, `Ctrl+Maj+Espace` shortcut, new Settings → Voice page, and `requirements-voix.txt` (optional dependencies: faster-whisper, piper-tts). Cloned voice (`voix.py`): when `modeles/voix_clonee/` holds the reference sample, a 4-second extract (`reference_moss.wav`), the MOSS-TTS-Nano ONNX int8 models (`moss/`, about 280 MB, no PyTorch) and its small runtime (`moss/py/`), read-aloud uses that cloned voice (MOSS-TTS-Nano, offline) instead of Piper. Real speech and voice data stay local; total cloned-voice footprint is about 330 MB.
- Main menu panel in cards (`fenetre_menu.py`): mode segments, action cards and switches; each row triggers the same action as the classic menu.
- Design finishes: styled checkboxes (light and dark) with a small check drawn in the temp folder, explicit tab order in Settings, page titles and descriptions, circular rate gauge (`widgets_ui.py`) in the NVIDIA quota dialog.
- Lightweight Windows installer (`installateur.cs`, `build_setup.ps1`): replaces the Inno Setup wizard and the heavy PyInstaller/QtWebEngine setup. `build_setup.ps1` compiles a small native .NET Framework executable (about 0.3 MB) with `csc.exe`. It shows a small white square with the Sigma logo for one second, then a dark window that downloads `Sigma.exe` from the latest GitHub release with real progress, installs it for the current user in `%LOCALAPPDATA%\Programs\Sigma` with the Desktop and Start Menu shortcuts, then closes and opens Sigma. The cross stops the download and deletes the partial installation; minimize sends the window to background and the download continues.
- Free image creation (`image_web.py`): the new **Créer** mode under the bar turns the typed description (or the selected text) into an image through the free public Pollinations web service (`image.pollinations.ai`), with no key, no account and no credit limit. The image is saved in `Images\` next to Sigma and shown in the answer; a click opens it. Personal data and enterprise online bans refuse the request. `/image <description>` also works, and *Réessayer* makes a new image.
- Screenshots for 0.0.5 (`bar-v005-1.png`, `answer-v005-1.png`, `settings-v005-1.png`, `shortcuts-v005-1.png`).

### Changed

- The quick-action buttons under the bar are replaced by three short, exclusive mode buttons: **Joindre**, **Rechercher** and **Créer** (English: **Attach**, **Search**, **Create**). A click turns the mode blue without sending anything; a second click turns it off. The **Send** button applies the blue mode: **Rechercher** forces a web search like `/web`, **Créer** makes a free image, **Joindre** opens the image or document dialog (one dialog for both, `Ctrl+O` also works). Without a blue mode, Send asks the question normally. The mode turns off after one use, and Search and Create cannot be active at the same time. Send stays grey while the input field is empty and no file is attached, even when a mode is blue. The former *Résumer*, *Corriger* and *Traduire* buttons and the *Actions rapides* submenu are removed; the main menu, the main menu panel and the shortcut help follow.
- Removed the "Start with Windows" and "Rerun the startup tests" options from the menu, the main menu panel and Settings, plus the startup diagnostics button in Settings. Startup checks still run once at launch.
- Removed the "Private words" option from the menu, the main menu panel and Settings; stored private words are no longer loaded.
- Font is Segoe UI everywhere; `fonts/GoogleSans*.ttf` are removed and no longer bundled.
- The Settings button label shows a real `&` in “Quota & statut NVIDIA…”, and the version/folder line is translated.
- Automatic online mode sends without any confirmation: the one-time “first send” notice is removed, and the weak-answer NVIDIA proposal only appears in “Ask every time” mode.
- Answer status line: only the context level (“Medium”) or “Local” is shown, centered between the Réessayer/Étapes and Lire buttons; no model name and no quota counter. Response bubble status shows the level only.

### Fixed

- Colab Google sign-in (`colab_sigma.py`): the OAuth flow now uses a local loopback redirect (`http://127.0.0.1:<port>`) instead of the remote `sdk.cloud.google.com/applicationdefaultauthcode.html` page, which Google rejects with `400 redirect_uri_mismatch`. It also removes `include_granted_scopes=true` (Google returns a malformed 400 on the consent page after account selection) and adds PKCE (S256) with a random `state` checked on the local callback. The code is captured automatically in the background (copy-paste remains possible), then the local server closes. The Colab dialog now also accepts a personal "Desktop app" OAuth client ID and secret (stored encrypted in `.colab.json`, with a link to Google Cloud credentials and a private-window hint) to bypass the shared Google client when Google still answers `400 malformed`. The simple **Se connecter avec Google** button now requests only `openid`, `userinfo.email` and `colaboratory`; `cloud-platform` and `drive.file` are requested only by the automatic setup button, and Drive cache is skipped when those scopes were not granted. Colab setup now retries HTTP 429 responses (5 attempts with 15-90 s backoff, `Retry-After` honoured) and checks the boot status every 15 s (timeout 40 min), so Google's Colab rate limit no longer stops the model download. The Colab dialog also accepts the local OAuth callback code when a Google token is already stored, so reconnecting with Google works without forgetting the account first. Colab setup hides curl progress noise, waits up to 20 minutes for `llama-server`, stops at once when the process dies, and shows the last lines of `setup.log` and `llama.log` on failure.

- Sensitive-data filter: double spaces (for example a narrow space followed by a normal space) are collapsed before detection, so card numbers split this way stay local.
- Local PII model: spans made of a single repeated character (such as a long run of “x”) are ignored, removing false positives that forced tests and messages to stay local.
- Updates never touch local user folders: `skills/`, `modele_pii/`, `modeles/` and `llama/` are protected like `Memoire/`.

### Tests

- `tests_v005.py`: design (checkbox in both themes, menu panel, quota gauge), attack tests (update zip slip, missing `sigma.pyw`, signature, SHA-256, redirect, size, protected folders; filter bypasses; MCP consent; enterprise policy; `--sans-reseau`), voice tests without a real microphone, and tests for the new buttons, the image module (local test server), the image reply block and the `/image` flow with a mocked generator.

## [0.0.4] — 2026-12-20

### Added

- Windows setup wizard (`setup_sigma.iss`, `build_setup.ps1`): installs `Sigma.exe` per user into `%LOCALAPPDATA%\Programs\Sigma`, with French and English wizard, branded wizard images, an uninstaller, a checked-by-default Desktop shortcut and Start Menu shortcut, and a "Launch Sigma" option on the last page. The setup exe is signed with the Sigma code-signing certificate when present. Data stays in the install folder and is kept by upgrades and uninstalls.
- `sigma --verif` (also a button in Settings → System): read-only installation check (version, key files, settings, NVIDIA key presence without its value, local models, memory, trash, network), output in the configured language, exit code 0 or 1. Add `--sans-reseau` to cut external network access and `--strict` to fail on warnings.
- Verified fallback of `.sauvegarde/`: daily snapshot of settings (secrets excluded), memory index, memory trash, online call counter and local model choice with SHA-256 manifest; when a tracked file is missing or damaged, Sigma asks before restoring it, checks the snapshot hash again, and moves the damaged file to `.sauvegarde/corrompus/` (never deleted).
- Update signing key rotation and revocation (`cles_maj.py`): key ids in `SIGNATURE: <id>:<base64>`, `ANCIENNES_CLES` with optional end date, `CLES_REVOQUEES`, `VERSION_PLANCHER`, and release-note `REVOKED: <id>` lines. A revoked, expired or unknown key is refused before download.
- Frozen dependencies: `requirements.lock` (exact versions + SHA-256 for 37 packages, Windows x64 / Python 3.12), `python sbom.py --check`, `python sbom.py --cyclonedx`, and installer opt-in `-Locked`.
- Migration from Gemma 5.x / Sigma 0.0.1 (`migration.py`): old `Gemma` settings copied without overwriting current ones, old call counter copied, old memory index column migrated (unknown format copied first), old note tags and graph blocks converted with `.bak` copies.
- Hardened sensitive-data filter: fullwidth forms, invisible characters, Cyrillic homoglyphs and English cues (`my password`, `my address`...).
- `--sans-reseau` (or `SIGMA_SANS_RESEAU=1`): blocks all external connections, including child processes; local addresses stay allowed. Online routing and web search fall back to local.
- Theme setting in Settings → System: System (default), Light or Dark; changing it restarts Sigma.
- System prompts (local and online, French and English): Sigma now states its name explicitly and says it must never claim to be Gemma, Google or another model.
- Guided setup: the Privacy step now offers installing the small PII model (piily-small, about 107 MB) with the animated Google-style progress bar, progress in MB, cancellation on close and SHA-256 check (`installer_filtre.installer` takes `progres` and `arret`).
- Model download on demand in the guided setup: Sigma bundles no AI model. The user chooses the model, then clicks "Install this model"; the file is downloaded and checked (SHA-256). The download uses a new Google-style animated bar (`barre_telechargement.py`): rounded card, four-color spinner, gradient bar with moving highlight and percentage.
- Ergonomics: shortcuts `Ctrl+.` (stop) and `Ctrl+Shift+R` (try again), buttons "Copy the answer" and "Try again" with tooltips, clear translated message with a download link when no local model is installed.

### Changed

- Map requests with a polite prefix or a request verb are now detected: "Peux-tu me montrer une carte de Paris ?", "Génère une carte image de Paris", "Peux-tu générer ou afficher une carte de Paris ?", "Je voudrais voir la carte de Paris", "Donne-moi un plan de Paris". These show the map block instead of a text answer from the model.
- Online fallback when the primary NVIDIA model (Nemotron Ultra 550B) is degraded or unavailable: Sigma now switches to the generalist model on any refusal or HTTP 400/404 (not only 404) when no text was received yet, keeps that fallback for the session, and still retries local as a last resort.
- The installer no longer downloads a local model. It installs llama.cpp only; at first launch Sigma asks which model the user wants and downloads it. `-Model` still downloads a chosen model during installation.

- Lighter `Sigma.exe` and faster start (about 270 MB to 98 MB): the map block uses a lightweight static image instead of QtWebEngine. `carte_statique.py` looks up the place on OpenStreetMap Nominatim, downloads Esri tiles and assembles them into a native PNG card (`bloc_carte.py`) with markers, an itinerary line and a Plan/Satellite switch; a click opens Google Maps in the browser. No web engine is bundled. `build_exe.ps1` excludes QtWebEngine and the other unused PySide6 modules, and `build_hooks\` keeps only the English and French Qt translations. The unused Leaflet files are removed from `assets/`.
- Cleaner design: Segoe UI everywhere (Google Sans is no longer loaded; `fonts/GoogleSans*.ttf` are now unused), one soft-blue accent (`#3a6fd8`), near-white page, white cards with a thin border, outline buttons with one filled primary, visible keyboard focus rings, tooltips, accessible names, uniform quick-action chips and a Réglages sidebar with simple line icons (`icones.py`). Light and dark themes share the same palette map. Behaviour is unchanged.
- Tests: `TestDesign` and `TestThemesEnFenetre` (font, contrast, single accent, chip sizes, sidebar, FR/EN × light/dark rendering). Two existing tests now release their map widgets explicitly to avoid a Qt crash in the full run; no test was removed or weakened.
- Default interface language is now English. French stays available in Réglages → Système and on the first guided setup page; an already saved choice is kept.
- README: the top of the file presents the two install ways, the standalone `Sigma.exe` executable or the command-line installer.

## [0.0.3] — 2026-12-19

### Added

- Local model without LM Studio: `installer.ps1` downloads llama.cpp (`llama-server.exe`, CPU
  build, pinned release `b13523`, SHA-256 verified) into `llama\` and the chosen GGUF model
  (SHA-256 verified) into `modeles\`.
- Model choice at install: the installer proposes `gemma-3-1b-it` Q4_K_M (about 800 MB,
  recommended), `Qwen3-1.7B` Q4_K_M (about 1.1 GB), `gemma-3-4b-it` Q4_K_M (about 2.5 GB) and
  `Qwen3-4B` Q4_K_M (about 2.5 GB). The default is the model already chosen, or
  `gemma-3-1b-it`. The choice is saved in `modeles\choisi.txt`. New installer option
  `-Model <number or name>` to choose without the prompt, and `-SkipModel` to skip the
  downloads.
- `serveur_local.py`: starts `llama-server.exe` at Sigma launch (in the background) and does
  not stop it when Sigma exits, so it stays ready for the next launch. If a local server
  already answers at `http://127.0.0.1:1234`, Sigma uses it and starts nothing.
  `python ia.py "question"` uses the same helper. The server alias is the GGUF file name.
  llama-server runs with a 4096-token context and the thinking mode off
  (`--reasoning-budget 0`), so Qwen3 models answer directly.

- Interface language setting: French (default) or English, in Réglages → Système and on the first guided setup page (stored in QSettings key `langue`). `langue.py` translates the main window, menus, dialogs, guided setup, status/error messages and model instructions (`config.systeme()`, `config.systeme_en_ligne()`, `config.actions()`). Changing the language restarts Sigma.
- Single-file executable for Windows: `build_exe.ps1` runs PyInstaller and writes `dist\Sigma.exe` (about 270 MB), with Python, PySide6 and the dependencies inside. Users do not need Python installed. `chemins.py` separates bundled resources (`_MEIPASS`) from writable data next to the exe (`Memoire\`, `modeles\`, `llama\`, `.env`, `mcp.json`, `skills\`, `modele_pii\`, logs). In frozen mode: calculations use `Sigma.exe --calcul-serveur` as a child process, launch-at-startup points to the exe, and automatic update installation is replaced by a message to download the new exe.
- Guided setup: new "Modèle" step, shown only when no local model is installed. It lists the four models (gemma-3-1b-it recommended), shows the installed state, downloads the chosen model with a progress bar and SHA-256 check, saves it in `modeles/choisi.txt`, and restarts Sigma's own llama-server when the model changes. Navigation is blocked during the download; closing the window cancels it. `modeles_locaux.py` holds the catalogue and the download.
- Release asset `Sigma.exe` attached to the GitHub release, with its SHA-256 and Ed25519 signature in the release notes (`Sigma.exe SHA256:` and `Sigma.exe SIGNATURE:` lines).
- English layout fixes: quick-action chips resize to their label ("Summarize" was clipped), the input placeholder is translated ("Ask Sigma"), and the quota button label no longer uses a raw `&`.
- Modern "Quota & statut NVIDIA" card (`DialogueStatut`): status pill (Accès OK / Indisponible / Vérification), API message, two gauge cards (requests left this minute with a progress bar, calls today with the unlimited daily cap), an alert banner when quota blocks, the online model names, and an Actualiser button. The old markdown summary in the bar is replaced by this card. Light and dark themes supported.

### Changed

- The installer no longer tells the user to start LM Studio. If llama.cpp or the model
  cannot be downloaded, the installation still completes and Sigma falls back to a local
  server already running at `http://127.0.0.1:1234`.
- The "local server does not answer" error message now mentions llama.cpp.
- `llama/` and `modeles/` are git-ignored.

### Limits

- Notes vector search still needs an embedding model served at `/v1/embeddings`; without
  it, notes search uses keywords.
- The auto-start of llama-server was tested with the CPU build. The alternative model
  downloads use the same verified mechanism; only `gemma-3-1b-it` was run in tests.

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
