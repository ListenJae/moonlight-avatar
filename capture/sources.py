"""Multi-source facial capture engines:
1. WebcamSource: Any USB/built-in/virtual webcam (DirectShow/OpenCV) or RTSP/HTTP MJPEG stream.
2. IPhoneUDPSource: Native 60 FPS iPhone TrueDepth ARKit UDP receiver (iFacialMocap / VTube Studio iOS / Live Link Face / FaceCap OSC).
3. IPhoneBrowserSource: Zero-app-install iPhone/phone camera via built-in mobile web page over WebSocket + MediaPipe.
4. SimulatorSource: Synthetic animated face for rigging verification without a physical camera.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import socket
import sys
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from .mediapipe_tracker import MediaPipeFaceTracker
from .schema import HeadPose, TrackingFrame, empty_blendshapes, normalize_blendshape_name


def enumerate_webcams(max_index: int = 6) -> List[Dict[str, Any]]:
    """Probe available local cameras cleanly without blocking."""
    devices: List[Dict[str, Any]] = []
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, backend)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)
            devices.append({"index": idx, "name": f"Camera {idx} ({w}x{h})", "width": w, "height": h})
            cap.release()
    return devices


# ---------------------------------------------------------------------------
# 1. iPhone TrueDepth Packet Parsers (iFacialMocap, VTS iOS JSON, OSC/FaceCap)
# ---------------------------------------------------------------------------

def parse_ifacialmocap_packet(raw: bytes) -> Optional[TrackingFrame]:
    """Parse iFacialMocap / Waidayo / FaceMotion3D ASCII UDP payload or VTube Studio iOS JSON."""
    text = raw.decode("utf-8", errors="ignore").strip()
    if not text:
        return None

    # Format A: VTube Studio iPhone JSON UDP
    if text.startswith("{"):
        try:
            data = json.loads(text)
            bs = empty_blendshapes()
            for item in data.get("BlendShapes", []):
                k = normalize_blendshape_name(str(item.get("k", "")))
                if k:
                    bs[k] = float(item.get("v", 0.0))
            rot = data.get("Rotation", {})
            pos = data.get("Position", {})
            head = HeadPose(
                yaw=float(rot.get("y", 0.0)),
                pitch=float(rot.get("x", 0.0)),
                roll=float(rot.get("z", 0.0)),
                tx=float(pos.get("x", 0.0)),
                ty=float(pos.get("y", 0.0)),
                tz=float(pos.get("z", 0.0)),
            )
            eye_l = data.get("EyeLeft", {})
            eye_r = data.get("EyeRight", {})
            return TrackingFrame(
                timestamp=time.time(),
                source="iphone_vts_udp",
                face_detected=bool(data.get("FaceFound", True)),
                head=head,
                blendshapes=bs,
                left_eye_euler=(float(eye_l.get("x", 0.0)), float(eye_l.get("y", 0.0))),
                right_eye_euler=(float(eye_r.get("x", 0.0)), float(eye_r.get("y", 0.0))),
            )
        except Exception:
            return None

    # Format B: iFacialMocap pipe-delimited string
    # Example: eyeBlink_L-12|eyeBlink_R-14|...|head#1.2,-3.4,0.5,0.01,0.02,-0.5|rightEye#0,0,0|leftEye#0,0,0|
    if "|" not in text and "=" not in text:
        return None

    bs = empty_blendshapes()
    head = HeadPose()
    left_eye = (0.0, 0.0)
    right_eye = (0.0, 0.0)
    parsed_any = False

    # Split head section if '=' separates blendshapes and transforms
    if "=" in text:
        bs_part, transform_part = text.split("=", 1)
        tokens = bs_part.split("|") + transform_part.split("|")
    else:
        tokens = text.split("|")

    for tok in tokens:
        tok = tok.strip()
        if not tok:
            continue
        if "#" in tok:
            key, vals_str = tok.split("#", 1)
            parts = [p for p in vals_str.split(",") if p.strip()]
            try:
                floats = [float(p) for p in parts]
            except ValueError:
                continue
            key_l = key.strip().lower()
            if key_l == "head" and len(floats) >= 3:
                # iFacialMocap sends pitch(X), yaw(Y), roll(Z) in degrees + optional tx,ty,tz
                head.pitch = -floats[0]
                head.yaw = floats[1]
                head.roll = floats[2]
                if len(floats) >= 6:
                    head.tx, head.ty, head.tz = floats[3], floats[4], floats[5]
                parsed_any = True
            elif key_l == "lefteye" and len(floats) >= 2:
                left_eye = (floats[0], floats[1])
                parsed_any = True
            elif key_l == "righteye" and len(floats) >= 2:
                right_eye = (floats[0], floats[1])
                parsed_any = True
        elif "-" in tok or "&" in tok:
            sep = "&" if "&" in tok else "-"
            raw_name, raw_val = tok.rsplit(sep, 1)
            canon = normalize_blendshape_name(raw_name)
            if canon:
                try:
                    val = float(raw_val)
                    # iFacialMocap encodes blendshapes 0..100; normalize to 0..1
                    if val > 1.0:
                        val = val / 100.0
                    bs[canon] = max(0.0, min(1.0, val))
                    parsed_any = True
                except ValueError:
                    pass

    if not parsed_any:
        return None

    return TrackingFrame(
        timestamp=time.time(),
        source="iphone_ifacialmocap",
        face_detected=True,
        head=head,
        blendshapes=bs,
        left_eye_euler=left_eye,
        right_eye_euler=right_eye,
    )


def _read_osc_string(buf: bytes, offset: int) -> Tuple[str, int]:
    end = buf.find(b"\x00", offset)
    if end == -1:
        return "", len(buf)
    s = buf[offset:end].decode("utf-8", errors="ignore")
    next_off = (end + 4) & ~3
    return s, next_off


def parse_osc_messages(packet: bytes) -> List[Tuple[str, List[Any]]]:
    """Minimal zero-dependency OSC message/bundle parser for Live Link Face & FaceCap."""
    results: List[Tuple[str, List[Any]]] = []
    if packet.startswith(b"#bundle\x00"):
        off = 16  # skip '#bundle\0' + 8-byte timetag
        while off + 4 <= len(packet):
            size = struct.unpack(">i", packet[off:off + 4])[0]
            off += 4
            if size <= 0 or off + size > len(packet):
                break
            results.extend(parse_osc_messages(packet[off:off + size]))
            off += size
        return results

    address, off = _read_osc_string(packet, 0)
    if not address.startswith("/") or off >= len(packet):
        return results
    typetags, off = _read_osc_string(packet, off)
    if not typetags.startswith(","):
        return results

    args: List[Any] = []
    for tag in typetags[1:]:
        if tag == "f" and off + 4 <= len(packet):
            args.append(struct.unpack(">f", packet[off:off + 4])[0])
            off += 4
        elif tag == "i" and off + 4 <= len(packet):
            args.append(struct.unpack(">i", packet[off:off + 4])[0])
            off += 4
        elif tag == "s":
            s, off = _read_osc_string(packet, off)
            args.append(s)
        elif tag == "d" and off + 8 <= len(packet):
            args.append(struct.unpack(">d", packet[off:off + 8])[0])
            off += 8
    results.append((address, args))
    return results


# FaceCap 52 blendshape index order (standard ARKit alphabetical order)
FACECAP_ORDER: Tuple[str, ...] = (
    "browInnerUp", "browDownLeft", "browDownRight", "browOuterUpLeft", "browOuterUpRight",
    "eyeLookUpLeft", "eyeLookUpRight", "eyeLookDownLeft", "eyeLookDownRight",
    "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight",
    "eyeBlinkLeft", "eyeBlinkRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "noseSneerLeft", "noseSneerRight",
    "jawOpen", "jawForward", "jawLeft", "jawRight",
    "mouthFunnel", "mouthPucker", "mouthLeft", "mouthRight",
    "mouthRollUpper", "mouthRollLower", "mouthShrugUpper", "mouthShrugLower",
    "mouthClose", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthDimpleLeft", "mouthDimpleRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "mouthLowerDownLeft", "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight",
    "mouthStretchLeft", "mouthStretchRight", "tongueOut",
)


# ---------------------------------------------------------------------------
# Base Source & Concrete Implementations
# ---------------------------------------------------------------------------

class BaseCaptureSource:
    name: str = "base"

    def __init__(self, on_frame: Callable[[TrackingFrame], None]) -> None:
        self._on_frame = on_frame
        self._running = False
        self._status = "stopped"
        self._error: Optional[str] = None
        self._fps = 0.0

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "source": self.name,
            "running": self._running,
            "status": self._status,
            "error": self._error,
            "fps": round(self._fps, 1),
        }

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        self._running = False
        self._status = "stopped"


class WebcamSource(BaseCaptureSource):
    """Captures from any local webcam index OR RTSP/HTTP MJPEG stream URL using MediaPipe."""

    name = "webcam"

    def __init__(
        self,
        on_frame: Callable[[TrackingFrame], None],
        model_path: Path,
        device: Any = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
        draw_overlay: bool = True,
    ) -> None:
        super().__init__(on_frame)
        self.model_path = model_path
        self.device = device
        self.width = width
        self.height = height
        self.target_fps = fps
        self.draw_overlay = draw_overlay
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._error = None
        self._status = "starting"
        self._thread = threading.Thread(target=self._loop, daemon=True, name="WebcamCaptureThread")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._status = "stopped"

    def _loop(self) -> None:
        tracker: Optional[MediaPipeFaceTracker] = None
        cap: Optional[cv2.VideoCapture] = None
        try:
            tracker = MediaPipeFaceTracker(self.model_path, draw_overlay=self.draw_overlay)
            if isinstance(self.device, int):
                backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
                cap = cv2.VideoCapture(self.device, backend)
                if not cap.isOpened():
                    cap = cv2.VideoCapture(self.device)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                cap.set(cv2.CAP_PROP_FPS, self.target_fps)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                src_label = f"webcam:{self.device}"
            else:
                cap = cv2.VideoCapture(str(self.device))
                src_label = f"stream:{self.device}"

            if not cap or not cap.isOpened():
                self._error = f"Could not open video source '{self.device}'. Check camera connection/permissions or switch to iPhone/Simulator mode."
                self._status = "error"
                self._running = False
                return

            self._status = "running"
            frame_times: List[float] = []

            while self._running:
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    time.sleep(0.02)
                    continue

                tf = tracker.process_bgr(frame_bgr, source_name=src_label, flip_preview=False)
                now = time.monotonic()
                frame_times.append(now)
                frame_times = [t for t in frame_times if now - t <= 1.0]
                self._fps = float(len(frame_times))
                tf.fps = self._fps
                self._on_frame(tf)
        except Exception as exc:
            self._error = str(exc)
            self._status = "error"
        finally:
            if cap is not None:
                cap.release()
            if tracker is not None:
                tracker.close()
            self._running = False
            if self._status == "running":
                self._status = "stopped"


class IPhoneUDPSource(BaseCaptureSource):
    """Receives native 60 FPS iPhone TrueDepth ARKit tracking over UDP.
    Simultaneously listens on:
    - Port 49983: iFacialMocap / VTube Studio iOS / Waidayo / FaceMotion3D
    - Port 11111: FaceCap OSC / Live Link Face OSC
    """

    name = "iphone_udp"

    def __init__(
        self,
        on_frame: Callable[[TrackingFrame], None],
        ifacialmocap_port: int = 49983,
        osc_port: int = 11111,
    ) -> None:
        super().__init__(on_frame)
        self.ifacialmocap_port = ifacialmocap_port
        self.osc_port = osc_port
        self._threads: List[threading.Thread] = []
        self._sockets: List[socket.socket] = []
        self._last_sender: Optional[str] = None
        self._protocol_detected: str = "waiting"
        self._osc_state_bs = empty_blendshapes()
        self._osc_state_head = HeadPose()
        self._osc_left_eye = (0.0, 0.0)
        self._osc_right_eye = (0.0, 0.0)

    @property
    def status(self) -> Dict[str, Any]:
        base = super().status
        base.update({
            "ifacialmocap_port": self.ifacialmocap_port,
            "osc_port": self.osc_port,
            "last_sender": self._last_sender,
            "protocol_detected": self._protocol_detected,
        })
        return base

    def send_ifacialmocap_handshake(self, iphone_ip: str, port: int = 49983) -> bool:
        """Ping iFacialMocap app on the iPhone so it immediately starts streaming back to this PC."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.sendto(b"iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719", (iphone_ip, port))
            return True
        except OSError:
            return False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._error = None
        self._status = "listening"
        self._threads = [
            threading.Thread(target=self._listen_ifacialmocap, daemon=True, name="IPhoneUDP-49983"),
            threading.Thread(target=self._listen_osc, daemon=True, name="IPhoneOSC-11111"),
        ]
        for th in self._threads:
            th.start()

    def stop(self) -> None:
        self._running = False
        for sock in self._sockets:
            try:
                sock.close()
            except OSError:
                pass
        self._sockets.clear()
        for th in self._threads:
            if th.is_alive():
                th.join(timeout=1.5)
        self._threads.clear()
        self._status = "stopped"

    def _listen_ifacialmocap(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.ifacialmocap_port))
            sock.settimeout(0.5)
            self._sockets.append(sock)
        except OSError as exc:
            self._error = f"UDP {self.ifacialmocap_port} bind error: {exc}"
            return

        frame_times: List[float] = []
        while self._running:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break

            tf = parse_ifacialmocap_packet(data)
            if tf is None:
                continue
            self._last_sender = f"{addr[0]}:{addr[1]}"
            self._protocol_detected = tf.source
            self._status = "streaming"

            now = time.monotonic()
            frame_times.append(now)
            frame_times = [t for t in frame_times if now - t <= 1.0]
            self._fps = float(len(frame_times))
            tf.fps = self._fps
            self._on_frame(tf)

    def _listen_osc(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.osc_port))
            sock.settimeout(0.5)
            self._sockets.append(sock)
        except OSError as exc:
            self._error = f"UDP {self.osc_port} bind error: {exc}"
            return

        frame_times: List[float] = []
        while self._running:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break

            msgs = parse_osc_messages(data)
            if not msgs:
                continue

            updated = False
            for address, args in msgs:
                if address == "/W" and len(args) >= 2:
                    idx = int(args[0])
                    val = float(args[1])
                    if 0 <= idx < len(FACECAP_ORDER):
                        self._osc_state_bs[FACECAP_ORDER[idx]] = max(0.0, min(1.0, val))
                        updated = True
                elif address == "/HR" and len(args) >= 3:
                    self._osc_state_head.pitch = -float(args[0])
                    self._osc_state_head.yaw = float(args[1])
                    self._osc_state_head.roll = float(args[2])
                    updated = True
                elif address == "/HT" and len(args) >= 3:
                    self._osc_state_head.tx = float(args[0])
                    self._osc_state_head.ty = float(args[1])
                    self._osc_state_head.tz = float(args[2])
                    updated = True
                elif address == "/ELR" and len(args) >= 2:
                    self._osc_left_eye = (float(args[0]), float(args[1]))
                    updated = True
                elif address == "/ERR" and len(args) >= 2:
                    self._osc_right_eye = (float(args[0]), float(args[1]))
                    updated = True
                elif address.startswith("/blendshape/") or address.startswith("/arkit/"):
                    raw_bs = address.rsplit("/", 1)[-1]
                    canon = normalize_blendshape_name(raw_bs)
                    if canon and args:
                        self._osc_state_bs[canon] = max(0.0, min(1.0, float(args[0])))
                        updated = True

            if updated:
                self._last_sender = f"{addr[0]}:{addr[1]}"
                self._protocol_detected = "iphone_osc_facecap"
                self._status = "streaming"
                now = time.monotonic()
                frame_times.append(now)
                frame_times = [t for t in frame_times if now - t <= 1.0]
                self._fps = float(len(frame_times))
                self._on_frame(
                    TrackingFrame(
                        timestamp=time.time(),
                        source="iphone_osc",
                        face_detected=True,
                        head=HeadPose(
                            yaw=self._osc_state_head.yaw,
                            pitch=self._osc_state_head.pitch,
                            roll=self._osc_state_head.roll,
                            tx=self._osc_state_head.tx,
                            ty=self._osc_state_head.ty,
                            tz=self._osc_state_head.tz,
                        ),
                        blendshapes=dict(self._osc_state_bs),
                        left_eye_euler=self._osc_left_eye,
                        right_eye_euler=self._osc_right_eye,
                        fps=self._fps,
                    )
                )


