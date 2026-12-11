'''
File:   fkw_detector/transform_and_inference.py

Spec:   Repeatedly transform and inference selected wave files.
        This script uses the SQLite file_tracker database to know which files to process.
        For each file it sets attempted_sampling = 1 before any work starts, and
        sample_success = 1 once the file has been converted to wave, turned into a
        spectrogram and inferenced. Each update is committed
        immediately so progress survives a crash.

I/O:    This file reads and writes to the SQLite database. 

ID:     ti

Usage:  python3 fkw_detector/transform_and_inference.py
        Or, import this file and call main() from another script.
'''

import sys
import os
import sqlite3
import yaml
import re
from datetime import datetime, timedelta

# Add project root to sys.path so audio_transform can be imported
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

import fkw_detector.audio_to_spectro as audio_to_spectro
import fkw_detector.dat_to_wav as dat_to_wav
import fkw_detector.inference as inference
import fkw_detector.packetize_results as packetize_results

# ==============================================================================
# --- Configuration Defaults ---
WAVE_OUTPUT_DIR = project_root + '/data_products/wave_outputs'
SPECTRO_OUTPUT_DIR = project_root + '/data_products/spectro_outputs'
INFERENCE_OUTPUT_DIR = project_root + '/data_products/inference_outputs'
CONFIG_PATH = os.path.join(project_root, "config/config.yaml") 


# --- YAML Configuration Defaults ---
# TODO: verify this on the Pi
try:
    with open(CONFIG_PATH, "r") as config_file:
        config = yaml.safe_load(config_file) or {}
except (FileNotFoundError, PermissionError):
    print("ERROR: sch: YAML failed to open for initial configs")
    config = {}  # File couldn't be opened, fall back to empty dict


# # .get() keeps the system running even if theres trouble in yaml town
LOCAL_AUDIO_PATH = config.get("SSD_DIR", '2024_descent') # TODO: make this pi relevant (Must be explicit!) 
DATE_TIME = config.get("DATE_TIME") # Date time of the start of the dive set by serial command handler. 
SAMPLE_EVERY_X_FILES = config.get("SAMPLE_EVERY_X_FILES", 4) # Sample every Xth file
NUMBER_OF_SAMPLES = config.get("NUMBER_OF_SAMPLES", 30) # Sample X total files
OLDEST_SAMPLE_IN_DAYS = config.get("OLDEST_SAMPLE_IN_DAYS", 3) # Don't sample files older than X days # TODO: not implemented yet
CONFIDENCE_THRESHOLD = config.get("CONFIDENCE_THRESHOLD")
MISSION_MODE = config.get("MISSION_MODE", "True") # True means apply the oldest sample in days filter, otherwise sample all

# Database
data_base_directory = config.get("DATABASE_DIR", "database")
data_base_file = config.get("DATABASE_FILE", "file_tracker.db")
DB_DIR = os.path.join(project_root, data_base_directory)
DATABASE_PATH = os.path.join(DB_DIR, data_base_file)


# Model
model_path = config.get("MODEL_PATH", "models/fkw_whistle_classifier_2.py")
MODEL_PATH = os.path.join(project_root, model_path)
# ==============================================================================

# ==============================================================================
# --- Helper Functions XD ---

WISPR_NAME = re.compile(r'WISPR_(\d{6}_\d{6})\.dat$', re.IGNORECASE)


def get_file_timestamp(rel_path):
    """Return the UTC time in a WISPR file name, or None if it can't be parsed."""
    match = WISPR_NAME.search(os.path.basename(rel_path))
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), '%y%m%d_%H%M%S')
    except ValueError:  # e.g. month 13
        return None


def filter_to_window(rel_paths, date_time, window_in_days):
    """Keep files timestamped within `days` * 24 hours before date_time (inclusive)."""
    if type(window_in_days) is not int or window_in_days < 1:
        raise ValueError(f'OLDEST_SAMPLE_IN_DAYS must be a whole number >= 1, got {window_in_days!r}')

    # str() accepts both a quoted YAML string and an unquoted YAML datetime
    end = datetime.strptime(str(date_time), '%Y-%m-%d %H:%M:%S') # Time in YAML
    start = end - timedelta(hours=24 * window_in_days) # X Days bfore time in YAML

    selected = []
    print(f'ti: checking if {len(rel_paths)} pending files are in date window {start} to {end} UTC')
    for rel_path in rel_paths:
        timestamp = get_file_timestamp(rel_path)
        if timestamp is None:
            print(f'ti: skipping {rel_path}: no timestamp in file name')
        elif start <= timestamp <= end:
            selected.append(rel_path)

    print(f'ti: {len(selected)} of {len(rel_paths)} pending files are in the date window')
    return selected

def to_wispr_format_string(date_time):
    """'2024-09-30 23:59:59' -> '240930_235959'"""
    parsed = datetime.strptime(str(date_time), '%Y-%m-%d %H:%M:%S')
    return parsed.strftime('%y%m%d_%H%M%S')

