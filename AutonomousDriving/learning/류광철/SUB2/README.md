# Jetson 보드를 활용한 인공지능 신경망 구축

## 1. 젯슨 오린 나노 보드 셋팅

![image](/img/1.png)
![image](/img/2.png)
---
### 1-1. Jetpack(6.2) 다운로드 & 이미지 굽기
---
![image](/img/3.png)
![image](/img/4.png)
---
### 1-2. 필요 패키지 다운로드
---
- OpenCV
- cuda 12.6에 맞는 torch & torchvision 다운로드

```python
https://pypi.jetson-ai-lab.io/jp6/cu126
```

- torch 2.9.1

```python
pip install https://pypi.jetson-ai-lab.io/jp6/cu126/+f/02f/de421eabbf626/torch-2.9.1-cp310-cp310-linux_aarch64.whl#sha256=02fde421eabbf62633092de30405ea4d917323c55bea22bfd10dfeb1f1023506
```

- torchvision-0.24.1

```python
pip install https://pypi.jetson-ai-lab.io/jp6/cu126/+f/d5b/caaf709f11750/torchvision-0.24.1-cp310-cp310-linux_aarch64.whl#sha256=d5bcaaf709f11750b5bb0f6ec30f37605da2f3d5cb3cd2b0fe5fac2850e08642
```
---
### 1-3. 버전 확인
---
```python
import torch
import torchvision

print(f"PyTorch version: {torch.__version__}")
print(f"torchvision version: {torchvision.__version__}")
print(torch.cuda.is_available())
```
![image](/img/5.png)
---
## 2. Jetson Flask & YoloV8

### 2-1. yolov8_stream.py
---
- yolo v8 모델을 통한 실시간 추론 웹 플라스크

```python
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

        # JPEG로 인코딩해서 스트리밍
        ok, buffer = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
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

```
---
### 2-1. Output
---
![image](/img/6.png)