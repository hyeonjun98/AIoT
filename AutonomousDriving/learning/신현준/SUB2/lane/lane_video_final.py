import os
import cv2
import numpy as np
import argparse

def roi_mask(img):
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)

    # ROI를 좀 넓게 잡아서 오른쪽 점선까지 포함
    poly = np.array([[
        (int(w*0.05), h),
        (int(w*0.45), int(h*0.62)),
        (int(w*0.55), int(h*0.62)),
        (int(w*0.98), h),
    ]], dtype=np.int32)

    cv2.fillPoly(mask, poly, 255)
    return cv2.bitwise_and(img, img, mask=mask), mask

def color_mask_hls(frame_bgr):
    hls = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HLS)

    # Yellow (대략)
    # H: 15~40, L: 30~, S: 80~
    lower_y = np.array([15,  30,  80], dtype=np.uint8)
    upper_y = np.array([40, 255, 255], dtype=np.uint8)
    mask_y = cv2.inRange(hls, lower_y, upper_y)

    # White: L 높고, S 낮은 영역 (점선/햇빛 변동 대비용)
    # L_min을 너무 높이면 그림자에서 죽어서 180~200 사이 튜닝 권장
    lower_w = np.array([0,  190,   0], dtype=np.uint8)
    upper_w = np.array([179, 255,  80], dtype=np.uint8)
    mask_w = cv2.inRange(hls, lower_w, upper_w)

    mask = cv2.bitwise_or(mask_y, mask_w)

    # 점선 보강: close + dilate
    kernel = np.ones((5,5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
    mask = cv2.dilate(mask, kernel, iterations=1)
    return mask, mask_y, mask_w

def canny_edges(frame_bgr, mask):
    masked = cv2.bitwise_and(frame_bgr, frame_bgr, mask=mask)
    gray = cv2.cvtColor(masked, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5,5), 0)
    edges = cv2.Canny(blur, 50, 150)
    return edges, masked

def hough_lines(edges):
    # 점선 검출용: minLineLength 짧게, maxLineGap 크게
    return cv2.HoughLinesP(
        edges, rho=1, theta=np.pi/180,
        threshold=25, minLineLength=20, maxLineGap=300
    )

def average_lane(lines, w, h):
    left, right = [], []
    if lines is None:
        return None, None

    for x1,y1,x2,y2 in lines[:,0]:
        if x2 == x1:
            continue
        slope = (y2 - y1) / (x2 - x1)
        if abs(slope) < 0.35:   # 너무 수평은 제거
            continue

        intercept = y1 - slope*x1
        length = np.hypot(x2-x1, y2-y1)

        # 화면 기준: 왼쪽 차선(slope<0), 오른쪽 차선(slope>0)
        if slope < 0 and x1 < w*0.7 and x2 < w*0.7:
            left.append((slope, intercept, length))
        elif slope > 0 and x1 > w*0.3 and x2 > w*0.3:
            right.append((slope, intercept, length))

    def weighted_avg(group):
        if not group:
            return None
        slopes = np.array([g[0] for g in group])
        ints   = np.array([g[1] for g in group])
        lens   = np.array([g[2] for g in group])
        m = np.sum(slopes * lens) / np.sum(lens)
        b = np.sum(ints   * lens) / np.sum(lens)
        return m, b

    return weighted_avg(left), weighted_avg(right)

def line_to_points(line, h, y_top_ratio=0.62):
    if line is None:
        return None
    m, b = line
    y1 = h
    y2 = int(h * y_top_ratio)
    x1 = int((y1 - b) / m)
    x2 = int((y2 - b) / m)
    return (x1,y1,x2,y2)

def draw_lane(frame, left_line, right_line, alpha=0.35):
    overlay = frame.copy()
    h, w = frame.shape[:2]

    lp = line_to_points(left_line, h)
    rp = line_to_points(right_line, h)

    # 라인 그리기
    if lp is not None:
        cv2.line(overlay, (lp[0],lp[1]), (lp[2],lp[3]), (0,255,0), 10)
    if rp is not None:
        cv2.line(overlay, (rp[0],rp[1]), (rp[2],rp[3]), (0,255,0), 10)

    # 영역 채우기(둘 다 있을 때)
    if lp is not None and rp is not None:
        pts = np.array([[(lp[0],lp[1]), (lp[2],lp[3]), (rp[2],rp[3]), (rp[0],rp[1])]], dtype=np.int32)
        cv2.fillPoly(overlay, pts, (0,255,0))

    return cv2.addWeighted(overlay, alpha, frame, 1-alpha, 0)

def ema(prev, cur, k=0.2):
    if cur is None:
        return prev
    if prev is None:
        return cur
    return (prev[0]*(1-k) + cur[0]*k, prev[1]*(1-k) + cur[1]*k)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--debug_dir', default=None)
    ap.add_argument('--save_every', type=int, default=60)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.source)
    if not cap.isOpened():
        raise RuntimeError(f"VideoCapture open 실패: {args.source}")

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(args.out, fourcc, fps, (w, h))
    if not out.isOpened():
        raise RuntimeError("VideoWriter open 실패(코덱/경로 확인)")

    if args.debug_dir:
        os.makedirs(args.debug_dir, exist_ok=True)

    prev_left, prev_right = None, None
    idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        roi_frame, roi = roi_mask(frame)
        mask, mask_y, mask_w = color_mask_hls(roi_frame)
        edges, masked = canny_edges(frame, mask)  # frame에 mask 씌운 결과로 에지

        lines = hough_lines(edges)
        left, right = average_lane(lines, w, h)

        # 스무딩 + 실패 시 이전값 유지
        left = ema(prev_left, left, k=0.25)
        right = ema(prev_right, right, k=0.25)
        prev_left, prev_right = left, right

        result = draw_lane(frame, left, right, alpha=0.35)
        out.write(result)

        if args.debug_dir and (idx % args.save_every == 0):
            cv2.imwrite(os.path.join(args.debug_dir, f'{idx:06d}_mask.png'), mask)
            cv2.imwrite(os.path.join(args.debug_dir, f'{idx:06d}_edges.png'), edges)
            cv2.imwrite(os.path.join(args.debug_dir, f'{idx:06d}_result.png'), result)

        idx += 1

    cap.release()
    out.release()
    print("saved:", args.out)
    if args.debug_dir:
        print("debug saved in:", args.debug_dir)

if __name__ == "__main__":
    main()
