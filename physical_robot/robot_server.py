"""
Stretch 2 Robot Server API
Lightweight HTTP & MJPEG streaming server for Hello Robot Stretch 2.
Runs on the robot (or host machine) and connects the real hardware to the HRI web interface.

Endpoints:
- GET  /status          : Returns robot connection, joints, battery, and lidar state.
- GET  /video_feed      : Live MJPEG stream from the RealSense head camera.
- POST /api/execute     : Executes natural language instructions through the VLA policy under HRI conditions.
- POST /api/replay      : Replays the last clarification action (gesture / audio).
- POST /api/gesture     : Triggers communicative gestures (inquiry_sweep, nod, shrug).
- POST /api/speak       : Direct TTS speaker test.
- POST /api/stow        : Stows arm for safe mobility.
"""

import os
import sys
import json
import argparse
import logging
from typing import Dict, Any

from stretch_controller import StretchController
from tts_engine import TTSEngine
from camera_stream import CameraStream
from lidar_safety import LidarSafetyMonitor
from vla_policy import VLAPolicyManager

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger("RobotServer")

# Global subsystems
controller: StretchController = None
tts: TTSEngine = None
camera: CameraStream = None
lidar: LidarSafetyMonitor = None
vla: VLAPolicyManager = None

# Check Flask availability
HAS_FLASK = False
try:
    from flask import Flask, request, jsonify, Response
    HAS_FLASK = True
except ImportError:
    logger.warning("Flask not installed. Using standard library http.server fallback.")


# =============================================================================
# FLASK IMPLEMENTATION (When Flask is available)
# =============================================================================
if HAS_FLASK:
    app = Flask(__name__)

    @app.after_request
    def add_cors_headers(response):
        response.headers['Access-Control-Allow-Origin'] = '*'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
        response.headers['Access-Control-Allow-Methods'] = 'GET,POST,OPTIONS'
        return response

    @app.route('/', defaults={'path': ''}, methods=['OPTIONS'])
    @app.route('/<path:path>', methods=['OPTIONS'])
    def options_handler(path):
        return ('', 204)

    @app.route('/status', methods=['GET'])
    def get_status():
        ctrl_stat = controller.get_status() if controller else {"connected": False}
        lidar_stat = lidar.get_status() if lidar else {}
        last_speech = tts.get_last_utterance() if tts else ""
        cam_mode = camera.mode if camera else "OFFLINE"

        return jsonify({
            "status": "online",
            "robot": ctrl_stat,
            "lidar": lidar_stat,
            "camera_mode": cam_mode,
            "last_spoken": last_speech,
            "waiting_for_clarification": vla.waiting_for_clarification if vla else False
        })

    @app.route('/video_feed')
    def video_feed():
        if not camera or not camera.is_running:
            return "Camera offline", 503
        return Response(camera.generate_mjpeg(), mimetype='multipart/x-mixed-replace; boundary=frame')

    @app.route('/api/execute', methods=['POST'])
    def execute_instruction():
        data = request.json or {}
        instruction = data.get("instruction", "").strip()
        condition = data.get("condition", "hybrid").strip()

        if not instruction:
            return jsonify({"status": "error", "message": "Instruction is required."}), 400

        frame = camera.get_latest_frame() if camera else None
        result = vla.execute_command(instruction=instruction, condition=condition, rgb_image=frame)
        return jsonify(result)

    @app.route('/api/replay', methods=['POST'])
    def replay_action():
        result = vla.replay_last_action()
        return jsonify(result)

    @app.route('/api/gesture', methods=['POST'])
    def trigger_gesture():
        data = request.json or {}
        gtype = data.get("type", "inquiry_sweep")
        side = data.get("side", "both")

        if gtype in ("inquiry_sweep", "query"):
            controller.gesture_intent_query(target_side=side)
        elif gtype == "nod":
            controller.gesture_confirm_nod()
        elif gtype == "shrug":
            controller.gesture_shrug()
        elif gtype == "ready":
            controller.reset_to_ready()
        else:
            return jsonify({"status": "error", "message": f"Unknown gesture type: {gtype}"}), 400

        return jsonify({"status": "success", "gesture": gtype})

    @app.route('/api/speak', methods=['POST'])
    def trigger_speech():
        data = request.json or {}
        text = data.get("text", "").strip()
        if not text:
            return jsonify({"status": "error", "message": "Text is required."}), 400

        success = tts.speak(text, blocking=False)
        return jsonify({"status": "success", "spoken": text, "executed": success})

    @app.route('/api/stow', methods=['POST'])
    def stow_robot():
        success = controller.stow()
        return jsonify({"status": "success" if success else "error"})

    @app.route('/api/align_camera', methods=['POST'])
    def align_camera():
        data = request.json or {}
        mode = data.get("mode", "workspace")
        if mode == "hand":
            controller.align_camera_to_hand()
        else:
            controller.align_camera_to_workspace()
        return jsonify({"status": "success", "mode": mode})


