'''
File:   logger/make_and_append_packets.py

Spec:   Make an empty packet at the start of a FKW cycle.
        Providing helper functions to apopend data to the packet.
        Scrape data_products/packets for detection info and append
        it to the current mission packet. Maintain a database 
        of which packets have or have not been sent. 

Output: This script creates a file called transmittables/240930_235959_report.csv

        date_time={DATE_TIME}, dive_climb={DIVE_CLIMB}. # Line one: essentials 
        confidence_threshold={CONFIDENCE_THRESHOLD}, sample_every_x_files={SAMPLE_EVERY_X_FILES}, number_of_samples={NUMBER_OF_SAMPLES}, oldest_sample_in_days={OLDEST_SAMPLE_IN_DAYS} # line two: optional parameters (may or may not be included)
        x files transfered, x run time # Line three, rsync info from another script, passed into this script
        X files processed, Y failed # Line four, info from another script
        Total run time = X # Line five, mission stats 
        start_time,detections # Line six through x, header and appropriate data (length may very)
        2024-09-30 01:50:48,3
        2024-09-30 00:01:05,1
        
    mission_params = {DATE_TIME, DIVE_CLIMB, CONFIDENCE_THRESHOLD, SAMPLE_EVERY_X_FILES, NUMBER_OF_SAMPLES, OLDEST_SAMPLE_IN_DAYS}

ID:     map 

Usage:  Main creates the packet, other functions add to the packet.

I/O:    ...
'''

import os 
import sys 
import pandas as pd  
import yaml
from datetime import datetime

# --- Add project root --- 
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

# ==============================================================================
# --- Configuration Defaults ---
CONFIG_PATH = os.path.join(project_root, "config/config.yaml") 

try:
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
except (FileNotFoundError, PermissionError):
    print("ERROR: sch: YAML failed to open for initial configs")
    config = {}  # File couldn't be opened, fall back to empty dict

DATE_TIME = config.get("DATE_TIME") # Date time of the start of the dive set by serial command handler. 
DIVE_CLIMB = config.get("DIVE_CLIMB")
CONFIDENCE_THRESHOLD = config.get("CONFIDENCE_THRESHOLD")
SAMPLE_EVERY_X_FILES = config.get("SAMPLE_EVERY_X_FILES", 4) # Sample every Xth file
NUMBER_OF_SAMPLES = config.get("NUMBER_OF_SAMPLES", 30) # Sample X total files
OLDEST_SAMPLE_IN_DAYS = config.get("OLDEST_SAMPLE_IN_DAYS", 3) # Don't sample files older than X days # TODO: not implemented yet

transmittables_directory_path = os.path.join(project_root,"transmittables") # TODO: migrate to config (here and transmit tracker)
wispr_style_time_stamp = datetime.strptime(DATE_TIME, "%Y-%m-%d %H:%M:%S").strftime("%y%m%d_%H%M%S")

this_run_packet = os.path.join(transmittables_directory_path, wispr_style_time_stamp + "_report.csv")
# ==============================================================================
# --- Public functions ---

def create_packet(path=this_run_packet):
    '''
        Create the report file and write the essential (line 1) and
        optional (line 2) parameters. Overwrites any existing file.
    '''
    os.makedirs(os.path.dirname(path), exist_ok=True)

    essentials = {
        "date_time": DATE_TIME,
        "dive_climb": DIVE_CLIMB,
    }
    optional = {
        "confidence_threshold": CONFIDENCE_THRESHOLD,
        "sample_every_x_files": SAMPLE_EVERY_X_FILES,
        "number_of_samples": NUMBER_OF_SAMPLES,
        "oldest_sample_in_days": OLDEST_SAMPLE_IN_DAYS,
    }
    optional = {k: v for k, v in optional.items() if v is not None}

    with open(path, "w") as f:
        f.write(", ".join(f"{k}={v}" for k, v in essentials.items()) + "\n")
        f.write(", ".join(f"{k}={v}" for k, v in optional.items()) + "\n")


def append_line(text, path=this_run_packet):
    '''
        Append one line of text to the packet, e.g.
        append_line("ctp: Total bytes sent: 982, Total time: 0.03 seconds")
    '''
    if text is None:
            print("WARNING: map: append line received none")
            return
    text = str(text).replace("\r", " ").replace("\n", " ").strip()
    with open(path, "a") as f:
        f.write(text + "\n")


def append_csv(csv_path, path=this_run_packet):
    '''
        Append the full contents of a CSV file (header included) to the packet, e.g.
        append_csv("data_products/packets/240930_235959_detections.csv")
        Prints a warning and returns if csv_path is None or doesn't exist.
    '''
    if csv_path is None:
        print("WARNING: map: append_csv received None, nothing appended")
        return

    if not os.path.isfile(csv_path):
        print(f"WARNING: map: append_csv could not find '{csv_path}', nothing appended")
        return

    with open(csv_path, "r") as src:
        content = src.read()

    if not content:
        return  # Nothing to append

    if not content.endswith("\n"):
        content += "\n"  # Keep the next append on its own line

    with open(path, "a") as dst:
        dst.write(content)


def main():
    '''
        Main creates the packet and writes the essential/optional info. Then it exits.
    '''
    create_packet()


if __name__ == "__main__":
    main()