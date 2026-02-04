import argparse
import time
import numpy as np
import cv2
from flask import Flask, Response, render_template_string, request

app = Flask(__name__)

# -----------------------
# Lane functions (same idea as your code, realtime-friendly)
# -----------------------
def make_roi_mask(h, w, top_y_ratio=0.62, top_half_width_ratio=0.10, bottom_margin_ratio=0.02):
    top_y = int(h * top_y_ratio)
    bottom_y = h - 1
    cx = w // 2
    top_half = int(w * top_half_width_ratio)
    bottom_margin = int(w * bottom_margin_ratio)

    pts = np.array([[
        (bottom_margin, bottom_y),
        (cx - top_half, top_y),
        (cx + top_half, top_y),
        (w - 1 - bottom_margin, bottom_y),
    ]], dtype=np.int32)

    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, pts, 255)
    return mask, pts

def color_lane_mask_bgr(frame_bgr):
    hls = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HLS)
    H, L, S = cv2.split(hls)

    white = (L >= 175) & (S <= 200)
    yellow = (H >= 15) & (H <= 40) & (S >= 80) & (L >= 120)

    mask = (white | yellow).astype(np.uint8) * 255
    return mask

def hough_lane_lines(edges, roi_mask,
                     rho=1, theta=np.pi/180, threshold=25,
                     min_line_len=30, max_line_gap=180):
    masked_edges = cv2.bitwise_and(edges, edges, mask=roi_mask)
    lines = cv2.HoughLinesP(masked_edges, rho, theta, threshold,
                            minLineLength=min_line_len, maxLineGap=max_line_gap)
    return lines

def fit_lane(lines, h, w, side="left"):
    if lines is None:
        return None

    slopes, intercepts, weights = [], [], []

    for l in lines:
        x1, y1, x2, y2 = l[0]
        if x2 == x1:
            continue
        m = (y2 - y1) / (x2 - x1)
        if abs(m) < 0.4:
            continue

        if side == "left" and m >= 0:
            continue
        if side == "right" and m <= 0:
            continue

        x_mid = (x1 + x2) / 2
        if side == "left" and x_mid > w * 0.65:
            continue
        if side == "right" and x_mid < w * 0.35:
            continue

        b = y1 - m * x1
        length = np.hypot(x2 - x1, y2 - y1)

        slopes.append(m)
        intercepts.append(b)
        weights.append(length)

    if not slopes:
        return None

    m = np.average(slopes, weights=weights)
    b = np.average(intercepts, weights=weights)
    return (m, b)

def ema(prev, new, alpha=0.25):
    if prev is None:
        return new
    return alpha * new + (1 - alpha) * prev

def line_from_mb(mb, h, w, top_y_ratio=0.62):
    if mb is None:
        return None
    m, b = mb
    y1 = h - 1
    y2 = int(h * top_y_ratio)
    x1 = int((y1 - b) / (m + 1e-6))
    x2 = int((y2 - b) / (m + 1e-6))
    x1 = max(-w, min(2*w, x1))
    x2 = max(-w, min(2*w, x2))
    return (x1, y1, x2, y2)

def open_capture(device, width, height, fps, gst):
    if gst:
        pipeline = (
            f"v4l2src device={device} ! "
            f"video/x-raw, width={width}, height={height}, framerate={fps}/1 ! "
            f"videoconvert ! video/x-raw, format=BGR ! appsink drop=1"
        )
        cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
        return cap, pipeline
    else:
        cap = cv2.VideoCapture(device)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        return cap, None

# -----------------------
# Globals for stream
# -----------------------
CAP = None
ROI_MASK = None
W = H = 0
PREV_LEFT = None
PREV_RIGHT = None

ARGS = None

