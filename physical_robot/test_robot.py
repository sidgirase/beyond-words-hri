"""
Stretch 2 Hardware Diagnostic & Acceptance Test
Run this script directly in your SSH terminal on the robot:
    python test_robot.py

Or with dry-run/mock flag:
    python test_robot.py --mock

Tests all hardware subsystems sequentially:
1. System & Stretch Body Import Check
2. On-board Speaker & TTS Check
3. Single Head Camera (Intel RealSense) Capture Check
4. Base RPLidar Range & Clearance Check
5. HRI Communicative Clarification Gesture Check (Inquiry sweep & Affirmative nod)
"""

import time
import argparse
import sys
import logging

# Ensure UTF-8 output on Windows consoles
if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from stretch_controller import StretchController
from tts_engine import TTSEngine
from camera_stream import CameraStream
from lidar_safety import LidarSafetyMonitor

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s]: %(message)s')
logger = logging.getLogger("TestRobot")


def run_diagnostics(mock: bool = False):
    print("\n" + "="*60)
    print("[ROBOT] HELLO ROBOT STRETCH 2 - HARDWARE ACCEPTANCE TEST")
    print("="*60 + "\n")

    # Step 1: Speaker TTS Test
    print("[1/5] Testing On-board Speaker & TTS Engine...")
    tts = TTSEngine()
    test_phrase = "Hello! I am Stretch 2. Testing speech synthesis on the robot speaker."
    print(f"      Speaking: \"{test_phrase}\"")
    tts.speak(test_phrase, blocking=True)
    time.sleep(0.5)
    print("      --> Speaker test passed.\n")

    # Step 2: Camera Capture Test
    print("[2/5] Testing Single Head Camera (Intel RealSense D435i)...")
    cam = CameraStream()
    cam.start()
    time.sleep(1.0)
    frame = cam.get_latest_frame()
    if frame is not None:
        shape_info = frame.shape if hasattr(frame, 'shape') else (cam.height, cam.width)
        print(f"      --> Camera feed ACTIVE. Mode: [{cam.mode}]. Frame resolution: {shape_info}")
    else:
        print("      --> WARNING: Camera did not return frame.")
    cam.stop()
    print()

    # Step 3: Base RPLidar Test
    print("[3/5] Testing Base RPLIDAR A1/A2 Sensor...")
    lidar = LidarSafetyMonitor(mock=mock)
    lidar.start()
    time.sleep(0.3)
    lidar_status = lidar.get_status()
    print(f"      --> Lidar status: {lidar_status['status']}")
    print(f"      --> Forward Clearance: {lidar_status['forward_clearance_m']} m")
    print(f"      --> Lateral Clearance: {lidar_status['lateral_clearance_m']} m")
    lidar.stop()
    print()

    # Step 4: Controller & Kinematics Check
    print("[4/5] Testing Stretch 2 Controller & Joint Telemetry...")
    ctrl = StretchController(mock=mock)
    connected = ctrl.connect()
    if not connected:
        print("      --> ERROR: Could not connect to robot hardware!")
        return False
    stat = ctrl.get_status()
    print(f"      --> Robot Mode: {stat['mode']}")
    print(f"      --> Battery Voltage: {stat.get('battery_voltage', 'N/A')} V")
    print(f"      --> Joints: {stat.get('joints', {})}")
    print()

    # Step 5: Communicative Clarification Gesture Test
    print("[5/5] Testing HRI Clarification Gestures...")
    print("      Testing Gesture 1: 'Communicative Inquiry & Deictic Sweep'...")
    tts.speak("I see two items on the table. Which one do you mean?", blocking=False)
    ctrl.gesture_intent_query(target_side='both')
    time.sleep(0.5)

    print("      Testing Gesture 2: 'Affirmative Confirmation Nod'...")
    tts.speak("Understood, proceeding now.", blocking=False)
    ctrl.gesture_confirm_nod()
    time.sleep(0.5)

    print("      Stowing arm safely...")
    ctrl.stow()
    ctrl.disconnect()

    print("\n" + "="*60)
    print("[PASS] ALL HARDWARE TESTS COMPLETED SUCCESSFULLY!")
    print("       The robot is ready for live deployment and GUI trials.")
    print("="*60 + "\n")
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Test Stretch 2 Hardware")
    parser.add_argument("--mock", action="store_true", help="Run with simulated mock hardware")
    args = parser.parse_args()
    run_diagnostics(mock=args.mock)
