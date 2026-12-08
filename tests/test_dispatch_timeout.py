"""A stalled receiver must not stop telemetry for every other client. No camera/network used."""
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from capture.outputs import RigWebSocketHub
from capture.schema import TrackingFrame
from server import FacialCaptureApp
from unittest.mock import patch


class Receiver:
    def __init__(self, stalled=False):
        self.stalled = stalled
        self.messages = []
        self.closed = False

    async def send(self, text):
        if self.stalled:
            await asyncio.Event().wait()
        self.messages.append(json.loads(text))

    send_str = send

    async def close(self):
        self.closed = True


class DisconnectedReceiver(Receiver):
    async def send(self, text):
        raise asyncio.CancelledError()

    send_str = send


async def check():
    good, bad, disconnected = Receiver(), Receiver(stalled=True), DisconnectedReceiver()
    hub = RigWebSocketHub()
    hub._clients.update((good, bad, disconnected))
    await asyncio.wait_for(hub.broadcast({'live2d': {'ParamAngleX': 2}}), timeout=0.8)
    assert len(good.messages) == 1 and bad.closed and bad not in hub._clients
    assert disconnected.closed and disconnected not in hub._clients

    with patch('server.get_lan_ips', return_value=['127.0.0.1']):
        app = FacialCaptureApp(ROOT / 'config.json', 'iphone_browser')
    app.rig_ws.enabled = False
    app.osc.enabled = False
    app._latest_frame = TrackingFrame(source='iphone_browser', face_detected=True)
    app._latest_live2d = {'ParamAngleX': 2}
    good, bad, disconnected = Receiver(), Receiver(stalled=True), DisconnectedReceiver()
    app._dashboard_clients.update((good, bad, disconnected))
    task = asyncio.create_task(app._dispatch_loop())
    try:
        await asyncio.sleep(0.8)
        assert len(good.messages) >= 2, 'A stalled dashboard blocked healthy receivers'
        assert bad.closed and bad not in app._dashboard_clients
        assert disconnected.closed and disconnected not in app._dashboard_clients
        assert app._dispatch_frames >= 2 and app._dispatch_error is None
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    print('PASS: stalled rig/dashboard clients are disconnected; healthy telemetry continues.')


if __name__ == '__main__':
    asyncio.run(check())
