"""Adaptive One-Euro smoothing filter and neutral pose calibrator for low-latency VTuber tracking."""

from __future__ import annotations

import math
from typing import Dict, Optional

from .schema import HeadPose


SMOOTHING_PRESETS: Dict[str, Dict[str, float]] = {
    "off": {"min_cutoff": 100.0, "beta": 0.0, "d_cutoff": 1.0},
    "snappy": {"min_cutoff": 2.4, "beta": 0.35, "d_cutoff": 1.0},
    "balanced": {"min_cutoff": 1.4, "beta": 0.18, "d_cutoff": 1.0},
    "cinematic": {"min_cutoff": 0.75, "beta": 0.08, "d_cutoff": 1.0},
}


class LowPassFilter:
    def __init__(self) -> None:
        self._y: Optional[float] = None

    def reset(self) -> None:
        self._y = None

    def apply(self, value: float, alpha: float) -> float:
        if self._y is None:
            self._y = value
        else:
            self._y = alpha * value + (1.0 - alpha) * self._y
        return self._y


class OneEuroFilter:
    """Casiez et al. (2012) One-Euro adaptive low-pass filter."""

    def __init__(self, min_cutoff: float = 1.4, beta: float = 0.18, d_cutoff: float = 1.0) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_filter = LowPassFilter()
        self._dx_filter = LowPassFilter()
        self._last_time: Optional[float] = None
        self._last_raw: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-4))
        return 1.0 / (1.0 + tau / max(dt, 1e-4))

    def reset(self) -> None:
        self._x_filter.reset()
        self._dx_filter.reset()
        self._last_time = None
        self._last_raw = None

    def update(self, value: float, timestamp: float) -> float:
        if self.min_cutoff >= 99.0:
            self._last_time = timestamp
            self._last_raw = value
            return value

        if self._last_time is None or self._last_raw is None:
            self._last_time = timestamp
            self._last_raw = value
            return self._x_filter.apply(value, 1.0)

        dt = max(1e-3, min(0.25, timestamp - self._last_time))
        self._last_time = timestamp

        dx = (value - self._last_raw) / dt
        self._last_raw = value

        edx = self._dx_filter.apply(dx, self._alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self._x_filter.apply(value, self._alpha(cutoff, dt))


class MultiChannelSmoother:
    """Manages independent One-Euro filters for all Live2D parameters."""

    def __init__(self, preset: str = "balanced") -> None:
        self._filters: Dict[str, OneEuroFilter] = {}
        self.preset_name = preset
        cfg = SMOOTHING_PRESETS.get(preset, SMOOTHING_PRESETS["balanced"])
        self.min_cutoff = cfg["min_cutoff"]
        self.beta = cfg["beta"]
        self.d_cutoff = cfg["d_cutoff"]

    def set_preset(self, preset: str) -> None:
        if preset not in SMOOTHING_PRESETS:
            preset = "balanced"
        self.preset_name = preset
        cfg = SMOOTHING_PRESETS[preset]
        self.min_cutoff = cfg["min_cutoff"]
        self.beta = cfg["beta"]
        self.d_cutoff = cfg["d_cutoff"]
        for flt in self._filters.values():
            flt.min_cutoff = self.min_cutoff
            flt.beta = self.beta
            flt.d_cutoff = self.d_cutoff

    def reset(self) -> None:
        for flt in self._filters.values():
            flt.reset()

    def filter_dict(self, values: Dict[str, float], timestamp: float) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for key, val in values.items():
            # Premade discrete selectors should never be blurred across integer indices
            if key in ("ParamPremadeEyes", "ParamPremadeMouth"):
                out[key] = val
                continue
            flt = self._filters.get(key)
            if flt is None:
                # Blink and mouth benefit from slightly faster responsiveness
                if "Eye" in key and "Open" in key:
                    flt = OneEuroFilter(self.min_cutoff * 1.6, self.beta * 1.8, self.d_cutoff)
                elif "Mouth" in key:
                    flt = OneEuroFilter(self.min_cutoff * 1.4, self.beta * 1.5, self.d_cutoff)
                else:
                    flt = OneEuroFilter(self.min_cutoff, self.beta, self.d_cutoff)
                self._filters[key] = flt
            out[key] = flt.update(val, timestamp)
        return out


class NeutralCalibrator:
    """Stores neutral head pose and optional resting brow/gaze baselines for instant recentering."""

    def __init__(self) -> None:
        self.head_offset = HeadPose()
        self.brow_l_offset = 0.0
        self.brow_r_offset = 0.0
        self.gaze_x_offset = 0.0
        self.gaze_y_offset = 0.0
        self.calibrated = False

    def calibrate(self, head: HeadPose, brow_l: float = 0.0, brow_r: float = 0.0, gaze_x: float = 0.0, gaze_y: float = 0.0) -> None:
        self.head_offset = HeadPose(
            yaw=head.yaw,
            pitch=head.pitch,
            roll=head.roll,
            tx=head.tx,
            ty=head.ty,
            tz=head.tz,
        )
        self.brow_l_offset = brow_l
        self.brow_r_offset = brow_r
        self.gaze_x_offset = gaze_x
        self.gaze_y_offset = gaze_y
        self.calibrated = True

    def reset(self) -> None:
        self.head_offset = HeadPose()
        self.brow_l_offset = 0.0
        self.brow_r_offset = 0.0
        self.gaze_x_offset = 0.0
        self.gaze_y_offset = 0.0
        self.calibrated = False

    def apply_head(self, head: HeadPose) -> HeadPose:
        if not self.calibrated:
            return head
        return HeadPose(
            yaw=head.yaw - self.head_offset.yaw,
            pitch=head.pitch - self.head_offset.pitch,
            roll=head.roll - self.head_offset.roll,
            tx=head.tx - self.head_offset.tx,
            ty=head.ty - self.head_offset.ty,
            tz=head.tz - self.head_offset.tz,
        )
