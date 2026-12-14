'''
File:   serial_command_handler.py

Spec:   This script listens for the start and download commands from the glider.
        Only one command will come in on each power cycle for the pi. That is,
        the glider will power cycle the pi before asking for a second download or start. 

I/O:    This program listens on a serial port (default: /dev/ttyXXX) for commands from the Seaglider.
        This program outputs the results of the most recent dive to the Seaglider through serial (or ymodem TBD).
        Allowed commands are:
            1. start 
                - Receives: 'start,a,12345678,2026-08-19T20:59:20Z'
                            '\r'
                - (Yes, a new line then a \r (return))
                - Launches main.py and analyzes directive stored in param. 
                - Params must be a number between 0 and 15,999,999 (TODO: needs testing)
            2. download 
                - Prepares data for download and sends a packet to Seaglider. 

ID:     sch

Usage:  <python3 pi_logger/serial_command_handler.py>
'''


import subprocess
import time
import sys
import os
import serial
from datetime import datetime, timezone
import yaml

# --- Add project root ---
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

import logger.transmit_tracker as tt 

# ==============================================================================
# --- Configuration Defaults ---
CONFIG_PATH = 'config/config.yaml'

# --- YAML Configuration Defaults ---
try:
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
except (FileNotFoundError, PermissionError):
    print("ERROR: sch: YAML failed to open for initial configs")
    config = {}  # File couldn't be opened, fall back to empty dict

SERIAL_PORT = config.get("SERIAL_PORT", '/dev/ttys001')
BAUD_RATE = config.get("BAUD_RATE", 9600)
TERMINATOR = config.get("TERMINATOR", "\r")
DELIMITER = config.get("DELIMITER", ",")
PROMPT = config.get("PROMPT", "P>")
MISSION_MODE = config.get("MISSION_MODE", "True") # False means skip setting the time

# ==============================================================================

# ==============================================================================


# ==============================================================================
# --- Handler Functions ---
# ==============================================================================
def set_pi_datetime(date_string):
    # Parse ISO format (replace 'Z' with explicit UTC offset for older Python versions)
    dt = datetime.fromisoformat(date_string.replace("Z", "+00:00"))

    # Format as 'YYYY-MM-DD HH:MM:SS' in UTC
    formatted_time = dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # --- Save date into config.yaml ---
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
    
        config["DATE_TIME"] = formatted_time
    
        with open(CONFIG_PATH, "w") as config_file:
            yaml.safe_dump(config, config_file, sort_keys=False)

    # --- Use a subprocess to set the datetime on the pi ---
    if MISSION_MODE:
        subprocess.run(["sudo", "date", "-u", "-s", formatted_time], check=True)
        new_time = datetime.now(timezone.utc)
        print(f"\nsch: set_pi_datetime has been called with string -> [{date_string}]\n" \
        f"     new datetime -> [{new_time}]")
    
    else:
        print(f"\nWARNING: sch: RPi time set skipped due to MISSION_MODE = {MISSION_MODE}.")


def set_mission_params(param_string):
    # print(f"sch: set_mission_params has been called with string -> [{param_string}]")
    # TODO: Implement later
    print(f"WARNING: sch: set mission params passing, not implemented yet\n")


def set_dive_climb(dive_letter):
    print(f"\nsch: set_dive_climb has been called with letter -> [{dive_letter}]")
    # Check for valid dive letter
    if dive_letter not in ("a","b",):
        print("ERROR: sch: Dive letter must be 'a' or 'b'")
        return 

    # Open config then write dive letter
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}

    config["DIVE_CLIMB"] = dive_letter

    with open(CONFIG_PATH, "w") as config_file:
        yaml.safe_dump(config, config_file, sort_keys=False)

    print(f"sch: set_dive_climb: updated DIVE_CLIMB to [{dive_letter}]")


def start_fkw_detector():
    '''
        Start FKW_detector by calling main() in logger/process_control.py
    '''
    print(f"sch: starting fkw_detector via process control.\n")
    import logger.process_control as process_control
    process_control.main()
    
def handle_start(cmd):
    parsed_start_cmd = [item.strip() for item in cmd.split(",")]

    if (len(parsed_start_cmd) != 4
        or not parsed_start_cmd[1].isalpha()
        or len(parsed_start_cmd[1]) != 1
        or not parsed_start_cmd[2].isdigit()
        or not parsed_start_cmd[3].replace('Z', '').replace('-', '').replace(':', '').replace('T', '').isalnum()):
        print("ERROR: sch: invalid start command format... Ignoring.\n")
        return False

    _, pi_dive, pi_params, pi_date = parsed_start_cmd

    if pi_dive not in ("a", "b"):
        print("ERROR: sch: Dive letter must be 'a' or 'b'. Ignoring.\n")
        return False

    try:
        set_pi_datetime(pi_date)
        set_mission_params(pi_params)
        set_dive_climb(pi_dive)
        start_fkw_detector()
    except Exception as e:
        print(f"ERROR: sch: start failed: {e}")
        return False

    return True

