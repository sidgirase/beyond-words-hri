"""
Stretch 2 Robot Controller
Provides safe hardware control for Hello Robot Stretch 2 via stretch_body.
Supports:
- Mobile Base (linear translation, rotation, velocity)
- Mast Lift (prismatic vertical axis)
- Telescoping Arm (horizontal extension)
- Wrist & Gripper (yaw, pitch, roll, pinch)
- Pan/Tilt Head (camera orientation)
- Base Lidar collision monitoring integration
- Expressive HRI Communicative Gestures (Inquiry sweep, deictic pointing, shrug, nod)
- Mock mode fallback for safe development without hardware attached.
"""

import time
import logging
import math
from typing import Dict, Any, Optional, Tuple

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger("StretchController")

# Try importing native stretch_body; fall back to Mock if not on the physical robot
HAS_STRETCH_BODY = False
try:
    import stretch_body.robot
    HAS_STRETCH_BODY = True
    logger.info("Found native stretch_body package. Hardware interface enabled.")
except ImportError:
    logger.warning("stretch_body not found on this machine. Running in MOCK / DRY-RUN mode.")


class StretchController:
    """
    Unified controller for Hello Robot Stretch 2.
    Adheres strictly to Stretch 2 kinematic bounds:
    - Lift: 0.0 m (bottom) to 1.10 m (top)
    - Arm: 0.0 m (retracted) to 0.52 m (fully extended)
    - Wrist Yaw: -1.75 rad to 4.36 rad
    - Head Pan: -4.0 rad to 1.7 rad
    - Head Tilt: -1.5 rad to 0.4 rad
    - Gripper: -100% (closed) to 50% / 100% (open)
    """

    # Kinematic limits (meters / radians)
    LIMITS = {
        'lift': (0.15, 1.05),        # Conservative soft limits (hard: 0.0 - 1.10)
        'arm': (0.00, 0.50),         # Conservative soft limits (hard: 0.0 - 0.52)
        'wrist_yaw': (-1.70, 4.30),
        'wrist_pitch': (-1.50, 0.50),
        'wrist_roll': (-3.14, 3.14),
        'head_pan': (-3.80, 1.50),
        'head_tilt': (-1.40, 0.35),
        'gripper': (-100.0, 50.0),   # stretch_gripper percentage
    }

    def __init__(self, mock: bool = False, enable_lidar: bool = True):
        self.mock = mock or (not HAS_STRETCH_BODY)
        self.robot = None
        self.is_connected = False
        self.enable_lidar = enable_lidar
        self.last_status: Dict[str, Any] = {}

        # Simulated joint states for mock mode
        self.sim_state = {
            'lift': 0.60,
            'arm': 0.05,
            'wrist_yaw': 0.0,
            'wrist_pitch': 0.0,
            'wrist_roll': 0.0,
            'head_pan': 0.0,
            'head_tilt': -0.2,
            'gripper': 0.0,
            'base_x': 0.0,
            'base_y': 0.0,
            'base_theta': 0.0
        }

    def connect(self) -> bool:
        """Initialize the stretch robot safely without modifying any config files."""
        if self.mock:
            logger.info("[MOCK] Initialized virtual Stretch 2 robot controller.")
            self.is_connected = True
            return True

        try:
            logger.info("Initializing connection to Hello Robot Stretch 2 hardware...")
            self.robot = stretch_body.robot.Robot()
            if not self.robot.startup():
                logger.error("Failed to startup Stretch 2 robot! Check e-stop and power switches.")
                self.is_connected = False
                return False

            self.is_connected = True
            logger.info("Successfully connected to Stretch 2 robot.")
            return True
        except Exception as e:
            logger.error(f"Exception while connecting to Stretch 2: {e}")
            logger.warning("Failing over to MOCK mode for safety.")
            self.mock = True
            self.is_connected = True
            return True

    def disconnect(self):
        """Safely shut down the robot connection."""
        if self.robot is not None and not self.mock:
            try:
                self.robot.stop()
            except Exception as e:
                logger.error(f"Error stopping robot: {e}")
        self.is_connected = False
        logger.info("Stretch controller disconnected.")

    def get_status(self) -> Dict[str, Any]:
        """Returns the current joint positions, battery, and connection status."""
        if self.mock or self.robot is None:
            return {
                'connected': self.is_connected,
                'mode': 'MOCK',
                'joints': self.sim_state.copy(),
                'battery_voltage': 12.6,
                'is_homed': True,
                'timestamp': time.time()
            }

        try:
            status = self.robot.get_status()
            joints = {
                'lift': status['lift']['pos'],
                'arm': status['arm']['pos'],
                'wrist_yaw': status['end_of_arm']['wrist_yaw']['pos'] if 'wrist_yaw' in status['end_of_arm'] else 0.0,
                'head_pan': status['head']['head_pan']['pos'],
                'head_tilt': status['head']['head_tilt']['pos'],
                'gripper': status['end_of_arm']['stretch_gripper']['pos'] if 'stretch_gripper' in status['end_of_arm'] else 0.0,
                'base_x': status['base']['x'],
                'base_y': status['base']['y'],
                'base_theta': status['base']['theta']
            }
            voltage = status.get('pimu', {}).get('voltage', 12.0)
            return {
                'connected': True,
                'mode': 'REAL_HARDWARE',
                'joints': joints,
                'battery_voltage': round(voltage, 2),
                'is_homed': self.robot.is_homed(),
                'timestamp': time.time()
            }
        except Exception as e:
            logger.error(f"Error reading robot status: {e}")
            return {'connected': False, 'mode': 'ERROR', 'error': str(e)}

    def home(self) -> bool:
        """Homes the robot joints if not already homed."""
        if self.mock:
            logger.info("[MOCK] Homing completed.")
            return True
        try:
            logger.info("Homing Stretch joints...")
            return self.robot.home()
        except Exception as e:
            logger.error(f"Failed to home robot: {e}")
            return False

    def stow(self) -> bool:
        """Moves the robot arm to a safe, retracted driving/idle pose."""
        logger.info("Stowing Stretch arm for safe transit...")
        return self.move_joints(lift=0.75, arm=0.01, wrist_yaw=0.0, head_pan=0.0, head_tilt=-0.3, gripper=-50.0)

    def clamp(self, joint_name: str, value: float) -> float:
        """Clamps joint value to safe physical limits."""
        if joint_name in self.LIMITS:
            low, high = self.LIMITS[joint_name]
            clamped = max(low, min(high, value))
            if clamped != value:
                logger.warning(f"Clamped {joint_name} from {value:.3f} to {clamped:.3f}")
            return clamped
        return value

    def move_joints(self,
                    lift: Optional[float] = None,
                    arm: Optional[float] = None,
                    wrist_yaw: Optional[float] = None,
                    wrist_pitch: Optional[float] = None,
                    wrist_roll: Optional[float] = None,
                    head_pan: Optional[float] = None,
                    head_tilt: Optional[float] = None,
                    gripper: Optional[float] = None,
                    blocking: bool = True,
                    timeout: float = 5.0) -> bool:
        """
        Commands specified joints to target positions with strict limit safety.
        """
        if self.mock:
            if lift is not None: self.sim_state['lift'] = self.clamp('lift', lift)
            if arm is not None: self.sim_state['arm'] = self.clamp('arm', arm)
            if wrist_yaw is not None: self.sim_state['wrist_yaw'] = self.clamp('wrist_yaw', wrist_yaw)
            if wrist_pitch is not None: self.sim_state['wrist_pitch'] = self.clamp('wrist_pitch', wrist_pitch)
            if wrist_roll is not None: self.sim_state['wrist_roll'] = self.clamp('wrist_roll', wrist_roll)
            if head_pan is not None: self.sim_state['head_pan'] = self.clamp('head_pan', head_pan)
            if head_tilt is not None: self.sim_state['head_tilt'] = self.clamp('head_tilt', head_tilt)
            if gripper is not None: self.sim_state['gripper'] = self.clamp('gripper', gripper)
            if blocking:
                time.sleep(0.3)
            return True

        try:
            if lift is not None:
                self.robot.lift.move_to(self.clamp('lift', lift))
            if arm is not None:
                self.robot.arm.move_to(self.clamp('arm', arm))
            if wrist_yaw is not None:
                self.robot.end_of_arm.move_to('wrist_yaw', self.clamp('wrist_yaw', wrist_yaw))
            if wrist_pitch is not None and 'wrist_pitch' in self.robot.end_of_arm.joints:
                self.robot.end_of_arm.move_to('wrist_pitch', self.clamp('wrist_pitch', wrist_pitch))
            if wrist_roll is not None and 'wrist_roll' in self.robot.end_of_arm.joints:
                self.robot.end_of_arm.move_to('wrist_roll', self.clamp('wrist_roll', wrist_roll))
            if head_pan is not None:
                self.robot.head.move_to('head_pan', self.clamp('head_pan', head_pan))
            if head_tilt is not None:
                self.robot.head.move_to('head_tilt', self.clamp('head_tilt', head_tilt))
            if gripper is not None:
                self.robot.end_of_arm.move_to('stretch_gripper', self.clamp('gripper', gripper))

            self.robot.push_command()

            if blocking:
                start = time.time()
                while time.time() - start < timeout:
                    time.sleep(0.1)
                self.robot.pull_status()
            return True
        except Exception as e:
            logger.error(f"Error commanding joints: {e}")
            return False

    def move_base(self, x_m: float = 0.0, theta_rad: float = 0.0, blocking: bool = True) -> bool:
        """
        Translates base forward/back by x_m meters and rotates by theta_rad radians.
        """
        if self.mock:
            self.sim_state['base_x'] += x_m * math.cos(self.sim_state['base_theta'])
            self.sim_state['base_y'] += x_m * math.sin(self.sim_state['base_theta'])
            self.sim_state['base_theta'] += theta_rad
            logger.info(f"[MOCK] Base moved: dx={x_m:.2f}m, dtheta={theta_rad:.2f}rad")
            if blocking:
                time.sleep(0.5)
            return True

        try:
            if abs(x_m) > 0.001:
                self.robot.base.translate_by(x_m)
            if abs(theta_rad) > 0.001:
                self.robot.base.rotate_by(theta_rad)
            self.robot.push_command()
            if blocking:
                duration = max(abs(x_m) / 0.15, abs(theta_rad) / 0.5) + 0.5
                time.sleep(min(duration, 5.0))
            return True
        except Exception as e:
            logger.error(f"Error commanding base: {e}")
            return False

    # =========================================================================
    # KINEMATIC GAZE CONTROLLER (HEAD-TO-HAND & WORKSPACE ALIGNMENT)
    # =========================================================================

    def compute_gaze_to_point(self, target_x: float, target_y: float, target_z: float) -> Tuple[float, float]:
        """
        Calculates head_pan and head_tilt angles to point the RealSense camera
        optical axis directly at a 3D target point (in base frame meters).
        Camera is at top of mast: (x ~= 0.05, y ~= 0.0, z ~= 1.18).
        """
        cam_x = 0.05
        cam_y = 0.0
        cam_z = 1.18

        dx = target_x - cam_x
        dy = target_y - cam_y
        dz = target_z - cam_z

        dist_horiz = math.sqrt(dx * dx + dy * dy)
        if dist_horiz < 0.05:
            dist_horiz = 0.05

        # Pan rotates around Z axis (positive is left, negative is right toward arm)
        pan = math.atan2(dy, dx)
        # Tilt rotates around Y axis (negative is downward toward table/floor)
        tilt = math.atan2(dz, dist_horiz)

        clamped_pan = self.clamp('head_pan', pan)
        clamped_tilt = self.clamp('head_tilt', tilt)
        return clamped_pan, clamped_tilt

    def align_camera_to_hand(self, lift_pos: Optional[float] = None, arm_pos: Optional[float] = None) -> bool:
        """
        Aligns the RealSense camera pan & tilt directly onto the robot's gripper hand.
        Ensures the hand is clearly visible in the camera frame before and during manipulation.
        """
        current_lift = lift_pos if lift_pos is not None else (self.sim_state['lift'] if self.mock else self.robot.lift.status['pos'])
        current_arm = arm_pos if arm_pos is not None else (self.sim_state['arm'] if self.mock else self.robot.arm.status['pos'])

        # End effector position in front/right workspace
        # Stretch arm extends to the right (negative y) with wrist yawed forward
        hand_x = 0.40 + (current_arm * 0.4)
        hand_y = -0.15 - (current_arm * 0.6)
        hand_z = current_lift

        pan, tilt = self.compute_gaze_to_point(hand_x, hand_y, hand_z)
        logger.info(f"Auto-Gaze: Aligning camera to hand at ({hand_x:.2f}, {hand_y:.2f}, {hand_z:.2f}) -> pan={pan:.2f} rad, tilt={tilt:.2f} rad")
        return self.move_joints(head_pan=pan, head_tilt=tilt, blocking=True)

    def align_camera_to_workspace(self) -> bool:
        """
        Points camera down at the center of the tabletop manipulation workspace
        where both candidate objects and the reaching hand are visible.
        """
        # Table center: 0.50m in front of base, -0.10m lateral, 0.55m height
        pan, tilt = self.compute_gaze_to_point(0.50, -0.10, 0.55)
        logger.info(f"Auto-Gaze: Aligning camera to tabletop workspace -> pan={pan:.2f} rad, tilt={tilt:.2f} rad")
        return self.move_joints(head_pan=pan, head_tilt=tilt, blocking=True)

    # =========================================================================
    # HRI COMMUNICATIVE CLARIFICATION GESTURES
    # Grounded in physical HRI: deictic pointing, inquiry sweeps, nodding, shrugging
    # =========================================================================

    def gesture_intent_query(self, target_side: str = 'both') -> bool:
        """
        Primary Clarification Condition Gesture: 'Communicative Inquiry & Deictic Pointing'.
        Actively coordinates camera gaze with hand position so both hand and candidate
        objects are in the live camera feed!
        """
        logger.info(f"Executing Communicative Clarification Gesture: 'Inquiry & Deictic Sweep' (side: {target_side})")

        # Phase 1: Pre-align head gaze directly at the tabletop workspace & hand
        self.align_camera_to_workspace()
        time.sleep(0.2)

        # Phase 2: Elevate hand into the camera's active FOV and open gripper in asking pose
        # Lift=0.58m, arm=0.20m, wrist_yaw=0.0 positions the gripper right in the camera view
        self.move_joints(lift=0.58, arm=0.20, wrist_yaw=0.0, gripper=45.0, blocking=True)
        time.sleep(0.3)

        if target_side in ('both', 'sweep'):
            # Deictic sweep: camera head pan tracks the arm as it points between left and right objects
            # Point toward Left option (camera pans slightly left to follow hand)
            self.move_joints(wrist_yaw=-0.50, head_pan=-0.15, head_tilt=-0.60, blocking=True)
            time.sleep(0.5)
            # Point toward Right option (camera pans right to follow hand)
            self.move_joints(wrist_yaw=0.50, head_pan=-0.45, head_tilt=-0.60, blocking=True)
            time.sleep(0.5)
            # Return to center holding stance with hand and options centered in frame
            self.move_joints(wrist_yaw=0.0, head_pan=-0.30, head_tilt=-0.65, blocking=True)
        elif target_side == 'left':
            self.move_joints(wrist_yaw=-0.50, head_pan=-0.15, head_tilt=-0.60, blocking=True)
        elif target_side == 'right':
            self.move_joints(wrist_yaw=0.50, head_pan=-0.45, head_tilt=-0.60, blocking=True)

        time.sleep(0.3)
        return True

    def gesture_confirm_nod(self) -> bool:
        """
        Confirmation Gesture: Head nod + subtle arm acknowledgment.
        Signals: 'Got it! Proceeding with target.'
        """
        logger.info("Executing Confirmation Gesture: 'Affirmative Nod'")
        current_pan = self.sim_state['head_pan'] if self.mock else self.robot.head.status['head_pan']['pos']
        # Nod downward and return to workspace inspection angle
        self.move_joints(head_pan=current_pan, head_tilt=-0.80, blocking=True)
        time.sleep(0.25)
        self.move_joints(head_pan=current_pan, head_tilt=-0.50, blocking=True)
        time.sleep(0.25)
        self.move_joints(head_pan=current_pan, head_tilt=-0.65, blocking=True)
        return True

    def gesture_shrug(self) -> bool:
        """
        Ambiguity / Confusion Gesture: 'Robot Shrug'.
        Raises lift slightly, opens gripper wide, tilts head to side.
        """
        logger.info("Executing Ambiguity Gesture: 'Robot Shrug'")
        current_lift = self.sim_state['lift'] if self.mock else self.robot.lift.status['pos']
        self.move_joints(lift=min(current_lift + 0.08, 0.95), arm=0.15, wrist_yaw=0.0, gripper=50.0, head_tilt=-0.40, head_pan=-0.10, blocking=True)
        time.sleep(0.5)
        self.move_joints(head_pan=-0.40, blocking=True)
        time.sleep(0.5)
        self.move_joints(head_pan=-0.30, head_tilt=-0.65, blocking=True)
        return True

    def reset_to_ready(self) -> bool:
        """Returns the robot to the observation ready stance with Hand-Eye Alignment."""
        logger.info("Resetting Stretch to Observation Stance with Hand-Eye Alignment...")
        return self.move_joints(
            lift=0.55,
            arm=0.12,          # Arm slightly forward into frame
            wrist_yaw=0.0,
            head_pan=-0.30,    # Angled directly at table workspace
            head_tilt=-0.65,   # Angled down at table
            gripper=-10.0,
            blocking=True
        )


if __name__ == '__main__':
    # Quick standalone test
    ctrl = StretchController(mock=True)
    ctrl.connect()
    print("Status:", ctrl.get_status())
    print("Testing Gesture...")
    ctrl.gesture_intent_query(target_side='both')
    ctrl.gesture_confirm_nod()
    ctrl.stow()
    ctrl.disconnect()
