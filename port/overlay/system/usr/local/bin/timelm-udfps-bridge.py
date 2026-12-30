#!/usr/bin/env python3
"""Minimal non-grabbing UDFPS bridge for LG V60 (timelm, SW43103 + /dev/esfp0).

Controls ONLY hardware fp_lhbm (no repowerd HBM calls, no panel0-backlight writes):
  Screen-off LPWG longpress (uevent TOUCH_GESTURE_WAKEUP=LONG_DOWN) -> wake screen via repowerd
  Enroll / IdentifyUser start -> stay in normal panel brightness (NO fp_lhbm=2!)
    If finger is still held from LPWG longpress -> fire fp_lhbm=1 + SendFingerDown immediately
  Finger DOWN in (540,2217,r=115) -> fp_lhbm=1 (ON) + settle (50ms 1st, 35ms next) + SendFingerDown
  Finger UP (after 25ms debounce) / hold timeout (3s) -> SendFingerUp + fp_lhbm=0 (OFF, auto-restores bl_level)
  OnSucceeded -> fp_lhbm=0 (OFF) immediately (0ms)
  Cancel / OnFailed -> fp_lhbm=0 (OFF) immediately, clear active op after 1.2s hysteresis
  Startup / SIGTERM / exit -> fp_lhbm=3 (EXIT, clears any prior lhbm_ready_enable)
"""

import errno
import glob
import math
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

SENSOR_X = 540
SENSOR_Y = 2217
SENSOR_R = 115
LHBM_PATH = "/sys/devices/virtual/panel/brightness/fp_lhbm"
BACKLIGHT_PATH = "/sys/class/backlight/panel0-backlight/brightness"
LONGPRESS_PATH = "/sys/devices/virtual/input/lge_touch/longpress"
UDFPS_PRESSED_PATH = "/sys/devices/virtual/input/lge_touch/udfps_pressed"
LHBM_SETTLE_FIRST_SEC = 0.05
LHBM_SETTLE_NEXT_SEC = 0.035
UP_DEBOUNCE_SEC = 0.025
MAX_LHBM_SECONDS = 3.0
MAX_SYNTH_LHBM_SECONDS = 1.0
OP_TIMEOUT_SEC = 65.0
EXIT_HYSTERESIS_SEC = 1.2

LGE_FP_LHBM_OFF = "0"
LGE_FP_LHBM_ON = "1"
LGE_FP_LHBM_EXIT = "3"

EV_SYN = 0x00
EV_ABS = 0x03
SYN_REPORT = 0x00
ABS_MT_SLOT = 0x2F
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39

EVENT_FMT = "qqHHi"
EVENT_SIZE = struct.calcsize(EVENT_FMT)
NETLINK_KOBJECT_UEVENT = 15

active = False
synthetic_active = False
activated_at = 0.0
ready = False
first_tap = True
op_until = 0.0
op_event = None
exit_at = 0.0
up_at = 0.0
lpwg_pressed = False
lpwg_wake_until = 0.0
lpwg_scan_pending = False
op_lock = threading.Lock()
running = True


def find_touch_device():
    for name_path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        try:
            with open(name_path, "r") as f:
                if f.read().strip() == "touch_dev":
                    ev = os.path.basename(os.path.dirname(os.path.dirname(name_path)))
                    return f"/dev/input/{ev}"
        except OSError:
            continue
    return None


def read_sysfs(path):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except OSError:
        return None


def set_dim_signal(enabled):
    # Toggle dummy /run/timelm-udfps-ring via repowerd (does NOT touch fp_lhbm or backlight)
    # so UDFPSDimmer.qml shows/hides the compensating black dim layer during fp_lhbm=1
    # for BOTH screen-on touch and screen-off synthetic LONG_DOWN.
    call_busctl([
        "call",
        "com.lomiri.Repowerd",
        "/com/canonical/Unity/Screen",
        "com.canonical.Unity.Screen",
        "setHighBrightnessModeEnabled",
        "b",
        "true" if enabled else "false",
    ])


def enable_longpress():
    try:
        with open(LONGPRESS_PATH, "w") as f:
            f.write("1 0 380 2056 320 320\n")
        log("LPWG longpress=1 enabled (380,2056)-(699,2375) [320x320]")
    except OSError as exc:
        log(f"longpress=1 failed: {exc}")


