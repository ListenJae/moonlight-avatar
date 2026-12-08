"""Canonical facial tracking schema: 52 ARKit blendshapes + 3D Head Pose + Live2D parameters."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Dict, List, Optional, Tuple


# All 52 standard Apple ARKit / MediaPipe Face Landmarker blendshape names
ARKIT_BLENDSHAPES: Tuple[str, ...] = (
    "browDownLeft",
    "browDownRight",
    "browInnerUp",
    "browOuterUpLeft",
    "browOuterUpRight",
    "cheekPuff",
    "cheekSquintLeft",
    "cheekSquintRight",
    "eyeBlinkLeft",
    "eyeBlinkRight",
    "eyeLookDownLeft",
    "eyeLookDownRight",
    "eyeLookInLeft",
    "eyeLookInRight",
    "eyeLookOutLeft",
    "eyeLookOutRight",
    "eyeLookUpLeft",
    "eyeLookUpRight",
    "eyeSquintLeft",
    "eyeSquintRight",
    "eyeWideLeft",
    "eyeWideRight",
    "jawForward",
    "jawLeft",
    "jawOpen",
    "jawRight",
    "mouthClose",
    "mouthDimpleLeft",
    "mouthDimpleRight",
    "mouthFrownLeft",
    "mouthFrownRight",
    "mouthFunnel",
    "mouthLeft",
    "mouthLowerDownLeft",
    "mouthLowerDownRight",
    "mouthPressLeft",
    "mouthPressRight",
    "mouthPucker",
    "mouthRight",
    "mouthRollLower",
    "mouthRollUpper",
    "mouthShrugLower",
    "mouthShrugUpper",
    "mouthSmileLeft",
    "mouthSmileRight",
    "mouthStretchLeft",
    "mouthStretchRight",
    "mouthUpperUpLeft",
    "mouthUpperUpRight",
    "noseSneerLeft",
    "noseSneerRight",
    "tongueOut",
)

# Lowercase lookup map for normalizing iFacialMocap / Live Link Face / OSC names
ARKIT_CANONICAL_LOOKUP: Dict[str, str] = {name.lower(): name for name in ARKIT_BLENDSHAPES}
# Common iFacialMocap / FaceCap aliases
ARKIT_ALIASES: Dict[str, str] = {
    "eyeblink_l": "eyeBlinkLeft",
    "eyeblink_r": "eyeBlinkRight",
    "eyesquint_l": "eyeSquintLeft",
    "eyesquint_r": "eyeSquintRight",
    "eyewide_l": "eyeWideLeft",
    "eyewide_r": "eyeWideRight",
    "eyelookdown_l": "eyeLookDownLeft",
    "eyelookdown_r": "eyeLookDownRight",
    "eyelookin_l": "eyeLookInLeft",
    "eyelookin_r": "eyeLookInRight",
    "eyelookout_l": "eyeLookOutLeft",
    "eyelookout_r": "eyeLookOutRight",
    "eyelookup_l": "eyeLookUpLeft",
    "eyelookup_r": "eyeLookUpRight",
    "browdown_l": "browDownLeft",
    "browdown_r": "browDownRight",
    "browouterup_l": "browOuterUpLeft",
    "browouterup_r": "browOuterUpRight",
    "cheeksquint_l": "cheekSquintLeft",
    "cheeksquint_r": "cheekSquintRight",
    "mouthsmile_l": "mouthSmileLeft",
    "mouthsmile_r": "mouthSmileRight",
    "mouthfrown_l": "mouthFrownLeft",
    "mouthfrown_r": "mouthFrownRight",
    "mouthdimple_l": "mouthDimpleLeft",
    "mouthdimple_r": "mouthDimpleRight",
    "mouthpress_l": "mouthPressLeft",
    "mouthpress_r": "mouthPressRight",
    "mouthstretch_l": "mouthStretchLeft",
    "mouthstretch_r": "mouthStretchRight",
    "mouthlowerdown_l": "mouthLowerDownLeft",
    "mouthlowerdown_r": "mouthLowerDownRight",
    "mouthupperup_l": "mouthUpperUpLeft",
    "mouthupperup_r": "mouthUpperUpRight",
    "nosesneer_l": "noseSneerLeft",
    "nosesneer_r": "noseSneerRight",
}


def normalize_blendshape_name(raw_name: str) -> Optional[str]:
    """Normalize blendshape names from iFacialMocap, Live Link Face, MediaPipe, or OSC."""
    key = raw_name.strip().lower()
    if key in ARKIT_CANONICAL_LOOKUP:
        return ARKIT_CANONICAL_LOOKUP[key]
    if key in ARKIT_ALIASES:
        return ARKIT_ALIASES[key]
    # Handle trailing _L / _R -> Left / Right
    if key.endswith("_l"):
        candidate = key[:-2] + "left"
        if candidate in ARKIT_CANONICAL_LOOKUP:
            return ARKIT_CANONICAL_LOOKUP[candidate]
    elif key.endswith("_r"):
        candidate = key[:-2] + "right"
        if candidate in ARKIT_CANONICAL_LOOKUP:
            return ARKIT_CANONICAL_LOOKUP[candidate]
    return None


def empty_blendshapes() -> Dict[str, float]:
    """Return a zero-initialized dict of all 52 ARKit blendshapes."""
    return {name: 0.0 for name in ARKIT_BLENDSHAPES}


@dataclass
class HeadPose:
    """3D Head orientation in degrees and translation in meters/normalized units."""
    yaw: float = 0.0     # Turning left/right (-left, +right in viewer coords)
    pitch: float = 0.0   # Looking down/up (-down, +up)
    roll: float = 0.0    # Tilting left/right (-CCW, +CW)
    tx: float = 0.0
    ty: float = 0.0
    tz: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "yaw": round(self.yaw, 3),
            "pitch": round(self.pitch, 3),
            "roll": round(self.roll, 3),
            "tx": round(self.tx, 4),
            "ty": round(self.ty, 4),
            "tz": round(self.tz, 4),
        }


@dataclass
class TrackingFrame:
    """Raw normalized facial capture frame produced by any input source."""
    timestamp: float = field(default_factory=time.time)
    source: str = "none"
    face_detected: bool = False
    head: HeadPose = field(default_factory=HeadPose)
    blendshapes: Dict[str, float] = field(default_factory=empty_blendshapes)
    left_eye_euler: Tuple[float, float] = (0.0, 0.0)   # (pitch, yaw) degrees if provided by TrueDepth
    right_eye_euler: Tuple[float, float] = (0.0, 0.0)
    fps: float = 0.0
    latency_ms: float = 0.0
    preview_jpeg: Optional[bytes] = None
    landmarks_2d: Optional[List[Tuple[float, float]]] = None  # Sparse normalized preview points

    def to_telemetry(self, live2d: Dict[str, float], active_expressions: List[str], mouth_stage: int) -> Dict:
        return {
            "timestamp": round(self.timestamp, 4),
            "source": self.source,
            "face_detected": self.face_detected,
            "fps": round(self.fps, 1),
            "latency_ms": round(self.latency_ms, 1),
            "head": self.head.to_dict(),
            "live2d": {k: round(float(v), 4) for k, v in live2d.items()},
            "mouth_stage": mouth_stage,
            "active_expressions": active_expressions,
            "blendshapes": {k: round(float(v), 4) for k, v in self.blendshapes.items()},
        }
