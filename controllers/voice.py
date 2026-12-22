"""
Offline voice control with Vosk, limited to the words in config.VOICE_COMMANDS.

A background thread reads the laptop mic and feeds Vosk. We act on *partial*
results (Vosk's guess while you're still talking), which cuts the delay to
roughly half a second instead of waiting for you to finish the sentence.
"""
import json
import queue
import threading
import time
from collections import deque

import config


class VoiceController:
    def __init__(self, car):
        self.car = car
        self.status = "off"          # off | loading | listening | muted | error
        self.error = ""
        self.muted = False
        self.heard = deque(maxlen=20)  # recent recognized phrases for the UI
        self._model = None
        self._thread = None
        self._stop = threading.Event()

    # ------------------------------------------------------------ control
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        if self.status != "error":
            self.status = "off"

    def set_muted(self, muted):
        self.muted = bool(muted)
        if self.muted:
            # Muted means you can't say "stop" anymore, so stop now.
            self.car.stop("voice muted", source="voice")
        if self.status in ("listening", "muted"):
            self.status = "muted" if self.muted else "listening"
        self.car.log("voice", "Muted" if self.muted else "Unmuted")

    def snapshot(self):
        return {"status": self.status, "error": self.error,
                "muted": self.muted, "heard": list(self.heard)}

    # ------------------------------------------------------------ worker
    def _fail(self, msg):
        self.status, self.error = "error", msg
        self.car.log("voice", msg)
        self.car.stop("voice error")

    def _handle(self, text):
        """Act on the last command word in the text."""
        words = [w for w in text.split() if w in config.VOICE_COMMANDS]
        if not words:
            return False
        word = words[-1]          # last word wins ("forward no stop" -> stop)
        cmd = config.VOICE_COMMANDS[word]
        accepted = self.car.drive(cmd, "voice")
        self.heard.appendleft({"t": time.strftime("%H:%M:%S"), "text": text,
                               "action": cmd if accepted else "ignored"})
        return True

    def _run(self):
        # Imported here so the rest of the app still works if these aren't installed
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model, SetLogLevel
        except Exception as e:
            return self._fail(f"Voice libraries missing: {e}")

        if self._model is None:
            self.status = "loading"
            try:
                SetLogLevel(-1)
                self._model = Model(model_name=config.VOICE_MODEL_NAME)  # downloads once
            except Exception as e:
                return self._fail(f"Could not load Vosk model: {e}")

        # Grammar = only our words (+ "[unk]" for everything else)
        grammar = json.dumps(sorted(config.VOICE_COMMANDS) + ["[unk]"])
        rec = KaldiRecognizer(self._model, config.VOICE_SAMPLE_RATE, grammar)
        audio = queue.Queue()

        def on_audio(indata, frames, t, status):
            audio.put(bytes(indata))

        try:
            stream = sd.RawInputStream(samplerate=config.VOICE_SAMPLE_RATE, blocksize=1600,
                                       dtype="int16", channels=1, callback=on_audio)
        except Exception as e:
            return self._fail(f"Microphone not available (check mic permission): {e}")

        self.status = "muted" if self.muted else "listening"
        self.car.log("voice", "Listening")
        with stream:
            while not self._stop.is_set():
                try:
                    data = audio.get(timeout=0.3)
                except queue.Empty:
                    continue
                if self.muted:
                    continue
                if rec.AcceptWaveform(data):
                    text = json.loads(rec.Result()).get("text", "")
                    if text and text != "[unk]":
                        self._handle(text)
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "")
                    if partial and self._handle(partial):
                        rec.Reset()   # don't fire the same word again on the final result
        self.car.log("voice", "Stopped listening")
