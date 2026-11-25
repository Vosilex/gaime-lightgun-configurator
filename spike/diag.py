r"""GAIME v1 lightgun diagnostic spike (throwaway).

Shows, live in the console:
  - digitizer reports (X/Y 0..10000, tip/in-range bits) via Raw Input
  - keyboard-interface key presses from the gun only, via Raw Input
  - anything arriving on the vendor HID channel (interface 2)
Opens a camera preview window for the gun's UVC camera (press q / Esc in it to quit).

Run:  spike\.venv\Scripts\python spike\diag.py [camera_index]
"""
import ctypes
import ctypes.wintypes as wt
import sys
import threading
import time

import cv2
import hid

VID, PID = 0x2E2C, 0x0631
TAG = "VID_2E2C&PID_0631"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_INPUT = 0x00FF
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIM_TYPEKEYBOARD, RIM_TYPEHID = 1, 2

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT),
                ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD),
                ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT), ("Reserved", wt.USHORT),
                ("VKey", wt.USHORT), ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]


class RAWHID(ctypes.Structure):
    _fields_ = [("dwSizeHid", wt.DWORD), ("dwCount", wt.DWORD)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
user32.GetRawInputDeviceInfoW.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT)]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]

_name_cache = {}
lock = threading.Lock()


import os

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diag.log")
_log_file = open(LOG_PATH, "w", encoding="utf-8")


def log(*a):
    line = " ".join([time.strftime("%H:%M:%S"), *map(str, a)])
    with lock:
        print(line, flush=True)
        _log_file.write(line + "\n")
        _log_file.flush()


def device_name(h):
    if h not in _name_cache:
        n = wt.UINT(0)
        user32.GetRawInputDeviceInfoW(h, RIDI_DEVICENAME, None, ctypes.byref(n))
        buf = ctypes.create_unicode_buffer(n.value + 1)
        user32.GetRawInputDeviceInfoW(h, RIDI_DEVICENAME, buf, ctypes.byref(n))
        _name_cache[h] = buf.value
    return _name_cache[h]


last_touch = [None]


def decode_touch(r):
    # report id 1: byte1 bit0 tip, bit1 in-range; X = bytes 2-3, Y = bytes 4-5 (LE, 0..10000)
    if len(r) >= 6 and r[0] == 1:
        tip, rng = r[1] & 1, (r[1] >> 1) & 1
        x, y = r[2] | r[3] << 8, r[4] | r[5] << 8
        return f"tip={tip} range={rng} x={x:5d} y={y:5d}  ({x / 100:5.1f}% , {y / 100:5.1f}%)"
    return "?"


def wndproc(hwnd, msg, wparam, lparam):
    if msg == WM_INPUT:
        size = wt.UINT(0)
        hdr = ctypes.sizeof(RAWINPUTHEADER)
        user32.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), hdr)
        buf = ctypes.create_string_buffer(size.value)
        user32.GetRawInputData(lparam, RID_INPUT, buf, ctypes.byref(size), hdr)
        h = RAWINPUTHEADER.from_buffer_copy(buf)
        if TAG in device_name(h.hDevice).upper():
            if h.dwType == RIM_TYPEKEYBOARD:
                k = RAWKEYBOARD.from_buffer_copy(buf, hdr)
                state = "UP  " if k.Flags & 1 else "DOWN"
                log(f"[KEY]   {state} vkey=0x{k.VKey:02X} scan=0x{k.MakeCode:02X} flags=0x{k.Flags:X}")
            elif h.dwType == RIM_TYPEHID:
                rh = RAWHID.from_buffer_copy(buf, hdr)
                off = hdr + ctypes.sizeof(RAWHID)
                for i in range(rh.dwCount):
                    r = buf.raw[off + i * rh.dwSizeHid: off + (i + 1) * rh.dwSizeHid]
                    txt = decode_touch(r)
                    # print only on change of tip/range or every ~10th packet to keep it readable
                    key = r[:2]
                    if key != last_touch[0] or int(time.time() * 10) % 10 == 0:
                        log(f"[TOUCH] {r.hex(' ')}  ->  {txt}")
                    last_touch[0] = key
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


_wndproc_ref = WNDPROC(wndproc)


def rawinput_loop():
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW(lpfnWndProc=_wndproc_ref, hInstance=hinst, lpszClassName="GaimeDiag")
    user32.RegisterClassW(ctypes.byref(wc))
    hwnd = user32.CreateWindowExW(0, "GaimeDiag", "GaimeDiag", 0, 0, 0, 0, 0, None, None, hinst, None)
    devs = (RAWINPUTDEVICE * 2)(
        RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd),  # keyboards
        RAWINPUTDEVICE(0x0D, 0x04, RIDEV_INPUTSINK, hwnd),  # touch screens
    )
    if not user32.RegisterRawInputDevices(devs, 2, ctypes.sizeof(RAWINPUTDEVICE)):
        log("RegisterRawInputDevices failed", ctypes.get_last_error())
        return
    log("Raw Input listening (keyboard + touch from the gun only)")
    msg = wt.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def vendor_loop():
    path = next((d["path"] for d in hid.enumerate(VID, PID) if d["interface_number"] == 2), None)
    if not path:
        log("[VENDOR] interface 2 not found")
        return
    h = hid.device()
    h.open_path(path)
    log("[VENDOR] listening on interface 2 (64-byte reports)")
    last = None
    while True:
        r = h.read(64, 200)
        if r and r != last:
            log(f"[VENDOR] {bytes(r).hex(' ')}")
            last = r


def camera_loop(index):
    # Raw YUY2 bytes via Media Foundation; the gun's stream is mono data replicated into every byte,
    # so show it as a grayscale image of width*2 x height (default it is a scrolling test pattern).
    cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
    if not cap.isOpened():
        log(f"[CAM] cannot open camera index {index}")
        return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
    cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
    w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    log(f"[CAM] index {index} opened, {int(w)}x{int(h)} @ {cap.get(cv2.CAP_PROP_FPS):.0f} fps")
    t0, n = time.time(), 0
    while True:
        ok, frame = cap.read()
        if not ok:
            log("[CAM] frame read failed")
            break
        n += 1
        if time.time() - t0 >= 5:
            log(f"[CAM] measured {n / (time.time() - t0):.1f} fps")
            t0, n = time.time(), 0
        raw = frame.reshape(-1)
        if raw.size == int(w) * int(h) * 2:
            frame = raw.reshape(int(h), int(w) * 2)
            if n == 1:
                log(f"[CAM] row values col0: {frame[:12, 0].tolist()} ... row-uniform={bool((frame.std(axis=1) == 0).all())}")
        cv2.imshow(f"GAIME camera (index {index}) - q to quit", frame)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break
    cap.release()
    cv2.destroyAllWindows()


def list_cameras():
    found = []
    for i in range(6):
        c = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if c.isOpened():
            found.append((i, int(c.get(cv2.CAP_PROP_FRAME_WIDTH)), int(c.get(cv2.CAP_PROP_FRAME_HEIGHT))))
        c.release()
    return found


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--list":
        for i, w, h in list_cameras():
            print(f"camera index {i}: {w}x{h}")
        sys.exit()
    threading.Thread(target=rawinput_loop, daemon=True).start()
    threading.Thread(target=vendor_loop, daemon=True).start()
    if len(sys.argv) > 1:
        camera_loop(int(sys.argv[1]))
    else:
        log("No camera index given - run with --list to find it. Ctrl+C to quit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
