import os
import argparse
import cv2
import numpy as np

def color_mask_white_yellow(bgr):
    hls = cv2.cvtColor(bgr, cv2.COLOR_BGR2HLS)

    # yellow
    lower_y = np.array([15, 30, 80], dtype=np.uint8)
    upper_y = np.array([35, 204, 255], dtype=np.uint8)
    mask_y = cv2.inRange(hls, lower_y, upper_y)

    # white
    lower_w = np.array([0, 200, 0], dtype=np.uint8)
    upper_w = np.array([180, 255, 80], dtype=np.uint8)
    mask_w = cv2.inRange(hls, lower_w, upper_w)

    mask = cv2.bitwise_or(mask_y, mask_w)

    # ✅ 노이즈 제거(모폴로지)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=1)
    return mask

def make_roi_mask(h, w):
    poly = np.array([[
        (int(0.10*w), h),
        (int(0.45*w), int(0.60*h)),
        (int(0.55*w), int(0.60*h)),
        (int(0.90*w), h),
    ]], dtype=np.int32)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, poly, 255)
    return mask

def hough_lines(roi_edges):
    return cv2.HoughLinesP(
        roi_edges, 1, np.pi/180,
        threshold=45, minLineLength=45, maxLineGap=170
    )

def robust_weighted_fit(segments, slope_thresh=0.5):
    """
    segments: list of (x1,y1,x2,y2)
    return: (slope, intercept) using length-weighted average + outlier reject
    """
    if not segments:
        return None

    vals = []
    for x1, y1, x2, y2 in segments:
        dx = (x2 - x1)
        dy = (y2 - y1)
        if dx == 0:
            continue
        slope = dy / dx
        if abs(slope) < slope_thresh:
            continue
        intercept = y1 - slope * x1
        length = (dx*dx + dy*dy) ** 0.5
        vals.append((slope, intercept, length))

    if not vals:
        return None

    slopes = np.array([v[0] for v in vals], dtype=np.float32)
    inters = np.array([v[1] for v in vals], dtype=np.float32)
    lens   = np.array([v[2] for v in vals], dtype=np.float32)

    # ✅ slope outlier 제거: median 기준으로 너무 먼 건 버림
    med = np.median(slopes)
    keep = np.abs(slopes - med) < max(0.35 * abs(med), 0.25)
    slopes, inters, lens = slopes[keep], inters[keep], lens[keep]
    if len(slopes) == 0:
        return None

    w = lens / (lens.sum() + 1e-6)
    slope = (slopes * w).sum()
    intercept = (inters * w).sum()
    return float(slope), float(intercept)

def line_from_params(h, w, params, y2_ratio=0.60):
    if params is None:
        return None
    slope, intercept = params
    y1 = h
    y2 = int(h * y2_ratio)
    x1 = int((y1 - intercept) / slope)
    x2 = int((y2 - intercept) / slope)
    x1 = max(0, min(w-1, x1))
    x2 = max(0, min(w-1, x2))
    return np.array([x1, y1, x2, y2], dtype=np.float32)

def ema(prev_line, new_line, alpha=0.15):
    if new_line is None:
        return prev_line
    if prev_line is None:
        return new_line
    return (1 - alpha) * prev_line + alpha * new_line

def draw_lane_overlay(frame, left_line, right_line, fill=True):
    overlay = frame.copy()

    def draw_line(line):
        if line is None:
            return
        x1, y1, x2, y2 = line.astype(int)
        cv2.line(overlay, (x1, y1), (x2, y2), (0, 255, 0), 7)

    draw_line(left_line)
    draw_line(right_line)

    if fill and (left_line is not None) and (right_line is not None):
        lx1, ly1, lx2, ly2 = left_line.astype(int)
        rx1, ry1, rx2, ry2 = right_line.astype(int)
        pts = np.array([[
            (lx1, ly1),
            (lx2, ly2),
            (rx2, ry2),
            (rx1, ry1),
        ]], dtype=np.int32)
        cv2.fillPoly(overlay, pts, (0, 255, 0))

    return cv2.addWeighted(frame, 0.80, overlay, 0.40, 0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="0(웹캠) 또는 video 파일 경로")
    ap.add_argument("--out", default="output/out_v4.mp4")
    ap.add_argument("--w", type=int, default=640)
    ap.add_argument("--h", type=int, default=360)
    ap.add_argument("--alpha", type=float, default=0.15)
    ap.add_argument("--no_fill", action="store_true")
    args = ap.parse_args()

    src = int(args.source) if str(args.source).isdigit() else args.source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError("VideoCapture open 실패: source 확인")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 1:
        fps = 30

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    writer = cv2.VideoWriter(
        args.out,
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (args.w, args.h)
    )

    roi_mask = make_roi_mask(args.h, args.w)

    prev_left = None
    prev_right = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.resize(frame, (args.w, args.h))

        mask = color_mask_white_yellow(frame)
        masked = cv2.bitwise_and(frame, frame, mask=mask)

        gray = cv2.cvtColor(masked, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blur, 50, 150)

        roi_edges = cv2.bitwise_and(edges, roi_mask)

        lines = hough_lines(roi_edges)

        left_segs, right_segs = [], []
        if lines is not None:
            for x1, y1, x2, y2 in lines.reshape(-1, 4):
                if x2 == x1:
                    continue
                slope = (y2 - y1) / (x2 - x1)
                if slope < 0:
                    left_segs.append((x1, y1, x2, y2))
                else:
                    right_segs.append((x1, y1, x2, y2))

        left_params = robust_weighted_fit(left_segs)
        right_params = robust_weighted_fit(right_segs)

        left_line = line_from_params(args.h, args.w, left_params)
        right_line = line_from_params(args.h, args.w, right_params)

        # ✅ lane width sanity check: 너무 말도 안 되면 이번 프레임 라인 버리고 이전값 유지
        if left_line is not None and right_line is not None:
            lx = left_line[0]
            rx = right_line[0]
            width = rx - lx
            if not (0.25 * args.w < width < 0.95 * args.w):
                left_line = None
                right_line = None

        prev_left = ema(prev_left, left_line, alpha=args.alpha)
        prev_right = ema(prev_right, right_line, alpha=args.alpha)

        out = draw_lane_overlay(frame, prev_left, prev_right, fill=not args.no_fill)
        writer.write(out)

    cap.release()
    writer.release()
    print("saved:", args.out)

if __name__ == "__main__":
    main()
