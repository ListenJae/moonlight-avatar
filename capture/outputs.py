"""Multi-protocol Rigging Connectors:
1. VTubeStudioConnector: Official VTube Studio Public API v1.0 (ws://127.0.0.1:8001)
2. RigWebSocketHub: Real-time 60Hz JSON WebSocket server (ws://0.0.0.0:8765) for custom Cubism/Unity/Godot/Web rigs
3. OSCVMCOutput: UDP VMC Protocol (/VMC/Ext/*) + Live2D OSC (/live2d/param/*) + optional ARKit OSC
"""

from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from pythonosc.osc_bundle_builder import IMMEDIATELY, OscBundleBuilder
from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.udp_client import SimpleUDPClient
import websockets

from .schema import HeadPose


def euler_deg_to_quat_xyzw(pitch_deg: float, yaw_deg: float, roll_deg: float) -> Tuple[float, float, float, float]:
    """Convert Euler angles (degrees) into a unit quaternion (x, y, z, w) for VMC bone poses."""
    rx = math.radians(pitch_deg) * 0.5
    ry = math.radians(yaw_deg) * 0.5
    rz = math.radians(roll_deg) * 0.5
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    qx = sx * cy * cz - cx * sy * sz
    qy = cx * sy * cz + sx * cy * sz
    qz = cx * cy * sz - sx * sy * cz
    qw = cx * cy * cz + sx * sy * sz
    return qx, qy, qz, qw


# ---------------------------------------------------------------------------
# 1. VTube Studio Public API Connector (ws://127.0.0.1:8001)
# ---------------------------------------------------------------------------

