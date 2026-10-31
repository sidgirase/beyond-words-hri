"""
Camera Stream Manager for Stretch 2 Single Head Camera
Handles the Intel RealSense D435i mounted on the pan/tilt head.
Features:
- Native RealSense RGB stream capture via `pyrealsense2` (if installed on robot)
- OpenCV V4L2 capture (/dev/video*) (if cv2 is installed)
- Pure-Python PIL fallback (zero system dependency crash)
- REAL-TIME VISUAL HAND & OBJECT TRACKING:
  - Detects Stretch 2 gripper hand in the camera FOV
  - Detects candidate tabletop objects (red cup, blue cup, bowl)
  - Computes visual delta vector (du, dv) between hand and target
  - Overlays real-time HUD (crosshairs, bounding boxes, visual guidance lines)
- MJPEG HTTP generator for streaming live video directly into the web GUI.
"""

import time
import io
import logging
import threading
from typing import Optional, Generator, Tuple, Dict, Any

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger("CameraStream")

# 1. Check pyrealsense2
HAS_REALSENSE = False
try:
    import pyrealsense2 as rs
    HAS_REALSENSE = True
except ImportError:
    pass

# 2. Check OpenCV
HAS_CV2 = False
try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    pass

# 3. Check Pillow
HAS_PIL = False
try:
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    HAS_PIL = True
except ImportError:
    pass


