#!/bin/bash
echo "-- Starting ffem --"
source /home/ffem/ffem-env/bin/activate
python3 -m pip install /home/ffem/energy-metering/ --no-cache-dir
nohup python3 pduPublisher.py > console-out.log 2>&1 &
echo "-- View logging output with: tail -f console-out.log"
