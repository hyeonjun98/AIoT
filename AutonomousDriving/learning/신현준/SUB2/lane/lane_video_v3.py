import os
import argparse
import cv2
import numpy as np

def color_mask_white_yellow(bgr):
    hls = cv2.cvtColor(bgr, cv2.COLOR_BGR2HLS)

    lower_y = np.array([15, 30, 80], dtype=np.uint8)
    upper_y = np.array([35, 204, 255], dtype=np.uint8)
    mask_y = cv2.inRange(hls, lower_y, upper_y)

    lower_w = np.array([0, 200, 0], dtype=np.uint8)
    upper_w = np.array([180, 255, 80], dtype=np.uint8)
    mask_w = cv2.inRange(hls, lower_w, upper_w)

    return cv2.bitwise_or(mask_y, mask_w)

def region_of_interest(edge_img):
    h, w = edge_img.shape[:2]
    poly = np.array([[
        (int(0.10*w), h),
        (int(0.45*w), int(0.60*h)),
        (int(0.55*w), int(0.60*h)),
        (int(0.90*w), h),
    ]], dtype=np.int32)

    mask = np.zeros_like(edge_img)
    cv2.fillPoly(mask, poly, 255)
    return cv2.bitwise_and(edge_img, mask)

def hough_lines(roi_edges):
    return cv2.HoughLinesP(
        roi_edges, 1, np.pi/180,
        threshold=50, minLineLength=50, maxLineGap=150
    )

def average_lane_lines(frame, lines, slope_thresh=0.5):
    if lines is None:
        return None

    h, w = frame.shape[:2]
    left, right = [], []

    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        if x2 == x1:
            continue
        slope = (y2 - y1) / (x2 - x1)
        if abs(slope) < slope_thresh:
            continue
        intercept = y1 - slope * x1
        (left if slope < 0 else right).append((slope, intercept))

    def make_line(params):
        if not params:
            return None
        slope, intercept = np.mean(params, axis=0)
        y1 = h
        y2 = int(h * 0.60)
        x1 = int((y1 - intercept) / slope)
        x2 = int((y2 - intercept) / slope)
        return np.array([x1, y1, x2, y2], dtype=np.float32)

    return make_line(left), make_line(right)

def ema_smooth(prev_line, new_line, alpha=0.2):
    """
    prev_line/new_line: np.array([x1,y1,x2,y2]) or None
    alpha 낮을수록 더 부드러움(느리게 반응)
    """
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

    return cv2.addWeighted(frame, 0.8, overlay, 0.4, 0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="0(웹캠) 또는 video 파일 경로")
    ap.add_argument("--out", default="output/out_video_v3.mp4")
    ap.add_argument("--w", type=int, default=640)
    ap.add_argument("--h", type=int, default=360)
    ap.add_argument("--alpha", type=float, default=0.2, help="EMA 스무딩 alpha(0.05~0.3 추천)")
    ap.add_argument("--no_fill", action="store_true", help="영역 채움 끄기")
    args = ap.parse_args()

    src = int(args.source) if str(args.source).isdigit() else args.source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError("VideoCapture open 실패: source 확인")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 1:
        fps = 30

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(args.out, fourcc, fps, (args.w, args.h))

    show = bool(os.environ.get("DISPLAY"))

    prev_left = None
    prev_right = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.resize(frame, (args.w, args.h))

        # Step3: 색상 필터
        mask = color_mask_white_yellow(frame)
        masked = cv2.bitwise_and(frame, frame, mask=mask)

        # Canny
        gray = cv2.cvtColor(masked, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blur, 50, 150)

        # ROI + Hough
        roi_edges = region_of_interest(edges)
        lines = hough_lines(roi_edges)
        lane = average_lane_lines(frame, lines)

        if lane is not None:
            left, right = lane
        else:
            left, right = None, None

        # EMA 스무딩
        prev_left = ema_smooth(prev_left, left, alpha=args.alpha)
        prev_right = ema_smooth(prev_right, right, alpha=args.alpha)

        out = draw_lane_overlay(frame, prev_left, prev_right, fill=not args.no_fill)

        writer.write(out)

        if show:
            cv2.imshow("lane_video_v3", out)
            if (cv2.waitKey(1) & 0xFF) == ord("q"):
                break

    cap.release()
    writer.release()
    if show:
        cv2.destroyAllWindows()

    print("saved:", args.out)

if __name__ == "__main__":
    main()
