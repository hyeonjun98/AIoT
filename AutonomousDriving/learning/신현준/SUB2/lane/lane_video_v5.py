import os
import cv2
import numpy as np
import argparse


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def roi_mask(shape, top_y_ratio=0.62):
    """
    ROI를 트라페조이드 형태로 생성
    """
    h, w = shape[:2]
    top_y = int(h * top_y_ratio)

    vertices = np.array([[
        (int(w * 0.10), h - 1),
        (int(w * 0.45), top_y),
        (int(w * 0.55), top_y),
        (int(w * 0.95), h - 1),
    ]], dtype=np.int32)

    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, vertices, 255)
    return mask


def apply_roi(img, mask):
    if len(img.shape) == 2:
        return cv2.bitwise_and(img, img, mask=mask)
    return cv2.bitwise_and(img, img, mask=mask)


def color_lane_mask(bgr):
    """
    HLS 기반 흰색/노란색 마스크 (레퍼런스 쪽이 이 방식 많이 씀)
    """
    hls = cv2.cvtColor(bgr, cv2.COLOR_BGR2HLS)

    # 노란색(대략): H 15~35, L 제한, S 높음
    lower_y = np.array([15, 30, 115], dtype=np.uint8)
    upper_y = np.array([35, 255, 255], dtype=np.uint8)
    mask_y = cv2.inRange(hls, lower_y, upper_y)

    # 흰색: L(밝기) 높게
    # 실전에서 흰 차선이 안 잡히면 L 하한을 180~200 사이로 낮춰보면 됨
    lower_w = np.array([0, 190, 0], dtype=np.uint8)
    upper_w = np.array([180, 255, 255], dtype=np.uint8)
    mask_w = cv2.inRange(hls, lower_w, upper_w)

    mask = cv2.bitwise_or(mask_y, mask_w)

    # 노이즈 줄이기 (closing)
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
    return mask, mask_y, mask_w


def auto_canny_threshold(gray, valid_mask=None):
    """
    ROI/마스크 영역 안에서 median 기반으로 Canny threshold 자동 설정
    """
    if valid_mask is not None:
        pixels = gray[valid_mask > 0]
        pixels = pixels[pixels > 0]
        if pixels.size < 50:
            return 60, 180
        v = np.median(pixels)
    else:
        v = np.median(gray)

    sigma = 0.33
    lower = int(max(0, (1.0 - sigma) * v))
    upper = int(min(255, (1.0 + sigma) * v))
    lower = max(lower, 30)
    upper = max(upper, 80)
    return lower, upper


def hough_lines(edges):
    """
    확률적 허프 변환으로 라인 세그먼트 검출
    """
    # challenge에서 끊긴 라인이 많아서 maxLineGap은 좀 크게
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180,
        threshold=20,
        minLineLength=20,
        maxLineGap=220
    )
    return lines


def weighted_average_line(lines, img_shape, side, min_abs_slope=0.45):
    """
    slope/intercept를 길이로 가중평균해서 대표 라인 1개로 만들기
    side: 'left' or 'right'
    """
    if lines is None:
        return None

    h, w = img_shape[:2]
    items = []

    for l in lines:
        x1, y1, x2, y2 = l[0]
        if x2 == x1:
            continue
        slope = (y2 - y1) / (x2 - x1)
        if abs(slope) < min_abs_slope:
            continue

        # left: slope 음수, right: slope 양수
        if side == "left" and slope >= 0:
            continue
        if side == "right" and slope <= 0:
            continue

        intercept = y1 - slope * x1
        length = np.hypot(x2 - x1, y2 - y1)
        items.append((slope, intercept, length))

    if not items:
        return None

    slopes = np.array([i[0] for i in items], dtype=np.float32)
    intercepts = np.array([i[1] for i in items], dtype=np.float32)
    lengths = np.array([i[2] for i in items], dtype=np.float32)
    wsum = np.sum(lengths) + 1e-6

    m = float(np.sum(slopes * lengths) / wsum)
    b = float(np.sum(intercepts * lengths) / wsum)

    # 라인 endpoint 계산 (y는 아래~위)
    y1 = h - 1
    y2 = int(h * 0.62)

    x1 = int((y1 - b) / (m + 1e-6))
    x2 = int((y2 - b) / (m + 1e-6))

    return (x1, y1, x2, y2, m, b)