NO_REPORT_MESSAGE = "sch: No new transmittables"
REPORT_ERROR_MESSAGE = "sch: Transmittables unavailable"
PROMPT_ATTEMPTS = 3

def send_prompt(ser):
    '''
        Send the prompt to the glider. Retries a few times, because the glider
        hangs without it. Returns True if the prompt was written and flushed.
    '''
    for attempt in range(1, PROMPT_ATTEMPTS + 1):
        try:
            ser.write(f"\r\n{PROMPT}".encode('utf-8'))
            ser.flush()
            return True
        except Exception as e:
            print(f"ERROR: sch: prompt send attempt {attempt}/{PROMPT_ATTEMPTS} failed: {e}")
            time.sleep(0.2)
    return False

def send_report_to_glider(ser):
    '''
        Send the newest unsent transmittables/ report, then the prompt.
        The prompt is sent no matter what happens before it.
        Returns True if the prompt went out, False if it could not be sent.
    '''
    print("sch: send_report_to_glider has been called")

    # --- 1. Decide what to send ---
    report_path = None
    try:
        report_path = tt.get_latest_unsent_path()
        if report_path is None:
            print("WARNING: sch: no unsent reports in transmittables/")
            body = NO_REPORT_MESSAGE
        else:
            with open(report_path, 'r') as f:
                body = f.read()
    except Exception as e:
        print(f"ERROR: sch: could not load a report: {e}")
        report_path = None            # nothing real was sent, so don't mark it
        body = REPORT_ERROR_MESSAGE

    # --- 2. Send the body ---
    body_sent = False
    try:
        ser.write(body.encode('utf-8'))
        if not body.endswith('\n') and not body.endswith('\r'):
            ser.write(b'\n')
        body_sent = True
    except Exception as e:
        print(f"ERROR: sch: failed writing report body: {e}")

    # --- 3. Always send the prompt ---
    prompt_sent = send_prompt(ser)

    # --- 4. Bookkeeping: the data is already out, so a DB failure can't undo it ---
    if report_path is not None and body_sent:
        try:
            tt.mark_transmitted(report_path)
        except Exception as e:
            print(f"ERROR: sch: sent {report_path} but could not mark it transmitted: {e}")

    if prompt_sent:
        print("sch: report and prompt sent over serial.")
    else:
        print("ERROR: sch: prompt could not be sent!")
    return prompt_sent             

# ==============================================================================
# --- Process Control Helpers ---
# ==============================================================================


# def shutdown_pi():
#     """
#     Called after prep_download() completes.
#     """
#     print("sch: Executing shutdown_pi()...")
#     # TODO: Implement system shutdown logic here (e.g., os.system("sudo shutdown -h now"))



# ==============================================================================
# --- Main Serial Listener Loop ---
# ==============================================================================
def run_serial_handler():
    '''
        Listen for either the 'start' or 'download' command from the glider
        and respond accordingly. Only one task is completed per power cycle.
    '''
    print(f"sch: Starting serial listener on {SERIAL_PORT} @ {BAUD_RATE} baud...\n")

    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    except Exception as e:
        print(f"[Error] Failed to open serial port {SERIAL_PORT}: {e}")
        sys.exit(1)

    buffer = ""
    task_status = False                    # Only allows one successful start or download! 

    while True:
        # 1. Read available incoming bytes and append to the buffer
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
            buffer += data

        # 2. Check if a complete line/command has arrived (looking for \n or \r)
        if '\n' in buffer or '\r' in buffer:
            lines = buffer.replace('\r', '\n').split('\n')
            buffer = lines.pop()         # incomplete fragment stays in the buffer

            for line in lines:
                cmd = line.strip()
                if not cmd:
                    continue             # Ignore empty lines

                # NEW: once a task has succeeded, ignore everything else
                if task_status:
                    print(f"WARNING: sch: task already completed this power cycle, ignoring [{cmd}]")
                    continue

                print(f"sch: Processing complete command -> [{cmd}]")

                if cmd.startswith('start'):
                    task_status = handle_start(cmd)            # True only on full success

                elif 'download' in cmd:
                    print("##########################################################")
                    print(f"sch: download case received -> [{cmd}]")
                    task_status = send_report_to_glider(ser)   # True only if the send succeeded
                    print('##########################################################')

        # Small sleep to prevent aggressive CPU spinning when idle
        time.sleep(0.05)


if __name__ == '__main__':
    run_serial_handler()