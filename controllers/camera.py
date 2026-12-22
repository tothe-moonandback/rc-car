"""
Webcam hand-gesture control with MediaPipe Hand Landmarker (Tasks API).

Runs in its own thread only while Camera mode is active. Each frame:
  webcam -> MediaPipe landmarks -> gesture name -> (debounce) -> car command
The annotated frame is JPEG-encoded and served to the browser as MJPEG.
"""
import math
import os
import sys
import threading
import time
import urllib.request

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

import config
from controllers.car import MOTION

# Landmark indices (see MediaPipe hand landmark diagram)
WRIST, THUMB_IP, THUMB_TIP = 0, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_MCP, PINKY_PIP, PINKY_TIP = 17, 18, 20

CONNECTIONS = [(c.start, c.end) for c in vision.HandLandmarksConnections.HAND_CONNECTIONS]


def _dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def classify(lm):
    """Turn 21 landmarks into a gesture name. Uses distance ratios, so it works
    no matter how far your hand is from the camera."""
    wrist = lm[WRIST]
    palm = _dist(wrist, lm[MIDDLE_MCP]) or 1e-6

    def extended(tip, pip):
        return _dist(lm[tip], wrist) > _dist(lm[pip], wrist) * config.FINGER_EXTENDED_RATIO

    index = extended(INDEX_TIP, INDEX_PIP)
    middle = extended(MIDDLE_TIP, MIDDLE_PIP)
    ring = extended(RING_TIP, RING_PIP)
    pinky = extended(PINKY_TIP, PINKY_PIP)
    fingers = sum((index, middle, ring, pinky))

    # Palm center ~ midpoint of index and pinky knuckles
    cx = (lm[INDEX_MCP].x + lm[PINKY_MCP].x) / 2
    cy = (lm[INDEX_MCP].y + lm[PINKY_MCP].y) / 2
    thumb_out = math.hypot(lm[THUMB_TIP].x - cx, lm[THUMB_TIP].y - cy) / palm > config.THUMB_OUT_RATIO

    if fingers == 4:
        return "open_palm"
    if fingers == 0:
        # Thumbs up: thumb sticking out AND pointing up (image y grows downward)
        if thumb_out and lm[THUMB_TIP].y < lm[INDEX_MCP].y - 0.3 * palm:
            return "thumbs_up"
        if not thumb_out or lm[THUMB_TIP].y > lm[INDEX_MCP].y:
            return "fist"
        return "unknown"
    if index and fingers == 1:
        dx = lm[INDEX_TIP].x - lm[INDEX_MCP].x
        dy = lm[INDEX_TIP].y - lm[INDEX_MCP].y
        if abs(dx) > abs(dy) * config.POINT_HORIZONTAL_RATIO:
            return "point_left" if dx < 0 else "point_right"
        return "point_up"
    return "unknown"


def ensure_model():
    # Relative paths are relative to the project folder, not wherever you ran python from
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), config.HAND_MODEL_PATH)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        print(f"[camera] downloading hand model to {path} ...")
        urllib.request.urlretrieve(config.HAND_MODEL_URL, path)
    return path


