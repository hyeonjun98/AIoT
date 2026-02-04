import cv2
import numpy as np
from flask import Flask, Response

import socket, json, time, threading
from adafruit_pca9685 import PCA9685
from adafruit_servokit import ServoKit
import board, busio

import torch
from ultralytics import YOLO

# Flask / Camera
app = Flask(__name__)

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
cap.set(cv2.CAP_PROP_FPS, 30)

model = YOLO("yolov8n.pt")
device = "cuda" if torch.cuda.is_available() else "cpu"
model.to(device)
print(f"Using device: {device}")

# Motor / Servo
class PWMThrottleHat:
    def __init__(self, pwm, channel):
        self.pwm = pwm
        self.channel = channel
        self.pwm.frequency = 60

    def set_throttle(self, throttle):
        throttle = max(-1.0, min(1.0, throttle))
        pulse = int(0xFFFF * abs(throttle))

        if throttle < 0:  # 전진
            self.pwm.channels[self.channel + 5].duty_cycle = pulse
            self.pwm.channels[self.channel + 4].duty_cycle = 0
            self.pwm.channels[self.channel + 3].duty_cycle = 0xFFFF
        elif throttle > 0:  # 후진
            self.pwm.channels[self.channel + 5].duty_cycle = pulse
            self.pwm.channels[self.channel + 4].duty_cycle = 0xFFFF
            self.pwm.channels[self.channel + 3].duty_cycle = 0
        else:
            self.pwm.channels[self.channel + 5].duty_cycle = 0
            self.pwm.channels[self.channel + 4].duty_cycle = 0
            self.pwm.channels[self.channel + 3].duty_cycle = 0

def clamp(x,a,b): return a if x<a else b if x>b else x

i2c = busio.I2C(board.SCL, board.SDA)
pca = PCA9685(i2c); pca.frequency = 60
motor_hat = PWMThrottleHat(pca, 0)

kit = ServoKit(channels=16, i2c=i2c, address=0x60)
SERVO_CH = 0
CENTER = 100
RANGE = 70
kit.servo[SERVO_CH].angle = CENTER

def apply(throttle, steer):
    motor_hat.set_throttle(throttle)
    angle = int(CENTER + steer * RANGE)
    kit.servo[SERVO_CH].angle = clamp(angle, 0, 180)


# Shared State
# 초기 모드 수동
MODE_AUTO = False
mode_lock = threading.Lock()

# 수동 입력 최신값
manual_th = 0.0
manual_st = 0.0
last_manual = time.time()

# 자동 모드 파라미터
AUTO_THROTTLE = 0.4
KP = 0.8
last_line_time = 0.0

# UDP Receiver (수동 + 토글)
HOST = "0.0.0.0"
PORT = 5005

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((HOST, PORT))
sock.settimeout(0.1)
print(f"Listening UDP on {HOST}:{PORT}")

def udp_loop():
    global manual_th, manual_st, last_manual, MODE_AUTO

    prev_toggle = 0

    while True:
        try:
            data, addr = sock.recvfrom(1024)
            msg = json.loads(data.decode("utf-8"))

            toggle = int(bool(msg.get("toggle", 0)))
            if toggle == 1 and prev_toggle == 0:
                with mode_lock:
                    MODE_AUTO = not MODE_AUTO
                print("[MODE]", "AUTO" if MODE_AUTO else "MANUAL")
            prev_toggle = toggle

            th = float(msg.get("throttle", 0.0))
            st = float(msg.get("steer", 0.0))
            manual_th = clamp(th, -1.0, 1.0)
            manual_st = clamp(st, -1.0, 1.0)
            last_manual = time.time()

        except socket.timeout:
            prev_toggle = 0
        except Exception:
            prev_toggle = 0

prev_steer = 0.0
# yolo 프레임 줄이기
YOLO_EVERY_N = 10
yolo_cnt = 0
yolo_last = None

SUITCASE_CLASS_ID = 28
SUITCASE_CONF_TH = 0.2
suitcase_detected = False

