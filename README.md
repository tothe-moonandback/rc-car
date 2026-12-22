# RC car dashboard

Drive an Arduino Uno + L298N + HC-05 car from a laptop with three modes: hand gestures (webcam), voice, or an on-screen/keyboard remote. One web dashboard, which also works on your phone over Wi-Fi.

```
rc-car/
├── app.py                 FastAPI server, mode switching, shutdown handling
├── config.py              every setting: baud, speeds, gesture map, voice words, timeouts
├── controllers/
│   ├── car.py             decides what gets sent; all safety rules live here
│   ├── bluetooth.py       PySerial link to the HC-05, plus Simulation mode
│   ├── camera.py          webcam + MediaPipe hand tracking + gesture classifier
│   └── voice.py           offline speech (Vosk) in a background thread
├── templates/index.html
├── static/style.css, app.js
└── arduino/car_controller/car_controller.ino
```

## 1. Wiring

| Arduino | Goes to |
|---|---|
| D9 (PWM) | L298N ENA (left side speed) |
| D8, D7 | L298N IN1, IN2 |
| D3 (PWM) | L298N ENB (right side speed) |
| D5, D4 | L298N IN3, IN4 |
| D10 | HC-05 TXD |
| D11 | HC-05 RXD (not used by the sketch, can stay connected) |
| 5V, GND | HC-05 VCC, GND |

- Pull the ENA/ENB jumper caps off the L298N, otherwise the speed slider does nothing.
- All grounds must be connected: battery, L298N, Arduino, HC-05.
- The HC-05 RXD pin is 3.3V. The sketch never drives it, so no voltage divider is needed. Add one (1kΩ and 2kΩ) if you change the sketch to send data back.
- Power: the L298N eats about 2V. Two 18650 cells (7.4V) work well. A 9V battery or 4xAA will feel slow and brown out the Arduino.
- If the car drives backward on F, or turns the wrong way, swap that motor's two wires on the L298N.

## 2. Upload the sketch

The easy way, for an Uno: open `browser/upload.html` in Chrome or Edge, connect the Uno by USB and click the button. It writes a ready-compiled copy of `car_controller.ino`, so after changing the sketch use Arduino IDE instead:

1. Open `arduino/car_controller/car_controller.ino` in Arduino IDE.
2. Board: Arduino Uno. Pick the USB port and upload. The HC-05 sits on D10/D11, not D0/D1, so you can leave it plugged in while uploading.
3. Optional quick test: open Serial Monitor at 9600 and type `F`. The wheels spin for half a second, then stop. That's the safety watchdog, not a bug: the car needs a command at least every 500 ms or it stops.

## 3. Python setup (macOS)

The short way: this installs Python 3.11 and the libraries, then opens the dashboard. Use the same command every time you want to start the app.

```bash
bash start_mac.sh
```

Or do it by hand:

Use Python 3.11. MediaPipe is usually the last library to support new Python versions.

```bash
brew install python@3.11
```

