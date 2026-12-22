#!/usr/bin/env python3
"""audio-pipe: hear what BlackHole carries, while the recorder tapes it.

  audio-pipe [level]  read BlackHole 2ch, play it on the headphones (level 0.0-1.0)

Sets External Headphones' hardware volume through CoreAudio without changing
the default output (BlackHole 2ch), and passes samples through untouched.
Runs in the foreground so you can watch it and Ctrl-C it.
"""
import argparse, ctypes, os, sys, time

VENV_PY = os.path.expanduser("~/Work/Scratch/self-hosting/record/venv/bin/python")

if not os.environ.get("AUDIO_PIPE_CHILD") and os.path.exists(VENV_PY):
    os.environ["AUDIO_PIPE_CHILD"] = "1"
    os.execv(VENV_PY, [VENV_PY, os.path.realpath(__file__)] + sys.argv[1:])

parser = argparse.ArgumentParser(
    prog="audio-pipe",
    description="Read BlackHole 2ch and play it on External Headphones (or speakers).",
)
parser.add_argument(
    "level",
    nargs="?",
    type=float,
    default=None,
    help="set output device hardware volume (0.0 to 1.0); omit to keep current level",
)
args = parser.parse_args()
if args.level is not None and not (0.0 <= args.level <= 1.0):
    parser.error("level must be between 0.0 and 1.0")


class _Addr(ctypes.Structure):
    _fields_ = [
        ("mSelector", ctypes.c_uint32),
        ("mScope", ctypes.c_uint32),
        ("mElement", ctypes.c_uint32),
    ]


def _fourcc(s):
    return int.from_bytes(s.encode("ascii"), "big")


def _coreaudio_volume(device_name, level=None):
    ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFRelease.argtypes = [ctypes.c_void_p]

    kSystem = 1
    kDevices = _fourcc("dev#")
    kName = _fourcc("lnam")
    kGlobal = _fourcc("glob")
    kOutput = _fourcc("outp")
    kVirtualMainVol = _fourcc("vmvc")
    kUTF8 = 0x08000100

    addr = _Addr(kDevices, kGlobal, 0)
    size = ctypes.c_uint32(0)
    if ca.AudioObjectGetPropertyDataSize(kSystem, ctypes.byref(addr), 0, None, ctypes.byref(size)) != 0:
        return None
    count = size.value // ctypes.sizeof(ctypes.c_uint32)
    devs = (ctypes.c_uint32 * count)()
    if ca.AudioObjectGetPropertyData(kSystem, ctypes.byref(addr), 0, None, ctypes.byref(size), devs) != 0:
        return None

    for dev in devs:
        naddr = _Addr(kName, kGlobal, 0)
        cfstr = ctypes.c_void_p()
        nsize = ctypes.c_uint32(ctypes.sizeof(cfstr))
        if ca.AudioObjectGetPropertyData(dev, ctypes.byref(naddr), 0, None, ctypes.byref(nsize), ctypes.byref(cfstr)) != 0:
            continue
        buf = ctypes.create_string_buffer(256)
        ok = cf.CFStringGetCString(cfstr, buf, len(buf), kUTF8)
        cf.CFRelease(cfstr)
        if not ok or buf.value.decode("utf-8", "replace") != device_name:
            continue
        vaddr = _Addr(kVirtualMainVol, kOutput, 0)
        if level is not None:
            val = ctypes.c_float(level)
            ca.AudioObjectSetPropertyData(dev, ctypes.byref(vaddr), 0, None, ctypes.c_uint32(ctypes.sizeof(val)), ctypes.byref(val))
        cur = ctypes.c_float(-1.0)
        vsize = ctypes.c_uint32(ctypes.sizeof(cur))
        if ca.AudioObjectGetPropertyData(dev, ctypes.byref(vaddr), 0, None, ctypes.byref(vsize), ctypes.byref(cur)) == 0:
            return cur.value
    return None


import sounddevice as sd

names = [d["name"] or "" for d in sd.query_devices()]
bh = next((i for i, n in enumerate(names) if n.startswith("BlackHole 2ch")), None)
out = next((i for i, n in enumerate(names) if n.startswith("External Headphones")), None) \
    or next((i for i, n in enumerate(names) if n.startswith("MacBook Air Speakers")), None)
if bh is None or out is None:
    sys.exit(f"need BlackHole 2ch and headphones; have {names}")

vol = _coreaudio_volume(names[out], args.level)
vol_str = f"volume {vol * 100:.0f}%" if vol is not None else "volume unknown"
print(f"pipe: {names[bh]} -> {names[out]} ({vol_str}), Ctrl-C to stop", flush=True)


def cb(indata, outdata, frames, t, status):
    outdata[:] = indata


try:
    with sd.Stream(samplerate=48000, blocksize=4096, device=(bh, out),
                   channels=2, dtype="float32", callback=cb):
        while True:
            time.sleep(1)
except KeyboardInterrupt:
    print()