def is_backlight_on():
    bl = read_sysfs(BACKLIGHT_PATH)
    return bool(bl and bl.isdigit() and int(bl) > 0)


def write_lhbm(state):
    cur = read_sysfs(LHBM_PATH)
    if state == LGE_FP_LHBM_OFF and cur == "0":
        return
    if state == cur:
        return
    for attempt in (1, 2):
        try:
            with open(LHBM_PATH, "w") as f:
                f.write(state + "\n")
            return
        except OSError as exc:
            if state == LGE_FP_LHBM_ON and exc.errno == errno.EINVAL and attempt == 1:
                time.sleep(0.04)
                continue
            log(f"fp_lhbm={state} failed: {exc}")
            return


def call_busctl(args):
    try:
        return subprocess.run(
            ["busctl", "--system", *args],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            check=False,
        )
    except Exception:
        return None


def log(msg):
    t = time.time()
    ms = int((t - int(t)) * 1000)
    ts = time.strftime("%H:%M:%S", time.localtime(t))
    print(f"{ts}.{ms:03d} timelm-udfps-bridge: {msg}", flush=True)


def wake_screen():
    for attempt in (1, 2):
        try:
            res = subprocess.run(
                [
                    "busctl", "--system", "call",
                    "com.lomiri.Repowerd",
                    "/com/canonical/Unity/Screen",
                    "com.canonical.Unity.Screen",
                    "setScreenPowerMode",
                    "si", "on", "4",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=1.5,
                check=False,
            )
            out = (res.stdout or res.stderr).strip()
            log(f"setScreenPowerMode(on,4) attempt={attempt} rc={res.returncode} out={out}")
            if res.returncode == 0 and "true" in out:
                return True
        except Exception as exc:
            log(f"setScreenPowerMode(on,4) attempt={attempt} err={exc}")
        if attempt == 1:
            time.sleep(0.25)
    return False


def send_finger_down(x, y):
    call_busctl([
        "call",
        "com.ubports.biometryd.Service",
        "/default_device",
        "com.ubports.biometryd.Device",
        "SendFingerDown",
        "uudd",
        str(int(x)),
        str(int(y)),
        "10.0",
        "10.0",
    ])


def send_finger_up():
    call_busctl([
        "call",
        "com.ubports.biometryd.Service",
        "/default_device",
        "com.ubports.biometryd.Device",
        "SendFingerUp",
    ])


def vibrate_tick(ms=35):
    call_busctl([
        "call",
        "com.lomiri.hfd",
        "/com/lomiri/hfd",
        "com.lomiri.hfd.Vibrator",
        "vibrate",
        "i",
        str(ms),
    ])


def is_op_active():
    with op_lock:
        return time.monotonic() < op_until


def renew_op():
    global op_until
    with op_lock:
        if 0 < op_until < float("inf"):
            op_until = time.monotonic() + OP_TIMEOUT_SEC


def set_op_event(kind):
    global op_until, op_event
    with op_lock:
        if kind == "identify":
            # Pre-armed IdentifyUser stays active indefinitely while locked;
            # only real hardware fp_lhbm=1 has a hold timeout (3s / 1s synth).
            op_until = float("inf")
            op_event = "start"
        elif kind == "enroll":
            op_until = time.monotonic() + OP_TIMEOUT_SEC
            op_event = "start"
        elif kind == "succeed":
            op_until = 0.0
            op_event = "succeed"
        elif kind == "stop":
            op_until = 0.0
            op_event = "stop"


def pop_op_event():
    global op_event
    with op_lock:
        ev = op_event
        op_event = None
        return ev


def monitor_uevent():
    """Listen on NETLINK_KOBJECT_UEVENT for SW42902 LPWG LONG_DOWN / LONG_UP (0% CPU)."""
    global lpwg_pressed, lpwg_wake_until, lpwg_scan_pending
    try:
        sock = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_KOBJECT_UEVENT)
        sock.bind((os.getpid(), -1))
        sock.settimeout(1.0)
    except OSError as exc:
        print(f"timelm-udfps-bridge: netlink uevent unavailable: {exc}", file=sys.stderr, flush=True)
        return

    last_down = 0.0
    try:
        while running:
            try:
                data = sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if b"TOUCH_GESTURE_WAKEUP=LONG_DOWN" in data:
                now = time.monotonic()
                lpwg_pressed = True
                if now - last_down > 0.8:
                    last_down = now
                    log(f"LPWG LONG_DOWN (ready={ready}) -> dim on + waking screen")
                    set_dim_signal(True)
                    if wake_screen():
                        lpwg_wake_until = time.monotonic() + 0.5
                        lpwg_scan_pending = True
                    else:
                        set_dim_signal(False)
            elif b"TOUCH_GESTURE_WAKEUP=LONG_UP" in data:
                if lpwg_pressed:
                    lpwg_pressed = False
                    log("LPWG LONG_UP")
    finally:
        sock.close()


