'''
File:   copy_to_pi.py

Spec:   This script is used to copy WISPR data (stored as .dat files) 
        from the WISPR3 to the Raspberry Pi's SSD storage.
        This script assumes that the Pi is connected to an M.2 memory hat
        and therefore has large amounts of local (not in /media) memory.
        This script finds both storage devices using a soft search and copies 
        the WISPR data into the directory that it finds. 
        This script is mostly a wrapper for the 'rsync' command, which is 
        used to do the actual copying. 

I/O:    This script reads from config/config.yaml file to find 
        the memory locations of the WISPR and SSD. 

Usage:  <python3 memory_management/copy_to_pi.py>

ID:     ctp
'''

import subprocess 
import yaml
from pathlib import Path
import sys 
import os 
import time 
import re

# Add project root to sys.path so audio_transform can be imported
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

# ==============================================================================
# --- Configuration Defaults ---
CONFIG_PATH="config/config.yaml"

# --- YAML Configuration Defaults ---
# TODO: verify this on the Pi
try:
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
except (FileNotFoundError, PermissionError):
    print("ERROR: sch: YAML failed to open for initial configs")
    config = {}  # File couldn't be opened, fall back to empty dict


LOCAL_AUDIO_PATH = config.get("SSD_DIR", '2024_descent') # TODO: make this pi relevant (Must be explicit!) 
WISPR3_DATA_DIR = config.get("WISPR3_DATA_DIR", 'wispr_sd')
MISSION_MODE = config.get("MISSION_MODE", "True") # TODO: True will mean to skip copying entirely

# ==============================================================================

# --- Helper Functions 
def soft_search_WISPR(where_to_look):
    '''
    This function looks for a WISPR3 directory in a user specified location.
    This function allows for non-exact matches. Be careful!
    Inputs:
        Where_to_look: The directory to look for the WISPR3 data directory.
        Ex. If the files are in <path/to/WISPR3_storage/files> (omit 'files' part of this string')
        Use: <path/to/WISPR3_MicroSD> 
        The "path/to" and "WISPR3_MicroSD" will be split

    Outputs: 
        <path/to/WISPR3_MicroSD> (NO TRAILING SLASH)
    '''
    # 1. Convert the input into a Path object.
    orignal_full_path = Path(where_to_look).expanduser().resolve() 

    #2. Strip the path into the parent_dir and target_dir.
    parent_dir = orignal_full_path.parent
    target_dir = orignal_full_path.name
    target_dir_upper = target_dir.upper() # Convert to uppercase for case-insensitive matching.

    # 3. Check that the parent directory exists. If not, raise an error.
    if not parent_dir.is_dir():
        raise FileNotFoundError(f"Parent directory {parent_dir} not found.")
    
    print(f"ctp: Looking in {parent_dir} for WISPR3 MicroSD card named something like {target_dir}...")

    # 4. List the directories in the parent directory.
    for item in parent_dir.iterdir():
        if item.is_dir():
            current_dir_upper = item.name.upper()
            
            # 5. Look for a directory that contains 'WISPR' or the target_dir in the name. 
            if "WISPR" in current_dir_upper or target_dir_upper in current_dir_upper:
                # 6. Return the path without the trailing slash.
                discovered_path = str(item) # Path lib natively comits the trailing slash when cast to a string. 
                print(f"ctp: soft_search_WISPR found: {discovered_path}")
    
                return discovered_path # :D 
            
    # 7. If no directory is found, raise an error.
    raise FileNotFoundError(f"No directory containing 'WISPR' or '{target_dir}' found in {parent_dir}.")

def soft_search_SSD(where_to_look):
    '''
    This function looks for an SSD directory instead of a WISPR3 directory.
    '''
    # 1. Convert the input into a Path object.
    orignal_full_path = Path(where_to_look).expanduser().resolve() 

    #2. Strip the path into the parent_dir and target_dir.
    parent_dir = orignal_full_path.parent
    target_dir = orignal_full_path.name
    target_dir_upper = target_dir.upper() # Convert to uppercase for case-insensitive matching.

    # 3. Check that the parent directory exists. If not, raise an error.
    if not parent_dir.is_dir():
        raise FileNotFoundError(f"Parent directory {parent_dir} not found.")
    
    print(f"ctp: Looking in {parent_dir} for SSD card named something like {target_dir}...")

    # 4. List the directories in the parent directory.
    for item in parent_dir.iterdir():
        if item.is_dir():
            current_dir_upper = item.name.upper()
            
            # 5. Look for a directory that contains 'SSD' or the target_dir in the name. 
            # TODO: what should this actually be? 
            if "SSD" in current_dir_upper or target_dir_upper in current_dir_upper:
                # 6. Return the path without the trailing slash.
                discovered_path = str(item) # Path lib natively comits the trailing slash when cast to a string. 
                print(f"ctp: soft_search_SSD found: {discovered_path}")
    
                return discovered_path # :D 
            
    # 7. If no directory is found, raise an error.
    raise FileNotFoundError(f"No directory containing 'SSD' or '{target_dir}' found in {parent_dir}.")


