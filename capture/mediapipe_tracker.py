"""MediaPipe Face Landmarker wrapper extracting 52 ARKit blendshapes, 3D head pose, and preview overlay."""

from __future__ import annotations

import math
from pathlib import Path
import time
from typing import Dict, List, Optional, Tuple

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
import numpy as np

from .schema import HeadPose, TrackingFrame, empty_blendshapes, normalize_blendshape_name


# Key facial landmark contours for sleek studio overlay
OVAL_IDX = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
LEFT_EYE_IDX = [33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7]
RIGHT_EYE_IDX = [362, 398, 384, 385, 386, 387, 388, 466, 263, 249, 390, 373, 374, 380, 381, 382]
LIPS_OUTER_IDX = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
LEFT_BROW_IDX = [70, 63, 105, 66, 107]
RIGHT_BROW_IDX = [336, 296, 334, 293, 300]
LEFT_IRIS_IDX = [468, 469, 470, 471, 472]
RIGHT_IRIS_IDX = [473, 474, 475, 476, 477]


def rotation_matrix_to_euler_deg(matrix_4x4: np.ndarray) -> HeadPose:
    """Decompose MediaPipe 4x4 facial transformation matrix into (yaw, pitch, roll) in degrees."""
    R = np.array(matrix_4x4[:3, :3], dtype=np.float64)
    # MediaPipe facial matrix is right-handed camera space (+X right, +Y up, +Z toward viewer).
    sy = math.sqrt(R[0, 0] * R[0, 0] + R[1, 0] * R[1, 0])
    singular = sy < 1e-6
    if not singular:
        pitch = math.atan2(R[2, 1], R[2, 2])
        yaw = math.atan2(-R[2, 0], sy)
        roll = math.atan2(R[1, 0], R[0, 0])
    else:
        pitch = math.atan2(-R[1, 2], R[1, 1])
        yaw = math.atan2(-R[2, 0], sy)
        roll = 0.0

    tx = float(matrix_4x4[0, 3])
    ty = float(matrix_4x4[1, 3])
    tz = float(matrix_4x4[2, 3])

    return HeadPose(
        yaw=math.degrees(yaw),
        pitch=math.degrees(pitch),
        roll=math.degrees(roll),
        tx=tx,
        ty=ty,
        tz=tz,
    )


class MediaPipeFaceTracker:
    """Runs MediaPipe Face Landmarker on BGR frames to output 52 ARKit blendshapes + 3D HeadPose."""

    def __init__(self, model_path: Path, draw_overlay: bool = True, preview_width: int = 480) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(f"MediaPipe model not found at {self.model_path}")
        self.draw_overlay = draw_overlay
        self.preview_width = preview_width
        self._last_ts_ms = 0

        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.45,
            min_face_presence_confidence=0.45,
            min_tracking_confidence=0.45,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)

    def close(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None

    def process_bgr(self, frame_bgr: np.ndarray, source_name: str = "webcam", flip_preview: bool = False) -> TrackingFrame:
        """Analyze one BGR image frame and return a populated TrackingFrame."""
        t0 = time.perf_counter()
        if flip_preview:
            frame_bgr = cv2.flip(frame_bgr, 1)

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        now_ms = int(time.monotonic() * 1000)
        if now_ms <= self._last_ts_ms:
            now_ms = self._last_ts_ms + 1
        self._last_ts_ms = now_ms

        result = self._landmarker.detect_for_video(mp_image, now_ms)

        blendshapes = empty_blendshapes()
        head = HeadPose()
        face_detected = False
        landmarks_2d: Optional[List[Tuple[float, float]]] = None

        if result.face_landmarks:
            face_detected = True
            lm_list = result.face_landmarks[0]

            if result.face_blendshapes:
                for cat in result.face_blendshapes[0]:
                    canon = normalize_blendshape_name(cat.category_name)
                    if canon is not None:
                        blendshapes[canon] = float(cat.score)

            if result.facial_transformation_matrixes:
                mat = np.asarray(result.facial_transformation_matrixes[0], dtype=np.float64)
                head = rotation_matrix_to_euler_deg(mat)

            if self.draw_overlay:
                self._draw_landmarks(frame_bgr, lm_list)

            # Save a lightweight subset for optional client overlay
            landmarks_2d = [(round(lm_list[i].x, 4), round(lm_list[i].y, 4)) for i in (1, 33, 263, 61, 291, 152) if i < len(lm_list)]

        preview_jpeg = self._encode_preview(frame_bgr)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        return TrackingFrame(
            timestamp=time.time(),
            source=source_name,
            face_detected=face_detected,
            head=head,
            blendshapes=blendshapes,
            latency_ms=latency_ms,
            preview_jpeg=preview_jpeg,
            landmarks_2d=landmarks_2d,
        )

    def _draw_landmarks(self, img: np.ndarray, landmarks) -> None:
        h, w = img.shape[:2]

        def pts(indices: List[int]) -> np.ndarray:
            arr = []
            for idx in indices:
                if idx < len(landmarks):
                    arr.append([int(landmarks[idx].x * w), int(landmarks[idx].y * h)])
            return np.array(arr, dtype=np.int32)

        cv2.polylines(img, [pts(OVAL_IDX)], True, (190, 145, 95), 1, cv2.LINE_AA)
        cv2.polylines(img, [pts(LEFT_EYE_IDX)], True, (110, 235, 255), 1, cv2.LINE_AA)
        cv2.polylines(img, [pts(RIGHT_EYE_IDX)], True, (110, 235, 255), 1, cv2.LINE_AA)
        cv2.polylines(img, [pts(LIPS_OUTER_IDX)], True, (175, 130, 255), 1, cv2.LINE_AA)
        cv2.polylines(img, [pts(LEFT_BROW_IDX)], False, (125, 255, 180), 2, cv2.LINE_AA)
        cv2.polylines(img, [pts(RIGHT_BROW_IDX)], False, (125, 255, 180), 2, cv2.LINE_AA)

        for iris_idx in (468, 473):
            if iris_idx < len(landmarks):
                cx = int(landmarks[iris_idx].x * w)
                cy = int(landmarks[iris_idx].y * h)
                cv2.circle(img, (cx, cy), 3, (0, 220, 255), -1, cv2.LINE_AA)

    def _encode_preview(self, img: np.ndarray) -> bytes:
        h, w = img.shape[:2]
        if w > self.preview_width:
            scale = self.preview_width / float(w)
            img = cv2.resize(img, (self.preview_width, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
        return buf.tobytes() if ok else b""