class IPhoneBrowserSource(BaseCaptureSource):
    """Processes live JPEG camera frames pushed from any iPhone/Android browser via WebSocket."""

    name = "iphone_browser"

    def __init__(self, on_frame: Callable[[TrackingFrame], None], model_path: Path, draw_overlay: bool = True) -> None:
        super().__init__(on_frame)
        self.model_path = model_path
        self.draw_overlay = draw_overlay
        self._tracker: Optional[MediaPipeFaceTracker] = None
        self._lock = threading.Lock()
        self._frame_times: List[float] = []
        self._connected_clients = 0

    @property
    def status(self) -> Dict[str, Any]:
        base = super().status
        base["connected_phones"] = self._connected_clients
        return base

    def set_connected_clients(self, count: int) -> None:
        self._connected_clients = count
        if self._running:
            self._status = "streaming" if count > 0 else "waiting_for_phone"

    def start(self) -> None:
        if self._running:
            return
        self._error = None
        with self._lock:
            if self._tracker is None:
                self._tracker = MediaPipeFaceTracker(self.model_path, draw_overlay=self.draw_overlay)
        self._running = True
        self._status = "streaming" if self._connected_clients > 0 else "waiting_for_phone"

    def stop(self) -> None:
        self._running = False
        with self._lock:
            if self._tracker is not None:
                self._tracker.close()
                self._tracker = None
        self._status = "stopped"

    def ingest_jpeg(self, jpeg_bytes: bytes) -> None:
        """Called when a mobile browser sends a camera JPEG frame over WebSocket."""
        if not self._running or not jpeg_bytes:
            return
        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame_bgr is None:
            return
        with self._lock:
            if self._tracker is None:
                return
            tf = self._tracker.process_bgr(frame_bgr, source_name="iphone_browser", flip_preview=False)
        now = time.monotonic()
        self._frame_times.append(now)
        self._frame_times = [t for t in self._frame_times if now - t <= 1.0]
        self._fps = float(len(self._frame_times))
        tf.fps = self._fps
        self._status = "streaming"
        self._on_frame(tf)


