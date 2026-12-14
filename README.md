# NEXORA

**Intelligent Automation Suite**  
Desktop Automation & File Management Platform

*Automate. Organize. Optimize. Powered by intelligent workflows.*

A warm, minimalist **Windows desktop automation app** (Python 3.12 · PySide6 · SQLite) that organises files,
renames them in bulk, runs rules on new files, schedules tasks and creates verified backups.
An optional AI assistant (Groq) turns plain-language requests into rules that **you review before saving**.

* Works fully **offline**. Only the optional AI Assistant needs internet.
* **Safe by design:** previews and confirmation before every file change, no overwriting, no deleting, protected
  system folders, path-traversal blocking, an operation journal and one-click **undo** for moves/renames.
* All dashboard numbers come from the real SQLite database. There is no demo or placeholder data.

![Dashboard](docs/screenshots/dashboard.png)

## Pages

Dashboard · Automations · File Organizer · Bulk Renamer · Rule Builder · Folder Monitor · Scheduler ·
Backup Manager · Activity History · AI Assistant · Settings. More screenshots are in `docs/screenshots/`.
See [docs/user_guide.md](docs/user_guide.md).

## Install and run (Windows 10/11)

1. Install **Python 3.12 or newer** from python.org (tick "Add python.exe to PATH").
2. Open PowerShell in this folder and run:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

(macOS/Linux work for development too: `source .venv/bin/activate`.)

The database (`autopilot_pro.db`) and logs are created automatically in `%APPDATA%\AutoPilotPro\`
(`~/.autopilot_pro/` on Linux/macOS). Override the location with the `AUTOPILOT_DATA_DIR` environment variable.

## Configure the optional Groq AI Assistant

The app launches and works without a key. To enable the assistant:

**Option A, recommended (secure storage):** open *Settings → AI Assistant (Groq)*, paste the key and press
*Save key*. It is stored in the Windows Credential Manager through `keyring`, never in the database or a file.
Press *Test connection* to verify it (this also lists the models your account can use).

**Option B, environment / `.env`:** copy `.env.example` to `.env` and fill in `GROQ_API_KEY=`
(optionally `GROQ_MODEL=`). The key in secure storage wins if both exist. Never commit `.env`.

Model: choose any model in *Settings → Model* (default `llama-3.3-70b-versatile`; Groq's model list changes over
time, so use *Test connection* to see what is currently available to you).

Privacy: only the sentence you type is sent to Groq. File names and file contents are never sent. The AI's answer is
parsed as data, validated with Pydantic, shown for review/editing, and only then saved. It cannot run code, shell
commands or touch files; answers containing keys such as `command`/`script`/`shell` are rejected.

## Tests and code quality

```powershell
pytest            # 150+ automated tests (backend + GUI, runs headless)
ruff check .      # linting
```

GUI tests use `pytest-qt` with Qt's offscreen platform, so no display is needed.

## Build the Windows executable

```powershell
build_windows.bat
```

or manually: `pip install -r requirements.txt` then `pyinstaller AutoPilotPro.spec --noconfirm --clean`.
Result: `dist\AutoPilotPro\AutoPilotPro.exe` (a folder build; zip and share the whole `AutoPilotPro` folder).
Verify a build with `dist\AutoPilotPro\AutoPilotPro.exe --selftest` (visits every page, checks bundled assets and
the database, prints `SELFTEST OK`). Icons/images/theme are bundled by the spec and located through
`app.config.resource_path`, so they load correctly after packaging.

## Project layout

See [docs/architecture.md](docs/architecture.md). In short: `app/ui` (PySide6 pages) → `app/services` and
`app/core` (file logic, rule engine; Qt-free and unit tested) → `app/database` (SQLAlchemy + SQLite) and `app/ai`
(Groq). `assets/` holds icons and illustrations; `tools/` regenerates assets and screenshots.

## Good to know

* The folder monitor and scheduler run **while NEXORA is open** (closing the window quits the app).
* Scheduled "organise" tasks move files without a preview. You must tick an acknowledgement when creating them, and
  every move can be undone from *Activity History → Undo journal*.
* Copies made by "copy" rules and backups are never auto-deleted and are not "undoable" for that reason.
