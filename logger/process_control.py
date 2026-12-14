'''
File:   logger/process_control.py

Spec:   Call copy_to_pi, track_files, & transform_and_inference
        in that order. This program calls the main function in each
        script that it calls upon. This script also inserts 
        extra memory information into the transmitted packets. 

I/O:    This script utilizes the returns from each script.  

ID:     pc

Usage:  python3 logger/process_control.py
'''

import sys
import os
import time 


# --- Add project root --- 
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

import memory_management.copy_to_pi as copy_to_pi
import fkw_detector.track_files as track_files
import fkw_detector.transform_and_inference as transform_and_inference
import logger.make_and_append_packets as map
import memory_management.create_memory_report as cmr
def format_mission_time(elapsed):
    total_tenths = round(elapsed * 10)        # round to nearest 0.1 s first
    hours, rem = divmod(total_tenths, 36000)  # 3600 s * 10
    minutes, rem = divmod(rem, 600)           # 60 s * 10
    seconds = rem / 10
    return f"mission_time = {hours:02d} hours {minutes:02d} minutes and {seconds:04.1f} seconds"


def main():
    '''Run all the essential parts of the FKW detector!'''
    # Time the entire ai_pi run
    start_time = time.perf_counter()

    print(f"##########################################################")
    print(f'pc: False Killer Whale Detector has been activated!\n')


    # --- Create Transmittable Mission Report (TMR) --- 
    map.main() 

    # --- Sync memory from WISPR to Pi --- 
    ctp_status, ctp_message = copy_to_pi.main()
    if not ctp_status ==  True:
        print(f"pc: copy to pi returned bad status: {ctp_status}")
    # Append memory data into the Transmittable Mission Report (TMR)
    map.append_line(ctp_message)

    # --- Track all files copied to Pi ---
    tf_status = track_files.main()
    if not tf_status == True: 
        print(f"pc: track files returned bad status: {tf_status}")

    # --- Apply the False Killer Whale Detector to select files ---
    ti_status, ti_message, path_to_packet = transform_and_inference.main()
    if not ti_status == True:
        print(f"pc: transform and inference returned bad status: {ti_status}")

    # Report the pi's memory status
    map.append_line(cmr.create_memory_report())

    # End the ai_pi timer
    elapsed = time.perf_counter() - start_time
    map.append_line(format_mission_time(elapsed))

    # Append detections to the mission report
    map.append_csv(path_to_packet)

    print(f'\npc: Finished all processes. Mission Complete!')
    print(f"##########################################################")

if __name__ == "__main__":
    main()