# =============================================================================
# ZERO-DEPENDENCY HTTP.SERVER FALLBACK (When Flask is not installed)
# =============================================================================
else:
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class ZeroDepRobotHandler(BaseHTTPRequestHandler):
        def _send_cors(self, code=200, content_type="application/json"):
            self.send_response(code)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Content-Type", content_type)
            self.end_headers()

        def do_OPTIONS(self):
            self._send_cors(204)

        def do_GET(self):
            if self.path == "/status":
                ctrl_stat = controller.get_status() if controller else {"connected": False}
                lidar_stat = lidar.get_status() if lidar else {}
                resp = {
                    "status": "online",
                    "robot": ctrl_stat,
                    "lidar": lidar_stat,
                    "camera_mode": camera.mode if camera else "OFFLINE",
                    "last_spoken": tts.get_last_utterance() if tts else "",
                    "waiting_for_clarification": vla.waiting_for_clarification if vla else False
                }
                self._send_cors(200)
                self.wfile.write(json.dumps(resp).encode("utf-8"))

            elif self.path == "/video_feed":
                if not camera or not camera.is_running:
                    self._send_cors(503, "text/plain")
                    self.wfile.write(b"Camera offline")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                try:
                    for chunk in camera.generate_mjpeg():
                        self.wfile.write(chunk)
                except Exception:
                    pass
            else:
                self._send_cors(404, "text/plain")
                self.wfile.write(b"Not found")

        def do_POST(self):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                data = json.loads(body)
            except Exception:
                data = {}

            if self.path == "/api/execute":
                instruction = data.get("instruction", "").strip()
                condition = data.get("condition", "hybrid").strip()
                frame = camera.get_latest_frame() if camera else None
                result = vla.execute_command(instruction=instruction, condition=condition, rgb_image=frame)
                self._send_cors(200)
                self.wfile.write(json.dumps(result).encode("utf-8"))

            elif self.path == "/api/replay":
                result = vla.replay_last_action()
                self._send_cors(200)
                self.wfile.write(json.dumps(result).encode("utf-8"))

            elif self.path == "/api/gesture":
                gtype = data.get("type", "inquiry_sweep")
                if gtype in ("inquiry_sweep", "query"):
                    controller.gesture_intent_query(target_side=data.get("side", "both"))
                elif gtype == "nod":
                    controller.gesture_confirm_nod()
                elif gtype == "shrug":
                    controller.gesture_shrug()
                elif gtype == "ready":
                    controller.reset_to_ready()
                self._send_cors(200)
                self.wfile.write(json.dumps({"status": "success", "gesture": gtype}).encode("utf-8"))

            elif self.path == "/api/speak":
                text = data.get("text", "")
                success = tts.speak(text, blocking=False)
                self._send_cors(200)
                self.wfile.write(json.dumps({"status": "success", "spoken": text, "executed": success}).encode("utf-8"))

            elif self.path == "/api/stow":
                success = controller.stow()
                self._send_cors(200)
                self.wfile.write(json.dumps({"status": "success" if success else "error"}).encode("utf-8"))

            else:
                self._send_cors(404)
                self.wfile.write(b"{}")


def init_subsystems(mock: bool = False, cam_index: int = 0):
    global controller, tts, camera, lidar, vla

    logger.info(f"Initializing Stretch 2 subsystems (mock={mock})...")
    controller = StretchController(mock=mock)
    controller.connect()

    tts = TTSEngine()
    lidar = LidarSafetyMonitor(mock=mock)
    lidar.start()

    camera = CameraStream(device_index=cam_index)
    camera.start()

    vla = VLAPolicyManager(controller=controller, tts=tts, lidar=lidar, camera=camera)
    
    # Immediately position camera head to look directly at the tabletop workspace and hand
    logger.info("Auto-Gaze: Aligning head camera to tabletop workspace and hand...")
    controller.align_camera_to_workspace()
    logger.info("All Stretch 2 robot subsystems initialized with Hand-Eye Gaze.")


def main():
    parser = argparse.ArgumentParser(description="Stretch 2 Robot Server")
    parser.add_argument("--mock", action="store_true", help="Force mock mode without physical hardware")
    parser.add_argument("--port", type=int, default=5001, help="Server port (default: 5001)")
    parser.add_argument("--cam_index", type=int, default=0, help="Camera device index")
    args = parser.parse_args()

    init_subsystems(mock=args.mock, cam_index=args.cam_index)
    logger.info(f"Starting Stretch 2 Robot Server on port {args.port} (Flask={HAS_FLASK})...")

    if HAS_FLASK:
        app.run(host="0.0.0.0", port=args.port, debug=False)
    else:
        server = HTTPServer(("0.0.0.0", args.port), ZeroDepRobotHandler)
        server.serve_forever()


if __name__ == '__main__':
    main()
