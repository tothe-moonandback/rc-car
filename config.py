"""
All the knobs for the RC car dashboard live here.
Edit this file instead of digging through the controllers.
"""

# ---------------------------------------------------------------- web server
HOST = "0.0.0.0"   # 0.0.0.0 = reachable from your phone on the same Wi-Fi
PORT = 8000        # not 5000: macOS AirPlay Receiver already uses 5000

# ---------------------------------------------------------------- bluetooth / serial
SERIAL_BAUD = 9600            # HC-05 default data-mode baud rate
DEFAULT_SERIAL_PORT = None    # e.g. "/dev/cu.HC-05" to preselect it in the dropdown
START_IN_MOCK = True          # start in Simulation mode so nothing moves by accident
SERIAL_WRITE_TIMEOUT = 1.0    # seconds; a stalled write counts as a lost link

# ---------------------------------------------------------------- speed (PWM 0-255)
DEFAULT_SPEED = 180
SPEED_STEP = 30               # how much "faster" / "slower" changes the speed
MIN_SPEED = 0
MAX_SPEED = 255

# ---------------------------------------------------------------- safety
# The current command is re-sent this often. The Arduino stops the motors if it
# hears nothing for CMD_TIMEOUT_MS (set in the sketch, 500 ms by default).
HEARTBEAT_INTERVAL = 0.15     # seconds

# Camera and Remote must keep "refreshing" their command. If the active one goes
# quiet for this long (webcam froze, phone lost Wi-Fi), the car is stopped.
# Voice is exempt: a spoken "forward" stays active until you say "stop".
SOURCE_TIMEOUT = 0.6          # seconds

# ---------------------------------------------------------------- camera (MediaPipe)
CAMERA_INDEX = 0              # 0 = built-in FaceTime camera
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
MIRROR_CAMERA = True          # selfie view, so "point left" means YOUR left

HAND_MODEL_PATH = "models/hand_landmarker.task"
HAND_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
                  "hand_landmarker/float16/latest/hand_landmarker.task")
MIN_DETECTION_CONFIDENCE = 0.6
MIN_TRACKING_CONFIDENCE = 0.5

GESTURE_STABLE_FRAMES = 5     # a gesture must hold this many frames before it fires
NO_HAND_STOP_FRAMES = 3       # frames without a hand before we send Stop

# Gesture name -> car command. Gestures the classifier knows:
#   open_palm, fist, thumbs_up, point_left, point_right, point_up, unknown
# Commands: F B L R S. Leave a gesture out (or map it to None) to ignore it.
GESTURE_MAP = {
    "open_palm": "F",
    "fist": "S",
    "thumbs_up": "B",
    "point_left": "L",
    "point_right": "R",
    "point_up": "S",
    "unknown": "S",
}

# Classifier tuning. Only touch these if gestures get misread.
FINGER_EXTENDED_RATIO = 1.15  # tip must be this much farther from the wrist than the middle joint
THUMB_OUT_RATIO = 0.9         # thumb tip distance from palm center, in palm lengths
POINT_HORIZONTAL_RATIO = 1.2  # |dx| must beat |dy| by this much to count as left/right

# ---------------------------------------------------------------- voice (Vosk, offline)
VOICE_MODEL_NAME = "vosk-model-small-en-us-0.15"  # ~40 MB, downloaded on first use
VOICE_SAMPLE_RATE = 16000

# Spoken word -> command. "+" / "-" mean faster / slower.
# Only these words are listened for, which keeps recognition fast and accurate.
VOICE_COMMANDS = {
    "forward": "F",
    "backward": "B",
    "back": "B",
    "left": "L",
    "right": "R",
    "stop": "S",
    "faster": "+",
    "slower": "-",
}

# ---------------------------------------------------------------- dashboard
LOG_SIZE = 80                 # command log entries kept in memory
STATE_PUSH_INTERVAL = 0.2     # seconds between status updates to the browser
