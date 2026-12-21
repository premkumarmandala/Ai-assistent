r"""External end-to-end check, run from a SEPARATE process (like a meeting app would be).

1. Start the app:   .venv\Scripts\python.exe -m app.main
2. Run this:        .venv\Scripts\python.exe tests\e2e_external.py
It sends the global hotkeys, reads window state via Win32 and screenshots the
overlay's screen area with exclusion on/off. Assumes the default shortcuts and that
the overlay starts visible with exclusion on. Leaves it as it found it.
Not collected by pytest (needs the app running). Requires Pillow.
"""
import ctypes, time
from ctypes import wintypes
from PIL import ImageGrab, ImageChops, ImageStat

u32 = ctypes.windll.user32
u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2: window rects in physical pixels, like the capture
u32.FindWindowW.restype = wintypes.HWND

def press(*vks):
    for vk in vks: u32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks): u32.keybd_event(vk, 0, 2, 0)
    time.sleep(0.6)

CTRL, ALT = 0x11, 0x12
def hotkey(letter): press(CTRL, ALT, ord(letter))

def affinity(h):
    v = wintypes.DWORD(); u32.GetWindowDisplayAffinity(h, ctypes.byref(v)); return v.value

def rect(h):
    r = wintypes.RECT(); u32.GetWindowRect(h, ctypes.byref(r)); return (r.left, r.top, r.right, r.bottom)

def changed_fraction(a, b):
    # share of pixels whose colour changed noticeably (robust when overlay and background are both dark)
    d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 20 else 0)
    return ImageStat.Stat(d).mean[0] / 255

def grab(h):
    return ImageGrab.grab(bbox=rect(h), all_screens=True).convert("RGB")

overlay = u32.FindWindowW(None, "Assistant")
dash = u32.FindWindowW(None, "AI Meeting Assistant")
results = []
def check(name, ok, extra=""):
    results.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name} {extra}")

check("overlay window found", bool(overlay)); check("dashboard window found", bool(dash))
check("overlay visible at start", bool(u32.IsWindowVisible(overlay)))
check("overlay affinity = 0x11 at start", affinity(overlay) == 0x11, hex(affinity(overlay)))

hotkey("H"); check("Ctrl+Alt+H hides overlay", not u32.IsWindowVisible(overlay))
hotkey("H"); check("Ctrl+Alt+H shows overlay again", bool(u32.IsWindowVisible(overlay)))
check("affinity still 0x11 after hide/show", affinity(overlay) == 0x11)

# external GDI capture of the overlay's own rectangle, exclusion ON vs OFF
excluded_img = grab(overlay)
hotkey("X"); check("Ctrl+Alt+X turns exclusion off", affinity(overlay) == 0, hex(affinity(overlay)))
time.sleep(0.4); visible_img = grab(overlay)
diff = changed_fraction(excluded_img, visible_img)
check("external screenshot changes when exclusion toggles (overlay absent when ON)", diff > 0.05, f"({diff:.1%} of pixels changed)")
hotkey("X"); check("Ctrl+Alt+X turns exclusion back on", affinity(overlay) == 0x11)
time.sleep(0.4); again = grab(overlay)
diff2 = changed_fraction(excluded_img, again)
check("re-excluded screenshot matches the first excluded one", diff2 < 0.01, f"({diff2:.1%} of pixels changed)")

h_full = rect(overlay)[3] - rect(overlay)[1]
hotkey("P"); h_compact = rect(overlay)[3] - rect(overlay)[1]
check("Ctrl+Alt+P switches to compact", h_compact < h_full, f"({h_full}px -> {h_compact}px)")
check("affinity 0x11 in compact mode", affinity(overlay) == 0x11)
hotkey("P"); check("Ctrl+Alt+P back to full", rect(overlay)[3] - rect(overlay)[1] == h_full)

u32.ShowWindow(dash, 6)  # minimize dashboard
time.sleep(0.4)
hotkey("D"); check("Ctrl+Alt+D brings dashboard to the foreground", u32.GetForegroundWindow() == dash and not u32.IsIconic(dash))
print(f"\n{sum(results)}/{len(results)} checks passed")
