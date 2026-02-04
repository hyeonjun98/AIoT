# edge/motion_stop.py
import cv2
import numpy as np

class StopDetector:
    def __init__(self, motion_threshold=1.5):
        self.threshold = motion_threshold
        self.prev_gray = None

    def update(self, frame):
        # 다운스케일(속도 개선)
        small = cv2.resize(frame, (320, 180))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        if self.prev_gray is None:
            self.prev_gray = gray
            return False, 999.0

        flow = cv2.calcOpticalFlowFarneback(
            self.prev_gray, gray, None,
            0.5, 3, 15, 3, 5, 1.2, 0
        )
        mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        motion = float(np.mean(mag))
        self.prev_gray = gray

        is_stop = motion < self.threshold
        return is_stop, motion