def sanity_check_pair(left_line, right_line, img_shape):
    """
    좌/우 라인이 둘 다 있을 때 말이 되는 쌍인지 검사 (오탐 방지)
    """
    if left_line is None or right_line is None:
        return True

    h, w = img_shape[:2]
    lx1, ly1, lx2, ly2, lm, lb = left_line
    rx1, ry1, rx2, ry2, rm, rb = right_line

    # 바닥(y=h)에서 두 라인 간격(차선폭)이 너무 작거나 너무 크면 버림
    lane_width = abs(rx1 - lx1)
    if lane_width < 0.25 * w or lane_width > 0.95 * w:
        return False

    # 위쪽(y=0.62h)에서도 어느 정도 벌어져 있어야 함
    lane_width_top = abs(rx2 - lx2)
    if lane_width_top < 0.10 * w:
        return False

    return True


class LaneSmoother:
    """
    프레임 간 EMA 스무딩 (m,b) 안정화
    """
    def __init__(self, alpha=0.2, max_missing=10):
        self.alpha = alpha
        self.max_missing = max_missing
        self.left_mb = None
        self.right_mb = None
        self.left_missing = 0
        self.right_missing = 0

    def _ema(self, old, new):
        if old is None:
            return new
        return (self.alpha * new[0] + (1 - self.alpha) * old[0],
                self.alpha * new[1] + (1 - self.alpha) * old[1])

    def update(self, left_line, right_line):
        # left
        if left_line is not None:
            _, _, _, _, m, b = left_line
            self.left_mb = self._ema(self.left_mb, (m, b))
            self.left_missing = 0
        else:
            self.left_missing += 1
            if self.left_missing > self.max_missing:
                self.left_mb = None

        # right
        if right_line is not None:
            _, _, _, _, m, b = right_line
            self.right_mb = self._ema(self.right_mb, (m, b))
            self.right_missing = 0
        else:
            self.right_missing += 1
            if self.right_missing > self.max_missing:
                self.right_mb = None

    def to_line(self, img_shape):
        h, w = img_shape[:2]
        y1 = h - 1
        y2 = int(h * 0.62)

        left = None
        if self.left_mb is not None:
            m, b = self.left_mb
            x1 = int((y1 - b) / (m + 1e-6))
            x2 = int((y2 - b) / (m + 1e-6))
            left = (x1, y1, x2, y2)

        right = None
        if self.right_mb is not None:
            m, b = self.right_mb
            x1 = int((y1 - b) / (m + 1e-6))
            x2 = int((y2 - b) / (m + 1e-6))
            right = (x1, y1, x2, y2)

        return left, right


def draw_overlay(frame, left_xyxy, right_xyxy, fill=True):
    overlay = np.zeros_like(frame)

    if left_xyxy is not None and right_xyxy is not None and fill:
        lx1, ly1, lx2, ly2 = left_xyxy
        rx1, ry1, rx2, ry2 = right_xyxy
        pts = np.array([[
            (lx1, ly1),
            (lx2, ly2),
            (rx2, ry2),
            (rx1, ry1),
        ]], dtype=np.int32)
        cv2.fillPoly(overlay, pts, (0, 255, 0))

    # 라인도 그리기
    if left_xyxy is not None:
        cv2.line(overlay, (left_xyxy[0], left_xyxy[1]), (left_xyxy[2], left_xyxy[3]), (0, 255, 0), 10)
    if right_xyxy is not None:
        cv2.line(overlay, (right_xyxy[0], right_xyxy[1]), (right_xyxy[2], right_xyxy[3]), (0, 255, 0), 10)

    out = cv2.addWeighted(frame, 1.0, overlay, 0.35, 0)
    return out


