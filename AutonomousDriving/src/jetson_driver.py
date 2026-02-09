import cv2
import numpy as np
from flask import Flask, Response
import socket, json, time, threading
from adafruit_pca9685 import PCA9685
from adafruit_servokit import ServoKit
import board, busio
import torch
from ultralytics import YOLO

# ==========================================
# [설정] 라즈베리 파이의 IP 주소를 입력하세요
# ==========================================
RPI_IP = "192.168.100.247" 
RPI_UDP_PORT = 5006
status_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# ==========================================
# [성능 최적화] YOLO 실행 주기 설정
# 1: 매 프레임 실행 (가장 정확하지만 매우 느림)
# 2: 2프레임당 1번 실행 (추천)
# 5~10: 속도는 빠르지만 물체 감지가 늦어짐
# ==========================================
YOLO_EVERY_N = 1  # <--- 이 값을 조절하여 속도를 맞추세요 (현재 1로 설정)

app = Flask(__name__)

# 카메라 설정
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
cap.set(cv2.CAP_PROP_FPS, 30)

# YOLO 모델 설정
model = YOLO("yolov8n.pt")
device = "cuda" if torch.cuda.is_available() else "cpu"
model.to(device)

# 하드웨어 설정 (PCA9685, Servo)
i2c = busio.I2C(board.SCL, board.SDA)
pca = PCA9685(i2c)
pca.frequency = 60
kit = ServoKit(channels=16, i2c=i2c, address=0x60)

class PWMThrottleHat:
    def __init__(self, pwm, channel):
        self.pwm = pwm
        self.channel = channel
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

motor_hat = PWMThrottleHat(pca, 0)
SERVO_CH = 0
CENTER = 100
RANGE = 70
kit.servo[SERVO_CH].angle = CENTER

def clamp(x, a, b): return a if x < a else b if x > b else x

def apply(throttle, steer):
    motor_hat.set_throttle(throttle)
    angle = int(CENTER + steer * RANGE)
    kit.servo[SERVO_CH].angle = clamp(angle, 0, 180)

# 공유 상태 변수
MODE_AUTO = False
mode_lock = threading.Lock()
manual_th = 0.0
manual_st = 0.0
last_manual = time.time()
AUTO_THROTTLE = 0.4
KP = 0.8
last_line_time = 0.0
prev_steer = 0.0
suitcase_detected = False

# UDP 데이터 송신 함수 (라즈베리 파이행)
def send_to_rpi(is_auto, th, st, detected):
    data = {
        "mode": "AUTO" if is_auto else "MANUAL",
        "throttle": round(th, 2),
        "steer": round(st, 2),
        "detected": detected
    }
    try:
        status_sock.sendto(json.dumps(data).encode(), (RPI_IP, RPI_UDP_PORT))
    except: pass

# UDP 수신 루프 (조이스틱/토글용)
def udp_loop():
    global manual_th, manual_st, last_manual, MODE_AUTO
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 5005))
    sock.settimeout(0.1)
    prev_toggle = 0
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            msg = json.loads(data.decode("utf-8"))
            toggle = int(bool(msg.get("toggle", 0)))
            if toggle == 1 and prev_toggle == 0:
                with mode_lock: MODE_AUTO = not MODE_AUTO
            prev_toggle = toggle
            manual_th = clamp(float(msg.get("throttle", 0.0)), -1.0, 1.0)
            manual_st = clamp(float(msg.get("steer", 0.0)), -1.0, 1.0)
            last_manual = time.time()
        except: pass

def lane_steer_from_frame(frame):
    global prev_steer
    h, w = frame.shape[:2]
    y0 = int(h * 0.5)
    roi = frame[y0:h, :]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    lower = np.array([0, 0, 180], dtype=np.uint8)
    upper = np.array([180, 60, 255], dtype=np.uint8)
    mask = cv2.inRange(hsv, lower, upper)
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    edges = cv2.Canny(mask, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=40, minLineLength=40, maxLineGap=20)
    best_line = None
    max_len = 0
    if lines is not None:
        for x1, y1, x2, y2 in lines[:, 0]:
            length = (x2 - x1)**2 + (y2 - y1)**2
            if length > max_len:
                max_len = length
                best_line = (x1, y1, x2, y2)
    if best_line is None:
        steer = prev_steer * 0.8
        prev_steer = steer
        return steer, mask, y0, roi, None
    x1, y1, x2, y2 = best_line
    cx = (x1 + x2) / 2.0
    err = (cx - (w / 2.0)) / (w / 2.0)
    steer_target = clamp(-KP * err, -1.0, 1.0)
    steer = prev_steer * 0.8 + steer_target * 0.2
    prev_steer = steer
    return steer, mask, y0, roi, best_line

def gen_frames():
    global last_line_time, suitcase_detected
    yolo_cnt = 0
    yolo_last = None
    while True:
        ok, frame = cap.read()
        if not ok: continue
        now = time.time()
        
        yolo_cnt += 1
        # 최적화된 YOLO 실행 로직
        if (yolo_last is None) or (yolo_cnt % YOLO_EVERY_N == 0):
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = model(rgb, verbose=False)
            r = results[0]
            suitcase_detected = False
            annotated = frame.copy()
            if r.boxes is not None:
                for box, conf, cls in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy().astype(int)):
                    if cls == 28: # suitcase
                        x1, y1, x2, y2 = map(int, box)
                        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 255), 2)
                        cv2.putText(annotated, f"suitcase {conf:.2f}", (x1, max(0, y1-5)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                        if conf >= 0.2: suitcase_detected = True
            yolo_last = annotated
        
        # 실제 송출할 영상 (YOLO 결과가 입혀진 영상)
        out = yolo_last.copy()
        with mode_lock: is_auto = MODE_AUTO
        
        if not is_auto:
            th, st = manual_th, manual_st
            if now - last_manual > 0.3: th, st = 0.0, 0.0
            apply(th, st)
            cv2.putText(out, "MANUAL", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)
        else:
            steer, mask, y0, roi, best_line = lane_steer_from_frame(frame)
            if suitcase_detected:
                th = 0.0
                apply(0.0, 0.0)
                cv2.putText(out, "STOP!", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0,0,255), 2)
            else:
                th = AUTO_THROTTLE
                if best_line is None:
                    if now - last_line_time > 0.5: th = 0.0
                else:
                    last_line_time = now
                apply(th, steer)
            if best_line is not None:
                x1, y1, x2, y2 = best_line
                cv2.line(out, (x1, y1 + y0), (x2, y2 + y0), (0, 0, 255), 3)
            out[y0:frame.shape[0], :][mask > 0] = (0, 255, 0)
            cv2.putText(out, "AUTO", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)

        send_to_rpi(is_auto, th, steer if is_auto else manual_st, suitcase_detected)
        
        # 이미지 인코딩 (화질을 70으로 살짝 낮춰 전송 속도 향상)
        ret, buf = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        if not ret: continue
        yield (b"--frame\r\n" b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")

@app.route("/")
def stream():
    return Response(gen_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

if __name__ == "__main__":
    threading.Thread(target=udp_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True)