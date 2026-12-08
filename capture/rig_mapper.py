"""Maps 52 ARKit blendshapes + 3D Head Pose -> Live2D Cubism parameters & expressions."""

from __future__ import annotations

import json
from bisect import bisect_right
import math
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .schema import HeadPose, TrackingFrame
from .smoothing import MultiChannelSmoother, NeutralCalibrator


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def mouth_stage_index(value, stages, boundaries=None):
    # Use the model's opacity switch points, not midpoints between sample poses.
    if boundaries is not None:
        if len(boundaries) != len(stages) - 1 or sorted(boundaries) != boundaries:
            raise ValueError('Mouth boundaries must be sorted and separate each stage')
        return bisect_right(boundaries, value)
    return min(range(len(stages)), key=lambda i: abs(stages[i] - value))


def remap(value: float, in_lo: float, in_hi: float, out_lo: float = 0.0, out_hi: float = 1.0) -> float:
    if abs(in_hi - in_lo) < 1e-6:
        return out_lo
    t = clamp((value - in_lo) / (in_hi - in_lo), 0.0, 1.0)
    return out_lo + t * (out_hi - out_lo)


class RigMapper:
    """Converts normalized ARKit TrackingFrames into Live2D Cubism parameters."""

    def __init__(self, profiles_dir: Path, profile_id: str = "moonlight_detective") -> None:
        self.profiles_dir = Path(profiles_dir)
        self.profile: Dict[str, Any] = {}
        self.profile_id: str = profile_id
        self.calibrator = NeutralCalibrator()
        self.smoother = MultiChannelSmoother("balanced")

        self.mirror_x: bool = True
        self.link_blinks: bool = False
        self.quantize_mouth_stages: bool = False
        self.auto_breath: bool = True
        self.safe_roll_clamp: bool = True

        self.active_expressions: Set[str] = set()
        self.manual_overrides: Dict[str, float] = {}

        self._last_raw_head = HeadPose()
        self._last_raw_brow_l = 0.0
        self._last_raw_brow_r = 0.0
        self._last_raw_gaze_x = 0.0
        self._last_raw_gaze_y = 0.0
        self._start_time = time.monotonic()

        self.load_profile(profile_id)

    def available_profiles(self) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        for path in sorted(self.profiles_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                out.append({
                    "id": data.get("id", path.stem),
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                })
            except Exception:
                pass
        return out

    def load_profile(self, profile_id: str) -> None:
        path = self.profiles_dir / f"{profile_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Rig profile not found: {path}")
        self.profile = json.loads(path.read_text(encoding="utf-8"))
        self.profile_id = self.profile.get("id", profile_id)
        self.active_expressions.clear()
        self.smoother.reset()

    def calibrate_neutral(self) -> None:
        self.calibrator.calibrate(
            self._last_raw_head,
            brow_l=self._last_raw_brow_l,
            brow_r=self._last_raw_brow_r,
            gaze_x=self._last_raw_gaze_x,
            gaze_y=self._last_raw_gaze_y,
        )

    def reset_calibration(self) -> None:
        self.calibrator.reset()

    def toggle_expression(self, name: str, active: Optional[bool] = None) -> bool:
        if active is None:
            if name in self.active_expressions:
                self.active_expressions.remove(name)
                return False
            self.active_expressions.add(name)
            return True
        if active:
            self.active_expressions.add(name)
            return True
        self.active_expressions.discard(name)
        return False

    def clear_expressions(self) -> None:
        self.active_expressions.clear()

    def set_manual_override(self, param_id: str, value: Optional[float]) -> None:
        if value is None:
            self.manual_overrides.pop(param_id, None)
        else:
            self.manual_overrides[param_id] = float(value)

    def clear_manual_overrides(self) -> None:
        self.manual_overrides.clear()

    def _param_bounds(self, param_id: str, default_min: float, default_max: float) -> Tuple[float, float]:
        spec = self.profile.get("parameters", {}).get(param_id, {})
        if param_id == "ParamAngleZ" and self.safe_roll_clamp and "safe_min" in spec and "safe_max" in spec:
            return float(spec["safe_min"]), float(spec["safe_max"])
        return float(spec.get("min", default_min)), float(spec.get("max", default_max))

    def map_frame(self, frame: TrackingFrame) -> Tuple[Dict[str, float], int]:
        """Compute smoothed Live2D parameter dict and discrete mouth stage (0..6)."""
        bs = frame.blendshapes
        self._last_raw_head = frame.head

        # Apply neutral pose calibration
        head = self.calibrator.apply_head(frame.head)

        hg = self.profile.get("head_gains", {})
        et = self.profile.get("eye_tuning", {})
        mt = self.profile.get("mouth_tuning", {})
        bt = self.profile.get("brow_tuning", {})

        # 1. Head & Body Rotation
        yaw_sign = -1.0 if self.mirror_x else 1.0
        roll_sign = -1.0 if self.mirror_x else 1.0

        angle_x = head.yaw * yaw_sign * float(hg.get("yaw_scale", 1.15))
        angle_y = head.pitch * float(hg.get("pitch_scale", 1.15))
        angle_z = head.roll * roll_sign * float(hg.get("roll_scale", 0.5))

        ax_min, ax_max = self._param_bounds("ParamAngleX", -30.0, 30.0)
        ay_min, ay_max = self._param_bounds("ParamAngleY", -30.0, 30.0)
        az_min, az_max = self._param_bounds("ParamAngleZ", -30.0, 30.0)

        angle_x = clamp(angle_x, ax_min, ax_max)
        angle_y = clamp(angle_y, ay_min, ay_max)
        angle_z = clamp(angle_z, az_min, az_max)

        body_x = clamp(angle_x * float(hg.get("body_x_ratio", 0.35)), -10.0, 10.0)
        body_y = clamp(angle_y * float(hg.get("body_y_ratio", 0.28)), -10.0, 10.0)
        body_z = clamp(angle_z * float(hg.get("body_z_ratio", 0.35)), -10.0, 10.0)

        # 2. Eyes (Character L/R vs Mirror mode)
        # Note: Live2D ParamEyeLOpen = Character's Left eye (viewer right).
        # In mirror_x=True mode, user's left blink drives character's right eye (same visual side).
        blink_low = float(et.get("blink_low", 0.08))
        blink_high = float(et.get("blink_high", 0.68))
        blink_gamma = float(et.get("blink_gamma", 1.15))

        raw_blink_user_l = bs.get("eyeBlinkLeft", 0.0)
        raw_blink_user_r = bs.get("eyeBlinkRight", 0.0)

        if self.link_blinks:
            avg_blink = max(raw_blink_user_l, raw_blink_user_r) if abs(raw_blink_user_l - raw_blink_user_r) < 0.25 else 0.5 * (raw_blink_user_l + raw_blink_user_r)
            raw_blink_user_l = avg_blink
            raw_blink_user_r = avg_blink

        norm_bl = remap(raw_blink_user_l, blink_low, blink_high, 0.0, 1.0) ** blink_gamma
        norm_br = remap(raw_blink_user_r, blink_low, blink_high, 0.0, 1.0) ** blink_gamma

        open_user_l = clamp(1.0 - norm_bl, 0.0, 1.0)
        open_user_r = clamp(1.0 - norm_br, 0.0, 1.0)

        smile_gain = float(et.get("smile_squint_gain", 1.2))
        smile_user_l = clamp((bs.get("cheekSquintLeft", 0.0) * 0.6 + bs.get("mouthSmileLeft", 0.0) * 0.4) * smile_gain, 0.0, 1.0)
        smile_user_r = clamp((bs.get("cheekSquintRight", 0.0) * 0.6 + bs.get("mouthSmileRight", 0.0) * 0.4) * smile_gain, 0.0, 1.0)

        if self.mirror_x:
            eye_l_open, eye_r_open = open_user_r, open_user_l
            eye_l_smile, eye_r_smile = smile_user_r, smile_user_l
        else:
            eye_l_open, eye_r_open = open_user_l, open_user_r
            eye_l_smile, eye_r_smile = smile_user_l, smile_user_r

        # 3. Eye Gaze
        # ARKit: Left eye looking left = eyeLookOutLeft; right eye looking left = eyeLookInRight
        gaze_x_raw = 0.5 * (
            (bs.get("eyeLookInLeft", 0.0) - bs.get("eyeLookOutLeft", 0.0))
            + (bs.get("eyeLookOutRight", 0.0) - bs.get("eyeLookInRight", 0.0))
        )
        gaze_y_raw = 0.5 * (
            (bs.get("eyeLookUpLeft", 0.0) - bs.get("eyeLookDownLeft", 0.0))
            + (bs.get("eyeLookUpRight", 0.0) - bs.get("eyeLookDownRight", 0.0))
        )
        # Blend TrueDepth eye euler if provided (iFacialMocap / VTS iOS)
        if frame.left_eye_euler != (0.0, 0.0) or frame.right_eye_euler != (0.0, 0.0):
            avg_eye_pitch = 0.5 * (frame.left_eye_euler[0] + frame.right_eye_euler[0])
            avg_eye_yaw = 0.5 * (frame.left_eye_euler[1] + frame.right_eye_euler[1])
            if abs(gaze_x_raw) < 0.05:
                gaze_x_raw = clamp(avg_eye_yaw / 25.0, -1.0, 1.0)
            if abs(gaze_y_raw) < 0.05:
                gaze_y_raw = clamp(-avg_eye_pitch / 20.0, -1.0, 1.0)

        self._last_raw_gaze_x = gaze_x_raw
        self._last_raw_gaze_y = gaze_y_raw
        gaze_x_cal = gaze_x_raw - (self.calibrator.gaze_x_offset if self.calibrator.calibrated else 0.0)
        gaze_y_cal = gaze_y_raw - (self.calibrator.gaze_y_offset if self.calibrator.calibrated else 0.0)

        eyeball_x = clamp(gaze_x_cal * (-1.0 if self.mirror_x else 1.0) * float(et.get("gaze_x_gain", 1.35)), -1.0, 1.0)
        eyeball_y = clamp(gaze_y_cal * float(et.get("gaze_y_gain", 1.45)), -1.0, 1.0)

        # 4. Eyebrows (with verified Moonlight Detective angle sign support!)
        brow_inner = bs.get("browInnerUp", 0.0)
        brow_up_ul = 0.55 * bs.get("browOuterUpLeft", 0.0) + 0.45 * brow_inner
        brow_up_ur = 0.55 * bs.get("browOuterUpRight", 0.0) + 0.45 * brow_inner
        brow_dn_ul = bs.get("browDownLeft", 0.0)
        brow_dn_ur = bs.get("browDownRight", 0.0)

        raw_by_ul = brow_up_ul - brow_dn_ul
        raw_by_ur = brow_up_ur - brow_dn_ur
        self._last_raw_brow_l = raw_by_ul
        self._last_raw_brow_r = raw_by_ur

        if self.calibrator.calibrated:
            raw_by_ul -= self.calibrator.brow_l_offset
            raw_by_ur -= self.calibrator.brow_r_offset

        by_gain = float(bt.get("y_gain", 1.35))
        ba_gain = float(bt.get("angle_gain", 1.35))
        bx_gain = float(bt.get("x_gain", 1.0))

        # Brow angle: angry (browDown) vs sad (browInnerUp)
        # Verified on Moonlight Detective MOC: +1 = medial ends DOWN (angry), -1 = medial ends UP (sad)
        angry_sign = 1.0 if self.profile.get("brow_angle_positive_is_angry", True) else -1.0
        angle_ul = clamp(angry_sign * (brow_dn_ul - 0.85 * brow_inner) * ba_gain, -1.0, 1.0)
        angle_ur = clamp(angry_sign * (brow_dn_ur - 0.85 * brow_inner) * ba_gain, -1.0, 1.0)

        brow_x_ul = clamp(-brow_dn_ul * 0.5 * bx_gain, -1.0, 1.0)
        brow_x_ur = clamp(-brow_dn_ur * 0.5 * bx_gain, -1.0, 1.0)

        if self.mirror_x:
            brow_ly, brow_ry = clamp(raw_by_ur * by_gain, -1.0, 1.0), clamp(raw_by_ul * by_gain, -1.0, 1.0)
            brow_lx, brow_rx = brow_x_ur, brow_x_ul
            brow_la, brow_ra = angle_ur, angle_ul
        else:
            brow_ly, brow_ry = clamp(raw_by_ul * by_gain, -1.0, 1.0), clamp(raw_by_ur * by_gain, -1.0, 1.0)
            brow_lx, brow_rx = brow_x_ul, brow_x_ur
            brow_la, brow_ra = angle_ul, angle_ur

        # 5. Mouth Open & Form
        jaw_open = bs.get("jawOpen", 0.0)
        mouth_close = bs.get("mouthClose", 0.0)
        mouth_funnel = bs.get("mouthFunnel", 0.0)
        raw_open = max(0.0, jaw_open - 0.35 * mouth_close) + float(mt.get("funnel_weight", 0.35)) * mouth_funnel * 0.25

        open_dz = float(mt.get("open_deadzone", 0.04))
        open_gain = float(mt.get("open_gain", 1.45))
        open_gamma = float(mt.get("open_gamma", 0.9))
        mouth_open = clamp(remap(raw_open * open_gain, open_dz, 1.0, 0.0, 1.0), 0.0, 1.0) ** open_gamma

        smile = 0.5 * (bs.get("mouthSmileLeft", 0.0) + bs.get("mouthSmileRight", 0.0)) * float(mt.get("smile_gain", 1.3))
        frown = 0.5 * (bs.get("mouthFrownLeft", 0.0) + bs.get("mouthFrownRight", 0.0)) * float(mt.get("frown_gain", 1.2))
        pucker = bs.get("mouthPucker", 0.0) * 0.35
        mouth_form = clamp(smile - frown - pucker, -1.0, 1.0)

        # 6. Cheek Blush (cheek puff / intense smile subtly activates or manual expression)
        cheek = clamp(bs.get("cheekPuff", 0.0) * 0.8 + max(0.0, smile - 0.65) * 0.6, 0.0, 1.0)

        # 7. Auto Breath (gentle 4.2s sinusoid)
        breath = 0.5 + 0.5 * math.sin((time.monotonic() - self._start_time) * (2.0 * math.pi / 4.2)) if self.auto_breath else 0.0

        params: Dict[str, float] = {
            "ParamAngleX": angle_x,
            "ParamAngleY": angle_y,
            "ParamAngleZ": angle_z,
            "ParamBodyAngleX": body_x,
            "ParamBodyAngleY": body_y,
            "ParamBodyAngleZ": body_z,
            "ParamEyeLOpen": eye_l_open,
            "ParamEyeROpen": eye_r_open,
            "ParamEyeLSmile": eye_l_smile,
            "ParamEyeRSmile": eye_r_smile,
            "ParamEyeBallX": eyeball_x,
            "ParamEyeBallY": eyeball_y,
            "ParamBrowLY": brow_ly,
            "ParamBrowRY": brow_ry,
            "ParamBrowLX": brow_lx,
            "ParamBrowRX": brow_rx,
            "ParamBrowLAngle": brow_la,
            "ParamBrowRAngle": brow_ra,
            "ParamMouthOpenY": mouth_open,
            "ParamMouthForm": mouth_form,
            "ParamCheek": cheek,
            "ParamBreath": breath,
        }

        if "ParamPremadeEyes" in self.profile.get("parameters", {}):
            params["ParamPremadeEyes"] = 0.0
            params["ParamPremadeMouth"] = 0.0

        # Smooth live tracking before discrete expression overlays
        smoothed = self.smoother.filter_dict(params, frame.timestamp)

        # Apply active expression overrides (matching Cubism exp3 Add / Overwrite semantics)
        if self.active_expressions:
            expr_index = {e["name"]: e for e in self.profile.get("expressions", [])}
            for expr_name in self.active_expressions:
                expr = expr_index.get(expr_name)
                if not expr:
                    continue
                blend = expr.get("blend", "Overwrite")
                for pid, val in expr.get("overrides", {}).items():
                    if pid not in smoothed:
                        continue
                    if blend == "Add" or (blend == "Mixed" and pid != "ParamMouthOpenY"):
                        smoothed[pid] = smoothed[pid] + float(val)
                    else:
                        smoothed[pid] = float(val)

        # Apply manual test slider overrides from Studio UI
        for pid, val in self.manual_overrides.items():
            if pid in smoothed:
                smoothed[pid] = float(val)

        # Final clamp to profile parameter ranges
        for pid, spec in self.profile.get("parameters", {}).items():
            if pid in smoothed:
                lo, hi = self._param_bounds(pid, float(spec.get("min", -1.0)), float(spec.get("max", 1.0)))
                smoothed[pid] = clamp(smoothed[pid], lo, hi)

        # Compute 7-stage discrete mouth index (for Moonlight Detective MOUTH_STAGE_00..06)
        stages: List[float] = self.profile.get("mouth_discrete_stages", [])
        mouth_stage = 0
        if stages:
            cur_m = smoothed["ParamMouthOpenY"]
            mouth_stage = mouth_stage_index(cur_m, stages, self.profile.get('mouth_stage_boundaries'))
            if self.quantize_mouth_stages:
                smoothed["ParamMouthOpenY"] = stages[mouth_stage]

        return smoothed, mouth_stage
