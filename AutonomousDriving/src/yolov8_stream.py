import cv2
import torch
from ultralytics import YOLO
from flask import Flask, Response

app = Flask(__name__)

# YOLOv8 모델 로드
model = YOLO("yolov8n.pt")
device = "cuda" if torch.cuda.is_available() else "cpu"
model.to(device)
print(f"Using device: {device}")

# 카메라 열기 USB 0
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    raise RuntimeError("Error: Could not open camera (/dev/video0).")

def gen_frames():
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # YOLO는 RGB 입력
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = model(rgb, verbose=False)

        # 결과 프레임(BGR)을 얻기
        annotated = results[0].plot()
        annotated_bgr = cv2.cvtColor(annotated, cv2.COLOR_RGB2BGR)

        # JPEG로 인코딩해서 스트리밍
        ok, buffer = cv2.imencode(".jpg", annotated_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            continue

        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n")

@app.route("/")
def index():
    return "<h2>YOLOv8 Stream</h2><img src='/video'>"

@app.route("/video")
def video():
    return Response(gen_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)