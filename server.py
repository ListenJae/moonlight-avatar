"""Main Facial Capture & Live2D Rigging Bridge Server.

Runs:
- Studio Dashboard HTTP server (default http://127.0.0.1:8760)
- Optional LAN HTTPS server for iPhone Safari Browser Camera (default https://<LAN-IP>:8761/mobile)
- Rig Telemetry WebSocket Hub (default ws://0.0.0.0:8765)
- VTube Studio Public API Connector (ws://127.0.0.1:8001)
- OSC / VMC UDP Output (udp://127.0.0.1:39539)
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set

from aiohttp import WSMsgType, web
import qrcode

from capture.outputs import OSCVMCOutput, RigWebSocketHub, VTubeStudioConnector
from capture.rig_mapper import RigMapper
from capture.schema import TrackingFrame
from capture.sources import (
    BaseCaptureSource,
    IPhoneBrowserSource,
    IPhoneUDPSource,
    SimulatorSource,
    WebcamSource,
    enumerate_webcams,
)
from ssl_helper import create_ssl_context, get_lan_ips


BASE_DIR = Path(__file__).resolve().parent


class FacialCaptureApp:
    """Orchestrates capture sources, Live2D rig mapping, multi-protocol outputs, and Studio UI."""

    def __init__(self, config_path: Path, initial_source: Optional[str] = None) -> None:
        self.base_dir = BASE_DIR
        self.config_path = config_path
        self.config: Dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))

        self.model_path = self.base_dir / "models" / "face_landmarker.task"
        self.profiles_dir = self.base_dir / "rig_profiles"
        self.web_dir = self.base_dir / "web"
        self.cert_dir = self.base_dir / ".certs"

        rig_cfg = self.config.get("rig", {})
        cap_cfg = self.config.get("capture", {})
        out_cfg = self.config.get("outputs", {})

        self.mapper = RigMapper(self.profiles_dir, rig_cfg.get("profile", "moonlight_detective"))
        self.mapper.mirror_x = bool(cap_cfg.get("mirror_x", True))
        self.mapper.smoother.set_preset(rig_cfg.get("smoothing_preset", "balanced"))
        self.mapper.link_blinks = bool(rig_cfg.get("link_blinks", False))
        self.mapper.quantize_mouth_stages = bool(rig_cfg.get("quantize_mouth_stages", False))
        self.mapper.auto_breath = bool(rig_cfg.get("auto_breath", True))

        vts_cfg = out_cfg.get("vtube_studio", {})
        self.vts = VTubeStudioConnector(
            host=vts_cfg.get("host", "127.0.0.1"),
            port=int(vts_cfg.get("port", 8001)),
            plugin_name=vts_cfg.get("plugin_name", "Antigravity Facial Capture"),
            plugin_developer=vts_cfg.get("plugin_developer", "Moonlight Detective Studio"),
            token_path=self.base_dir / ".vts_token.json",
            mode=vts_cfg.get("mode", "vts_tracking"),
            enabled=bool(vts_cfg.get("enabled", True)),
        )

        osc_cfg = out_cfg.get("osc_vmc", {})
        self.osc = OSCVMCOutput(
            host=osc_cfg.get("host", "127.0.0.1"),
            port=int(osc_cfg.get("port", 39539)),
            enabled=bool(osc_cfg.get("enabled", True)),
            send_vmc=bool(osc_cfg.get("send_vmc", True)),
            send_live2d_osc=bool(osc_cfg.get("send_live2d_osc", True)),
            send_arkit_osc=bool(osc_cfg.get("send_arkit_osc", False)),
        )

        ws_cfg = out_cfg.get("rig_websocket", {})
        self.rig_ws = RigWebSocketHub(
            host=ws_cfg.get("host", "0.0.0.0"),
            port=int(ws_cfg.get("port", 8765)),
            enabled=bool(ws_cfg.get("enabled", True)),
        )

        # Latest state shared between capture thread and async dispatch loop
        self._latest_frame: TrackingFrame = TrackingFrame()
        self._latest_live2d: Dict[str, float] = {}
        self._latest_mouth_stage: int = 0
        self._latest_preview_b64: Optional[str] = None
        self._frame_seq: int = 0

        self._active_source: Optional[BaseCaptureSource] = None
        self._active_source_kind: str = initial_source or cap_cfg.get("default_source", "webcam")
        self._webcam_index: int = int(cap_cfg.get("webcam_index", 0))
        self._stream_url: str = str(cap_cfg.get("stream_url", ""))
        self._cached_cameras: List[Dict[str, Any]] = []

        self._iphone_browser_source = IPhoneBrowserSource(self._on_capture_frame, self.model_path)
        self._dashboard_clients: Set[web.WebSocketResponse] = set()
        self._mobile_clients: Set[web.WebSocketResponse] = set()
        self._dispatch_task: Optional[asyncio.Task] = None
        self._dispatch_error: Optional[str] = None
        self._dispatch_frames = 0

        self.lan_ips = get_lan_ips()
        self.https_active = False

    def _on_capture_frame(self, frame: TrackingFrame) -> None:
        """Thread-safe callback invoked by whichever capture source is active."""
        live2d, mouth_stage = self.mapper.map_frame(frame)
        self._latest_frame = frame
        self._latest_live2d = live2d
        self._latest_mouth_stage = mouth_stage
        if frame.preview_jpeg:
            self._latest_preview_b64 = base64.b64encode(frame.preview_jpeg).decode("ascii")
        elif frame.source.startswith("iphone_") and frame.source != "iphone_browser":
            self._latest_preview_b64 = None
        elif frame.source == "simulator":
            self._latest_preview_b64 = None
        self._frame_seq += 1

        # Push synchronously to UDP OSC/VMC and stage for VTube Studio async loop
        self.vts.update_tracking(live2d, frame.face_detected)
        self.osc.send_frame(frame.head, live2d, frame.blendshapes)

    def switch_source(
        self,
        kind: str,
        webcam_index: Optional[int] = None,
        stream_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self._active_source is not None:
            self._active_source.stop()
            self._active_source = None

        cap_cfg = self.config.get("capture", {})
        self._active_source_kind = kind
        if webcam_index is not None:
            self._webcam_index = int(webcam_index)
        if stream_url is not None:
            self._stream_url = str(stream_url).strip()

        if kind == "webcam":
            src: BaseCaptureSource = WebcamSource(
                on_frame=self._on_capture_frame,
                model_path=self.model_path,
                device=self._webcam_index,
                width=int(cap_cfg.get("webcam_width", 640)),
                height=int(cap_cfg.get("webcam_height", 480)),
                fps=int(cap_cfg.get("webcam_fps", 30)),
            )
        elif kind == "stream":
            src = WebcamSource(
                on_frame=self._on_capture_frame,
                model_path=self.model_path,
                device=self._stream_url,
            )
        elif kind == "iphone_udp":
            src = IPhoneUDPSource(
                on_frame=self._on_capture_frame,
                ifacialmocap_port=int(cap_cfg.get("iphone_ifacialmocap_port", 49983)),
                osc_port=int(cap_cfg.get("iphone_osc_port", 11111)),
            )
        elif kind == "iphone_browser":
            src = self._iphone_browser_source
        elif kind == "simulator":
            src = SimulatorSource(on_frame=self._on_capture_frame, fps=30)
        else:
            raise ValueError(f"Unknown capture source kind: {kind}")

        self._active_source = src
        src.start()
        return src.status

    def get_mobile_url(self) -> str:
        srv = self.config.get("server", {})
        lan_ip = self.lan_ips[0] if self.lan_ips else "127.0.0.1"
        if self.https_active:
            return f"https://{lan_ip}:{int(srv.get('https_port', 8761))}/mobile"
        return f"http://{lan_ip}:{int(srv.get('http_port', 8760))}/mobile"

    def get_status(self) -> Dict[str, Any]:
        srv = self.config.get("server", {})
        cap_cfg = self.config.get("capture", {})
        return {
            "source_kind": self._active_source_kind,
            "source": self._active_source.status if self._active_source else {"status": "stopped"},
            "webcam_index": self._webcam_index,
            "stream_url": self._stream_url,
            "cameras": self._cached_cameras,
            "lan_ips": self.lan_ips,
            "mobile_url": self.get_mobile_url(),
            "https_active": self.https_active,
            "telemetry": {
                "running": self._dispatch_task is not None and not self._dispatch_task.done(),
                "frames_broadcast": self._dispatch_frames,
                "last_error": self._dispatch_error,
            },
            "iphone_ports": {
                "ifacialmocap": int(cap_cfg.get("iphone_ifacialmocap_port", 49983)),
                "osc_facecap": int(cap_cfg.get("iphone_osc_port", 11111)),
            },
            "rig": {
                "profile_id": self.mapper.profile_id,
                "profile": self.mapper.profile,
                "available_profiles": self.mapper.available_profiles(),
                "mirror_x": self.mapper.mirror_x,
                "smoothing_preset": self.mapper.smoother.preset_name,
                "link_blinks": self.mapper.link_blinks,
                "quantize_mouth_stages": self.mapper.quantize_mouth_stages,
                "auto_breath": self.mapper.auto_breath,
                "safe_roll_clamp": self.mapper.safe_roll_clamp,
                "calibrated": self.mapper.calibrator.calibrated,
                "active_expressions": sorted(self.mapper.active_expressions),
                "manual_overrides": dict(self.mapper.manual_overrides),
            },
            "outputs": {
                "vtube_studio": self.vts.status,
                "osc_vmc": self.osc.status,
                "rig_websocket": self.rig_ws.status,
            },
            "server_ports": {
                "http": int(srv.get("http_port", 8760)),
                "https": int(srv.get("https_port", 8761)),
                "rig_ws": int(srv.get("rig_ws_port", 8765)),
            },
        }

    # --- Async dispatch loop for Dashboard WS and Rig WS Hub ---

    async def _dispatch_loop(self) -> None:
        last_sent_seq = -1
        last_preview_time = 0.0
        while True:
            try:
                now = time.monotonic()
                # Also allow manual overrides or auto-breath updates when idle/stopped
                if self._frame_seq != last_sent_seq or self._latest_live2d:
                    last_sent_seq = self._frame_seq
                    telemetry = self._latest_frame.to_telemetry(
                        self._latest_live2d,
                        sorted(self.mapper.active_expressions),
                        self._latest_mouth_stage,
                    )
                    # Broadcast to external Rig WebSocket clients at up to 60 Hz
                    await self.rig_ws.broadcast(telemetry)

                    # Broadcast to Studio Dashboard UI clients at ~30 Hz
                    if self._dashboard_clients and (now - last_preview_time) >= (1.0 / 30.0):
                        last_preview_time = now
                        dash_msg = {
                            "type": "telemetry",
                            "data": telemetry,
                            "preview_jpg": self._latest_preview_b64,
                            "outputs": {
                                "vtube_studio": self.vts.status,
                                "osc_vmc": self.osc.status,
                                "rig_websocket": self.rig_ws.status,
                            },
                            "source": self._active_source.status if self._active_source else {},
                        }
                        payload = json.dumps(dash_msg, separators=(",", ":"))
                        clients = list(self._dashboard_clients)
                        # A disconnected socket may cancel its drain future; keep that cancellation local.
                        results = await asyncio.gather(
                            *(asyncio.wait_for(ws.send_str(payload), timeout=0.5) for ws in clients),
                            return_exceptions=True,
                        )
                        dead = [ws for ws, result in zip(clients, results) if isinstance(result, BaseException)]
                        self._dashboard_clients.difference_update(dead)
                        await asyncio.gather(
                            *(asyncio.wait_for(ws.close(), timeout=0.2) for ws in dead),
                            return_exceptions=True,
                        )

                    self._dispatch_frames += 1
                    self._dispatch_error = None

                await asyncio.sleep(1.0 / 60.0)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                if error != self._dispatch_error:
                    logging.getLogger(__name__).exception('Tracking telemetry dispatch failed')
                self._dispatch_error = error
                await asyncio.sleep(0.05)

    # --- HTTP / WebSocket Handlers ---

    async def handle_index(self, request: web.Request) -> web.StreamResponse:
        return web.FileResponse(self.web_dir / "index.html")

    async def handle_mobile(self, request: web.Request) -> web.StreamResponse:
        return web.FileResponse(self.web_dir / "mobile.html")

    async def handle_status(self, request: web.Request) -> web.Response:
        return web.json_response(self.get_status())

    async def handle_cameras(self, request: web.Request) -> web.Response:
        loop = asyncio.get_running_loop()
        self._cached_cameras = await loop.run_in_executor(None, enumerate_webcams, 6)
        return web.json_response({"cameras": self._cached_cameras})

    async def handle_qr(self, request: web.Request) -> web.Response:
        url = self.get_mobile_url()
        img = qrcode.make(url, box_size=6, border=2)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return web.Response(body=buf.getvalue(), content_type="image/png")

    async def handle_source(self, request: web.Request) -> web.Response:
        body = await request.json()
        kind = str(body.get("kind", "webcam"))
        webcam_index = body.get("webcam_index")
        stream_url = body.get("stream_url")
        status = self.switch_source(kind, webcam_index=webcam_index, stream_url=stream_url)
        return web.json_response({"ok": True, "source": status, "state": self.get_status()})

    async def handle_iphone_ping(self, request: web.Request) -> web.Response:
        body = await request.json()
        iphone_ip = str(body.get("iphone_ip", "")).strip()
        port = int(body.get("port", 49983))
        if not iphone_ip:
            return web.json_response({"ok": False, "error": "Provide iPhone IP address"}, status=400)
        if not isinstance(self._active_source, IPhoneUDPSource):
            self.switch_source("iphone_udp")
        assert isinstance(self._active_source, IPhoneUDPSource)
        ok = self._active_source.send_ifacialmocap_handshake(iphone_ip, port)
        return web.json_response({"ok": ok, "target": f"{iphone_ip}:{port}"})

    async def handle_calibrate(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = body.get("action", "calibrate")
        if action == "reset":
            self.mapper.reset_calibration()
        else:
            self.mapper.calibrate_neutral()
        return web.json_response({"ok": True, "calibrated": self.mapper.calibrator.calibrated})

    async def handle_settings(self, request: web.Request) -> web.Response:
        body = await request.json()
        if "profile" in body and body["profile"] != self.mapper.profile_id:
            self.mapper.load_profile(str(body["profile"]))
        if "mirror_x" in body:
            self.mapper.mirror_x = bool(body["mirror_x"])
        if "smoothing_preset" in body:
            self.mapper.smoother.set_preset(str(body["smoothing_preset"]))
        if "link_blinks" in body:
            self.mapper.link_blinks = bool(body["link_blinks"])
        if "quantize_mouth_stages" in body:
            self.mapper.quantize_mouth_stages = bool(body["quantize_mouth_stages"])
        if "auto_breath" in body:
            self.mapper.auto_breath = bool(body["auto_breath"])
        if "safe_roll_clamp" in body:
            self.mapper.safe_roll_clamp = bool(body["safe_roll_clamp"])
        return web.json_response({"ok": True, "state": self.get_status()})

    async def handle_expression(self, request: web.Request) -> web.Response:
        body = await request.json()
        if body.get("clear_all"):
            for expr in self.mapper.profile.get("expressions", []):
                if expr["name"] in self.mapper.active_expressions and expr.get("file"):
                    self.vts.queue_expression(expr["file"], False)
            self.mapper.clear_expressions()
            return web.json_response({"ok": True, "active_expressions": []})

        name = str(body.get("name", ""))
        active = body.get("active")
        now_active = self.mapper.toggle_expression(name, active=active)
        for expr in self.mapper.profile.get("expressions", []):
            if expr["name"] == name and expr.get("file"):
                self.vts.queue_expression(expr["file"], now_active)
                break
        return web.json_response({"ok": True, "name": name, "active": now_active, "active_expressions": sorted(self.mapper.active_expressions)})

    async def handle_override(self, request: web.Request) -> web.Response:
        body = await request.json()
        if body.get("clear_all"):
            self.mapper.clear_manual_overrides()
        else:
            param_id = str(body.get("param_id", ""))
            value = body.get("value")
            if param_id:
                self.mapper.set_manual_override(param_id, None if value is None else float(value))
        # Immediately recompute so overrides show even if no face is moving
        self._on_capture_frame(self._latest_frame)
        return web.json_response({"ok": True, "manual_overrides": dict(self.mapper.manual_overrides)})

    async def handle_outputs(self, request: web.Request) -> web.Response:
        body = await request.json()
        if "vtube_studio" in body:
            v = body["vtube_studio"]
            if "enabled" in v:
                self.vts.enabled = bool(v["enabled"])
            if "host" in v:
                self.vts.host = str(v["host"])
            if "port" in v:
                self.vts.port = int(v["port"])
            if "mode" in v:
                self.vts.mode = str(v["mode"])
        if "osc_vmc" in body:
            o = body["osc_vmc"]
            self.osc.reconfigure(
                host=str(o.get("host", self.osc.host)),
                port=int(o.get("port", self.osc.port)),
                enabled=bool(o.get("enabled", self.osc.enabled)),
                send_vmc=bool(o.get("send_vmc", self.osc.send_vmc)),
                send_live2d_osc=bool(o.get("send_live2d_osc", self.osc.send_live2d_osc)),
                send_arkit_osc=bool(o.get("send_arkit_osc", self.osc.send_arkit_osc)),
            )
        return web.json_response({"ok": True, "outputs": self.get_status()["outputs"]})

    async def handle_ws_dashboard(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self._dashboard_clients.add(ws)
        try:
            await ws.send_str(json.dumps({"type": "state", "data": self.get_status()}))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT and msg.data == "ping":
                    await ws.send_str("pong")
        finally:
            self._dashboard_clients.discard(ws)
        return ws

    async def handle_ws_mobile(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(max_msg_size=4 * 1024 * 1024)
        await ws.prepare(request)
        self._mobile_clients.add(ws)
        self._iphone_browser_source.set_connected_clients(len(self._mobile_clients))

        # Automatically switch active capture source to iPhone Browser when a phone connects
        if self._active_source_kind != "iphone_browser":
            self.switch_source("iphone_browser")

        loop = asyncio.get_running_loop()
        busy = False
        try:
            await ws.send_json({"type": "connected", "message": "Streaming iPhone camera to Facial Capture Studio"})
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    if not busy:
                        busy = True
                        try:
                            await loop.run_in_executor(None, self._iphone_browser_source.ingest_jpeg, msg.data)
                        finally:
                            busy = False
                        await ws.send_json({
                            "type": "ack",
                            "face_detected": self._latest_frame.face_detected,
                            "fps": round(self._iphone_browser_source.status.get("fps", 0.0), 1),
                        })
                elif msg.type == WSMsgType.TEXT:
                    if msg.data == "calibrate":
                        self.mapper.calibrate_neutral()
                        await ws.send_json({"type": "calibrated"})
        finally:
            self._mobile_clients.discard(ws)
            self._iphone_browser_source.set_connected_clients(len(self._mobile_clients))
        return ws

    # --- Lifecycle ---

    def build_web_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self.handle_index)
        app.router.add_get("/mobile", self.handle_mobile)
        app.router.add_static("/static", self.web_dir)
        app.router.add_get("/api/status", self.handle_status)
        app.router.add_get("/api/cameras", self.handle_cameras)
        app.router.add_get("/api/qr.png", self.handle_qr)
        app.router.add_post("/api/source", self.handle_source)
        app.router.add_post("/api/iphone/ping", self.handle_iphone_ping)
        app.router.add_post("/api/calibrate", self.handle_calibrate)
        app.router.add_post("/api/settings", self.handle_settings)
        app.router.add_post("/api/expression", self.handle_expression)
        app.router.add_post("/api/override", self.handle_override)
        app.router.add_post("/api/outputs", self.handle_outputs)
        app.router.add_get("/ws/dashboard", self.handle_ws_dashboard)
        app.router.add_get("/ws/mobile", self.handle_ws_mobile)
        return app

    async def start_services(self, skip_camera_scan: bool = False) -> None:
        if not skip_camera_scan:
            loop = asyncio.get_running_loop()
            self._cached_cameras = await loop.run_in_executor(None, enumerate_webcams, 4)

        await self.rig_ws.start()
        self.vts.start()
        self.switch_source(self._active_source_kind)
        self._dispatch_task = asyncio.create_task(self._dispatch_loop(), name="DispatchLoop")

    async def shutdown(self) -> None:
        if self._active_source:
            self._active_source.stop()
        if self._dispatch_task:
            self._dispatch_task.cancel()
            try:
                await self._dispatch_task
            except asyncio.CancelledError:
                pass
        await self.vts.stop()
        await self.rig_ws.stop()


async def run_server(args: argparse.Namespace) -> None:
    app_ctrl = FacialCaptureApp(Path(args.config), initial_source=args.source)
    srv_cfg = app_ctrl.config.get("server", {})
    host = args.host or srv_cfg.get("host", "0.0.0.0")
    http_port = int(args.port or srv_cfg.get("http_port", 8760))
    https_port = int(args.https_port or srv_cfg.get("https_port", 8761))
    enable_https = (not args.no_https) and bool(srv_cfg.get("enable_https_for_iphone", True))

    web_app = app_ctrl.build_web_app()
    runner = web.AppRunner(web_app)
    await runner.setup()

    http_site = web.TCPSite(runner, host, http_port)
    await http_site.start()

    https_site: Optional[web.TCPSite] = None
    if enable_https:
        ssl_ctx = create_ssl_context(app_ctrl.cert_dir)
        if ssl_ctx is not None:
            try:
                https_site = web.TCPSite(runner, host, https_port, ssl_context=ssl_ctx)
                await https_site.start()
                app_ctrl.https_active = True
            except OSError as exc:
                print(f"[WARN] Could not start HTTPS server on port {https_port}: {exc}")

    await app_ctrl.start_services(skip_camera_scan=args.no_camera_scan)

    lan_ip = app_ctrl.lan_ips[0] if app_ctrl.lan_ips else "127.0.0.1"
    print("=" * 68)
    print("  Moonlight Detective — Facial Capture & Live2D Rigging Bridge")
    print("=" * 68)
    print(f"  Studio Dashboard : http://127.0.0.1:{http_port}")
    print(f"  iPhone Browser   : {app_ctrl.get_mobile_url()}")
    print(f"  iPhone TrueDepth : UDP {lan_ip}:{app_ctrl.config['capture']['iphone_ifacialmocap_port']} (iFacialMocap/VTS)")
    print(f"                   : UDP {lan_ip}:{app_ctrl.config['capture']['iphone_osc_port']} (FaceCap/LiveLink OSC)")
    print(f"  Rig WebSocket    : ws://127.0.0.1:{app_ctrl.rig_ws.port}")
    print(f"  VTube Studio API : ws://{app_ctrl.vts.host}:{app_ctrl.vts.port} ({app_ctrl.vts.mode})")
    print(f"  OSC / VMC Output : udp://{app_ctrl.osc.host}:{app_ctrl.osc.port}")
    print("=" * 68)

    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await app_ctrl.shutdown()
        await runner.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="Facial Capture & Live2D Rigging Bridge")
    parser.add_argument("--config", default=str(BASE_DIR / "config.json"), help="Path to config.json")
    parser.add_argument("--source", choices=["webcam", "stream", "iphone_udp", "iphone_browser", "simulator"], default=None)
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--https-port", type=int, default=None)
    parser.add_argument("--no-https", action="store_true")
    parser.add_argument("--no-camera-scan", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_server(args))


if __name__ == "__main__":
    main()
