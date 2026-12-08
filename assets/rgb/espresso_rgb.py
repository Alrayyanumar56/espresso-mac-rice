"""Espresso RGB: paints Corsair (iCUE) devices with a slowly drifting coffee gradient.

Needs iCUE 5 running and the official SDK bindings:  pip install --user cuesdk
Run in the background with pythonw (see install-rgb.ps1). Options:
  --static        no drift, plain left-to-right gradient
  --speed 0.03    drift speed (gradient widths per second)

Notes: the SDK only shows our colours while this process stays connected, so it
never disconnects (the bindings also crash on disconnect). It reconnects on its own
if iCUE restarts.
"""
import math, sys, time

from cuesdk import (CueSdk, CorsairDeviceFilter, CorsairDeviceType, CorsairSessionState,
                    CorsairAccessLevel, CorsairLedColor)

# LED-tuned coffee palette (LEDs emit light: true espresso brown would look "off")
STOPS = [(0.00, (110, 38, 6)),     # roast
         (0.35, (210, 92, 22)),    # caramel
         (0.70, (255, 160, 70)),   # latte
         (1.00, (255, 214, 150))]  # cream

def palette(t):
    t = t % 2.0
    t = 2.0 - t if t > 1.0 else t          # mirror so the drift loops seamlessly
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if t <= b:
            k = (t - a) / (b - a)
            k = k * k * (3 - 2 * k)         # smoothstep between stops
            return tuple(round(x + (y - x) * k) for x, y in zip(ca, cb))
    return STOPS[-1][1]

class Rgb:
    def __init__(self):
        self.sdk = CueSdk()
        self.state = None
        self.devices = []            # (device_id, [(led_id, x_norm)])
        self._cb = self._on_state    # one callback object for the life of the process: iCUE keeps its pointer
        self._asked = False

    def _on_state(self, evt):
        self.state = evt.state

    def connect(self):
        # Ask iCUE once. Calling connect again (say while iCUE is still starting at sign-in) swapped the callback
        # iCUE was about to call for a freed one, and the whole process died ("illegal instruction").
        if not self._asked:
            self.sdk.connect(self._cb)
            self._asked = True
        for _ in range(100):
            if self.state == CorsairSessionState.CSS_Connected:
                break
            time.sleep(0.1)
        if self.state != CorsairSessionState.CSS_Connected:
            return False
        devs, _ = self.sdk.get_devices(CorsairDeviceFilter(device_type_mask=CorsairDeviceType.CDT_All))
        self.devices = []
        for d in devs or []:
            pos, _ = self.sdk.get_led_positions(d.device_id)
            if not pos:
                continue
            xs = [p.cx for p in pos]
            lo, hi = min(xs), max(xs)
            span = (hi - lo) or 1.0
            self.devices.append((d.device_id, [(p.id, (p.cx - lo) / span) for p in pos]))
            self.sdk.request_control(d.device_id, CorsairAccessLevel.CAL_ExclusiveLightingControl)
        return bool(self.devices)

    def paint(self, phase):
        for dev_id, leds in self.devices:
            cols = []
            for led_id, x in leds:
                r, g, b = palette(x * 0.85 + phase)
                cols.append(CorsairLedColor(id=led_id, r=r, g=g, b=b, a=255))
            self.sdk.set_led_colors(dev_id, cols)

def main():
    static = "--static" in sys.argv
    speed = float(sys.argv[sys.argv.index("--speed") + 1]) if "--speed" in sys.argv else 0.03
    rgb = Rgb()
    while not rgb.connect():          # iCUE may still be starting at logon
        time.sleep(5)
    t0 = time.time()
    while True:
        if rgb.state != CorsairSessionState.CSS_Connected:
            while not rgb.connect():
                time.sleep(5)
        phase = 0.0 if static else (time.time() - t0) * speed
        rgb.paint(phase)
        time.sleep(1.0 if static else 1 / 15)

if __name__ == "__main__":
    main()