# Vision
def lane_steer_from_frame(frame):

    global prev_steer

    h, w = frame.shape[:2]
    y0 = int(h * 0.2)
    roi = frame[y0:h, :]

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)

    lower = np.array([0, 0, 180], dtype=np.uint8)
    upper = np.array([180, 60, 255], dtype=np.uint8)
    mask = cv2.inRange(hsv, lower, upper)

    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    # best 차선 찾기    
    edges = cv2.Canny(mask, 50, 150)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi/180,
        threshold=40,
        minLineLength=40,
        maxLineGap=20
    )

    best_line = None
    max_len = 0
    if lines is not None:
        for x1, y1, x2, y2 in lines[:, 0]:
            length = (x2 - x1) ** 2 + (y2 - y1) ** 2
            if length > max_len:
                max_len = length
                best_line = (x1, y1, x2, y2)

    # 차선 못 찾음
    if best_line is None:
        alpha = 0.2
        steer = prev_steer * (1 - alpha) + 0.0 * alpha
        prev_steer = steer
        return steer, mask, y0, roi, None
    
    x1, y1, x2, y2 = best_line
    cx = (x1 + x2) / 2.0
    err = (cx - (w / 2.0)) / (w / 2.0)

    alpha = 0.2

    # 1) raw 먼저 clamp
    steer_target = clamp(-KP * err, -1.0, 1.0)

    # 2) EMA
    steer = prev_steer * (1 - alpha) + steer_target * alpha
    prev_steer = steer

    return steer, mask, y0, roi, best_line


# Flask Streaming
def gen_frames():
    global last_line_time, yolo_cnt, yolo_last, suitcase_detected

    apply(0.0, 0.0)

    while True:
        ok, frame = cap.read()
        if not ok:
            continue

        now = time.time()

        yolo_cnt += 1
        if (yolo_last is None) or (yolo_cnt % YOLO_EVERY_N == 0):
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = model(rgb, verbose=False)
            r = results[0]

            suitcase_detected = False

            # suitcase 박스만 골라서 그리기
            annotated = frame.copy()

            if r.boxes is not None and len(r.boxes) > 0:
                boxes = r.boxes.xyxy.cpu().numpy()
                confs = r.boxes.conf.cpu().numpy()
                clss  = r.boxes.cls.cpu().numpy().astype(int)

                for (x1, y1, x2, y2), conf, cls_id in zip(boxes, confs, clss):
                    if cls_id != SUITCASE_CLASS_ID:
                        continue

                    # suitcase만 박스 표시
                    x1, y1, x2, y2 = map(int, [x1, y1, x2, y2])
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 255), 2)
                    cv2.putText(annotated, f"suitcase {conf:.2f}", (x1, max(0, y1 - 5)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

                    # stop 조건
                    if conf >= SUITCASE_CONF_TH:
                        suitcase_detected = True

            yolo_last = annotated



        out = yolo_last.copy() if yolo_last is not None else frame.copy()

        with mode_lock:
            is_auto = MODE_AUTO

        if not is_auto:
            # ===== 수동 모드 =====
            th, st = manual_th, manual_st

            if now - last_manual > 0.3:
                th, st = 0.0, 0.0

            apply(th, st)

            cv2.putText(out, "MANUAL", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)

        else:
            # ===== 자동 모드 =====
            steer, mask, y0, roi, best_line = lane_steer_from_frame(frame)

            if suitcase_detected:
                apply(0.0, 0.0)
                cv2.putText(out, "STOP!", (10, 70),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0,0,255), 2)
            else:
                if best_line is None:
                    if now - last_line_time > 0.5:
                        apply(0.0, steer)
                    else:
                        apply(AUTO_THROTTLE, steer)
                else:
                    last_line_time = now
                    apply(AUTO_THROTTLE, steer)


            # 차선 오버레이를 YOLO 위에 얹기
            if best_line is not None:
                x1, y1, x2, y2 = best_line
                cv2.line(out, (x1, y1 + y0), (x2, y2 + y0), (0, 0, 255), 3)

            out[y0:frame.shape[0], :][mask > 0] = (0, 255, 0)

            cv2.putText(out, "AUTO", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)

        ret, buf = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ret:
            continue

        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")


@app.route("/")
def root_stream():
    return Response(gen_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

# Main
if __name__ == "__main__":
    t = threading.Thread(target=udp_loop, daemon=True)
    t.start()

    try:
        app.run(host="0.0.0.0", port=5000, threaded=True)
    except KeyboardInterrupt:
        pass
    finally:
        apply(0.0, 0.0)
        kit.servo[SERVO_CH].angle = CENTER
        pca.deinit()
        cap.release()
        print("stopped")
