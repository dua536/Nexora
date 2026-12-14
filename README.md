<div align="center">

<img src="assets/images/logo.svg" alt="NEXORA logo" width="110">

# NEXORA

### Intelligent Automation Suite

**Automate. Organize. Optimize.**

*Stop doing repetitive file work by hand. Let NEXORA do it, safely, offline and with a one-click undo.*

<br>

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white)

![Tests](https://img.shields.io/badge/tests-150%2B-brightgreen)
![Offline](https://img.shields.io/badge/works-offline-8B5E3C)
![Undo](https://img.shields.io/badge/undo-supported-blue)
![Lint](https://img.shields.io/badge/lint-ruff-D7FF64)
![Status](https://img.shields.io/badge/status-active-success)

<br>

<img src="docs/screenshots/nexora-dashboard.png" alt="NEXORA dashboard" width="100%">

<br>

[**Quick Start**](#-quick-start) · [**Features**](#-features) · [**Safety**](#-safety-by-design) · [**AI Assistant**](#-ai-assistant-optional) · [**Architecture**](#-architecture) · [**Docs**](#-documentation)

</div>

---

## Why NEXORA?

Downloads folders turn into chaos. Files need renaming. Backups get forgotten. Doing this by hand wastes hours
every month, and most automation tools are either too technical or too risky.

NEXORA is built around three ideas:

| | |
|---|---|
| **Powerful** | Rules, folder watching, schedules, bulk renaming and backups in one app. |
| **Safe** | Preview before every change, no overwriting, no deleting, and undo for moves and renames. |
| **Private** | Runs entirely on your computer. No account, no cloud, no tracking. |

---

## At a Glance

| | | | |
|:---:|:---:|:---:|:---:|
| **11** | **150+** | **100%** | **0** |
| App pages | Automated tests | Works offline | Files overwritten or deleted |

---

## Features

### Automate
- **Rule Builder:** create "if this, then that" rules that match files by name, type or other conditions and then move, copy or rename them.
- **Folder Monitor:** watches folders in real time and applies your rules the moment new files arrive.
- **Scheduler:** run tasks daily, weekly or on custom intervals, so work happens while you do something else.

### Organize
- **File Organizer:** sorts files into categories by type, with a full preview before anything moves.
- **Bulk Renamer:** rename hundreds of files with patterns and review every new name before applying.

### Protect
- **Backup Manager:** create verified backups of your important folders.
- **Activity History:** a complete operation journal with one-click **undo** for moves and renames.

### Understand
- **Live Dashboard:** real statistics, activity chart, recent activity and system status, all from your own database.
- **AI Assistant (optional):** describe what you want in plain language and get a rule you can review and edit.

---

## Safety by Design

NEXORA is built so it cannot quietly damage your files.

| Protection | How it works |
|---|---|
| **Preview first** | Every file change is shown and confirmed before it runs. |
| **No overwriting** | Existing files are never replaced. |
| **No deleting** | NEXORA moves, copies and renames. It never deletes your files. |
| **Protected folders** | System folders cannot be touched. |
| **Path-traversal blocking** | Operations stay inside the folders you choose. |
| **Undo journal** | Every move and rename is recorded and reversible. |
| **Sandboxed AI** | The AI cannot run code, shell commands or access files. |
| **Secure key storage** | API keys live in the Windows Credential Manager, not in files. |

---

## How It Works

```mermaid
flowchart LR
    A[New file appears] --> B[Folder Monitor]
    B --> C{Rule matches?}
    C -- Yes --> D[Preview and safety checks]
    D --> E[Move / Copy / Rename]
    E --> F[(Logged in SQLite)]
    F --> G[Dashboard and Activity History]
    G -. one click .-> H[Undo]
    C -- No --> I[File left untouched]
```

---

## Screenshots

<details open>
<summary><b>Gallery</b> (click to collapse)</summary>

<br>

| | |
|:---:|:---:|
| <img src="docs/screenshots/automations.png" alt="Automations"><br>**Automations** | <img src="docs/screenshots/organizer.png" alt="File Organizer"><br>**File Organizer** |
| <img src="docs/screenshots/renamer.png" alt="Bulk Renamer"><br>**Bulk Renamer** | <img src="docs/screenshots/rules.png" alt="Rule Builder"><br>**Rule Builder** |
| <img src="docs/screenshots/monitor.png" alt="Folder Monitor"><br>**Folder Monitor** | <img src="docs/screenshots/scheduler.png" alt="Scheduler"><br>**Scheduler** |
| <img src="docs/screenshots/backup.png" alt="Backup Manager"><br>**Backup Manager** | <img src="docs/screenshots/history.png" alt="Activity History"><br>**Activity History** |
| <img src="docs/screenshots/ai.png" alt="AI Assistant"><br>**AI Assistant** | <img src="docs/screenshots/settings.png" alt="Settings"><br>**Settings** |

</details>

---

## Quick Start

### Requirements
- Windows 10 or 11 (macOS and Linux also work for development)
- **Python 3.12+** from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*)

### Install and run

```powershell
# 1. Get the code
git clone https://github.com/dua536/Nexora.git
cd Nexora

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch NEXORA
python main.py
```

> **macOS / Linux:** activate with `source .venv/bin/activate`.
> **PowerShell blocks activation?** Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first.

### Where your data is stored

Your database and logs are created automatically in `%APPDATA%\AutoPilotPro\`
(`~/.autopilot_pro/` on Linux and macOS). Set the `AUTOPILOT_DATA_DIR` environment variable to change it.

---

## AI Assistant (Optional)

NEXORA works fully without AI. To turn the assistant on, add a free [Groq](https://console.groq.com) API key.

**Option A: secure storage (recommended)**
Open *Settings → AI Assistant (Groq)*, paste your key and press **Save key**. It is stored in the Windows
Credential Manager through `keyring`. Press **Test connection** to verify it.

**Option B: `.env` file**

```powershell
copy .env.example .env
```

```env
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

The key in secure storage wins if both exist. **Never commit your `.env` file.**

### Privacy and safety of the AI

- Only the sentence you type is sent to Groq. **File names and file contents are never sent.**
- The answer is parsed as data and validated with Pydantic.
- You **review and edit** the generated rule before it is saved.
- Answers containing keys like `command`, `script` or `shell` are rejected.

---

## Architecture

```text
┌──────────────────────────────────────────────────────────┐
│  app/ui          PySide6 pages and widgets               │
├──────────────────────────────────────────────────────────┤
│  app/services    organizer · renamer · monitor ·         │
│  app/core        scheduler · backup · rule engine        │
│                  (Qt-free, fully unit tested)            │
├──────────────────────────────────────────────────────────┤
│  app/database    SQLAlchemy + SQLite                     │
│  app/ai          Groq client · key store · parser        │
└──────────────────────────────────────────────────────────┘
```

```text
Nexora/
├── main.py              # Entry point
├── app/
│   ├── ui/              # Pages and widgets
│   ├── services/        # File organizer, renamer, monitor, scheduler, backup
│   ├── core/            # Rule engine and validation
│   ├── database/        # Models and repositories
│   ├── ai/              # Groq client, key storage, response parser
│   ├── workers/         # Background workers
│   └── styles/          # Theme (QSS)
├── assets/              # Icons and illustrations
├── tests/               # Automated tests
├── tools/               # Asset and screenshot generators
├── docs/                # User guide, architecture, screenshots
├── requirements.txt
└── build_windows.bat
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12+ |
| Interface | PySide6 (Qt) |
| Database | SQLite via SQLAlchemy 2 |
| File watching | watchdog |
| Scheduling | APScheduler |
| AI (optional) | Groq API with Pydantic validation |
| Secrets | keyring |
| Testing | pytest, pytest-qt |
| Linting | ruff |
| Packaging | PyInstaller |

---

## Quality

```powershell
pytest            # 150+ tests: backend and GUI, runs headless
ruff check .      # linting
```

GUI tests use `pytest-qt` with Qt's offscreen platform, so no display is needed.

---

## Build a Windows Executable

```powershell
build_windows.bat
```

Or manually:

```powershell
pip install -r requirements.txt
pyinstaller AutoPilotPro.spec --noconfirm --clean
```

Your app is created at `dist\AutoPilotPro\AutoPilotPro.exe`. Zip and share the whole `AutoPilotPro` folder.

Verify the build:

```powershell
dist\AutoPilotPro\AutoPilotPro.exe --selftest
```

This visits every page, checks bundled assets and the database, and prints `SELFTEST OK`.

---

## FAQ

<details>
<summary><b>Does NEXORA need internet?</b></summary>
<br>
No. Everything runs on your computer. Only the optional AI Assistant needs internet.
</details>

<details>
<summary><b>Can NEXORA delete or overwrite my files?</b></summary>
<br>
No. It moves, copies and renames only, and it never replaces existing files. Moves and renames can be undone from Activity History.
</details>

<details>
<summary><b>Do the monitor and scheduler run in the background?</b></summary>
<br>
They run while NEXORA is open. Closing the window quits the app.
</details>

<details>
<summary><b>Is my data sent anywhere?</b></summary>
<br>
No. Your data stays in a local SQLite database. If you use the AI Assistant, only the sentence you type is sent, never file names or contents.
</details>

<details>
<summary><b>Can I undo scheduled organize tasks?</b></summary>
<br>
Yes. Scheduled organize tasks move files without a preview, so you must tick an acknowledgement when creating them, and every move can be undone from <i>Activity History → Undo journal</i>. Copies and backups are never auto-deleted, so they are not undoable.
</details>

---

## Roadmap

- [x] Rule engine, folder monitor and scheduler
- [x] Bulk renamer and file organizer
- [x] Verified backups
- [x] Undo journal
- [x] Optional AI rule assistant
- [ ] Installer package (`.msi` / setup wizard)
- [ ] Run in the system tray
- [ ] Import and export rules
- [ ] More rule conditions and actions

---

## Contributing

Contributions are welcome.

1. Fork the repository
2. Create a branch: `git checkout -b feature/my-feature`
3. Make your changes and run `pytest` and `ruff check .`
4. Commit: `git commit -m "Add my feature"`
5. Push and open a Pull Request

Found a bug or have an idea? [Open an issue](https://github.com/dua536/Nexora/issues).

---

## Documentation

- [User Guide](docs/user_guide.md)
- [Architecture](docs/architecture.md)

---

<div align="center">

### NEXORA
**Automate. Organize. Optimize.**

Made with care by [dua536](https://github.com/dua536)

If NEXORA saves you time, please give it a star.

</div>
