# Edge config

# MODEL_PATH = "best.pt"       # YOLO 학습 모델 경로
# CAMERA_INDEX = 0             # 웹캠이면 0, 장치에 따라 변경
# SERVER_URL = "http://127.0.0.1:8000/api/upload/segment/"
# DEVICE_ID = "car-001"
MODEL_PATH = "edge/best.pt"
SERVER_URL = "http://127.0.0.1:8000/api/upload/segment/"
DEVICE_ID = "car-001"
CAMERA_INDEX = 0



SEGMENT_SECONDS = 60 # 몇 초 단위로 영상 분할 업로드할지
FPS = 20
FRAME_W = 1280
FRAME_H = 720

# 신호 변화 알람 조건
REQUIRE_STOP = True
STOP_MOTION_THRESHOLD = 1.5  # 작을수록 정지 판정이 빡셈 (옵티컬플로우 평균 크기)
CHANGE_DEBOUNCE_SEC = 1.0  # 너무 잦은 변경 방지(초)
