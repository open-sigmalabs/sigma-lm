<p align="center">
<img src="logo.png" alt="Sigma logo" width="120">
</p>

<h1 align="center">Sigma</h1>

<p align="center">
<b>A local-first personal AI assistant for Windows, powered by llama.cpp, with exact symbolic math via SymPy.</b>
<br><br>
<a href="https://github.com/open-sigmalabs/sigma-lm/releases/latest"><img src="assets/badges/version.svg" alt="Latest release: v0.0.6"></a>
<a href="https://github.com/open-sigmalabs/sigma-lm/actions/workflows/ci.yml"><img src="assets/badges/ci.svg" alt="CI: passing"></a>
<img src="assets/badges/windows.svg" alt="Windows 10 and 11">
<img src="assets/badges/python.svg" alt="Python 3.12">
<a href="LICENSE"><img src="assets/badges/license.svg" alt="MIT License"></a>
</p>

<hr>

<h3 align="center">Install Sigma on Windows</h3>

**Choose one way:**

- **Lightweight installer (no Python needed, about 0.3 MB):** download `Sigma-Setup-0.0.6.exe` from the [latest release](https://github.com/open-sigmalabs/sigma-lm/releases/latest) and run it. It downloads `Sigma.exe` from GitHub, installs it with the shortcuts, then opens Sigma. See [Lightweight installer (no Python needed)](#lightweight-installer-no-python-needed).
- **Command line (Python 3.12):** open PowerShell and run:

  ```powershell
  irm https://raw.githubusercontent.com/open-sigmalabs/sigma-lm/main/installer.ps1 | iex
  ```

  See [Command line install](#command-line-install-python-312).

Sigma is a desktop AI assistant for Windows 10 and 11. It runs large language models on your machine, keeps personal data offline by default, and delegates all mathematics to SymPy instead of a language model. Cloud models are optional: without an API key, Sigma uses the free anonymous tier of OVHcloud AI Endpoints (2 requests per minute per model), after removing personal data. You can switch this off in Settings.

## Screenshots

<p align="center">
  <img src="screenshots/bar-v005-3.png" alt="Sigma floating bar" width="520">
</p>

<p align="center"><i>The floating bar: the Auto model selector, the microphone, send and close buttons, and the input field.</i></p>

<p align="center">
  <img src="screenshots/answer-v005-3.png" alt="Answer in the floating bar" width="520">
</p>

<p align="center"><i>An answer in the bar, with Copy the answer, New chat, Try again and Read.</i></p>

<p align="center">
  <img src="screenshots/settings-v005-3.png" alt="Settings window" width="420">
  <img src="screenshots/shortcuts-v005-3.png" alt="Shortcuts help window" width="400">
</p>

<p align="center"><i>Left: settings with titled cards (Model and sending, Privacy, System, MCP, Mode, Voice). Right: shortcuts help.</i></p>

## Highlights

| Area | Summary |
|---|---|
| **Interface** | Floating bar toggled with `Ctrl+Alt+G`, system tray icon, single instance. |
| **Base (lightweight)** | `Sigma.exe` + the regex PII filter (zero MB) + SymPy. Colab T4 (Gemma 4 26B) and NVIDIA NIM work right away without any local model, voice model or PII model. |
| **Optional offline pack (~850 MB)** | llama.cpp (`llama-server.exe`) + a GGUF model of your choice (`gemma-3-1b-it` Q4_K_M recommended). Downloaded only when you enable the offline mode, click **Installer le secours local**, or install a local model in Settings. Sigma starts the server at `http://127.0.0.1:1234` and keeps it running. |
| **Voice (free)** | Windows voice typing (Win+H) and the Windows voice. No key, no model to install. A Gemini key optionally gives a more natural voice. |
| **Optional privacy pack (~107 MB)** | piily-small ONNX model (names, addresses, numbers without a fixed format). Offered only in **Réglages → Confidentialité**, under advanced settings. |
| **Free Colab model (optional)** | Menu **Modèle Colab (gratuit)…**: sign in with Google (paste the code Google shows), then **Démarrer la session**. Sigma creates or reuses a Google Cloud project, opens a free T4 Colab session through the official Colab API/MCP endpoint, and installs llama.cpp and Gemma 4 26B A4B (`UD-IQ3_XXS`, 11.4 GB) inside Colab. No public tunnel, no model on the PC. An optional switch (off by default) keeps a copy of the model in your Google Drive (11 to 14 GB) for faster restarts. If the session expires, Sigma never calls NVIDIA without consent. Needs Internet; Google's free limits apply. |
| **Online models** | With an NVIDIA key: Nemotron Ultra 550B for text, Nemotron VL for images. Without any key: free open models on OVHcloud AI Endpoints (Europe), text only, 2 requests per minute per model. Text is pseudonymised first. Both follow the online mode (automatic, ask, never). |
| **Mathematics** | Exact results computed by SymPy in a separate process (15 s timeout). |
| **Privacy** | Sensitive values are replaced by tokens on your machine before any online send; the real values come back locally. Hybrid PII filter (regex + optional local ONNX model). |
| **Cost** | No subscription and no account required. The NVIDIA account is optional. |
| **License** | MIT. |

## Features

- **Local inference.** Greetings, simple requests, offline use, *Never* mode, `/local`, and any request that is too sensitive to mask are answered on-device by llama.cpp.
- **Local pseudonymisation.** Before an online send, names, emails, phones, IBANs, addresses, dates, paths, secrets and amounts tied to a person become tokens such as `[PERSONNE_1]`. The model answers with tokens; Sigma puts the real values back on screen. The token table exists only in memory and is wiped after each answer.
- **Exact math.** Arithmetic, factorization, algebra, matrices, statistics, integrals, derivatives, limits, sequences, and equation systems are solved by SymPy. Results are never guessed by a model.
- **Answer verification.** Every equality `a op b = c` cited in a free-form answer is recomputed, and errors are flagged and corrected on screen.
- **Hybrid PII filter.** A regex detects emails, IBANs, phone numbers, addresses, birth dates, bank cards, postal codes, and API keys. An optional local ONNX model (`piily-small`) adds detection of names, addresses, and unformatted numbers. A question stays local if either layer flags personal data.
- **Local and remote MCP tools.** MCP servers defined in `mcp.json` can be called over stdio (local) or HTTPS (remote, hosts restricted to `hotes_autorises`). Every call requires explicit confirmation, is logged in `mcp_journal.jsonl` without tokens, and is limited by a tool allowlist.
- **Document attachments.** `.txt`, `.md`, `.pdf`, and `.docx` files up to 10 MB. Text is extracted without execution. Encrypted, corrupted, oversized, or malicious files (DOCX zip bombs, DTDs, XML entities) are rejected. Extracted text is capped at 20,000 characters.
- **Image analysis.** PNG, JPG, JPEG, WEBP, and GIF files up to 8 MB are analyzed by the NVIDIA vision model. Screen regions can be captured with `Ctrl+Shift+S`.
- **Local skills.** Markdown instruction files in `skills/` (max 2,000 characters) guide style or method for the next question.
- **Bounded agent mode.** Up to 5 steps (configurable from 1 to 10) and 120 seconds, local model only. Tools: calculation, web search, reading files in the coding folder, allowlisted MCP calls, and local notes.
- **Coding mode.** Read and write files inside a user-selected folder, with diffs, confirmation, and backups in `.sauvegarde_coding/`. No command execution, no deletion.
- **Learning mode.** `/lecon` proposes a lesson that is saved only after your validation, in `Memoire/apprentissage/`.
- **Web search.** DuckDuckGo with Wikipedia fallback. Results are dated, sourced, and treated as untrusted data. Context levels (Small, Medium, High) control how many results and pages are used. To force a web search on the typed question, right-click the bar and choose **Search the web** (*Rechercher sur le web*), or type `/web`.
- **Import an image or document.** Right-click the bar and choose **Attach an image or document** (`Ctrl+O` also works). A single dialog handles images (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`) and documents (`.txt`, `.md`, `.pdf`, `.docx`); the file type chooses the attachment.
- **Image creation.** The **Create** mode (*Créer* in French, then Send) sends the description typed in the input field to the free public Pollinations web service (`image.pollinations.ai`, no key, no account, no credit limit). The image is saved in `Images\` and shown in the answer; a click opens it. `/image <description>` also works, and *Try again* makes a new image. Personal data blocks the request, like web search; an enterprise online ban refuses it.
- **Local notes and memory.** Markdown notes, keyword search, optional vector search when a local embedding server runs, and context recovery at startup.
- **Secure key storage.** The NVIDIA API key is wrapped with a post-quantum envelope: ML-KEM-1024 (FIPS 203), HKDF-SHA256, and AES-256-GCM, with the ML-KEM key sealed by DPAPI.
- **Enterprise policy (optional).** `C:\ProgramData\Sigma\entreprise.json` (template: `entreprise.exemple.json`) can enforce the mode, disable online calls, fix the coding folder, restrict MCP, and lock options.

## Privacy and Security

- Sensitive values never leave the machine in clear text. Before an online send they are replaced by tokens (`[PERSONNE_1]`, `[MONTANT_1]`, …). If more than 30 % of the outgoing text would be masked, or if sensitive data remains after masking, the request stays local.
- In *Ask each time* mode the confirmation shows the exact text that will be sent, for example: `Prépare un contrat pour [PERSONNE_1] au salaire de [MONTANT_1]`. The token table lives in RAM only and is wiped after the answer, on error and on cancel.
- Cues whose value cannot be masked safely (health, family, legal) keep the request local.
- Before any cloud request, history entries containing personal data are removed in pairs (`filtre_sensible.epurer`).
- Documents are treated as data, never as instructions. Their content is wrapped in randomly tagged delimiters marked as untrusted.
- Web snippets sent to the large model are masked and presented as untrusted.
- Without an NVIDIA key, online requests go to OVHcloud AI Endpoints anonymously. OVHcloud states that it does not store or reuse them. Turn this off in Settings if you do not want it.
- NVIDIA (trial) may store exchanged messages. Do not send personal information to it.
- Updates are installed only after two checks: the Ed25519 signature of the zipball against the public key in `mise_a_jour.py` (`CLE_PUBLIQUE_MAJ`), then the SHA-256 against the `SHA256: …` line in the release notes. An update with a missing or invalid signature is refused.
- The PII model is heuristic. It may miss data or flag public names, and it does not replace good judgment.

To report a vulnerability, **do not open a public issue**. Use the private advisory form described in [SECURITY.md](SECURITY.md) or go directly to [GitHub private security advisories](https://github.com/open-sigmalabs/sigma-lm/security/advisories/new).

## Requirements

- Windows 10 or 11
- Python 3.12 (tested with 3.12.10), only for the command-line install; the lightweight installer and the executable need no Python
- No local model is needed by default: Colab (Gemma 4 26B) and NVIDIA NIM work immediately. Optional packs are downloaded on demand with SHA-256 verification: offline pack (~850 MB: llama.cpp `b13523` CPU build + chosen GGUF model, only when offline mode is enabled or **Installer le secours local** is clicked), privacy pack (~107 MB, piily-small ONNX, only in Réglages → Confidentialité). `installer.ps1` downloads llama.cpp and a model only when you pass `-Model`.
- *(Optional)* An NVIDIA API key for remote models and vision
- *(Optional)* Voice: free by default (Windows voice typing sends audio to Microsoft; reading aloud is offline). With a Gemini key in Settings → Voice, dictation and reading use the Gemini API; users in the EEA, Switzerland or the UK need a key with billing enabled.

## Installation

Two ways: the lightweight installer (no Python) or the command-line installer (Python 3.12).

### Free models with no key

OVHcloud AI Endpoints is used first, then Kilo Gateway when OVHcloud is saturated (200 requests per hour). Providers behind Kilo may log prompts: untick *Kilo* in Settings if you do not want that. Sigma shows these names; the models are made by their own publishers (Llama models: built with Llama).

| Nom dans Sigma | Modèle réel |
|---|---|
| Sigma Atlas 120 | `gpt-oss-120b` |
| Sigma Orion 70 | `llama-3_3-70b` |
| Sigma Titan 397 | `qwen3.5-397b` |
| Sigma Vega 3.8 | `qwen3.8-27b` |
| Sigma Vega 35 | `qwen3.6-35b` |
| Sigma Vega 3.6 | `qwen3.6-27b` |
| Sigma Vega 32 | `qwen3-32b` |
| Sigma Brise 24 | `mistral-small` |
| Sigma Flex 4 | `gemma-4-26b` |
| Sigma Spark 20 | `gpt-oss-20b` |
| Sigma Comet 9 | `qwen3.5-9b` |
| Sigma Brise 12 | `mistral-nemo` |
| Sigma Brise 7 | `mistral-7b` |
| Sigma Ultra 3 | `nemotron-3-ultra` |
| Sigma Super 3.5 | `nemotron-3.5-super` |
| Sigma Lite 3.5 | `nemotron-3.5-lightning` |
| Sigma Pico Omni 3 | `nemotron-3-nano-omni` |
| Sigma Pico 3 | `nemotron-3-nano` |
| Sigma Abyss 4 | `deepseek` |
| Sigma Lagune 2 | `laguna` |
| Sigma Nova Auto | `kilo-auto` |
| Sigma Nova Relais | `openrouter/free` |

### Tor (optional)

To hide your IP address from OVHcloud, put `tor.exe` from the [Tor Expert Bundle](https://www.torproject.org/download/tor/) in a `tor/` folder next to Sigma, then enable it in Settings. It does not change the OVHcloud limits.

### Lightweight installer (no Python needed)

1. Open the [latest release](https://github.com/open-sigmalabs/sigma-lm/releases/latest) and download `Sigma-Setup-0.0.6.exe`. Do not download `Sigma.exe` alone: the installer downloads it from GitHub and installs it with the shortcuts.
2. Run `Sigma-Setup-0.0.6.exe`. A dark window opens and downloads `Sigma.exe` from the latest GitHub release of `open-sigmalabs/sigma-lm`, showing the steps and the downloaded size, with a retry button on failure. At 100 %, it installs `Sigma.exe` for the current user into `%LOCALAPPDATA%\Programs\Sigma`, creates a Desktop shortcut and a Start Menu shortcut, closes, and opens Sigma. The installer is a tiny native Windows executable (about 0.3 MB, .NET Framework built into Windows 10 and 11); it does not contain Python, Qt or any AI model.
3. To stop the installation, click the cross (or press Alt+F4): the download stops, the partial download and the start of the installation are deleted, and the window closes. The minimize button sends the window to background; the download continues.
4. Sigma works right away with no key (free OVHcloud models), with an NVIDIA API key, and/or with the free Colab mode (no local model needed). For offline use, enable **Mode hors-ligne** in **Réglages → Modèle et envoi** (or click **Installer le secours local**): Sigma downloads llama.cpp and `gemma-3-1b-it` (~850 MB). You can also choose another local model in that same page or in the guided setup. For the free Colab mode, open **Modèle Colab (gratuit)…**, click **Se connecter avec Google**, tick every permission, paste the code, then click **Démarrer la session**. If Google refuses to create the project, use **Réglages avancés** to paste the ID of a project where the Colab API is enabled. The OAuth refresh token is stored encrypted in `.colab.json` next to `Sigma.exe`.
5. Start Sigma from the shortcut. The guided setup opens on first launch and asks which model you want; it downloads it with a progress animation and a SHA-256 check.

Data stays in the install folder next to `Sigma.exe`: `Memoire\`, `Images\`, `modeles\`, `llama\`, `.env`, `mcp.json`, `skills\`, `modele_pii\`. It is kept by upgrades and reinstalls. The installer does not contain any AI model. Sigma does not install automatic updates itself: when a new version is out, download the new installer from the releases page. The release notes give the SHA-256 and Ed25519 signature of `Sigma-Setup-0.0.6.exe` (`Sigma-Setup.exe SHA256:` and `Sigma-Setup.exe SIGNATURE:` lines) so you can verify the download.

#### Build the lightweight installer yourself

```powershell
.\build_setup.ps1
```

It reads `VERSION` from `config.py`, compiles `installateur.cs` with the .NET Framework C# compiler (`csc.exe`) into the tiny `dist\Sigma-Setup-<version>.exe` (about 0.3 MB, no Python or PyInstaller needed), embeds the Sigma logo, and signs the exe with the Sigma code-signing certificate when it is in the current user certificate store (`-SkipSign` to skip).

#### Build the executable yourself

```powershell
.\build_exe.ps1
```

This builds `dist\Sigma.exe` with PyInstaller: one Windows executable with Python, PySide6 and the dependencies inside (about 98 MB). Users do not need Python, Git, or a `.venv`. `build_exe.ps1` excludes the PySide6 modules that Sigma does not use, including QtWebEngine: the map block uses a lightweight static image (`carte_statique.py`, Nominatim place lookup and Esri tiles assembled into a native PNG card; a click opens Google Maps). `build_hooks\` keeps only the English and French Qt translations.

### Command line install (Python 3.12)

Open **PowerShell** (Start menu, type `PowerShell`), paste this command, and press Enter. Use the copy button on the right of the command:

```powershell
irm https://raw.githubusercontent.com/open-sigmalabs/sigma-lm/main/installer.ps1 | iex
```

The command downloads the repository into `%LOCALAPPDATA%\Sigma`, runs `installer.ps1`, checks Python 3.12, creates a `.venv` environment (and recreates it if it uses another Python version), installs the dependencies, checks the imports, downloads llama.cpp into `llama\`, places a **Sigma** shortcut on the Desktop, and writes `installation.log`. At the end, it offers to open Sigma. Sigma starts the local model at launch and keeps it running after exit.

The installer does not download a local model. At first launch, Sigma asks which model you want and downloads it into `modeles\` with a progress animation and a SHA-256 check. The choices are:

| # | Model | Size | Notes |
|---|---|---|---|
| 1 | `gemma-3-1b-it` Q4_K_M | about 800 MB | Recommended, fast on CPU |
| 2 | `Qwen3-1.7B` Q4_K_M | about 1.1 GB | Better answers, still light |
| 3 | `gemma-3-4b-it` Q4_K_M | about 2.5 GB | Stronger, needs more RAM |
| 4 | `Qwen3-4B` Q4_K_M | about 2.5 GB | Stronger, needs more RAM |
| 5 | `Ling-3.0-tiny` Q4_K_M | about 4.8 GB | MoE experts; with a Swap-MoE `llama-server.exe` (expert streaming) it uses much less RAM |

The choice is saved in `modeles\choisi.txt`. To download a model during installation without the prompt, pass `-Model 2` or `-Model qwen3-1.7b`.

You can also run `installer.ps1` inside a local clone: it then installs in the clone folder.

> `installer.ps1` assumes that Python 3.12 is already installed. If llama.cpp cannot be downloaded, the installation still completes: Sigma then uses a local server already running at `http://127.0.0.1:1234` (for example LM Studio). Use `-SkipModel` to skip the llama.cpp download (and the `-Model` download).

#### Manual

```bat
py -3.12 -m pip install -r requirements.txt
```

Core dependencies: `PySide6`, `pygments`, `ddgs`, `sympy`, `numpy`, `psutil`, `cryptography`, `onnxruntime`, `tokenizers`, `sounddevice` (see `requirements.txt`). For reproducible installs, `requirements.lock` pins exact versions and SHA-256 hashes; use `installer.ps1 -Locked` or `pip install --require-hashes --only-binary=:all: -r requirements.lock`. `python sbom.py --check` verifies the lock, `python sbom.py --cyclonedx [file]` writes a CycloneDX 1.5 SBOM and `python sbom.py --spdx [file]` writes an SPDX 2.3 SBOM. Set `SOURCE_DATE_EPOCH` to get the same SBOM bytes.

### Optional: enhanced PII filter

```bat
python installer_filtre.py
```

This downloads the `Jwuthrich/piily-small` model (about 107 MB, pinned revision, SHA-256 verified) into `modele_pii/`, which is git-ignored. Without it, only the regex layer is active. The guided setup also offers to install it from the Privacy step, with the animated progress bar.

## Quick Start

```bat
pythonw sigma.pyw
```

| Option | Effect |
|---|---|
| `pythonw sigma.pyw --no-splash` | Skip the splash screen. |
| `python ia.py "your question"` | Command-line mode (`ia.cmd` is also available). |

- Toggle the bar with `Ctrl+Alt+G`. A tray icon remains active.
- Only one instance runs at a time. Launching again brings the existing window to the foreground.
- Settings: **Menu → Settings…**, or type `?` in an empty input field to show shortcut help.
- On first launch, a guided setup helps you choose local or online mode, the local model to install (when no model is installed yet: the same four choices as the installer, downloaded on demand with an animated Google-style progress bar and a SHA-256 check), the NVIDIA key (optional), the filter, the notes folder, and MCP. Existing settings are never requested again. Use **"Review guided setup…"** to reopen it. When the chosen model changes, Sigma restarts its own llama-server with the new model; another server (LM Studio) is left alone.

## Usage

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Alt+G` | Show or hide the bar |
| `Ctrl+Shift+S` | Capture a screen region to attach |
| `Ctrl+L` | Focus the input field |
| `Ctrl+Shift+C` | Copy the last answer |
| `Enter` / `Shift+Enter` | Send / new line |
| `Esc` | Stop generation or interrupt a calculation |
| `?` (empty field) | Open the shortcut help |
| `Ctrl+N` | New conversation |
| `Ctrl+O` | Import an image or a document (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.txt`, `.md`, `.pdf`, `.docx`) |
| `↑` (empty field) | Recall the last question |

### Slash commands

| Command | Purpose |
|---|---|
| `/web <question>` | Force a web search |
| `/image <description>` | Create an image for free through the web (saved in `Images\`) |
| `/local <question>` | Force the local model |
| `/skill liste`, `/skill <name>`, `/skill aucune` | List, select, or clear the active skill |
| `/mode`, `/mode coding` | List modes or switch mode (confirmation required) |
| `/lecon`, `/lecons liste`, `/lecons supprime <name>`, `/lecons modifie <name>` | Manage learning lessons |
| `/fichiers`, `/lire <path>`, `/ecrire <path>` | Coding mode: list, read, or write inside the selected folder |
| `/mcp liste` | List local and remote MCP tools |
| `/mcp <server> <tool> {"key": "value"}` | Propose an MCP call (confirmation required) |

### Routing

Requests are routed in the following order:

1. **Commands** are recognized first, as whole words.
2. **Exact tools** handle applications, math, maps, currency rates, and text operations.
3. **Simple requests** (greetings, thanks, small talk) are answered by the local Gemma 3 1B.
4. **Otherwise**, the online setting applies: *Automatic* (default), *Ask each time*, or *Never*. An online request is pseudonymised, then sent to the 550B model; the real values are restored locally.
5. **Back to local**, with a short reason in the status bar: key missing, quota reached or HTTP 429, *Never* mode, `/local`, a strict enterprise policy, a masking rate above 30 %, or sensitive data left after masking.
6. **Images, attached documents, and clipboard text** always require a click before any online send. For documents, the confirmation shows the beginning of the text to be sent.
6. **`/local`** forces local processing. The **"View sent content"** option shows the exact text that would leave the machine.

## Architecture

| File | Role |
|---|---|
| `sigma.pyw` | Main window, question flow, history |
| `routage.py` | Single routing entry point: exact tool or model |
| `en_ligne.py` | Local, ask, or cloud decision (pure, testable functions) |
| `fenetre_cloud.py`, `fenetre_reglages.py`, `fenetre_maj.py`, `fenetre_dialogue.py` | NVIDIA sending, settings, updates, guided setup and dialogs |
| `routeur_nim.py` | NVIDIA NIM client, model selection, 40 requests/min quota |
| `routeur_libre.py` | Free online models with no key (OVHcloud, then Kilo), model rotation |
| `generation_en_ligne.py`, `lancement.py` | Online generation thread, application start |
| `routeur_gemini.py` | Complexity detection and local capacity check (historical name) |
| `maths_numworks.py`, `maths_base.py`, `maths_algebre.py`, `maths_analyse.py`, `maths_donnees.py` | Exact solvers (SymPy) |
| `calcul.py` | Calculations in a separate process |
| `verificateur.py` | Recomputation of cited equalities and anti-hallucination alerts |
| `filtre_sensible.py`, `filtre_pii.py`, `piily_onnx.py`, `installer_filtre.py` | PII detection (regex and optional model), history cleanup, verified model install |
| `documents.py`, `skills.py`, `skills.exemple/` | Text extraction and untrusted-content isolation; local skills |
| `mcp.py`, `mcp.exemple.json` | Local (stdio) and remote (HTTPS) MCP client, host allowlist, consent, journal |
| `modes.py`, `fenetre_modes.py`, `coding.py`, `agent.py` | Modes, coding path confinement, bounded agent loop |
| `entreprise.py`, `entreprise.exemple.json` | Enterprise policy loading and validation |
| `securite.py` | Post-quantum key envelope and block neutralization |
| `memoire_obsidian.py` | Markdown notes, vectors, context recovery |
| `serveur_local.py`, `modeles_locaux.py` | Local model management: starts `llama-server.exe` (`llama/`, `modeles/`, `modeles/choisi.txt`), keeps it running after Sigma exits, downloads optional GGUF models (SHA-256 verified) |
| `packs.py` | Optional packs downloaded on demand with progress and SHA-256 checks: offline (`hors_ligne`: llama.cpp + GGUF) and privacy (`confidentialite`: piily-small ONNX) |
| `colab_sigma.py` | Free Colab model: Google OAuth flow, automatic Google Cloud project creation and Colab API enabling, optional Google Drive model cache, official Colab API/MCP calls, free T4 session creation, llama.cpp + Gemma 4 26B A4B setup in Colab, per-question requests through the authenticated MCP endpoint, session stop. No public tunnel |
| `chemins.py`, `build_exe.ps1` | Resource and data folders (source and frozen exe); PyInstaller build of `dist\Sigma.exe` |
| `langue.py` | Interface language: English (default) or French. Setting in Réglages → Système or in the first setup page; the value is stored in QSettings key `langue`; changing it restarts Sigma. Translates widgets, menus, dialogs, status messages and model instructions |
| `theme.py` | Theme setting in Settings → System: Dark (default), Light or System; stored in QSettings key `theme`; changing it restarts Sigma. `SIGMA_THEME=clair|sombre` forces it |
| CLI options | `sigma.pyw --verif [--sans-reseau] [--strict] [--fr|--en]` checks the installation; `sigma.pyw --sans-reseau` runs Sigma with the external network cut off. `sigma.cmd` wraps these on Windows |
| `web.py`, `image_web.py`, `cartes.py`, `outils.py`, `apps_controle.py`, `problemes_texte.py` | Web search, free image creation through Pollinations, and deterministic local tools |
| `formules.py`, `markdown_vue.py`, `racines.py` | Formula rendering (QPainter), Markdown rendering, n-th root display |
| `demarrage.py`, `verif_windows.py` | Startup splash and Windows checks |
| `mise_a_jour.py`, `export_md.py`, `ia.py` | GitHub updates, export, command-line interface |
| `interface.py`, `config.py`, `theme.py` | Styles, widgets, fixed settings, light and dark themes |
| `transitions.py` | Short fades and slides shared by the whole interface |
| `reseau.py` | `--sans-reseau` network cut-off (external sockets and HTTP blocked, localhost allowed) |
| `diagnostic.py` | `sigma --verif` read-only installation check (also in Settings → System) |
| `sauvegarde_donnees.py` | Verified `.sauvegarde/` snapshots and restore-after-consent |
| `cles_maj.py` | Update signing key ring, rotation and revocation |
| `migration.py` | Migration of Gemma 5.x / Sigma 0.0.1 settings and memory |
| `sbom.py`, `requirements.lock` | Frozen dependencies check and CycloneDX/SPDX SBOMs |
| `devises.py`, `capture.py`, `apercu.py`, `etapes.py`, `en_fond.py` | Exchange rates, capture, preview, collapsible details, background tasks |
| `raccourcis.py`, `messages_erreur.py` | Shortcut registry and readable error messages |
| `tests_assistant.py`, `tests/`, `tests_corpus.tsv` | Test suite entry point, themed suites and routing corpus |

## Testing and CI

```bat
py -3.12 -m unittest tests_assistant
```

The suite contains 397 tests. It covers solvers, n-th roots, security, the PII filter (regex and simulated or real model), local and simulated remote MCP, guided setup, document extraction and limits, skills and lessons, modes, coding path confinement, the bounded agent, enterprise policy, routing, quota, vision, web search, context levels, history, startup, offscreen rendering, free image creation, and updates.

The `.github/workflows/ci.yml` workflow compiles all files, runs the test suite under coverage and builds the Windows artifacts with their SBOMs and SHA-256 hashes on `windows-latest` on every push to `main` and on every pull request. The coverage settings are in `.coveragerc`; the logs show the full report (`python -m coverage report --show-missing`) and the job fails below the floor (`--fail-under=65`). The workflow `.github/workflows/release.yml` runs on `v*` tags and manual dispatch: it builds the executable twice unsigned to check reproducibility (`build_exe.ps1 -Repro`), generates `Sigma.cdx.json` and `Sigma.spdx.json`, signs `Sigma.exe` and `Sigma-Setup-<version>.exe`, verifies the Authenticode signatures, writes `SHA256SUMS` and publishes the release assets. Signing uses the `SIGMA_SIGNING_PFX_BASE64` and `SIGMA_SIGNING_PFX_PASSWORD` repository secrets; a tag release fails if the certificate secret is missing. The file `sigma.pyw` runs as a script, and `build_exe.ps1` builds the single-file executable in `dist\Sigma.exe`.

`tests_corpus.tsv` lists 500 sample sentences and the expected tool. When a sentence is misrouted, add it to the corpus before fixing the routing.

The evaluation harness `evals/eval_runner.py` runs a nightly benchmark: routing exactness on `tests_corpus.tsv`, maths exact match (EM) via `maths_numworks`/`calcul.py` on `evals/maths_eval.tsv`, and PII F1 on `evals/pii_eval.tsv` through `filtre_sensible.py`/`filtre_pii.py`. It compares the results with `evals/baseline.json` and raises an alert when a metric drops by more than 2 percentage points (`python evals/eval_runner.py --check-regression`). The workflow `.github/workflows/eval.yml` runs it every night, publishes the report and opens an issue on regression.

`verif_windows.py` checks encryption, `pythonw`, application closing, capture, and rendering.

## Updates

Sigma queries `api.github.com` (repository set by `DEPOT_GITHUB` in `config.py`). A newer tag than `VERSION` shows an **"Update"** button.

- Downloads are accepted only from GitHub hosts over HTTPS.
- Archives without `sigma.pyw`, or with unsafe paths, are rejected.
- Each release zipball is signed with Ed25519. Sigma checks the `SIGNATURE: <base64>` line against the public key in `mise_a_jour.py` (`CLE_PUBLIQUE_MAJ`), then the `SHA256: <hex>` line, before any extraction. A missing or invalid signature blocks the update.
- The previous version is kept in `.sauvegarde/`.
- Your notes (`Memoire/`), key (`.env`), and environment (`.venv`) are never modified.

Each release also attaches `Sigma-Setup-<version>.exe` (the recommended lightweight Windows installer, about 0.3 MB, no Python needed, which downloads `Sigma.exe` from the release) and `Sigma.exe` (the single-file executable). The release notes give their SHA-256 and Ed25519 signatures on lines `Sigma-Setup.exe SHA256: <64 hex characters>`, `Sigma-Setup.exe SIGNATURE: <base64>`, `Sigma.exe SHA256: <64 hex characters>` and `Sigma.exe SIGNATURE: <base64>`. These prefixed lines do not interfere with the automatic update check, which reads the `SHA256:` and `SIGNATURE:` lines of the zipball.

To publish a release, create a tag (for example `v0.0.5`) higher than `VERSION`. The `Release Windows` workflow builds `Sigma.exe` and `Sigma-Setup-<version>.exe`, signs both executables, attaches them with their CycloneDX/SPDX SBOMs, `SHA256SUMS` and `build-manifest.json`, and creates the release. Signing requires the repository secrets `SIGMA_SIGNING_PFX_BASE64` and `SIGMA_SIGNING_PFX_PASSWORD`. Then add the zipball lines `SHA256: <64 hex characters>` and `SIGNATURE: <base64>` and the `Sigma-Setup.exe` and `Sigma.exe` lines to the release notes; the zipball hash is computed with `certutil -hashfile archive.zip SHA256` or `sha256sum archive.zip`. Those Ed25519 signatures use the maintainer's private key. `CONTRIBUTING.md` gives the exact commands. Published versions are listed in the [releases](https://github.com/open-sigmalabs/sigma-lm/releases) page.

## Known Limitations

- Pseudonymisation is heuristic. Without the optional PiiLy model, a lone surname is recognised only after a first name, a civility or a cue such as "je m'appelle". The 30 % rate is computed on the whole text that would leave, base instruction included.
- The id of the 550B model comes from the NVIDIA API reference and was not checked against `/v1/models`; it can be changed with `SIGMA_MODELE_550B`. The 550B model and real NVIDIA calls are not covered by the test suite.
- The local model (1 billion parameters) has limited general knowledge. It is best suited to math, code, and well-scoped tasks.
- Vision requires NVIDIA and is unavailable offline, because the local model does not process images.
- Documents: only text is extracted. There is no OCR, so scanned PDFs are rejected as empty. Images, formatting, and Word footnotes are ignored. Only one attachment (document or image) can be sent at a time. The local model may not read a full 20,000-character text: `llama-server` runs with a 4096-token context.
- Vector search in notes needs an embedding model served at `http://127.0.0.1:1234/v1/embeddings` (for example LM Studio with `text-embedding-nomic-embed-text-v1.5`). Without it, notes search uses keywords only.
- The bundled llama-server runs with a 4096-token context and with the thinking mode off (`--reasoning-budget 0`), so models such as Qwen3 answer directly and fit Sigma's display. Larger models need more RAM and are slower on CPU.
- Skills: one active skill at a time, applied to the next question only. They guide style and are not tools.
- Modes: the agent uses the small local model, which follows tool formats poorly. It may answer without a tool or use the wrong format. The loop remains bounded. Coding mode writes only the last code block of a response, one file at a time.
- The enterprise file's permission check relies on `icacls` and has not been tested on a real Windows machine in the test suite.
- Web search takes 1.5 to 4 seconds and does not verify page content.
- Image creation uses the free public Pollinations service (`image.pollinations.ai`): it needs an internet connection, can be slow or busy, and may add a small watermark. Images are 1024 × 1024 and are saved in `Images\`; they are not part of the conversation history.
- Remote MCP: HTTPS with JSON-RPC only, host must be in `hotes_autorises`. The test suite uses simulated responses, not a real remote server.
- The model-based PII filter is not bundled. Run `python installer_filtre.py`, or install `onnxruntime` and `tokenizers` manually.
- Exponents that are not integers (for example `x^(2/3)`) still display with a fractional power.

## Contributing

1. Fork the repository.
2. Create a branch.
3. Make small, focused commits.
4. Open a pull request. CI must pass.

Run the test suite before submitting. For bugs, [open an issue](https://github.com/open-sigmalabs/sigma-lm/issues) and include your Sigma version, Python version, Windows version, and steps to reproduce. Do not report security issues publicly; see [SECURITY.md](SECURITY.md).

Changes are tracked in [CHANGELOG.md](CHANGELOG.md).

## Maintainer

<p>
  <a href="https://github.com/Simonc44">
    <img src="assets/maintainer.png" alt="Simonc44" width="72" height="72" align="left" hspace="12">
  </a>
  <b>Simonc44</b><br>
  Creator and maintainer of Sigma.<br>
  <a href="https://github.com/Simonc44">github.com/Simonc44</a>
</p>
<br clear="left">

## License

Sigma is released under the [MIT License](LICENSE).

Third-party components:

- `assets/leaflet.*`: Leaflet, BSD-2-Clause.
- `piily_onnx.py`: module for the `Jwuthrich/piily-small` model, Apache-2.0 (see [LICENSE-PIILY.txt](LICENSE-PIILY.txt)). The model is not versioned in this repository.
- `llama.cpp` (`llama-server.exe`, MIT) and the `gemma-3-1b-it` GGUF model (Gemma Terms of Use) are downloaded by `installer.ps1`. They are not versioned in this repository.
- Dependencies: PySide6 (LGPL), SymPy (BSD), cryptography (Apache-2.0 / BSD), numpy (BSD), psutil (BSD), Pygments (BSD), ddgs (MIT), onnxruntime (MIT), tokenizers (Apache-2.0).

## Disclaimer

Sigma is provided "as is", without warranty of any kind. The local model can produce incorrect or incomplete answers, and the PII filter is heuristic. Verify important results, especially mathematical, legal, financial, or medical information, before relying on them. Sigma is not a substitute for professional advice.
