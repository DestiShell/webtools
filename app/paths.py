import os
import sys

# Root of the webtools repository
if hasattr(sys, "_MEIPASS"):
    PROJECT_ROOT = sys._MEIPASS
else:
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_DIR = os.path.join(PROJECT_ROOT, "app")
ASSETS_DIR = os.path.join(APP_DIR, "ui", "assets")
VENDOR_DIR = os.path.join(PROJECT_ROOT, "vendor")
SCRIPTS_DIR = os.path.join(PROJECT_ROOT, "scripts")

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(DATA_DIR, "config")
PROFILES_DIR = os.path.join(DATA_DIR, "profiles")
DUMPS_DIR = os.path.join(DATA_DIR, "dumps")
LOGS_DIR = os.path.join(DATA_DIR, "logs")

for _d in (CONFIG_DIR, PROFILES_DIR, DUMPS_DIR, LOGS_DIR):
    os.makedirs(_d, exist_ok=True)

RULES_STORAGE_FILE = os.path.join(CONFIG_DIR, "autopatch_rules.json")
BOOKMARKS_FILE = os.path.join(CONFIG_DIR, "bookmarks.json")
TEMPLATES_FILE = os.path.join(CONFIG_DIR, "request_templates.json")
BROWSER_PROFILE_DIR = os.path.join(PROFILES_DIR, "browser_data")
CRASH_LOG_FILE = os.path.join(LOGS_DIR, "crash_log.txt")
DIRSEARCH_DICC_FILE = os.path.join(VENDOR_DIR, "dirsearch", "db", "dicc.txt")


def get_asset_path(filename: str) -> str:
    path = os.path.join(ASSETS_DIR, filename)
    if os.path.exists(path):
        return path
    fallback = os.path.join(PROJECT_ROOT, filename)
    if os.path.exists(fallback):
        return fallback
    return path
