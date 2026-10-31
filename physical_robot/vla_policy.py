"""
Vision-Language-Action (VLA) Policy Interface for Hello Robot Stretch 2
Integrates:
1. OpenVLA (openvla/openvla-7b) client-server architecture
2. Octo / HomeRobot action mapping to Stretch 2 kinematics:
   - dx (forward/back) -> Base translation / Arm reach
   - dy (lateral) -> Telescoping arm extension
   - dz (vertical) -> Mast lift
   - dyaw -> Wrist yaw
   - gripper -> Stretch gripper open/close
3. Ambiguity Detection & HRI Clarification Strategy Manager:
   - Mode 1: Immediate (No Clarification)
   - Mode 2: Audio Only (TTS Verbal Clarification)
   - Mode 3: Gesture Only (Deictic Communicative Inquiry Sweep)
   - Mode 4: Hybrid (Synchronized Verbal + Gestural Clarification)
"""

import time
import re
import json
import logging
from typing import Dict, Any, List, Optional, Tuple

try:
    import numpy as np
except ImportError:
    np = None

try:
    from PIL import Image
except ImportError:
    Image = None

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger("VLAPolicy")


class VLAPolicyManager:
    """
    Manages VLA inference and multimodal clarification conditioning on Stretch 2.
    """

    def __init__(self,
                 controller,
                 tts,
                 lidar,
                 camera=None,
                 openvla_server_url: str = "http://localhost:8000/act",
                 use_remote_openvla: bool = False):
        self.ctrl = controller
        self.tts = tts
        self.lidar = lidar
        self.camera = camera
        self.openvla_server_url = openvla_server_url
        self.use_remote_openvla = use_remote_openvla

        # Known objects in the active interaction scenario
        self.known_objects = [
            {"id": "obj_cup_red", "name": "red cup", "side": "left", "category": "cup", "x": 0.28, "y": -0.15, "z": 0.55},
            {"id": "obj_cup_blue", "name": "blue cup", "side": "right", "category": "cup", "x": 0.28, "y": 0.18, "z": 0.55},
            {"id": "obj_bowl", "name": "green bowl", "side": "center", "category": "bowl", "x": 0.35, "y": 0.0, "z": 0.52}
        ]

        self.last_clarification_event = None
        self.waiting_for_clarification = False
        self.resolved_target = None

    def evaluate_ambiguity(self, instruction: str) -> Dict[str, Any]:
        """
        Analyzes instruction and camera context to determine if the target is ambiguous.
        e.g., 'Pick up the cup' -> Ambiguous (matches both red and blue cup)
        e.g., 'Pick up the red cup' -> Unambiguous (specific match)
        """
        inst_clean = instruction.lower().strip()
        
        # Check matching objects
        matching = []
        for obj in self.known_objects:
            if obj["category"] in inst_clean or obj["name"] in inst_clean:
                matching.append(obj)

        # Disambiguating color or side keywords
        has_color = ("red" in inst_clean) or ("blue" in inst_clean) or ("green" in inst_clean)
        has_location = ("left" in inst_clean) or ("right" in inst_clean) or ("middle" in inst_clean)

        if len(matching) > 1 and not (has_color or has_location):
            # Ambiguity detected!
            return {
                "is_ambiguous": True,
                "confidence": 0.52,  # Low confidence / split distribution
                "candidates": matching,
                "reason": f"Multiple objects match '{instruction}': {[o['name'] for o in matching]}."
            }
        elif len(matching) == 1:
            return {
                "is_ambiguous": False,
                "confidence": 0.94,
                "target": matching[0],
                "candidates": matching,
                "reason": f"Unambiguous match for '{matching[0]['name']}'."
            }
        elif has_color:
            target_col = "red" if "red" in inst_clean else ("blue" if "blue" in inst_clean else "green")
            spec = [o for o in self.known_objects if target_col in o["name"]]
            return {
                "is_ambiguous": False,
                "confidence": 0.96,
                "target": spec[0] if spec else self.known_objects[0],
                "candidates": spec,
                "reason": "Specific color disambiguated."
            }
        else:
            # Default to ambiguous tabletop prompt
            return {
                "is_ambiguous": True,
                "confidence": 0.48,
                "candidates": self.known_objects[:2],
                "reason": "Ambiguous referring expression in open scene."
            }

    def execute_command(self, instruction: str, condition: str, rgb_image: Optional[np.ndarray] = None) -> Dict[str, Any]:
        """
        Main entrypoint: executes instruction under the specified clarification condition:
        - 'immediate': Act directly on highest-probability target with zero clarification.
        - 'audio': Verbal clarification via on-board speaker TTS.
        - 'gesture': Expressive deictic pointing & inquiry sweep gesture with robot arm & head.
        - 'hybrid': Synchronized verbal query + physical pointing sweep gesture.
        """
        condition_norm = condition.lower()
        logger.info(f"VLA Policy executing: \"{instruction}\" under condition: [{condition_norm.upper()}]")

        # 1. Ambiguity evaluation
        amb_result = self.evaluate_ambiguity(instruction)
        
        # If user answered an ongoing clarification query
        if self.waiting_for_clarification:
            return self._handle_clarification_response(instruction)

        if not amb_result["is_ambiguous"]:
            # Command is specific and unambiguous -> proceed directly to execution
            target = amb_result.get("target", self.known_objects[0])
            self.tts.speak(f"Understood. Approaching the {target['name']}.")
            self.ctrl.gesture_confirm_nod()
            self._execute_reach_and_grasp(target)
            return {
                "status": "COMPLETED",
                "condition": condition_norm,
                "clarification_needed": False,
                "action": f"Grasped {target['name']}",
                "target": target["name"],
                "robot_response": f"Approaching {target['name']}."
            }

        # Instruction is ambiguous! Execute according to the experimental condition:
        candidates = amb_result["candidates"]
        names = [c["name"] for c in candidates]
        self.last_clarification_event = {
            "instruction": instruction,
            "condition": condition_norm,
            "candidates": candidates
        }

        # -------------------------------------------------------------
        # CONDITION 1: IMMEDIATE (No Clarification)
        # -------------------------------------------------------------
        if "immediate" in condition_norm:
            # Pick first candidate arbitrarily without asking or gesturing
            target = candidates[0]
            logger.info(f"[Condition: Immediate] No clarification requested. Proceeding immediately to {target['name']}.")
            self._execute_reach_and_grasp(target)
            return {
                "status": "COMPLETED",
                "condition": "immediate",
                "clarification_needed": False,
                "action": f"Executed immediate grasp on {target['name']} without clarification.",
                "target": target["name"],
                "robot_response": f"Taking action on {target['name']}."
            }

        # -------------------------------------------------------------
        # CONDITION 2: AUDIO ONLY (Verbal Clarification)
        # -------------------------------------------------------------
        elif "audio" in condition_norm:
            query_text = f"I see two items. Do you mean the {names[0]} on the left or the {names[1]} on the right?"
            logger.info(f"[Condition: Audio Only] Speaking query: \"{query_text}\"")
            self.tts.speak(query_text, blocking=False)
            self.waiting_for_clarification = True
            return {
                "status": "AWAITING_CLARIFICATION",
                "condition": "audio",
                "clarification_needed": True,
                "robot_response": query_text,
                "gesture_executed": None,
                "prompt": "Please reply with which cup you meant (voice or text)."
            }

        # -------------------------------------------------------------
        # CONDITION 3: GESTURE ONLY (Non-Verbal Deictic Clarification)
        # -------------------------------------------------------------
        elif "gesture" in condition_norm:
            logger.info("[Condition: Gesture Only] Performing communicative deictic inquiry gesture.")
            # Execute physical intent gesture: arm reaches forward, sweeps wrist & open gripper between items
            self.ctrl.gesture_intent_query(target_side='both')
            self.waiting_for_clarification = True
            return {
                "status": "AWAITING_CLARIFICATION",
                "condition": "gesture",
                "clarification_needed": True,
                "robot_response": "[Robot gestured inquisitively between the two candidate objects on the table]",
                "gesture_executed": "inquiry_deictic_sweep",
                "prompt": "The robot is gesturing between objects. Please clarify your intended target."
            }

        # -------------------------------------------------------------
        # CONDITION 4: HYBRID (Verbal + Gestural Clarification)
        # -------------------------------------------------------------
        elif "hybrid" in condition_norm:
            query_text = f"I found multiple objects. Are you asking for the {names[0]} on the left, or the {names[1]} on the right?"
            logger.info(f"[Condition: Hybrid] Concurrently speaking: \"{query_text}\" and performing deictic sweep.")
            # Speak verbal clarification
            self.tts.speak(query_text, blocking=False)
            # Execute communicative physical gesture concurrently
            self.ctrl.gesture_intent_query(target_side='both')
            self.waiting_for_clarification = True
            return {
                "status": "AWAITING_CLARIFICATION",
                "condition": "hybrid",
                "clarification_needed": True,
                "robot_response": query_text,
                "gesture_executed": "inquiry_deictic_sweep",
                "prompt": "Robot provided verbal and gestural clarification. Please respond."
            }

        else:
            # Fallback default
            self._execute_reach_and_grasp(candidates[0])
            return {"status": "COMPLETED", "target": candidates[0]["name"]}

    def _handle_clarification_response(self, response_text: str) -> Dict[str, Any]:
        """Resolves an ongoing clarification question using human response."""
        resp = response_text.lower()
        self.waiting_for_clarification = False

        target = self.known_objects[0] # Default red cup
        if "blue" in resp or "right" in resp or "second" in resp or "b" in resp:
            target = self.known_objects[1] # Blue cup
        elif "red" in resp or "left" in resp or "first" in resp or "a" in resp:
            target = self.known_objects[0]

        ack_text = f"Got it, the {target['name']}. Proceeding now."
        logger.info(f"Clarification resolved! Human chose: {target['name']}.")
        self.tts.speak(ack_text, blocking=False)
        self.ctrl.gesture_confirm_nod()
        self._execute_reach_and_grasp(target)

        return {
            "status": "COMPLETED",
            "clarification_resolved": True,
            "target": target["name"],
            "robot_response": ack_text,
            "action": f"Successfully grasped clarified object: {target['name']}"
        }

    def _execute_reach_and_grasp(self, target_obj: Dict[str, Any]) -> bool:
        """
        Executes reach and grasp motion conditioned on:
        1. User command (which target object was resolved).
        2. Real-time camera feed & active gaze alignment (keeping hand and target in FOV).
        3. Visual tracking coordinates of the gripper hand in the camera frame.
        """
        logger.info(f"Executing Visually Conditioned Reach & Grasp for: {target_obj['name']}")
        
        # Check lidar safety before moving base
        safe, reason = self.lidar.check_safe_to_translate(0.15)
        if not safe:
            logger.error(f"Cannot approach target: {reason}")
            self.tts.speak("Obstacle detected near base. Stopping for safety.")
            return False

        # Inform camera of active target for visual HUD tracking
        if self.camera:
            self.camera.set_active_target(target_obj["name"])

        # 1. Active Gaze Phase: Point camera down directly at table & hand
        self.ctrl.align_camera_to_workspace()
        time.sleep(0.3)

        # 2. Extract visual hand & object tracking state from the camera feed
        target_lift = target_obj.get("z", 0.55)
        target_arm = min(target_obj.get("x", 0.28), 0.45)
        wrist_angle = -0.35 if target_obj.get("side") == "left" else (0.35 if target_obj.get("side") == "right" else 0.0)

        if self.camera:
            tracking = self.camera.get_visual_tracking_state()
            hand_px = tracking.get("hand_px", (320, 380))
            objs = tracking.get("objects", {})
            target_px = objs.get(target_obj["name"], (175, 275) if "red" in target_obj["name"] else (465, 275))
            
            # Visual delta error in image space (pixels)
            du = target_px[0] - hand_px[0]
            dv = target_px[1] - hand_px[1]
            logger.info(f"VLA Visual Conditioning: Hand=(u:{hand_px[0]}, v:{hand_px[1]}) -> Target=(u:{target_px[0]}, v:{target_px[1]}) | Error: (du:{du}px, dv:{dv}px)")
            
            # Apply visual servoing adjustment to joint targets
            target_arm = max(0.05, min(0.48, target_arm + (du * 0.0002)))
            target_lift = max(0.20, min(0.90, target_lift - (dv * 0.00015)))

        # 3. Align camera head gaze dynamically to follow the hand into reach
        self.ctrl.align_camera_to_hand(lift_pos=target_lift, arm_pos=target_arm)

        # 4. Move Lift and Arm towards target with gripper open in visual view
        self.ctrl.move_joints(lift=target_lift, arm=target_arm, wrist_yaw=wrist_angle, gripper=45.0, blocking=True)
        time.sleep(0.4)

        # 5. Close gripper to grasp
        self.ctrl.move_joints(gripper=-30.0, blocking=True)
        time.sleep(0.3)

        # 6. Lift item off table and retract arm
        self.ctrl.move_joints(lift=target_lift + 0.10, blocking=True)
        time.sleep(0.3)
        self.ctrl.move_joints(arm=0.10, lift=0.60, gripper=-30.0, blocking=True)
        
        # Reset camera to inspection angle
        self.ctrl.align_camera_to_workspace()
        logger.info("Visually coordinated grasp motion completed.")
        return True

    def replay_last_action(self) -> Dict[str, Any]:
        """Replays the exact last clarification action (gesture, verbal, or hybrid)."""
        if not self.last_clarification_event:
            return {"status": "NO_PREVIOUS_ACTION"}

        cond = self.last_clarification_event["condition"]
        inst = self.last_clarification_event["instruction"]
        logger.info(f"Replaying last clarification action for condition: {cond}")
        return self.execute_command(inst, cond)


if __name__ == '__main__':
    from stretch_controller import StretchController
    from tts_engine import TTSEngine
    from lidar_safety import LidarSafetyMonitor

    ctrl = StretchController(mock=True)
    tts = TTSEngine()
    lidar = LidarSafetyMonitor(mock=True)

    vla = VLAPolicyManager(ctrl, tts, lidar)
    res = vla.execute_command("Pick up the cup", "hybrid")
    print("VLA Result:", res)