class VTubeStudioConnector:
    """Connects to VTube Studio's local WebSocket API and streams live tracking + expressions."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8001,
        plugin_name: str = "Antigravity Facial Capture",
        plugin_developer: str = "Moonlight Detective Studio",
        token_path: Optional[Path] = None,
        mode: str = "vts_tracking",
        enabled: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.plugin_name = plugin_name
        self.plugin_developer = plugin_developer
        self.token_path = token_path or Path(".vts_token.json")
        self.mode = mode  # "vts_tracking" or "direct_live2d"
        self.enabled = enabled

        self._ws: Any = None
        self._authenticated = False
        self._status = "disabled" if not enabled else "disconnected"
        self._last_error: Optional[str] = None
        self._token: Optional[str] = self._load_token()
        self._task: Optional[asyncio.Task] = None
        self._latest_live2d: Dict[str, float] = {}
        self._latest_face_found: bool = False
        self._pending_expressions: List[Tuple[str, bool]] = []
        self._last_sent_count = 0

    def _load_token(self) -> Optional[str]:
        if self.token_path.exists():
            try:
                return json.loads(self.token_path.read_text(encoding="utf-8")).get("token")
            except Exception:
                return None
        return None

    def _save_token(self, token: str) -> None:
        self._token = token
        try:
            self.token_path.write_text(json.dumps({"token": token}, indent=2), encoding="utf-8")
        except OSError:
            pass

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "connected": self._ws is not None and self._authenticated,
            "status": self._status,
            "endpoint": f"ws://{self.host}:{self.port}",
            "mode": self.mode,
            "has_token": bool(self._token),
            "last_error": self._last_error,
            "frames_sent": self._last_sent_count,
        }

    def update_tracking(self, live2d: Dict[str, float], face_found: bool) -> None:
        self._latest_live2d = dict(live2d)
        self._latest_face_found = face_found

    def queue_expression(self, expression_file: str, active: bool) -> None:
        self._pending_expressions.append((expression_file, active))

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_loop(), name="VTubeStudioConnector")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        self._authenticated = False
        self._status = "stopped"

    async def _send_req(self, ws, message_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        req = {
            "apiName": "VTubeStudioPublicAPI",
            "apiVersion": "1.0",
            "requestID": uuid.uuid4().hex[:12],
            "messageType": message_type,
            "data": data,
        }
        await ws.send(json.dumps(req))
        raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
        return json.loads(raw)

    def _build_vts_param_values(self, live2d: Dict[str, float]) -> List[Dict[str, Any]]:
        if self.mode == "direct_live2d":
            return [{"id": k, "value": round(float(v), 4)} for k, v in live2d.items()]

        # Default VTube Studio tracking input IDs (works out of the box with VTS auto-setup)
        brows_avg = 0.5 * (live2d.get("ParamBrowLY", 0.0) + live2d.get("ParamBrowRY", 0.0))
        return [
            {"id": "FaceAngleX", "value": round(live2d.get("ParamAngleX", 0.0), 4)},
            {"id": "FaceAngleY", "value": round(live2d.get("ParamAngleY", 0.0), 4)},
            {"id": "FaceAngleZ", "value": round(live2d.get("ParamAngleZ", 0.0), 4)},
            {"id": "EyeOpenLeft", "value": round(live2d.get("ParamEyeLOpen", 1.0), 4)},
            {"id": "EyeOpenRight", "value": round(live2d.get("ParamEyeROpen", 1.0), 4)},
            {"id": "EyeLeftX", "value": round(live2d.get("ParamEyeBallX", 0.0), 4)},
            {"id": "EyeLeftY", "value": round(live2d.get("ParamEyeBallY", 0.0), 4)},
            {"id": "EyeRightX", "value": round(live2d.get("ParamEyeBallX", 0.0), 4)},
            {"id": "EyeRightY", "value": round(live2d.get("ParamEyeBallY", 0.0), 4)},
            {"id": "MouthOpen", "value": round(live2d.get("ParamMouthOpenY", 0.0), 4)},
            {"id": "MouthSmile", "value": round(0.5 + 0.5 * live2d.get("ParamMouthForm", 0.0), 4)},
            {"id": "Brows", "value": round(0.5 + 0.5 * brows_avg, 4)},
            {"id": "BrowLeftY", "value": round(0.5 + 0.5 * live2d.get("ParamBrowLY", 0.0), 4)},
            {"id": "BrowRightY", "value": round(0.5 + 0.5 * live2d.get("ParamBrowRY", 0.0), 4)},
            {"id": "CheekPuff", "value": round(live2d.get("ParamCheek", 0.0), 4)},
        ]

    async def _run_loop(self) -> None:
        while True:
            if not self.enabled:
                self._status = "disabled"
                self._authenticated = False
                await asyncio.sleep(0.5)
                continue

            url = f"ws://{self.host}:{self.port}"
            try:
                self._status = "connecting"
                async with websockets.connect(url, open_timeout=3.0, ping_interval=10.0) as ws:
                    self._ws = ws
                    self._last_error = None

                    # 1. Authenticate (request new token if missing/rejected)
                    if not self._token:
                        self._status = "awaiting_vts_approval"
                        tok_resp = await self._send_req(ws, "AuthenticationTokenRequest", {
                            "pluginName": self.plugin_name,
                            "pluginDeveloper": self.plugin_developer,
                        })
                        token = tok_resp.get("data", {}).get("authenticationToken")
                        if not token:
                            self._last_error = tok_resp.get("data", {}).get("message", "VTS auth approval denied")
                            self._status = "auth_denied"
                            await asyncio.sleep(3.0)
                            continue
                        self._save_token(token)

                    auth_resp = await self._send_req(ws, "AuthenticationRequest", {
                        "pluginName": self.plugin_name,
                        "pluginDeveloper": self.plugin_developer,
                        "authenticationToken": self._token,
                    })
                    if not auth_resp.get("data", {}).get("authenticated", False):
                        self._token = None
                        self._last_error = "Stored VTS token rejected; re-requesting approval."
                        self._status = "reauthenticating"
                        await asyncio.sleep(1.0)
                        continue

                    self._authenticated = True
                    self._status = "connected"

                    # 2. Stream parameters at ~60 Hz
                    while self.enabled:
                        # Process queued expression toggles first
                        while self._pending_expressions:
                            expr_file, active = self._pending_expressions.pop(0)
                            await self._send_req(ws, "ExpressionActivationRequest", {
                                "expressionFile": expr_file,
                                "active": active,
                            })

                        if self._latest_live2d:
                            param_values = self._build_vts_param_values(self._latest_live2d)
                            req = {
                                "apiName": "VTubeStudioPublicAPI",
                                "apiVersion": "1.0",
                                "requestID": "trk",
                                "messageType": "InjectParameterDataRequest",
                                "data": {
                                    "faceFound": self._latest_face_found,
                                    "mode": "set",
                                    "parameterValues": param_values,
                                },
                            }
                            await ws.send(json.dumps(req))
                            # Drain response without blocking hard
                            try:
                                await asyncio.wait_for(ws.recv(), timeout=0.05)
                            except asyncio.TimeoutError:
                                pass
                            self._last_sent_count += 1
                        await asyncio.sleep(1.0 / 60.0)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._ws = None
                self._authenticated = False
                self._status = "waiting_for_vts"
                self._last_error = f"VTube Studio not reachable on {url} ({type(exc).__name__})"
                await asyncio.sleep(2.5)


# ---------------------------------------------------------------------------
# 2. Rig WebSocket Broadcast Hub (ws://0.0.0.0:8765)
# ---------------------------------------------------------------------------

class RigWebSocketHub:
    """Broadcasts live tracking + Live2D parameters to any custom rig client over WebSocket."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765, enabled: bool = True) -> None:
        self.host = host
        self.port = port
        self.enabled = enabled
        self._clients: Set[Any] = set()
        self._server: Any = None
        self._frames_sent = 0
        self._last_error: Optional[str] = None

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "running": self._server is not None,
            "endpoint": f"ws://127.0.0.1:{self.port}",
            "clients": len(self._clients),
            "frames_sent": self._frames_sent,
            "last_error": self._last_error,
        }

    async def start(self) -> None:
        if not self.enabled or self._server is not None:
            return
        try:
            self._server = await websockets.serve(self._handler, self.host, self.port)
            self._last_error = None
        except OSError as exc:
            self._last_error = str(exc)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        for ws in list(self._clients):
            try:
                await ws.close()
            except Exception:
                pass
        self._clients.clear()

    async def _handler(self, ws) -> None:
        self._clients.add(ws)
        try:
            await ws.send(json.dumps({
                "type": "hello",
                "protocol": "moonlight-rig-ws-v1",
                "message": "Connected to Facial Capture Rig Stream",
            }))
            async for _ in ws:
                pass
        except Exception:
            pass
        finally:
            self._clients.discard(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        if not self.enabled or not self._clients:
            return
        text = json.dumps(payload, separators=(",", ":"))
        clients = list(self._clients)
        results = await asyncio.gather(
            *(asyncio.wait_for(ws.send(text), timeout=0.5) for ws in clients),
            return_exceptions=True,
        )
        dead = [ws for ws, result in zip(clients, results) if isinstance(result, BaseException)]
        self._clients.difference_update(dead)
        await asyncio.gather(
            *(asyncio.wait_for(ws.close(), timeout=0.2) for ws in dead),
            return_exceptions=True,
        )
        self._frames_sent += 1


# ---------------------------------------------------------------------------
# 3. OSC / VMC Protocol UDP Output (VSeeFace, Blender, Unity, Warudo, VRChat, Custom)
# ---------------------------------------------------------------------------

class OSCVMCOutput:
    """Streams VMC Protocol (/VMC/Ext/*) and Live2D OSC (/live2d/param/*) over UDP."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 39539,
        enabled: bool = True,
        send_vmc: bool = True,
        send_live2d_osc: bool = True,
        send_arkit_osc: bool = False,
    ) -> None:
        self.host = host
        self.port = port
        self.enabled = enabled
        self.send_vmc = send_vmc
        self.send_live2d_osc = send_live2d_osc
        self.send_arkit_osc = send_arkit_osc
        self._client = SimpleUDPClient(host, port)
        self._packets_sent = 0
        self._t0 = time.monotonic()

    def reconfigure(self, host: str, port: int, enabled: bool, send_vmc: bool, send_live2d_osc: bool, send_arkit_osc: bool) -> None:
        self.host = host
        self.port = int(port)
        self.enabled = bool(enabled)
        self.send_vmc = bool(send_vmc)
        self.send_live2d_osc = bool(send_live2d_osc)
        self.send_arkit_osc = bool(send_arkit_osc)
        self._client = SimpleUDPClient(self.host, self.port)

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "endpoint": f"udp://{self.host}:{self.port}",
            "send_vmc": self.send_vmc,
            "send_live2d_osc": self.send_live2d_osc,
            "send_arkit_osc": self.send_arkit_osc,
            "packets_sent": self._packets_sent,
        }

    def send_frame(self, head: HeadPose, live2d: Dict[str, float], blendshapes: Dict[str, float]) -> None:
        if not self.enabled:
            return

        bundle = OscBundleBuilder(IMMEDIATELY)

        if self.send_vmc:
            # VMC Head bone quaternion
            qx, qy, qz, qw = euler_deg_to_quat_xyzw(
                live2d.get("ParamAngleY", 0.0),
                live2d.get("ParamAngleX", 0.0),
                live2d.get("ParamAngleZ", 0.0),
            )
            m_head = OscMessageBuilder(address="/VMC/Ext/Bone/Pos")
            for v in ("Head", 0.0, 0.0, 0.0, float(qx), float(qy), float(qz), float(qw)):
                m_head.add_arg(v)
            bundle.add_content(m_head.build())

            # VMC Neck follow (35%)
            nqx, nqy, nqz, nqw = euler_deg_to_quat_xyzw(
                live2d.get("ParamBodyAngleY", 0.0),
                live2d.get("ParamBodyAngleX", 0.0),
                live2d.get("ParamBodyAngleZ", 0.0),
            )
            m_neck = OscMessageBuilder(address="/VMC/Ext/Bone/Pos")
            for v in ("Neck", 0.0, 0.0, 0.0, float(nqx), float(nqy), float(nqz), float(nqw)):
                m_neck.add_arg(v)
            bundle.add_content(m_neck.build())

            # Standard VRM / VMC Blendshape clips
            vmc_blends = {
                "Blink_L": max(0.0, min(1.0, 1.0 - live2d.get("ParamEyeLOpen", 1.0))),
                "Blink_R": max(0.0, min(1.0, 1.0 - live2d.get("ParamEyeROpen", 1.0))),
                "A": max(0.0, min(1.0, live2d.get("ParamMouthOpenY", 0.0))),
                "Joy": max(0.0, min(1.0, live2d.get("ParamMouthForm", 0.0))),
                "Sorrow": max(0.0, min(1.0, -live2d.get("ParamMouthForm", 0.0))),
                "Angry": max(0.0, min(1.0, live2d.get("ParamBrowLAngle", 0.0))),
                "Surprised": max(0.0, min(1.0, 0.5 * (live2d.get("ParamBrowLY", 0.0) + live2d.get("ParamBrowRY", 0.0)))),
            }
            for bname, bval in vmc_blends.items():
                mb = OscMessageBuilder(address="/VMC/Ext/Blend/Val")
                mb.add_arg(bname)
                mb.add_arg(float(bval))
                bundle.add_content(mb.build())

            m_apply = OscMessageBuilder(address="/VMC/Ext/Blend/Apply")
            bundle.add_content(m_apply.build())

            m_t = OscMessageBuilder(address="/VMC/Ext/T")
            m_t.add_arg(float(time.monotonic() - self._t0))
            bundle.add_content(m_t.build())

        if self.send_live2d_osc:
            for pid, pval in live2d.items():
                ml = OscMessageBuilder(address=f"/live2d/param/{pid}")
                ml.add_arg(float(pval))
                bundle.add_content(ml.build())

        if self.send_arkit_osc:
            for bname, bval in blendshapes.items():
                ma = OscMessageBuilder(address=f"/arkit/{bname}")
                ma.add_arg(float(bval))
                bundle.add_content(ma.build())

        try:
            self._client.send(bundle.build())
            self._packets_sent += 1
        except OSError:
            pass
