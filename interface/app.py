import os
import sys
import json
import logging
from datetime import datetime
import urllib.request
import urllib.error
from flask import Flask, render_template, request, jsonify, Response

# Add physical_robot folder to sys.path for direct import fallback
PHYSICAL_ROBOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'physical_robot'))
if PHYSICAL_ROBOT_DIR not in sys.path:
    sys.path.insert(0, PHYSICAL_ROBOT_DIR)

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger("InterfaceServer")

app = Flask(__name__)
DB_FILE = os.path.join(os.path.dirname(__file__), 'database.json')

# Target Stretch 2 Robot Server URL (can be customized via Admin panel)
ROBOT_SERVER_URL = os.environ.get("STRETCH_ROBOT_URL", "http://192.168.1.17:5001")

# Fallback local subsystems if robot server on 192.168.1.17 is not yet started
_local_subsystems = None

def get_local_subsystems():
    global _local_subsystems
    if _local_subsystems is None:
        try:
            from stretch_controller import StretchController
            from tts_engine import TTSEngine
            from camera_stream import CameraStream
            from lidar_safety import LidarSafetyMonitor
            from vla_policy import VLAPolicyManager

            ctrl = StretchController(mock=True)
            ctrl.connect()
            tts = TTSEngine()
            lidar = LidarSafetyMonitor(mock=True)
            lidar.start()
            cam = CameraStream()
            cam.start()
            vla = VLAPolicyManager(controller=ctrl, tts=tts, lidar=lidar)

            _local_subsystems = {
                "ctrl": ctrl,
                "tts": tts,
                "lidar": lidar,
                "cam": cam,
                "vla": vla
            }
            logger.info("Local Stretch mock subsystems initialized for offline GUI testing.")
        except Exception as e:
            logger.error(f"Failed to initialize local fallback subsystems: {e}")
            _local_subsystems = False
    return _local_subsystems if isinstance(_local_subsystems, dict) else None


import io
import tarfile