```bash
cd rc-car
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

```bash
python app.py
```

Open http://localhost:8000. The app starts in Simulation mode, so you can try all three modes before the car is connected.

The first time you open Camera mode it downloads the hand model (8 MB, saved to `models/`). The first time you open Voice mode it downloads the Vosk speech model (40 MB, saved to `~/.cache/vosk`). After that, both work offline.

### macOS permissions

The first time you use Camera or Voice mode, macOS asks whether Terminal (or VS Code, or whatever app you ran `python` from) can use the camera or microphone. Click Allow. If you clicked Don't Allow:

System Settings > Privacy & Security > Camera (or Microphone) > turn on Terminal, then quit and reopen Terminal.

When you first open the dashboard from your phone, macOS may ask whether Python can accept incoming network connections. Click Allow.

## Python setup (Windows)

Extract the zip, then double-click `start_windows.bat`. It installs Python 3.11 and the libraries, then opens the dashboard. Use the same file every time you want to start the app.

- If SmartScreen blocks it: More info > Run anyway.
- If Windows Firewall asks about Python, allow Private networks. The phone remote needs it.
- If the camera or mic doesn't work: Settings > Privacy & security > Camera (or Microphone), and turn on access for desktop apps.

## No-install version

`browser/rc_car.html` has the same three modes (Remote, Camera, Voice) in one page. Open it in Chrome or Edge on a computer, click Connect and pick the HC-05 port. It also has a donut (full-power spin): a button in Remote, the 🤘 gesture in Camera, and "donut" in Voice. Two fingers (✌️) or thumbs up mean backward. Use it when a computer blocks the Python app. Camera and Voice need internet. If the port connects but the car does not move, change "Car code" to match the sketch on the Arduino. Close the Python app first, since only one program can use the port.

## Wheels not turning

With the current `car_controller.ino` on the Arduino, hold Left wheels or Right wheels at the bottom of the Remote tab in the browser version to run one side at a time.

To test without Bluetooth: Upload `arduino/motor_test/motor_test.ino`, unplug USB and run on battery. It tests the left side, the right side, then both, with no Bluetooth involved. On a 4-wheel car, both left motors share OUT1/OUT2 and both right motors share OUT3/OUT4.

## 4. Pair the HC-05

Power the car. The HC-05 LED blinks fast, which means it isn't paired yet.

### macOS

1. System Settings > Bluetooth. Wait for HC-05 to show up under Nearby Devices and click Connect.
2. PIN is `1234` (some modules use `0000`).
3. It might say Connected and then drop back to Not Connected after a few seconds. That's normal. The real connection only opens when the app opens the serial port.
4. Check that the port exists:

   ```bash
   ls /dev/cu.*
   ```

   Look for something like `/dev/cu.HC-05`, `/dev/cu.HC-05-DevB` or `/dev/cu.HC-05-SPPDev`. Always use the `cu.` port, never `tty.`, because `tty.` can hang on open.

5. In the dashboard: click ↻ to refresh, pick the HC-05 port (the dropdown labels it), untick Simulation, and click Connect. The first connect can take about 5 seconds. Once it's connected, the HC-05 LED changes to a slow double blink.

If no `cu.HC-05` port appears, or it won't open: remove the device in Bluetooth settings (click ⓘ > Forget This Device), turn Bluetooth off and on, then pair again. macOS has been unreliable with HC-05 serial ports for years. If it keeps failing, the Windows laptop is the reliable fallback.

### Windows

1. Settings > Bluetooth & devices > Add device > Bluetooth > HC-05, PIN `1234`.
2. Click More Bluetooth settings > COM Ports tab. You'll see two COM ports for HC-05. Use the one marked Outgoing.
3. In the dashboard, click ↻, untick Simulation, pick that COMx (labelled "likely HC-05") and click Connect.

If the HC-05 doesn't show up in Add device on Windows 11, set Bluetooth devices discovery to Advanced in Settings > Bluetooth & devices > Devices.

## 5. Using it

Mode tabs (Remote / Camera / Voice): only the active mode can drive. Switching modes always sends Stop first.

Remote: hold a D-pad button or WASD/arrow keys to drive, and release to stop. The speed slider sends `V<0-255>`.

Camera (mirror view, so "left" means your left):

| Gesture | Command |
|---|---|
| Open palm | Forward |
| Fist | Stop |
| Thumbs up | Backward |
| Point left / right with your index finger | Turn left / right |
| Anything else, or no hand in view | Stop |

A gesture has to hold for 5 frames before it fires. Edit `GESTURE_MAP` in `config.py` to change what each gesture does.

Voice: say "forward", "backward" (or "back"), "left", "right", "stop", "faster", "slower". It only listens for those words, which keeps it fast. Muting the mic also stops the car, since you can't say "stop" while it's muted. Voice commands stay active until you say the next one, so keep a hand near Space.

Phone: open the Phone address that `python app.py` prints, for example `http://192.168.1.23:8000`. The phone and the laptop need to be on the same Wi-Fi.

## 6. Safety behavior

- Emergency STOP (button or Space) latches. Nothing drives again until you click Release E-stop.
- The laptop re-sends the current command every 150 ms. If the Arduino hears nothing for 500 ms (Bluetooth dropped, laptop froze), it stops the motors on its own.
- Remote and Camera have to keep refreshing their command. If the browser tab closes, the phone loses Wi-Fi or the webcam freezes, the car stops within 0.6 s.
- A lost Bluetooth link shows as LINK LOST and the app keeps running. Click Reconnect once the car is back in range.
- Ctrl+C sends Stop before the app exits.

## Protocol

Single ASCII characters: `F` `B` `L` `R` `S`. Speed is `V` followed by 0-255 and a newline, for example `V180\n`. The sketch also accepts small letters, phone-app speed steps (`0`-`9`, `q` for full), and `X` / `Y` to run only the left or right side. The baud rate is 9600, set in `config.py` (`SERIAL_BAUD`) and in the sketch (`BT_BAUD`).

## Troubleshooting

- Gestures misread: use good front lighting and keep your whole hand in frame. If a fist keeps reading as thumbs up, raise `THUMB_OUT_RATIO` in `config.py`.
- "Webcam not available": it's the camera permission (see above), or another app such as Zoom or FaceTime is using the camera.
- Voice hears things that weren't said: a noisy room or laptop fan. Mute the mic when you aren't using it.
- The car turns too fast: L and R spin in place at full slider speed, so lower the speed.
- `pip install` fails on mediapipe: check that `python --version` says 3.11 inside the venv.
