import socket, json, time
import pygame

JETSON_IP = "192.168.100.216"
PORT = 5005

MAX_THROTTLE = 0.5
DEADZONE = 0.12

AXIS_STEER = 0
AXIS_THROTTLE = 3

BTN_B = 1
prev_b = 0

def dz(x):
    return 0.0 if abs(x) < DEADZONE else x

def clamp(x, a, b):
    return a if x < a else b if x > b else x

pygame.init()
pygame.joystick.init()

if pygame.joystick.get_count() == 0:
    raise SystemExit("No joystick found on laptop")

js = pygame.joystick.Joystick(0)
js.init()
print("Using:", js.get_name(), "| axes:", js.get_numaxes(), "| buttons:", js.get_numbuttons())

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

try:
    while True:
        pygame.event.pump()

        steer_raw = dz(js.get_axis(AXIS_STEER))
        thr_raw   = dz(js.get_axis(AXIS_THROTTLE))

        STEER_GAIN = 1.0
        steer = STEER_GAIN * steer_raw
        steer = clamp(steer, -0.6, 0.6)

        throttle = (-thr_raw) * MAX_THROTTLE
        throttle = clamp(throttle, -MAX_THROTTLE, MAX_THROTTLE)

        if js.get_numbuttons() > 1 and js.get_button(1):
            throttle = 0.0
            steer = 0.0

        b = js.get_button(BTN_B) if js.get_numbuttons() > BTN_B else 0
        toggle = 1 if (b == 1 and prev_b == 0) else 0
        prev_b = b

        msg = {"throttle": throttle, "steer": steer}
        if toggle:
            msg["toggle"] = 1

        sock.sendto(json.dumps(msg).encode("utf-8"), (JETSON_IP, PORT))

        time.sleep(0.02)

except KeyboardInterrupt:
    pass
finally:
    sock.sendto(json.dumps({"throttle": 0.0, "steer": 0.0}).encode("utf-8"), (JETSON_IP, PORT))
    print("stopped")