@app.route('/api/download_robot_code')
def download_robot_code():
    """Serves a tar.gz bundle of physical_robot for 1-command download on Stretch 2."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(PHYSICAL_ROBOT_DIR, arcname="physical_robot")
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="application/gzip", headers={
        "Content-Disposition": "attachment; filename=physical_robot.tar.gz"
    })

def load_db():
    if not os.path.exists(DB_FILE):
        return []
    with open(DB_FILE, 'r') as f:
        try:
            return json.load(f)
        except Exception:
            return []

def save_db(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=4)


@app.route('/')
def index():
    return render_template('index.html')


# --- STUDY DATA PERSISTENCE ---
@app.route('/api/submit', methods=['POST'])
def submit():
    data = request.json or {}
    # Ignore test runs
    if data.get('user', {}).get('uuid') == 'test_user':
        return jsonify({"status": "success", "message": "Test data ignored."})
        
    data['timestamp'] = datetime.now().isoformat()
    db = load_db()
    db.append(data)
    save_db(db)
    return jsonify({"status": "success", "message": "Data saved locally."})


@app.route('/api/delete_user', methods=['POST'])
def delete_user():
    data = request.json or {}
    uuid_to_delete = data.get('uuid')
    db = load_db()
    db = [entry for entry in db if entry.get('user', {}).get('uuid') != uuid_to_delete]
    save_db(db)
    return jsonify({"status": "success", "message": f"Data for {uuid_to_delete} deleted."})


# --- STRETCH 2 PHYSICAL ROBOT API PROXY & INTEGRATION ---

@app.route('/api/robot/config', methods=['GET', 'POST'])
def robot_config():
    global ROBOT_SERVER_URL
    if request.method == 'POST':
        data = request.json or {}
        new_url = data.get('robot_url', '').strip()
        if new_url:
            if not new_url.startswith('http'):
                new_url = 'http://' + new_url
            ROBOT_SERVER_URL = new_url
            logger.info(f"Updated Stretch Robot Server URL to: {ROBOT_SERVER_URL}")
    return jsonify({"robot_url": ROBOT_SERVER_URL})


@app.route('/api/robot/status', methods=['GET'])
def robot_status():
    """Returns connectivity, joints, lidar, battery, and speech telemetry from Stretch 2."""
    # 1. Try querying remote robot server on 192.168.1.17:5001
    try:
        req = urllib.request.Request(f"{ROBOT_SERVER_URL}/status", headers={'User-Agent': 'HRI-GUI'})
        with urllib.request.urlopen(req, timeout=0.8) as response:
            if response.status == 200:
                data = json.loads(response.read().decode('utf-8'))
                data["backend"] = "REMOTE_STRETCH"
                data["server_url"] = ROBOT_SERVER_URL
                return jsonify(data)
    except Exception:
        pass

    # 2. Fall back to local controller / mock engine
    local = get_local_subsystems()
    if local:
        ctrl_stat = local["ctrl"].get_status()
        lidar_stat = local["lidar"].get_status()
        last_speech = local["tts"].get_last_utterance()
        cam_mode = local["cam"].mode
        return jsonify({
            "status": "online",
            "backend": "LOCAL_MOCK_FALLBACK",
            "server_url": ROBOT_SERVER_URL,
            "robot": ctrl_stat,
            "lidar": lidar_stat,
            "camera_mode": cam_mode,
            "last_spoken": last_speech,
            "waiting_for_clarification": local["vla"].waiting_for_clarification
        })

    return jsonify({
        "status": "offline",
        "backend": "NONE",
        "server_url": ROBOT_SERVER_URL,
        "message": f"Stretch 2 server at {ROBOT_SERVER_URL} is unreachable. Run robot_server.py on the robot.",
        "robot": {"connected": False, "mode": "DISCONNECTED", "joints": {}},
        "lidar": {"status": "OFFLINE"},
        "camera_mode": "OFFLINE",
        "last_spoken": "",
        "waiting_for_clarification": False
    }), 200


@app.route('/api/robot/video_feed')
def robot_video_feed():
    """Proxies MJPEG stream from Stretch 2 camera or local camera stream."""
    try:
        # Check remote video feed
        req = urllib.request.Request(f"{ROBOT_SERVER_URL}/video_feed", headers={'User-Agent': 'HRI-GUI'})
        remote_stream = urllib.request.urlopen(req, timeout=1.0)
        def generate_remote():
            try:
                while True:
                    chunk = remote_stream.read(4096)
                    if not chunk: break
                    yield chunk
            except Exception:
                pass
        return Response(generate_remote(), mimetype='multipart/x-mixed-replace; boundary=frame')
    except Exception:
        # Use local camera stream
        local = get_local_subsystems()
        if local and local["cam"]:
            return Response(local["cam"].generate_mjpeg(), mimetype='multipart/x-mixed-replace; boundary=frame')
        return "Camera unavailable", 503


@app.route('/api/robot/command', methods=['POST'])
def robot_command():
    """Sends natural language command conditioned on the experimental trial condition."""
    data = request.json or {}
    instruction = data.get("instruction", "").strip()
    condition = data.get("condition", "hybrid").strip()

    # Try remote robot server
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/execute",
            data=json.dumps({"instruction": instruction, "condition": condition}).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception as e:
        logger.warning(f"Remote command failed ({e}). Executing on local fallback...")

    # Fall back to local VLA policy manager
    local = get_local_subsystems()
    if local and local["vla"]:
        res = local["vla"].execute_command(instruction=instruction, condition=condition)
        return jsonify(res)

    return jsonify({"status": "error", "message": "No robot controller available."}), 500


@app.route('/api/robot/replay', methods=['POST'])
def robot_replay():
    """Replays the last clarification gesture/speech on the robot."""
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/replay",
            data=b"{}",
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception:
        local = get_local_subsystems()
        if local and local["vla"]:
            return jsonify(local["vla"].replay_last_action())
    return jsonify({"status": "error"}), 500


@app.route('/api/robot/test_tts', methods=['POST'])
def test_tts():
    """Tests speaker TTS on the Stretch 2 robot."""
    data = request.json or {}
    phrase = data.get("text", "Testing Stretch 2 on-board audio speaker. One, two, three.")
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/speak",
            data=json.dumps({"text": phrase}).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception:
        local = get_local_subsystems()
        if local and local["tts"]:
            local["tts"].speak(phrase, blocking=False)
            return jsonify({"status": "success", "spoken": phrase, "backend": "local"})
    return jsonify({"status": "error"}), 500


@app.route('/api/robot/test_gesture', methods=['POST'])
def test_gesture():
    """Tests communicative clarification gestures on Stretch 2."""
    data = request.json or {}
    gtype = data.get("type", "inquiry_sweep")
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/gesture",
            data=json.dumps({"type": gtype}).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception:
        local = get_local_subsystems()
        if local and local["ctrl"]:
            if gtype == "inquiry_sweep":
                local["ctrl"].gesture_intent_query()
            elif gtype == "nod":
                local["ctrl"].gesture_confirm_nod()
            elif gtype == "shrug":
                local["ctrl"].gesture_shrug()
            return jsonify({"status": "success", "gesture": gtype, "backend": "local"})
    return jsonify({"status": "error"}), 500


@app.route('/api/robot/stow', methods=['POST'])
def stow_robot():
    """Stows the arm for safe mobility."""
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/stow",
            data=b"{}",
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception:
        local = get_local_subsystems()
        if local and local["ctrl"]:
            local["ctrl"].stow()
            return jsonify({"status": "success", "backend": "local"})
    return jsonify({"status": "error"}), 500


@app.route('/api/robot/align_camera', methods=['POST'])
def proxy_align_camera():
    """Commands the Stretch 2 head to align camera directly with the hand & table."""
    data = request.json or {}
    try:
        req = urllib.request.Request(
            f"{ROBOT_SERVER_URL}/api/align_camera",
            data=json.dumps(data).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return jsonify(json.loads(resp.read().decode('utf-8')))
    except Exception:
        local = get_local_subsystems()
        if local and local["ctrl"]:
            local["ctrl"].align_camera_to_workspace()
            return jsonify({"status": "success", "backend": "local"})
    return jsonify({"status": "error"}), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