def monitor_biometry_dbus():
    """Watch Enroll/IdentifyUser/Cancel and Observer OnSucceeded/OnFailed without Introspect/tree."""
    match = "type='method_call',interface='com.ubports.biometryd.TemplateStore'"
    match2 = "type='method_call',interface='com.ubports.biometryd.Identifier'"
    match3 = "type='method_call',interface='com.ubports.biometryd.Operation',member='Cancel'"
    match4 = "type='method_call',interface='com.ubports.biometryd.Operation.Observer'"
    while running:
        proc = None
        try:
            proc = subprocess.Popen(
                ["dbus-monitor", "--system", match, match2, match3, match4],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            for line in proc.stdout:
                if not running:
                    break
                if "member=IdentifyUser" in line:
                    set_op_event("identify")
                elif "member=Enroll" in line:
                    set_op_event("enroll")
                elif "member=OnSucceeded" in line:
                    write_lhbm(LGE_FP_LHBM_OFF)
                    set_dim_signal(False)
                    set_op_event("succeed")
                elif "member=Cancel" in line or "member=OnFailed" in line:
                    set_op_event("stop")
        except Exception:
            time.sleep(2)
        finally:
            if proc:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    pass
        if running:
            time.sleep(1)


def enter_ready():
    global ready, first_tap, exit_at
    exit_at = 0.0
    if not ready:
        ready = True
        first_tap = True
        log("ARMED (IdentifyUser/Enroll, normal brightness, no fp_lhbm=2)")


def exit_ready(reason="exit"):
    global ready, first_tap, exit_at
    exit_at = 0.0
    was_active = active
    if active:
        finger_up()
    if ready:
        ready = False
        first_tap = True
        if was_active:
            write_lhbm(LGE_FP_LHBM_OFF)
        log(f"DISARMED ({reason})")


def trigger_finger_down(x, y, synthetic=False):
    global active, synthetic_active, activated_at, first_tap
    if not ready:
        enter_ready()
    renew_op()
    active = True
    synthetic_active = synthetic
    activated_at = time.monotonic()
    settle = LHBM_SETTLE_FIRST_SEC if first_tap else LHBM_SETTLE_NEXT_SEC
    first_tap = False
    tag = "synth" if synthetic else "touch"
    log(f"DOWN[{tag}] ({x}, {y}) settle={int(settle*1000)}ms -> fp_lhbm=1")
    set_dim_signal(True)
    write_lhbm(LGE_FP_LHBM_ON)
    time.sleep(settle)
    if running and active:
        send_finger_down(x, y)
        vibrate_tick(35)


def finger_up():
    global active, synthetic_active, activated_at, up_at
    up_at = 0.0
    if active:
        active = False
        synthetic_active = False
        activated_at = 0.0
        write_lhbm(LGE_FP_LHBM_OFF)
        set_dim_signal(False)
        send_finger_up()
        log("UP (fp_lhbm=0)")


def handle_stop(signum, frame):
    global running
    running = False


def in_sensor_zone(x, y):
    return math.hypot(x - SENSOR_X, y - SENSOR_Y) <= SENSOR_R


def main():
    global exit_at, up_at, lpwg_wake_until, lpwg_scan_pending
    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    write_lhbm(LGE_FP_LHBM_EXIT)
    set_dim_signal(False)
    enable_longpress()

    dev_path = None
    for _ in range(30):
        dev_path = find_touch_device()
        if dev_path and os.path.exists(dev_path):
            break
        time.sleep(1)
    if not dev_path:
        print("timelm-udfps-bridge: touch_dev not found", file=sys.stderr, flush=True)
        return 1

    mon_thread = threading.Thread(target=monitor_biometry_dbus, daemon=True)
    mon_thread.start()
    uevent_thread = threading.Thread(target=monitor_uevent, daemon=True)
    uevent_thread.start()

    print(f"timelm-udfps-bridge: watching {dev_path} (LPWG+direct ON=1 -> 50/35ms -> deb=25ms -> OFF=0, r={SENSOR_R})", flush=True)
    fd = os.open(dev_path, os.O_RDONLY | os.O_NONBLOCK)
    slots = {}
    cur_slot = 0
    buf = b""

    try:
        while running:
            ev = pop_op_event()
            if ev == "start":
                enter_ready()
            elif ev == "succeed":
                lpwg_scan_pending = False
                exit_ready("succeeded")
            elif ev == "stop":
                lpwg_scan_pending = False
                if active:
                    finger_up()
                if ready:
                    exit_at = time.monotonic() + EXIT_HYSTERESIS_SEC
            elif exit_at > 0 and time.monotonic() >= exit_at:
                exit_ready("hysteresis")
            elif ready and exit_at == 0.0 and not is_op_active():
                exit_ready("timeout")

            # Wait up to 500ms (20ms poll) for panel0-backlight > 0 after LPWG LONG_DOWN
            if lpwg_scan_pending:
                if time.monotonic() >= lpwg_wake_until:
                    lpwg_scan_pending = False
                    set_dim_signal(False)
                    log("LPWG scan skipped: backlight stayed 0 after 500ms")
                elif ready and not active and is_backlight_on():
                    lpwg_scan_pending = False
                    lpwg_wake_until = 0.0
                    log("LPWG panel ON (bl>0) -> triggering synth scan")
                    trigger_finger_down(SENSOR_X, SENSOR_Y, synthetic=True)

            timeout = 0.01 if up_at > 0 else (0.02 if lpwg_scan_pending else (0.2 if (active or ready) else 1.0))
            rlist, _, _ = select.select([fd], [], [], timeout)

            if up_at > 0 and time.monotonic() >= up_at:
                finger_up()

            max_hold = MAX_SYNTH_LHBM_SECONDS if synthetic_active else MAX_LHBM_SECONDS
            if active and (time.monotonic() - activated_at) >= max_hold:
                log(f"hold timeout ({max_hold}s, synthetic={synthetic_active}) -> releasing")
                finger_up()

            if not rlist:
                continue

            try:
                chunk = os.read(fd, EVENT_SIZE * 64)
            except BlockingIOError:
                continue
            if not chunk:
                break
            buf += chunk

            while len(buf) >= EVENT_SIZE:
                _, _, etype, code, value = struct.unpack(EVENT_FMT, buf[:EVENT_SIZE])
                buf = buf[EVENT_SIZE:]

                if etype == EV_ABS:
                    if code == ABS_MT_SLOT:
                        cur_slot = value
                    elif code == ABS_MT_TRACKING_ID:
                        slot = slots.setdefault(cur_slot, {"tid": -1, "x": 0, "y": 0})
                        slot["tid"] = value
                    elif code == ABS_MT_POSITION_X:
                        slot = slots.setdefault(cur_slot, {"tid": -1, "x": 0, "y": 0})
                        slot["x"] = value
                    elif code == ABS_MT_POSITION_Y:
                        slot = slots.setdefault(cur_slot, {"tid": -1, "x": 0, "y": 0})
                        slot["y"] = value
                elif etype == EV_SYN and code == SYN_REPORT:
                    hit = None
                    for slot in slots.values():
                        if slot["tid"] >= 0 and in_sensor_zone(slot["x"], slot["y"]):
                            hit = (slot["x"], slot["y"])
                            break
                    if hit:
                        up_at = 0.0
                    if hit and not active and is_op_active():
                        trigger_finger_down(hit[0], hit[1])
                    elif not hit and not lpwg_pressed and active and up_at == 0.0:
                        up_at = time.monotonic() + UP_DEBOUNCE_SEC
    finally:
        exit_ready("shutdown")
        set_dim_signal(False)
        write_lhbm(LGE_FP_LHBM_EXIT)
        try:
            os.close(fd)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
