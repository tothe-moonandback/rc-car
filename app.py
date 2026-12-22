"""
RC car dashboard server.

Run:  python app.py
Then open http://localhost:8000 on the laptop, or the LAN address it prints on your phone.
"""
import asyncio
import socket
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
from controllers.bluetooth import BluetoothLink, list_ports
from controllers.camera import CameraController
from controllers.car import Car
from controllers.voice import VoiceController

BASE = Path(__file__).parent

link = BluetoothLink()
car = Car(link)
camera = CameraController(car)
voice = VoiceController(car)


def apply_mode(mode):
    """Switch modes: Car sends Stop, then we start/stop the matching input."""
    if not car.set_mode(mode):
        return
    if mode == "camera":
        voice.stop()
        camera.start()
    elif mode == "voice":
        camera.stop()
        voice.start()
    else:
        camera.stop()
        voice.stop()


@asynccontextmanager
async def lifespan(app):
    yield
    # Runs on Ctrl+C / shutdown: stop the car before anything else closes
    camera.stop()
    voice.stop()
    car.shutdown()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(BASE / "templates" / "index.html")


# ------------------------------------------------------------ bluetooth API
class ConnectBody(BaseModel):
    port: str


class MockBody(BaseModel):
    enabled: bool


@app.get("/api/config")
def ui_config():
    """Gesture/voice mappings so the UI can show a legend."""
    return {"gestures": config.GESTURE_MAP, "voice": config.VOICE_COMMANDS,
            "min_speed": config.MIN_SPEED, "max_speed": config.MAX_SPEED}


@app.get("/api/ports")
def ports():
    return {"ports": list_ports(), "selected": link.port}


# Plain `def` endpoints run in a worker thread, so a slow Bluetooth open
# doesn't freeze the dashboard.
@app.post("/api/connect")
def connect(body: ConnectBody):
    car.stop("connecting")
    ok, msg = link.connect(body.port)
    car.log("bluetooth", msg)
    if ok:
        car.on_connected()
    return {"ok": ok, "message": msg}


@app.post("/api/reconnect")
def reconnect():
    if not link.port:
        return {"ok": False, "message": "No port selected yet"}
    return connect(ConnectBody(port=link.port))


@app.post("/api/disconnect")
def disconnect():
    car.stop("disconnecting")
    link.disconnect()
    car.log("bluetooth", "Disconnected")
    return {"ok": True}


@app.post("/api/mock")
def mock(body: MockBody):
    car.stop("switching link")
    link.set_mock(body.enabled)
    car.log("bluetooth", "Simulation mode ON" if body.enabled else "Simulation mode OFF")
    return {"ok": True}


# ------------------------------------------------------------ video
@app.get("/video_feed")
async def video_feed():
    async def frames():
        while True:
            jpg = camera.jpeg()
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(1 / 30)
    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


# ------------------------------------------------------------ live control
def full_state():
    s = car.snapshot()
    s["camera"] = camera.snapshot()
    s["voice"] = voice.snapshot()
    return s


@app.websocket("/ws")
async def ws(socket_: WebSocket):
    await socket_.accept()

    async def push():
        while True:
            await socket_.send_json(full_state())
            await asyncio.sleep(config.STATE_PUSH_INTERVAL)

    pusher = asyncio.create_task(push())
    try:
        while True:
            msg = await socket_.receive_json()
            kind = msg.get("type")
            if kind == "drive":
                car.drive(str(msg.get("cmd", "S")).upper(), "remote")
            elif kind == "speed":
                car.set_speed(msg.get("value", car.speed), "remote")
            elif kind == "mode":
                await asyncio.to_thread(apply_mode, msg.get("mode"))
            elif kind == "estop":
                car.emergency_stop()
            elif kind == "resume":
                car.resume()
            elif kind == "mute":
                voice.set_muted(msg.get("muted", True))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        pusher.cancel()
        # A remote that vanishes mid-drive must not leave the car moving
        if car.mode == "remote":
            car.stop("remote client disconnected")


def lan_ip():
    """Best guess at this laptop's Wi-Fi IP (no traffic is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    print(f"\n  Dashboard:  http://localhost:{config.PORT}")
    print(f"  Phone:      http://{lan_ip()}:{config.PORT}  (same Wi-Fi)\n")
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="warning",
                # Don't wait forever on the open video stream: the Stop is sent after this
                timeout_graceful_shutdown=1)