# -----------------------
# Web UI
# -----------------------
HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>Jetson Lane Stream</title>
  <style>
    body { font-family: sans-serif; background:#111; color:#eee; text-align:center; }
    .wrap { margin: 20px auto; width: 90%; max-width: 1100px; }
    img { width: 100%; border: 2px solid #333; border-radius: 8px; }
    .hint { opacity: 0.8; margin-top: 10px; }
    code { background:#222; padding:2px 6px; border-radius:4px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h2>Lane Detection (MJPEG)</h2>
    <img src="/video_feed?debug={{debug}}" />
    <div class="hint">
      debug=1 로 mask/edges 함께 보기: <code>/ ?debug=1</code>
    </div>
  </div>
</body>
</html>
"""

@app.route("/")
def index():
    debug = request.args.get("debug", "0")
    return render_template_string(HTML, debug=debug)

def gen_frames(debug_view=False):
    global CAP, ROI_MASK, PREV_LEFT, PREV_RIGHT, W, H, ARGS

    # FPS estimate
    t0 = time.time()
    frames = 0
    fps_est = 0.0

    while True:
        ok, frame = CAP.read()
        if not ok or frame is None:
            # If webcam hiccup, small sleep and retry
            time.sleep(0.02)
            continue

        # 1) ROI + color mask
        lane_color = color_lane_mask_bgr(frame)
        combined_mask = cv2.bitwise_and(lane_color, ROI_MASK)

        # 2) edges
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        masked_gray = cv2.bitwise_and(gray, gray, mask=combined_mask)
        edges = cv2.Canny(masked_gray, 60, 160)

        # 3) hough + fit
        lines = hough_lane_lines(edges, ROI_MASK,
                                 threshold=ARGS.hough_threshold,
                                 min_line_len=ARGS.min_line_len,
                                 max_line_gap=ARGS.max_line_gap)

        left_mb = fit_lane(lines, H, W, side="left")
        right_mb = fit_lane(lines, H, W, side="right")

        if left_mb is not None:
            PREV_LEFT = (ema(PREV_LEFT[0], left_mb[0], ARGS.ema_alpha) if PREV_LEFT else left_mb[0],
                         ema(PREV_LEFT[1], left_mb[1], ARGS.ema_alpha) if PREV_LEFT else left_mb[1])
        if right_mb is not None:
            PREV_RIGHT = (ema(PREV_RIGHT[0], right_mb[0], ARGS.ema_alpha) if PREV_RIGHT else right_mb[0],
                          ema(PREV_RIGHT[1], right_mb[1], ARGS.ema_alpha) if PREV_RIGHT else right_mb[1])

        # 4) overlay
        overlay = np.zeros_like(frame)

        L = line_from_mb(PREV_LEFT, H, W, top_y_ratio=ARGS.top_y_ratio)
        R = line_from_mb(PREV_RIGHT, H, W, top_y_ratio=ARGS.top_y_ratio)

        if L is not None:
            cv2.line(overlay, (L[0], L[1]), (L[2], L[3]), (0, 255, 255), 10)
        if R is not None:
            cv2.line(overlay, (R[0], R[1]), (R[2], R[3]), (255, 255, 255), 10)

        if L is not None and R is not None:
            poly = np.array([[
                (L[0], L[1]),
                (L[2], L[3]),
                (R[2], R[3]),
                (R[0], R[1]),
            ]], dtype=np.int32)
            cv2.fillPoly(overlay, poly, (0, 200, 0))

        out_frame = cv2.addWeighted(frame, 1.0, overlay, 0.35, 0)

        # FPS overlay
        frames += 1
        dt = time.time() - t0
        if dt >= 1.0:
            fps_est = frames / dt
            frames = 0
            t0 = time.time()
        cv2.putText(out_frame, f"FPS: {fps_est:.1f}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        if debug_view:
            # 작은 패널들 합쳐서 오른쪽 위에 붙이기
            mask_bgr = cv2.cvtColor(combined_mask, cv2.COLOR_GRAY2BGR)
            edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)

            # resize panels
            ph, pw = int(H * 0.25), int(W * 0.25)
            mask_small = cv2.resize(mask_bgr, (pw, ph))
            edges_small = cv2.resize(edges_bgr, (pw, ph))

            # stack vertical and overlay
            panel = np.vstack([mask_small, edges_small])
            y0, x0 = 10, W - pw - 10
            out_frame[y0:y0+panel.shape[0], x0:x0+panel.shape[1]] = panel

        # encode jpg
        ok, buffer = cv2.imencode(".jpg", out_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            continue
        frame_bytes = buffer.tobytes()

        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")

@app.route("/video_feed")
def video_feed():
    debug = request.args.get("debug", "0") == "1"
    return Response(gen_frames(debug_view=debug),
                    mimetype="multipart/x-mixed-replace; boundary=frame")

def main():
    global CAP, ROI_MASK, W, H, ARGS

    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="/dev/video0")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--gst", type=int, default=1)

    # ROI params
    ap.add_argument("--top_y_ratio", type=float, default=0.62)
    ap.add_argument("--top_half_width_ratio", type=float, default=0.10)
    ap.add_argument("--bottom_margin_ratio", type=float, default=0.02)

    # Lane params
    ap.add_argument("--ema_alpha", type=float, default=0.25)
    ap.add_argument("--hough_threshold", type=int, default=25)
    ap.add_argument("--min_line_len", type=int, default=30)
    ap.add_argument("--max_line_gap", type=int, default=180)

    # Web
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5000)

    ARGS = ap.parse_args()

    CAP, pipeline = open_capture(ARGS.device, ARGS.width, ARGS.height, ARGS.fps, ARGS.gst)
    if not CAP.isOpened():
        raise RuntimeError(f"VideoCapture open 실패: {ARGS.device}\n(pipeline={pipeline})")

    ok, frame = CAP.read()
    if not ok or frame is None:
        raise RuntimeError("첫 프레임을 읽지 못했습니다. 웹캠 연결/권한/포맷 확인 필요")

    H, W = frame.shape[:2]
    ROI_MASK, _ = make_roi_mask(H, W,
                                top_y_ratio=ARGS.top_y_ratio,
                                top_half_width_ratio=ARGS.top_half_width_ratio,
                                bottom_margin_ratio=ARGS.bottom_margin_ratio)

    print(f"[OK] camera opened: {ARGS.device} ({W}x{H}) gst={ARGS.gst}")
    print(f"[OK] open http://<JETSON_IP>:{ARGS.port}")

    # threaded=True: multiple clients / reload tolerant
    # use_reloader=False: avoid double-open camera
    app.run(host=ARGS.host, port=ARGS.port, threaded=True, use_reloader=False)

if __name__ == "__main__":
    main()
