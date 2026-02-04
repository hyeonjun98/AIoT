import cv2
import os
import time
from datetime import datetime


class SegmentWriter:
    def __init__(self, out_dir: str, fps: int, w: int, h: int, segment_seconds: int):
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self.fps = fps
        self.w = w
        self.h = h
        self.segment_seconds = segment_seconds

        self.writer = None
        self.seg_start = None
        self.current_path = None

    def _new_path(self):
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.out_dir, f"seg_{ts}.mp4")

    def _open_new(self):
        self.current_path = self._new_path()
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self.writer = cv2.VideoWriter(
            self.current_path, fourcc, self.fps, (self.w, self.h)
        )
        self.seg_start = time.time()

    def write(self, frame_bgr):
        if self.writer is None:
            self._open_new()

        self.writer.write(frame_bgr)

        if time.time() - self.seg_start >= self.segment_seconds:
            path = self.current_path
            self.writer.release()
            self.writer = None
            self.seg_start = None
            self.current_path = None
            return path  # 완성된 1분 파일 경로
        return None

    def close(self):
        if self.writer is not None:
            self.writer.release()
            self.writer = None