def _placeholder(text):
    img = np.full((config.CAMERA_HEIGHT, config.CAMERA_WIDTH, 3), 24, np.uint8)
    cv2.putText(img, text, (30, config.CAMERA_HEIGHT // 2), cv2.FONT_HERSHEY_SIMPLEX,
                0.8, (180, 180, 180), 2, cv2.LINE_AA)
    return cv2.imencode(".jpg", img)[1].tobytes()


class CameraController:
    def __init__(self, car):
        self.car = car
        self.status = "off"          # off | starting | running | error
        self.error = ""
        self.gesture = "-"
        self.fps = 0.0
        self._jpeg = _placeholder("Camera off")
        self._thread = None
        self._stop = threading.Event()

    # ------------------------------------------------------------ control
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.status, self.error = "starting", ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        if self.status != "error":
            self.status = "off"
        self.gesture = "-"
        self._jpeg = _placeholder("Camera off")

    def jpeg(self):
        return self._jpeg

    def snapshot(self):
        return {"status": self.status, "error": self.error,
                "gesture": self.gesture, "fps": round(self.fps, 1)}

    # ------------------------------------------------------------ worker
    def _fail(self, msg):
        self.status, self.error = "error", msg
        self._jpeg = _placeholder(msg[:60])
        self.car.log("camera", msg)
        self.car.stop("camera error")

    def _run(self):
        try:
            model = ensure_model()
        except Exception as e:
            return self._fail(f"Hand model download failed: {e}")

        # Native backend per OS. On Windows the default one can take many seconds to open.
        backend = {"darwin": cv2.CAP_AVFOUNDATION,
                   "win32": cv2.CAP_DSHOW}.get(sys.platform, cv2.CAP_ANY)
        cap = cv2.VideoCapture(config.CAMERA_INDEX, backend)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
        if not cap.isOpened():
            return self._fail("Webcam not available (check camera permission)")

        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=config.MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.MIN_TRACKING_CONFIDENCE,
        )
        landmarker = vision.HandLandmarker.create_from_options(options)
        self.status = "running"
        self.car.log("camera", "Camera started")

        candidate, stable, no_hand = None, 0, 0
        active_cmd = "S"
        t0, last_ts = time.monotonic(), 0
        prev = t0
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    return self._fail("Lost webcam feed")
                if config.MIRROR_CAMERA:
                    frame = cv2.flip(frame, 1)

                # MediaPipe wants RGB and strictly increasing timestamps (ms)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                ts = max(int((time.monotonic() - t0) * 1000), last_ts + 1)
                last_ts = ts
                result = landmarker.detect_for_video(
                    mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)

                if result.hand_landmarks:
                    no_hand = 0
                    lm = result.hand_landmarks[0]
                    gesture = classify(lm)
                    self._draw_hand(frame, lm)
                    # Debounce: only switch after N identical frames in a row
                    if gesture == candidate:
                        stable += 1
                    else:
                        candidate, stable = gesture, 1
                    if stable >= config.GESTURE_STABLE_FRAMES:
                        self.gesture = gesture
                        cmd = config.GESTURE_MAP.get(gesture)
                        if cmd:
                            active_cmd = cmd
                else:
                    no_hand += 1
                    candidate, stable = None, 0
                    if no_hand >= config.NO_HAND_STOP_FRAMES:
                        self.gesture = "no hand"
                        active_cmd = "S"

                # Sent every frame: keeps SOURCE_TIMEOUT happy and Car ignores repeats
                self.car.drive(active_cmd, "camera")

                now = time.monotonic()
                self.fps = 0.9 * self.fps + 0.1 / max(now - prev, 1e-3)
                prev = now
                self._draw_hud(frame, active_cmd)
                self._jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
        finally:
            landmarker.close()
            cap.release()
            self.car.stop("camera stopped")

    # ------------------------------------------------------------ drawing
    def _draw_hand(self, frame, lm):
        h, w = frame.shape[:2]
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        for a, b in CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], (90, 200, 255), 2, cv2.LINE_AA)
        for p in pts:
            cv2.circle(frame, p, 4, (255, 255, 255), -1, cv2.LINE_AA)

    def _draw_hud(self, frame, cmd):
        lines = [f"Gesture: {self.gesture}",
                 f"Command: {MOTION.get(cmd, cmd)}" + ("  [E-STOP]" if self.car.estopped else ""),
                 f"FPS: {self.fps:.0f}"]
        cv2.rectangle(frame, (0, 0), (300, 90), (0, 0, 0), -1)
        for i, text in enumerate(lines):
            cv2.putText(frame, text, (10, 25 + i * 27), cv2.FONT_HERSHEY_SIMPLEX,
                        0.65, (0, 255, 140), 2, cv2.LINE_AA)