# ==============================================================================
# --- Process Audio and Inference Results ---
def process_audio_and_inference(db_path, audio_root, model_path, 
                                confidence_threshold, mission_mode, 
                                date_time, oldest_sample_in_days, number_of_samples, run_name):
    """
    Process every file that is selected for sampling and has not been attempted yet.

    db_path:    path to the SQLite database
    audio_root: directory that file_name_and_path is relative to (e.g. LOCAL_AUDIO_PATH)
    run_name:   label used to name the detections CSV (replaces the old input CSV's file name)
    """
    detections_csv = f'{INFERENCE_OUTPUT_DIR}/{run_name}_detections.csv'

    spectrograms_processed = 0
    files_succeeded = 0
    files_failed = 0
    packetize_message = 'no files were packetized'

    # The timeout makes this wait for a lock instead of failing immediately if
    # another script is writing to the database (SQLite allows one writer at a time).
    conn = sqlite3.connect(db_path, timeout=30)
    try:
        # Matches idx_pending (select_for_sampling, attempted_sampling, file_name_and_path).
        # fetchall() so no cursor stays open while we write to the same table.
        rel_paths = [
            row[0] for row in conn.execute(
                'SELECT file_name_and_path FROM files '
                'WHERE select_for_sampling = 1 AND attempted_sampling = 0 '
                'ORDER BY file_name_and_path DESC'
            ).fetchall()
        ]

        # --- Only sample files within X days of the current date time (param stored in config.yaml) ---
        if mission_mode:
            print(f'ti: mission mode: ON')
            try:
                rel_paths = filter_to_window(rel_paths, date_time, oldest_sample_in_days)
            except ValueError as e:
                return False, f'Mission mode config error: {e}'

        # --- Only sample X number of files (param stored in config.yaml) ---
        if type(number_of_samples) is not int or number_of_samples < 0:
            print(f"ti: NUMBER_OF_SAMPLES must be a whole number >= 1, got {number_of_samples!r}")
            packetize_status, packetize_message, packetize_output_path = packetize_results.packetize_inference_outputs(detections_csv)
            return False, f'NUMBER_OF_SAMPLES must be a whole number >= 1, got {number_of_samples!r}', packetize_output_path
        
        rel_paths = rel_paths[0:number_of_samples]

        # --- Handle case with no files to analyze ---
        if len(rel_paths) < 1:
            print(f"++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++")   
            print("ti: No files to analyze")
            print(f"++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++\n")
            packetize_status, packetize_message, packetize_output_path = packetize_results.packetize_inference_outputs(detections_csv)
            return True, "No files to analyze", packetize_output_path        # TODO: check this for correctness!!!!!

        # --- Start sampling and updating the database --- 
        print(f'\n++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++')
        print(f'ti: Starting to sample [{len(rel_paths)}] dat files')
        print(f'ti: Max number of samples = [{number_of_samples}], oldest sample is [{oldest_sample_in_days}] days old, mission mode is [{mission_mode}]')
        print(f'++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++\n')
        
        for rel_path in rel_paths:
            # Mark as attempted first, so a file that crashes the script is not retried forever
            conn.execute(
                'UPDATE files SET attempted_sampling = 1 WHERE file_name_and_path = ?',
                (rel_path,)
            )
            conn.commit()

            file_path = os.path.join(audio_root, rel_path)

            # Convert dat to wav
            dat_status, dat_message, dat_out_path = dat_to_wav.convert_dat_to_wav(file_path, WAVE_OUTPUT_DIR)
            if not dat_status:
                print(f'ti: dat to wav failed for {rel_path}: {dat_message}\n')
                files_failed += 1
                continue

            # Convert wave to spectrogram
            spectro_status, spectro_message, spectro_files_list = audio_to_spectro.process_audio_to_spectrograms(dat_out_path, SPECTRO_OUTPUT_DIR)
            if not spectro_status:
                print(f'ti: wav to spectrogram failed for {rel_path}: {spectro_message}\n')
                files_failed += 1
                continue

            # Run inference on spectrograms
            inference_status, inference_message = inference.perform_inference(spectro_files_list, model_path, confidence_threshold, detections_csv)
            if not inference_status:
                print(f'ti: inference failed for {rel_path}: {inference_message}\n')
                files_failed += 1
                continue

            conn.execute(
                'UPDATE files SET sample_success = 1 WHERE file_name_and_path = ?',
                (rel_path,)
            )
            conn.commit()
            files_succeeded += 1
            spectrograms_processed += 2  # Two spectrograms processed every time the inference status returns True

            # Packetize results
            packetize_status, packetize_message, packetize_output_path = packetize_results.packetize_inference_outputs(detections_csv)
            # print(f"DEBUG -> {packetize_status, packetize_message, packetize_output}")
            if not packetize_status:
                print(f'ti: packetize failed after {rel_path}: {packetize_message}\n')

            print(f'ti: processed {rel_path}\n')
    finally:
        conn.close()
    print(f'\n++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++')
    print(f'ti: Successfully analyzed {files_succeeded} out of {files_succeeded + files_failed} dat files '
          f'({files_failed} failed)')
    print(f'++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++\n')

    print(f'ti: {packetize_message}')

    return True, f'ti: Successfully analyzed {files_succeeded} out of {files_succeeded + files_failed} dat files', packetize_output_path

def main():

    RUN_NAME = to_wispr_format_string(DATE_TIME)

    status, message, path_to_packet = process_audio_and_inference(
        db_path=DATABASE_PATH,
        audio_root=LOCAL_AUDIO_PATH,
        model_path=MODEL_PATH,
        confidence_threshold=CONFIDENCE_THRESHOLD,
        mission_mode=MISSION_MODE,
        date_time=DATE_TIME,
        oldest_sample_in_days=OLDEST_SAMPLE_IN_DAYS,
        number_of_samples=NUMBER_OF_SAMPLES,
        run_name=RUN_NAME
    )

    # print(f'ti: {message}')
    return status, message, path_to_packet

if __name__ == "__main__":
    main()
