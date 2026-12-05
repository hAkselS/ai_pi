# AI PI Config

## Use these parameters to contorl the operation of ai_pi! :D 

## IMPORTANT: ALWAYS SET MISSION_MODE TRUE BEFORE FLIGHT!
##### Mission mode is helps testing by preventing certain functions from running (like shutdown or clock set) in a benchtop scenario. 
MISSION_MODE: True

### Directories & Paths
#### Make sure to update these directories on the Raspberry Pi! 
SSD_DIR: 2024_descent
SERIAL_PORT: /dev/ttys001
WISPR3_DATA_DIR: FKW_detector/2024_descent

#### These directories should not need to change... ever 
DATABASE_DIR: database
DATABASE_FILE: file_tracker.db
MODEL_PATH: models/fkw_whistle_classifier_2.0.pt


### Parameters
#### User Defined Parameters
SAMPLE_EVERY_X_FILES: 5
NUMBER_OF_SAMPLES: 100
OLDEST_SAMPLE_IN_DAYS: 3 

#### Parameters used to talk to WISPR
BAUD_RATE: 9600
TERMINATOR: "\r"
DELIMITER: ','
PROMPT: P>

### State Variables Used by Multiple Scripts
DIVE_CLIMB: a
DATE_TIME: '2026-08-19 20:59:20'