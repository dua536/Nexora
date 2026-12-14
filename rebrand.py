import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP = {".venv", "venv", "__pycache__", "dist", "build", ".git", "node_modules"}
NAME = "NEXORA"
SUITE = "Intelligent Automation Suite"
SIDEBAR_TAG = "Automate. Organize. Optimize."
BANNER_TAG = "Powered by intelligent\\nworkflows."
PLATFORM = "Desktop Automation & File Management Platform"

README_HEADER = (
    f"# {NAME}\n\n"
    f"**{SUITE}**  \n"
    f"{PLATFORM}\n\n"
    f"*{SIDEBAR_TAG} Powered by intelligent workflows.*"
)


def convert(path, text):
    new = text
    if path.name == "README.md":
        new = re.sub(r"^# AutoPilot Pro[ \t]*$", lambda m: README_HEADER, new, count=1, flags=re.M)
    if path.name == "main_window.py":
        new = new.replace("self.setWindowTitle(APP_NAME)", f'self.setWindowTitle(f"{{APP_NAME}} - {SUITE}")')
        new = re.sub(r"Automate \S+ Organize \S+ Simplify", lambda m: SIDEBAR_TAG, new)
    if path.name == "dashboard.py":
        new = re.sub(r'Work Smarter,\\nNot Harder [^"]*', lambda m: BANNER_TAG, new)
    return new.replace("AutoPilot Pro", NAME)


changed = 0
for path in sorted(ROOT.rglob("*")):
    if not path.is_file() or path.suffix not in {".py", ".md", ".qss"}:
        continue
    if SKIP & set(path.relative_to(ROOT).parts) or path.name == "rebrand.py":
        continue
    with open(path, encoding="utf-8", newline="") as f:
        old = f.read()
    new = convert(path, old)
    if new != old:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        changed += 1
        print("updated:", path.relative_to(ROOT))
print(f"Done. {changed} file(s) updated.")