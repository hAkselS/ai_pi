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

# Add project root to sys.path so audio_transform can be imported
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(project_root)

import memory_management.copy_to_pi as copy_to_pi
import fkw_detector.track_files as track_files
import fkw_detector.transform_and_inference as transform_and_inference

def insert_extra_info():
    '''
        Insert additional information into to-be-transmitted packets. 
        Include total run time, amount of memory copied, & card memory information.
    '''
    pass

def main():
    '''Run all the essential parts of the FKW detector!'''

    print(f"##########################################################")
    print(f'pc: False Killer Whale Detector has been activated!\n')

    # --- Sync memory from WISPR to Pi --- 
    ctp_status, ctp_message = copy_to_pi.main()
    if not ctp_status ==  True:
        print(f"pc: copy to pi returned bad status: {ctp_status}")

    # --- Track all files copied to Pi ---
    tf_status = track_files.main()
    if not tf_status == True: 
        print(f"pc: track files returned bad status: {tf_status}")

    # --- Apply the False Killer Whale Detector to select files ---
    ti_status, ti_message, path_to_packet = transform_and_inference.main()
    if not ti_status == True:
        print(f"pc: transform and inference returned bad status: {ti_status}")

    print(f'\npc: Finished all processes. Mission Complete!')

if __name__ == "__main__":
    main()