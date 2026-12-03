'''
File:   system_control/transform_and_inference.py

Spec:   Repeatedly transform and inference selected wave files.
        This script uses the SQLite `files` table to know which files to process.
        For each file it sets attempted_sampling = 1 before any work starts, and
        sample_success = 1 once the file has been converted, turned into
        spectrograms and run through inference. Each update is committed
        immediately so progress survives a crash.

ID:     ti

Usage:  python3 system_control/transform_and_inference.py
'''

import sys
import os
import sqlite3

# Add project root to sys.path so audio_transform can be imported
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

import fkw_detector.audio_to_spectro as audio_to_spectro
import fkw_detector.dat_to_wav as dat_to_wav
import fkw_detector.inference as inference
import fkw_detector.packetize_results as packetize_results

# ==============================================================================
# --- Configuration Defaults ---
wave_output_dir = project_root + '/data_products/wave_outputs'
spectro_output_dir = project_root + '/data_products/spectro_outputs'
inference_output_dir = project_root + '/data_products/inference_outputs'
# ==============================================================================


def process_audio_and_inference(db_path, audio_root, model_path, confidence_threshold, run_name):
    """
    Process every file that is selected for sampling and has not been attempted yet.

    db_path:    path to the SQLite database
    audio_root: directory that file_name_and_path is relative to (e.g. LOCAL_AUDIO_PATH)
    run_name:   label used to name the detections CSV (replaces the old input CSV's file name)
    """
    detections_csv = f'{inference_output_dir}/{run_name}_detections.csv'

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
                'ORDER BY file_name_and_path'
            ).fetchall()
        ]

        for rel_path in rel_paths:
            # Mark as attempted first, so a file that crashes the script is not retried forever
            conn.execute(
                'UPDATE files SET attempted_sampling = 1 WHERE file_name_and_path = ?',
                (rel_path,)
            )
            conn.commit()

            file_path = os.path.join(audio_root, rel_path)

            # Convert dat to wav
            dat_status, dat_message, dat_out_path = dat_to_wav.convert_dat_to_wav(file_path, wave_output_dir)
            if not dat_status:
                print(f'ti: dat to wav failed for {rel_path}: {dat_message}\n')
                files_failed += 1
                continue

            # Convert wave to spectrogram
            spectro_status, spectro_message, spectro_files_list = audio_to_spectro.process_audio_to_spectrograms(dat_out_path, spectro_output_dir)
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
            packetize_status, packetize_message, packetize_output = packetize_results.packetize_inference_outputs(detections_csv)
            if not packetize_status:
                print(f'ti: packetize failed after {rel_path}: {packetize_message}\n')

            print(f'ti: processed {rel_path}\n')
    finally:
        conn.close()

    print(f'\nti: analyzed {spectrograms_processed} spectrograms '
          f'({files_succeeded} files succeeded, {files_failed} failed)')

    print(f'pr: {packetize_message}')

    # TODO: make this message more meaningful
    return True, f'Processed {spectrograms_processed} spectrograms'


def main():

    print(f"ti: PLEASE DO NOT RUN THIS SCRIPT BY ITSELF, RUN <python3 sys_control/main.py> INSTEAD, EXITING...")
    sys.exit(1)
    # TODO: Left off here. Update this script to use the config.yaml file and remove hardcoded paths. 
    # Figure out how to replace sys control. 
    # Plan on running this script from here (main)

if __name__ == "__main__":
    main()