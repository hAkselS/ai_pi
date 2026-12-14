'''
File:   logger/transmit_tracker.py

Spec:   Maintain a SQLite database of every report in transmittables/.
        Tracks the file name, whether it was transmitted, and when.
        Provides the path of the newest not-yet-transmitted report.

ID:     tt

Usage:  import logger.transmit_tracker as tt
        path = tt.get_latest_unsent_path()   # None if nothing to send
        tt.mark_transmitted(path)            # call after a successful send
        python3 logger/transmit_tracker.py   # prints the table (debugging)
'''

import os
import sys
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
import yaml

# --- Add project root ---
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

# ==================================================================================
# --- Configuration Defaults ---
CONFIG_PATH = "config/config.yaml"

# --- YAML Configuration Defaults ---
try:
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
except (FileNotFoundError, PermissionError):
    print("ERROR: tf: YAML failed to open for initial configs")
    config = {}  # File couldn't be opened, fall back to empty dict

data_base_directory = config.get("DATABASE_DIR")
transmittables_directory_path = os.path.join(project_root,"transmittables")

# Kept outside transmittables/ so the database itself is never scanned or sent
data_base_directory = config.get("DATABASE_DIR", "database")
DATABASE_PATH = os.path.join(data_base_directory, "transmittables.db")
FILE_SUFFIX = "_report.csv"


def _connect():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS files (
               name           TEXT PRIMARY KEY,
               transmitted    INTEGER NOT NULL DEFAULT 0,
               transmitted_at TEXT
           )"""
    )
    return conn


def sync_directory():
    '''
        Make the database match transmittables/: add new reports, drop rows
        for files that no longer exist. Existing rows keep their status.
    '''
    try:
        on_disk = {f for f in os.listdir(transmittables_directory_path) if f.endswith(FILE_SUFFIX)}
    except FileNotFoundError:
        on_disk = set()

    with closing(_connect()) as conn, conn:   # `with conn` commits
        for name in on_disk:
            conn.execute("INSERT OR IGNORE INTO files (name) VALUES (?)", (name,))
        for (name,) in conn.execute("SELECT name FROM files").fetchall():
            if name not in on_disk:
                conn.execute("DELETE FROM files WHERE name = ?", (name,))


def get_latest_unsent_path():
    '''
        Return the full path of the most recent report that has not been
        transmitted, or None if there isn't one. "Most recent" comes from the
        timestamp in the file name (yymmdd_hhmmss sorts correctly as text).
    '''
    sync_directory()
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT name FROM files WHERE transmitted = 0 ORDER BY name DESC LIMIT 1"
        ).fetchone()
    return os.path.join(transmittables_directory_path, row[0]) if row else None


def mark_transmitted(file_path):
    '''
        Record that a report was transmitted (UTC timestamp). Accepts a full
        path or a bare file name. Returns True if a row was updated.
    '''
    name = os.path.basename(file_path)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "UPDATE files SET transmitted = 1, transmitted_at = ? WHERE name = ?",
            (now, name),
        )
    if cur.rowcount == 0:
        print(f"WARNING: tt: mark_transmitted found no row for '{name}'")
        return False
    return True


def main():
    sync_directory()
    with closing(_connect()) as conn:
        for name, sent, sent_at in conn.execute(
            "SELECT name, transmitted, transmitted_at FROM files ORDER BY name"
        ):
            print(f"{name:35s} sent={sent}  at={sent_at}")


if __name__ == "__main__":
    main()