def process_frame(frame, roi_m, smoother, debug=False):
    h, w = frame.shape[:2]

    # 1) ROI
    roi_frame = apply_roi(frame, roi_m)

    # 2) 색 마스크 (흰/노랑)
    mask_all, mask_y, mask_w = color_lane_mask(roi_frame)

    # 3) 마스크를 frame에 적용 후 gray
    masked = cv2.bitwise_and(roi_frame, roi_frame, mask=mask_all)
    gray = cv2.cvtColor(masked, cv2.COLOR_BGR2GRAY)

    # 4) Blur + Canny
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    low, high = auto_canny_threshold(blur, valid_mask=mask_all)
    edges = cv2.Canny(blur, low, high)

    # 5) edges에도 ROI 적용(한번 더)
    edges_roi = apply_roi(edges, roi_m)

    # 6) Hough
    lines = hough_lines(edges_roi)
    left = weighted_average_line(lines, frame.shape, "left")
    right = weighted_average_line(lines, frame.shape, "right")

    # 7) sanity check
    if not sanity_check_pair(left, right, frame.shape):
        # 둘 중 이상한 쪽이 섞였을 확률 큼 → 이번 프레임은 갱신 보수적으로
        # 그냥 둘 다 None 처리해서 스무딩이 이전값 유지하도록
        left, right = None, None

    # 8) temporal smoothing 업데이트
    smoother.update(left, right)
    left_xyxy, right_xyxy = smoother.to_line(frame.shape)

    # 9) overlay
    out = draw_overlay(frame, left_xyxy, right_xyxy, fill=True)

    dbg = {}
    if debug:
        dbg = {
            "mask_all": mask_all,
            "mask_y": mask_y,
            "mask_w": mask_w,
            "edges": edges_roi,
            "low_high": (low, high),
        }
    return out, dbg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="input mp4 path")
    ap.add_argument("--out", required=True, help="output mp4 path")
    ap.add_argument("--debug", action="store_true", help="save debug images")
    ap.add_argument("--debug_every", type=int, default=60, help="save debug every N frames")
    args = ap.parse_args()

    src = args.source
    out_path = args.out

    ensure_dir(os.path.dirname(out_path) or ".")

    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError(f"VideoCapture open 실패: {src}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if fps <= 1:
        fps = 30.0

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (w, h))
    if not writer.isOpened():
        raise RuntimeError("VideoWriter open 실패 (코덱/경로 확인)")

    roi_m = roi_mask((h, w, 3), top_y_ratio=0.62)
    smoother = LaneSmoother(alpha=0.22, max_missing=12)

    frame_idx = 0
    debug_dir = os.path.join(os.path.dirname(out_path) or ".", "debug_v5")
    if args.debug:
        ensure_dir(debug_dir)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        out, dbg = process_frame(frame, roi_m, smoother, debug=args.debug)
        writer.write(out)

        if args.debug and (frame_idx % args.debug_every == 0):
            cv2.imwrite(os.path.join(debug_dir, f"frame_{frame_idx:05d}_mask.png"), dbg["mask_all"])
            cv2.imwrite(os.path.join(debug_dir, f"frame_{frame_idx:05d}_edges.png"), dbg["edges"])
            cv2.imwrite(os.path.join(debug_dir, f"frame_{frame_idx:05d}_out.png"), out)
            # threshold 로그 찍고 싶으면:
            # print(frame_idx, "canny", dbg["low_high"])

        frame_idx += 1

    cap.release()
    writer.release()

    print(f"saved: {out_path}")
    if args.debug:
        print(f"debug saved to: {debug_dir}")


if __name__ == "__main__":
    main()