class CameraStream:
    """
    RealSense D435i stream manager with real-time Hand & Object visual tracking.
    """

    def __init__(self, width: int = 640, height: int = 480, fps: int = 30, device_index: int = 0):
        self.width = width
        self.height = height
        self.fps = fps
        self.device_index = device_index
        
        self.rs_pipeline = None
        self.cv_capture = None
        self.is_running = False
        self.latest_frame = None
        self._lock = threading.Lock()
        self.mode = "INITIALIZING"

        # Real-time visual tracking state
        self.active_target_name = "red cup"
        self.tracking_state: Dict[str, Any] = {
            "hand_visible": False,
            "hand_px": (320, 380),
            "objects": {
                "red cup": (175, 275),
                "blue cup": (465, 275),
                "bowl": (320, 340)
            },
            "active_target": "red cup",
            "delta_px": (-145, -105)
        }

    def start(self) -> bool:
        """Start capturing from RealSense or fallback."""
        if self.is_running:
            return True

        # 1. Attempt Intel RealSense pipeline
        if HAS_REALSENSE:
            try:
                logger.info("Connecting to Intel RealSense D435i via pyrealsense2...")
                self.rs_pipeline = rs.pipeline()
                config = rs.config()
                config.enable_stream(rs.stream.color, self.width, self.height, rs.format.bgr8, self.fps)
                self.rs_pipeline.start(config)
                self.mode = "REALSENSE"
                self.is_running = True
                logger.info("RealSense D435i camera pipeline started successfully.")
                self._start_capture_thread()
                return True
            except Exception as e:
                logger.warning(f"RealSense D435i start failed: {e}. Trying UVC fallback.")
                self.rs_pipeline = None

        # 2. Attempt standard OpenCV camera
        if HAS_CV2:
            try:
                self.cv_capture = cv2.VideoCapture(self.device_index)
                if self.cv_capture.isOpened():
                    self.cv_capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                    self.cv_capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    ret, frame = self.cv_capture.read()
                    if ret and frame is not None:
                        self.mode = "OPENCV_UVC"
                        self.is_running = True
                        logger.info(f"OpenCV camera opened on device {self.device_index}.")
                        self._start_capture_thread()
                        return True
                    else:
                        self.cv_capture.release()
                        self.cv_capture = None
            except Exception as e:
                logger.warning(f"OpenCV camera open failed: {e}")

        # 3. Fallback to synthetic HUD stream
        self.mode = "SYNTHETIC_HUD"
        self.is_running = True
        logger.info("Starting synthetic camera feed with tabletop objects HUD.")
        self._start_capture_thread()
        return True

    def _start_capture_thread(self):
        t = threading.Thread(target=self._capture_loop, daemon=True)
        t.start()

    def _capture_loop(self):
        frame_count = 0
        while self.is_running:
            raw_frame = None
            if self.mode == "REALSENSE" and self.rs_pipeline and HAS_REALSENSE and HAS_CV2:
                try:
                    frames = self.rs_pipeline.wait_for_frames(timeout_ms=1000)
                    color_frame = frames.get_color_frame()
                    if color_frame:
                        raw_frame = np.asanyarray(color_frame.get_data())
                except Exception as e:
                    logger.debug(f"Frame dropped: {e}")

            elif self.mode == "OPENCV_UVC" and self.cv_capture and HAS_CV2:
                ret, raw = self.cv_capture.read()
                if ret and raw is not None:
                    raw_frame = raw

            if raw_frame is None:
                # Generate synthetic scene
                annotated_frame = self._generate_synthetic_scene(frame_count)
            else:
                # Process real-time hand-eye tracking annotations on real camera frame
                annotated_frame = self._annotate_real_frame(raw_frame, frame_count)

            frame_count += 1
            with self._lock:
                self.latest_frame = annotated_frame
            time.sleep(1.0 / self.fps)

    def _annotate_real_frame(self, frame, count: int):
        """Processes real camera frame: detects hand and candidate objects, overlays HUD."""
        if not HAS_CV2:
            return frame

        annotated = frame.copy()
        h, w = frame.shape[:2]

        # 1. Color segmentation to detect objects in the real scene
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Red mask
        mask_r1 = cv2.inRange(hsv, np.array([0, 100, 70]), np.array([10, 255, 255]))
        mask_r2 = cv2.inRange(hsv, np.array([170, 100, 70]), np.array([180, 255, 255]))
        mask_red = mask_r1 | mask_r2

        # Blue mask
        mask_blue = cv2.inRange(hsv, np.array([100, 100, 70]), np.array([130, 255, 255]))

        # Find Red Cup Centroid
        red_px = (int(w * 0.28), int(h * 0.58))
        contours_r, _ = cv2.findContours(mask_red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours_r:
            c_max = max(contours_r, key=cv2.contourArea)
            if cv2.contourArea(c_max) > 150:
                M = cv2.moments(c_max)
                if M["m00"] > 0:
                    red_px = (int(M["m10"] / M["m00"]), int(M["m01"] / M["m00"]))

        # Find Blue Cup Centroid
        blue_px = (int(w * 0.72), int(h * 0.58))
        contours_b, _ = cv2.findContours(mask_blue, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours_b:
            c_max = max(contours_b, key=cv2.contourArea)
            if cv2.contourArea(c_max) > 150:
                M = cv2.moments(c_max)
                if M["m00"] > 0:
                    blue_px = (int(M["m10"] / M["m00"]), int(M["m01"] / M["m00"]))

        # 2. Hand / Gripper Detection (lower-right region of camera frame where Stretch arm extends)
        # Check dark rubber fingertip / gripper body
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        lower_region = gray[int(h * 0.45):, :]
        _, dark_mask = cv2.threshold(lower_region, 50, 255, cv2.THRESH_BINARY_INV)
        contours_hand, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        hand_px = (int(w * 0.50), int(h * 0.80))
        hand_visible = False
        if contours_hand:
            c_hand = max(contours_hand, key=cv2.contourArea)
            if cv2.contourArea(c_hand) > 400:
                M = cv2.moments(c_hand)
                if M["m00"] > 0:
                    hand_px = (int(M["m10"] / M["m00"]), int(M["m01"] / M["m00"]) + int(h * 0.45))
                    hand_visible = True

        # Target object coordinates
        target_name = self.active_target_name
        target_px = red_px if "red" in target_name else blue_px

        # Update tracking state
        with self._lock:
            self.tracking_state = {
                "hand_visible": hand_visible,
                "hand_px": hand_px,
                "objects": {
                    "red cup": red_px,
                    "blue cup": blue_px
                },
                "active_target": target_name,
                "delta_px": (target_px[0] - hand_px[0], target_px[1] - hand_px[1])
            }

        # 3. Draw Visual Conditioning Overlays onto live frame
        # Bounding box on Red Cup
        cv2.rectangle(annotated, (red_px[0] - 35, red_px[1] - 40), (red_px[0] + 35, red_px[1] + 40), (0, 0, 255), 2)
        cv2.putText(annotated, "RED CUP (Target A)", (red_px[0] - 45, red_px[1] - 48), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1)

        # Bounding box on Blue Cup
        cv2.rectangle(annotated, (blue_px[0] - 35, blue_px[1] - 40), (blue_px[0] + 35, blue_px[1] + 40), (255, 120, 0), 2)
        cv2.putText(annotated, "BLUE CUP (Target B)", (blue_px[0] - 45, blue_px[1] - 48), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 120, 0), 1)

        # Draw Hand Crosshair / Bounding Tracker
        hand_color = (0, 255, 0) if hand_visible else (0, 200, 255)
        hx, hy = hand_px
        cv2.circle(annotated, (hx, hy), 18, hand_color, 2)
        cv2.drawMarker(annotated, (hx, hy), hand_color, markerType=cv2.MARKER_CROSS, markerSize=25, thickness=2)
        status_txt = "GRIPPER [IN FOV]" if hand_visible else "GRIPPER [PREDICTED]"
        cv2.putText(annotated, status_txt, (hx - 50, hy + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.45, hand_color, 1)

        # Draw Visual Alignment Guidance Line from Hand to Active Target
        tx, ty = target_px
        cv2.line(annotated, (hx, hy), (tx, ty), (0, 255, 255), 1, lineType=cv2.LINE_AA)
        mid_x, mid_y = int((hx + tx) / 2), int((hy + ty) / 2)
        cv2.putText(annotated, f"dx:{tx-hx}px dy:{ty-hy}px", (mid_x + 5, mid_y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)

        # HUD Header Banner
        cv2.rectangle(annotated, (0, 0), (w, 35), (20, 20, 20), -1)
        vis_tag = "HAND IN FOV: YES" if hand_visible else "HAND IN FOV: LOOKING"
        cv2.putText(annotated, f"VLA CONDITIONING | {vis_tag} | TARGET: {target_name.upper()}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 150), 1)

        return annotated

    def _generate_synthetic_scene(self, count: int):
        """Creates a mock tabletop scene with simulated hand-eye tracking."""
        if HAS_CV2:
            img = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            img[int(self.height * 0.4):, :] = (45, 45, 50)
            img[:int(self.height * 0.4), :] = (20, 20, 25)
            cv2.line(img, (0, int(self.height * 0.4)), (self.width, int(self.height * 0.4)), (80, 80, 85), 2)

            # Red Cup
            cv2.rectangle(img, (140, 230), (210, 320), (40, 40, 210), -1)
            cv2.putText(img, "Red Cup (A)", (130, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            # Blue Cup
            cv2.rectangle(img, (430, 230), (500, 320), (210, 100, 40), -1)
            cv2.putText(img, "Blue Cup (B)", (420, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            # Simulated Hand Gripper Position
            hand_x = int(320 + 80 * np.sin(count * 0.05))
            hand_y = int(380 - 30 * np.cos(count * 0.05))
            cv2.circle(img, (hand_x, hand_y), 18, (0, 255, 0), 2)
            cv2.drawMarker(img, (hand_x, hand_y), (0, 255, 0), markerType=cv2.MARKER_CROSS, markerSize=25, thickness=2)
            cv2.putText(img, "GRIPPER [IN FOV]", (hand_x - 45, hand_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1)

            # Visual alignment line
            target_x, target_y = (175, 275) if "red" in self.active_target_name else (465, 275)
            cv2.line(img, (hand_x, hand_y), (target_x, target_y), (0, 255, 255), 1)

            # Top HUD
            cv2.rectangle(img, (0, 0), (self.width, 35), (20, 20, 20), -1)
            cv2.putText(img, f"VLA CONDITIONING | HAND IN FOV: YES | TARGET: {self.active_target_name.upper()}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 150), 1)
            return img

        elif HAS_PIL:
            img = Image.new("RGB", (self.width, self.height), (20, 20, 25))
            draw = ImageDraw.Draw(img)
            draw.rectangle([0, int(self.height * 0.4), self.width, self.height], fill=(45, 45, 50))
            draw.line([(0, int(self.height * 0.4)), (self.width, int(self.height * 0.4))], fill=(80, 80, 85), width=2)
            draw.rectangle([140, 230, 210, 320], fill=(210, 40, 40))
            draw.text((130, 210), "Red Cup (A)", fill=(255, 255, 255))
            draw.rectangle([430, 230, 500, 320], fill=(40, 100, 210))
            draw.text((420, 210), "Blue Cup (B)", fill=(255, 255, 255))
            draw.text((15, 15), f"VLA CONDITIONING | HAND-EYE ALIGNMENT ACTIVE", fill=(0, 255, 150))
            return img
        else:
            return None

    def set_active_target(self, target_name: str):
        self.active_target_name = target_name.lower()

    def get_visual_tracking_state(self) -> Dict[str, Any]:
        """Returns the current visual tracking state for VLA policy conditioning."""
        with self._lock:
            return self.tracking_state.copy()

    def get_latest_frame(self):
        with self._lock:
            return self.latest_frame

    def generate_mjpeg(self) -> Generator[bytes, None, None]:
        while self.is_running:
            frame = self.get_latest_frame()
            if frame is not None:
                jpeg_bytes = None
                if HAS_CV2 and isinstance(frame, np.ndarray):
                    ret, jpeg = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                    if ret:
                        jpeg_bytes = jpeg.tobytes()
                elif HAS_PIL:
                    if isinstance(frame, Image.Image):
                        buf = io.BytesIO()
                        frame.save(buf, format="JPEG", quality=75)
                        jpeg_bytes = buf.getvalue()
                    elif isinstance(frame, np.ndarray):
                        pil_img = Image.fromarray(frame)
                        buf = io.BytesIO()
                        pil_img.save(buf, format="JPEG", quality=75)
                        jpeg_bytes = buf.getvalue()

                if jpeg_bytes:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + jpeg_bytes + b'\r\n')
            time.sleep(0.04)

    def stop(self):
        self.is_running = False
        if self.rs_pipeline:
            try: self.rs_pipeline.stop()
            except Exception: pass
            self.rs_pipeline = None

        if self.cv_capture:
            try: self.cv_capture.release()
            except Exception: pass
            self.cv_capture = None
        logger.info("Camera stream stopped.")


if __name__ == '__main__':
    cam = CameraStream()
    cam.start()
    time.sleep(0.5)
    f = cam.get_latest_frame()
    print("Camera initialized with tracking. Frame:", type(f))
    cam.stop()
