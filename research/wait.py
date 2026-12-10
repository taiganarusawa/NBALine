"""Waits until the research job in research/state.json ends, then prints how it ended and the end of its log.
Imports nothing heavy, so waiting costs no memory while a job trains. Run it as a background command:
    .venv/Scripts/python.exe research/wait.py"""
import ctypes
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "research" / "state.json"


def alive(pid) -> bool:
    k = ctypes.windll.kernel32
    handle = k.OpenProcess(0x1000, False, int(pid or 0))
    if not handle:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(handle, ctypes.byref(code))
    k.CloseHandle(handle)
    return code.value == 259


while True:
    s = json.loads(STATE.read_text())
    if s.get("status") != "running" or not alive(s.get("pid")):
        time.sleep(2)   # let the job finish writing its result
        s = json.loads(STATE.read_text())
        break
    time.sleep(60)
print({k: s.get(k) for k in ("name", "status", "minutes", "error")})
lines = (ROOT / s["log"]).read_text(encoding="utf-8", errors="replace").splitlines()
print("\n".join(l for l in lines[-16:] if "warning" not in l.lower()))