class SimulatorSource(BaseCaptureSource):
    """Generates realistic animated ARKit 52-blendshape + HeadPose frames for rigging tests without a camera."""

    name = "simulator"

    def __init__(self, on_frame: Callable[[TrackingFrame], None], fps: int = 30) -> None:
        super().__init__(on_frame)
        self.target_fps = fps
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._error = None
        self._status = "running"
        self._thread = threading.Thread(target=self._loop, daemon=True, name="SimulatorSource")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._status = "stopped"

    def _loop(self) -> None:
        t_start = time.monotonic()
        interval = 1.0 / max(1, self.target_fps)
        self._fps = float(self.target_fps)

        while self._running:
            t = time.monotonic() - t_start
            bs = empty_blendshapes()

            # Smooth head sway
            yaw = 14.0 * math.sin(t * 0.7)
            pitch = 8.0 * math.sin(t * 0.5 + 0.6)
            roll = 6.0 * math.sin(t * 0.45 + 1.2)

            # Natural periodic blinking every ~3.6 seconds
            blink_phase = t % 3.6
            blink = 0.0
            if 3.25 < blink_phase < 3.48:
                blink = math.sin(((blink_phase - 3.25) / 0.23) * math.pi)
            bs["eyeBlinkLeft"] = blink
            bs["eyeBlinkRight"] = blink

            # Expressive gaze sweep
            gaze_x = math.sin(t * 1.1)
            gaze_y = 0.6 * math.cos(t * 0.85)
            if gaze_x >= 0:
                bs["eyeLookOutLeft"] = gaze_x * 0.7
                bs["eyeLookInRight"] = gaze_x * 0.7
            else:
                bs["eyeLookInLeft"] = -gaze_x * 0.7
                bs["eyeLookOutRight"] = -gaze_x * 0.7
            if gaze_y >= 0:
                bs["eyeLookUpLeft"] = gaze_y * 0.7
                bs["eyeLookUpRight"] = gaze_y * 0.7
            else:
                bs["eyeLookDownLeft"] = -gaze_y * 0.7
                bs["eyeLookDownRight"] = -gaze_y * 0.7

            # Speech-like jaw modulation
            speech_env = max(0.0, math.sin(t * 0.55))
            jaw = speech_env * (0.35 + 0.35 * abs(math.sin(t * 5.2)))
            bs["jawOpen"] = min(1.0, jaw)

            # Gentle smile wave
            smile = 0.35 + 0.35 * math.sin(t * 0.4 + 0.5)
            bs["mouthSmileLeft"] = smile
            bs["mouthSmileRight"] = smile
            bs["cheekSquintLeft"] = smile * 0.5
            bs["cheekSquintRight"] = smile * 0.5

            # Subtle expressive brows
            brow_up = max(0.0, math.sin(t * 0.6)) * 0.45
            bs["browInnerUp"] = brow_up
            bs["browOuterUpLeft"] = brow_up * 0.7
            bs["browOuterUpRight"] = brow_up * 0.7

            tf = TrackingFrame(
                timestamp=time.time(),
                source="simulator",
                face_detected=True,
                head=HeadPose(yaw=yaw, pitch=pitch, roll=roll),
                blendshapes=bs,
                fps=self._fps,
                latency_ms=0.5,
            )
            self._on_frame(tf)
            time.sleep(interval)
