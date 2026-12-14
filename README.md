<div align="center">

# NEXORA

### Intelligent Automation Suite

**Automate. Organize. Optimize.**

A warm, minimalist **Windows desktop app** that organizes files, renames them in bulk, runs rules on new files,
schedules tasks and creates verified backups, with an optional AI assistant.

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Offline](https://img.shields.io/badge/Works-Offline-8B5E3C)

<br>

<img src="docs/screenshots/nexora-dashboard.png" alt="NEXORA dashboard" width="100%">

</div>

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Safety First](#safety-first)
- [Screenshots](#screenshots)
- [Installation](#installation)
- [Optional AI Assistant (Groq)](#optional-ai-assistant-groq)
- [Tests and Code Quality](#tests-and-code-quality)
- [Build the Windows Executable](#build-the-windows-executable)
- [Project Structure](#project-structure)
- [Tech Stack](#tech-stack)
- [Good to Know](#good-to-know)
- [Documentation](#documentation)

---

## Overview

NEXORA is a **Desktop Automation & File Management Platform**. It takes care of the repetitive file work
(sorting downloads, renaming batches, backing up folders) so you can focus on real work.

- **Works fully offline.** Only the optional AI Assistant needs internet.
- **Safe by design.** Every file change is previewed and confirmed first, and moves and renames can be undone.
- **Real data only.** Every dashboard number comes from the SQLite database. There is no demo or placeholder data.

---

## Features

| Feature | What it does |
|---|---|
| **Dashboard** | Live stats, activity chart, quick actions, recent activity and application status. |
| **Automations** | Create, enable, pause and manage all your automation rules in one place. |
| **File Organizer** | Sort and categorize files into folders by type, with a preview before anything moves. |
| **Bulk Renamer** | Rename many files at once with patterns, then review the result before applying. |
| **Rule Builder** | Build "if this, then that" rules that run automatically on matching files. |
| **Folder Monitor** | Watch folders in real time and apply rules the moment new files appear. |
| **Scheduler** | Run tasks on a schedule (daily, weekly or custom intervals). |
| **Backup Manager** | Create verified backups of your important folders. |
| **Activity History** | Full operation journal with one-click **undo** for moves and renames. |
| **AI Assistant** | Describe what you want in plain language and get a rule to review before saving. |
| **Settings** | Theme, data location, AI key and model selection. |

---

## Safety First

NEXORA is built so it cannot quietly damage your files:

- **Preview and confirm** before every file change.
- **No overwriting and no deleting.** Existing files are never replaced.
- **Protected system folders** are blocked from being touched.
- **Path-traversal blocking** keeps operations inside the folders you choose.
- **Operation journal and undo** for every move and rename.
- **AI is sandboxed.** It cannot run code, shell commands or touch files.

---

## Screenshots

<details>
<summary><b>Click to view more pages</b></summary>

<br>

| | |
|---|---|
| ![Automations](docs/screenshots/automations.png) | ![Organizer](docs/screenshots/organizer.png) |
| **Automations** | **File Organizer** |
| ![Renamer](docs/screenshots/renamer.png) | ![Rules](docs/screenshots/rules.png) |
| **Bulk Renamer** | **Rule Builder** |
| ![Monitor](docs/screenshots/monitor.png) | ![Scheduler](docs/screenshots/scheduler.png) |
| **Folder Monitor** | **Scheduler** |
| ![Backup](docs/screenshots/backup.png) | ![History](docs/screenshots/history.png) |
| **Backup Manager** | **Activity History** |
| ![AI](docs/screenshots/ai.png) | ![Settings](docs/screenshots/settings.png) |
| **AI Assistant** | **Settings** |

</details>

---

## Installation

### Requirements

- Windows 10 or 11 (macOS and Linux also work for development)
- **Python 3.12 or newer** from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*)

### Run from source

```powershell
# 1. Clone the repository
git clone https://github.com/dua536/Nexora.git
cd Nexora

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the app
python main.py
```

On macOS or Linux, activate with `source .venv/bin/activate`.

> **Tip:** If PowerShell blocks the activation script, run
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first.

### Where your data lives

The database and logs are created automatically in `%APPDATA%\AutoPilotPro\`
(`~/.autopilot_pro/` on Linux and macOS). Change the location with the `AUTOPILOT_DATA_DIR` environment variable.

---

## Optional AI Assistant (Groq)

NEXORA launches and works without a key. To enable the assistant:

**Option A: secure storage (recommended)**
Open *Settings → AI Assistant (Groq)*, paste your key and press **Save key**. It is stored in the Windows
Credential Manager through `keyring`, never in the database or a file. Press **Test connection** to verify it.

**Option B: `.env` file**

```powershell
copy .env.example .env
```

Then edit `.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

The key in secure storage wins if both exist. **Never commit your `.env` file.**

**Privacy:** only the sentence you type is sent to Groq. File names and file contents are never sent. The AI's
answer is parsed as data, validated with Pydantic, shown for your review and only then saved. Answers containing
keys such as `command`, `script` or `shell` are rejected.

---

## Tests and Code Quality

```powershell
pytest            # 150+ automated tests (backend and GUI, runs headless)
ruff check .      # linting
```

GUI tests use `pytest-qt` with Qt's offscreen platform, so no display is needed.

---

## Build the Windows Executable

```powershell
build_windows.bat
```

Or manually:

```powershell
pip install -r requirements.txt
pyinstaller AutoPilotPro.spec --noconfirm --clean
```

The result is `dist\AutoPilotPro\AutoPilotPro.exe`. Zip and share the whole `AutoPilotPro` folder.

Verify a build with:

```powershell
dist\AutoPilotPro\AutoPilotPro.exe --selftest
```

It visits every page, checks bundled assets and the database, and prints `SELFTEST OK`.

---

## Project Structure

```text
Nexora/
├── main.py              # Application entry point
├── app/
│   ├── ui/              # PySide6 pages and widgets
│   ├── services/        # File organizer, renamer, monitor, scheduler, backup
│   ├── core/            # Rule engine and validation (Qt-free, unit tested)
│   ├── database/        # SQLAlchemy models and SQLite access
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
| UI | PySide6 (Qt) |
| Database | SQLite via SQLAlchemy 2 |
| File watching | watchdog |
| Scheduling | APScheduler |
| AI (optional) | Groq API, validated with Pydantic |
| Secrets | keyring (Windows Credential Manager) |
| Testing | pytest, pytest-qt |
| Linting | ruff |
| Packaging | PyInstaller |

---

## Good to Know

- The folder monitor and scheduler run **while NEXORA is open**. Closing the window quits the app.
- Scheduled "organize" tasks move files without a preview. You must tick an acknowledgement when creating them,
  and every move can be undone from *Activity History → Undo journal*.
- Copies made by "copy" rules, and backups, are never auto-deleted and are not undoable for that reason.

---

## Documentation

- [User Guide](docs/user_guide.md)
- [Architecture](docs/architecture.md)

---

<div align="center">

**NEXORA** · Intelligent Automation Suite

Made with care by [dua536](https://github.com/dua536)

</div>
