# User guide

## Dashboard
Totals, enabled rules, completed and failed tasks, a chart of activity per day, quick actions, the latest activity,
upcoming scheduled tasks (use the switch to pause/resume) and system status. Everything is read from the database.
The top-bar search jumps to a page, or to matching rules / activity. The bell shows errors from the last 24 hours.

## File Organizer
1. Choose a folder and press **Scan Files**. 2. Tick the categories and edit destination folder names (relative
names are created inside the *destination base*, default: the scanned folder). 3. Review the preview, untick any
file you do not want moved. 4. **Organize Files** → confirm. Name clashes become `name (1).ext`. **Undo last
organize** moves everything back.

## Bulk Renamer
Load a folder (optionally filtered by extension) or choose files. Options: prefix, suffix, find/replace,
sequential numbering (start/step/digits), date (today or file-modified date, format like `YYYY-MM-DD`), and "keep
the original name". The preview updates as you type; rows with duplicate/existing/invalid names are highlighted and
skipped. **Rename Files** → confirm; **Undo last rename** restores names.

## Rule Builder & Automations
A rule = **trigger** (new file / schedule / manual) + **conditions** (extension, name contains/starts/ends with,
size, age; all must match) + **action** (move, copy, rename). Relative destinations are relative to your home folder
(or the base set in Settings). **Test on folder…** shows what would happen without changing anything. Automations
lists all rules with search, filters, enable/disable, **Run now** (with preview and confirmation), edit and delete.

## Folder Monitor
Add folders, pick which rule applies (or all enabled "new file" rules), press **Start Monitoring**. New files are
handled once they have stopped growing. The live log shows each decision. Optionally start automatically at launch.

## Scheduler
**Add Task**: run a rule on a folder, organise a folder, or back up a folder — one time, daily, or weekly on chosen
days. Pause/resume with the switch, **Run now**, edit, delete. The lower table is the execution history.

## Backup Manager
Pick source and destination, optionally verify (size + SHA-256), **Create Backup**. A dated folder is created in
the destination. Originals are never changed. History shows status, counts and verification; double-click a row
for failure details.

## Activity History
Search and filter by status, source and period; select a row to read the full text and error. **Export CSV**.
The **Undo journal** tab lists file operations with an **Undo** button.

## AI Assistant (optional)
Type what you want, press **Generate Rule**, review/edit the JSON, then **Save This Rule** or **Edit in Rule
Builder**. See README for configuring the Groq key.

## Settings
Name, theme and text size, notifications, monitor stability delay, default folders, Groq key/model/timeout with
**Test connection**, and the database/log locations.

## Troubleshooting
* *"The folder is protected"*: system folders and drive roots are blocked on purpose; choose a sub-folder.
* *AI says no key / cannot reach Groq*: the rest of the app is unaffected. Check Settings → Test connection.
* Logs: `%APPDATA%\AutoPilotPro\logs\autopilot_pro.log`.
