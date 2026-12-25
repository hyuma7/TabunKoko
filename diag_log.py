"""Lightweight local JSONL diagnostic logger for gesture & gaze tuning.

Records only numeric motion telemetry, pose/rejection reasons, and timing metrics
(never images, keystrokes, or window contents). Zero overhead when disabled.
"""
import json
import os
import threading
import time

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gesture_log.jsonl")
MAX_BYTES = 3 * 1024 * 1024  # 3 MB soft cap


class DiagLogger:
    def __init__(self, path=LOG_PATH, enabled=False):
        self.path = path
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._fh = None
        self._bytes = 0
        if self.enabled:
            self._open()

    def _open(self):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > MAX_BYTES:
                self._fh = open(self.path, "w", encoding="utf-8", buffering=1)
                self._bytes = 0
            else:
                self._bytes = os.path.getsize(self.path) if os.path.exists(self.path) else 0
                self._fh = open(self.path, "a", encoding="utf-8", buffering=1)
        except OSError:
            self._fh = None

    def set_enabled(self, on):
        on = bool(on)
        with self._lock:
            if on == self.enabled:
                return
            self.enabled = on
            if on:
                self._open()
                self._write_unlocked({"ev": "log_start", "ts": round(time.time(), 3)})
            else:
                if self._fh is not None:
                    self._write_unlocked({"ev": "log_stop", "ts": round(time.time(), 3)})
                    try:
                        self._fh.close()
                    except OSError:
                        pass
                    self._fh = None

    def clear(self):
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                except OSError:
                    pass
                self._fh = None
            try:
                if os.path.exists(self.path):
                    os.remove(self.path)
            except OSError:
                pass
            self._bytes = 0
            if self.enabled:
                self._open()
                self._write_unlocked({"ev": "log_clear", "ts": round(time.time(), 3)})

    def _write_unlocked(self, rec):
        if self._fh is None:
            return
        try:
            line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if self._bytes + len(line) > MAX_BYTES:
                self._fh.close()
                self._fh = open(self.path, "w", encoding="utf-8", buffering=1)
                self._bytes = 0
            self._fh.write(line)
            self._bytes += len(line)
        except OSError:
            pass

    def log(self, **fields):
        if not self.enabled:
            return
        with self._lock:
            if not self.enabled:
                return
            if self._fh is None:
                self._open()
            self._write_unlocked(fields)

    def close(self):
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                except OSError:
                    pass
                self._fh = None