def parse_bytes_sent(stdout):
    """Return rsync's total bytes sent as a string (e.g. '472.11M'), or 'unknown'."""
    # Preferred: the "Total bytes sent:" line from --stats (rsync 3.x).
    m = re.search(r"Total bytes sent:\s*([\d,\.]+[KMGTP]?)", stdout)
    if m:
        return m.group(1)

    # Fallback: the "sent X bytes  received Y bytes" summary line.
    m = re.search(r"^sent\s+([\d,\.]+[KMGTP]?)\s+bytes", stdout, re.MULTILINE)
    if m:
        return m.group(1)

    return "unknown"

def copy_to_pi():
    '''
    This function copies WISPR data from the WISPR3 to the SSD storage device
    using rsync. 

    Inputs:
        path_to_wispr3_data: The path to the WISPR3 data directory. 
        path_to_ssd: The path to the SSD storage device. 

    Outputs:
        Status. 
    '''
    # Get the default paths from the config file.
    path_to_wispr3_data = WISPR3_DATA_DIR
    path_to_ssd = LOCAL_AUDIO_PATH

    # Debug 
    print(f"ctp: Path to WISPR3 data: {path_to_wispr3_data}")
    print(f"ctp: Path to SSD: {path_to_ssd}")

    # Check that the paths are valid and make modifications if necessary.
    path_to_wispr3_data = soft_search_WISPR(path_to_wispr3_data) 
    path_to_ssd = soft_search_SSD(path_to_ssd)
    # Debug
    print(f"ctp: Adjusted path to WISPR3 data: {path_to_wispr3_data}")
    print(f"ctp: Adjusted path to SSD: {path_to_ssd}")

    # --- Construct the rsync command ---                   # Store everything inside "WISPR_data" on the SSD. 
    # rsync_command = f"rsync -ahv --update {path_to_wispr3_data} {path_to_ssd}/WISPR_data/" # Careful with the trailing slashes here.
    rsync_command = [
            "rsync",
            "-ahv",
            "--update",
            "--stats",
            path_to_wispr3_data,
            f"{path_to_ssd}/WISPR_data/" 
            ] 

    # Exit codes we treat as "good enough".
    # 0  = success
    # 24 = some source files vanished before they could be transferred
    RSYNC_OK_CODES = {0, 24}

    # --- Execute the rsync command. ---
    # Time the whole rsync run.
    start_time = time.perf_counter()
    try:
        result = subprocess.run(rsync_command, capture_output=True, text=True)
    except (FileNotFoundError, OSError) as e:
        msg = f"ERROR: could not run rsync: {e}"
        print(f"\nctp: {msg}")
        return False, msg
    elapsed = time.perf_counter() - start_time

    # Print the stats block (everything from "Number of files" onward).
    lines = result.stdout.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.startswith("Number of files")),
        None,
    )
    stats_lines = lines[start:] if start is not None else lines[-10:]

    banner = "=" * 60
    print(f"\n{banner}")
    print("--- ctp: rsync run stats ---")
    for line in stats_lines:
        print(line)
    print(f"{banner}\n")

    # Build the return message.
    bytes_sent = parse_bytes_sent(result.stdout)
    message = f"Total bytes sent: {bytes_sent}, Total time: {elapsed:.2f} seconds"

    if result.returncode in RSYNC_OK_CODES:
        if result.returncode == 24:
            print("ctp: WARNING: some source files vanished during transfer. Treating as success.")
        return True, message

    print(f"\nERROR: ctp: rsync failed with exit code {result.returncode}")
    if result.stderr:
        print(f"ctp: rsync stderr:\n{result.stderr}")
    return False, message


def main():
    status, message = copy_to_pi()

    print(f"ctp: {message}")

    return status

# Main function for testing    
if __name__ == '__main__': 
    main() 