# Stretch 2 Robot Physical Deployment Guide

This directory contains the deployment stack for the **Hello Robot Stretch 2** mobile manipulator.
It connects the physical robot (single head camera, mobile base, mast lift, arm, wrist, gripper, and base RPLidar) to the local HRI web GUI over your shared local Wi-Fi network.

---

## Network Architecture

```
+------------------------------------+          Wi-Fi Network (192.168.1.x)          +------------------------------------+
|            Local Computer          |                                               |        Stretch 2 Robot             |
|         IP: 192.168.1.18           | <===========================================> |       IP: 192.168.1.17             |
|                                    |                                               |                                    |
|  - Web Browser (Kiosk / User Study)|     HTTP REST Commands & Web Speech STT       |  - robot_server.py (port 5001)     |
|  - Flask GUI Server (port 5000)    | --------------------------------------------> |  - stretch_body (Joint Controller) |
|  - RealSense MJPEG Video Player    | <-------------------------------------------- |  - RealSense D435i Head Camera     |
|                                    |            MJPEG Camera Stream                |  - RPLidar Base Safety Interlock   |
|                                    |                                               |  - On-Board Speaker (TTS Engine)   |
|                                    |                                               |  - Expressive Gesture Generator    |
+------------------------------------+                                               +------------------------------------+
```

---

## Step 1: Safe Environment Verification on Stretch 2

In your SSH terminal (`ssh hello-robot@192.168.1.17`), run this **read-only** check to verify existing drivers without modifying any system packages:

```bash
# 1. Check Python version & stretch_body installation
python3 --version
python3 -c "import stretch_body.robot as r; print('✅ stretch_body found!')"

# 2. Check RealSense head camera & UVC video devices
ls -l /dev/video*
python3 -c "import pyrealsense2 as rs; print('✅ pyrealsense2 found!')" 2>/dev/null || echo "ℹ️ pyrealsense2 not in global python3, OpenCV fallback will be used"

# 3. Check on-board audio speaker tools (espeak / spd-say / ALSA)
which espeak spd-say aplay

# 4. Check RPLidar base device
ls -l /dev/hello-lrf 2>/dev/null || ls -l /dev/ttyUSB*
```

---

## Step 2: Sync Code to Stretch 2

From your local machine (in `c:\Users\sgirase3\Documents\HRI\HRI_Project`), copy the `physical_robot` folder to the robot:

```powershell
scp -r physical_robot hello-robot@192.168.1.17:~/physical_robot
```

---

## Step 3: Run Hardware Diagnostic Test on Robot

In your SSH terminal on Stretch 2:

```bash
cd ~/physical_robot
python3 test_robot.py
```

This safely tests:
1. **On-board Speaker & TTS**: Speaks a test greeting through the Stretch speaker.
2. **RealSense Camera**: Captures a test frame from the head camera.
3. **Base RPLidar**: Reads obstacle clearance.
4. **Stretch Controller**: Pings mast lift, arm, wrist, and head joints.
5. **Communicative Clarification Gestures**: Executes the **Inquiry & Deictic Sweep** gesture and the **Affirmative Confirmation Nod**.

---

## Step 4: Start the Robot Server on Stretch 2

In your SSH terminal on Stretch 2:

```bash
cd ~/physical_robot
python3 robot_server.py --port 5001
```

The server will listen on `http://0.0.0.0:5001` and expose:
* `GET /status` — Real-time telemetry (joints, battery, lidar clearance).
* `GET /video_feed` — Live MJPEG stream from the RealSense head camera.
* `POST /api/execute` — Multi-modal VLA condition executor (`immediate`, `audio`, `gesture`, `hybrid`).
* `POST /api/gesture` — Direct gesture triggers (`inquiry_sweep`, `nod`, `shrug`).
* `POST /api/speak` — Direct TTS trigger.

---

## Step 5: Start the Web GUI on Your Local Computer

On your local machine:

```powershell
cd c:\Users\sgirase3\Documents\HRI\HRI_Project\interface
.\.venv\Scripts\python app.py
```

Open your browser to: **`http://localhost:5000`**

1. Log in with password: `hri2026`.
2. Look at the top-right status pill in the Dashboard: it will display `🟢 Stretch 2 Hardware Online`.
3. Test the Speaker and Gestures directly using the diagnostic buttons in the Admin Panel.
4. Launch the participant session: the camera feed will stream live from the RealSense camera, and spoken / typed commands will condition the Stretch 2 robot directly!
