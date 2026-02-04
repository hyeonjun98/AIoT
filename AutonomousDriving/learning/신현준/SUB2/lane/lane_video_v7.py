import os
import argparse
import numpy as np
import cv2

# -----------------------------
# Optional MiDaS (Monocular Depth)
# -----------------------------
HAS_TORCH = True
try:
    import torch
    import torch.nn.functional as F
except Exception:
    HAS_TORCH = False


def make_roi_mask(h, w, top_y_ratio=0.62, top_half_width_ratio=0.10, bottom_margin_ratio=0.02):
    """
    Trapezoid ROI similar to lane detection standard:
    bottom: almost full width, top: narrow around center
    """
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
    """
    White + Yellow mask in HLS
    (Jetson/OpenCV friendly)
    """
    hls = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HLS)
    H, L, S = cv2.split(hls)

    # White: high L, low-ish S
    white = (L >= 175) & (S <= 200)

    # Yellow: H in [15, 40], decent S and L
    yellow = (H >= 15) & (H <= 40) & (S >= 80) & (L >= 120)

    mask = (white | yellow).astype(np.uint8) * 255
    return mask


class MiDaSDepth:
    def __init__(self, device="cuda"):
        self.ok = False
        if not HAS_TORCH:
            return
        self.device = device if (device == "cuda" and torch.cuda.is_available()) else "cpu"
        try:
            # downloads on first run (needs internet)
            self.midas = torch.hub.load("intel-isl/MiDaS", "MiDaS_small")
            self.midas.to(self.device).eval()

            transforms = torch.hub.load("intel-isl/MiDaS", "transforms")
            self.transform = transforms.small_transform
            self.ok = True
        except Exception as e:
            print("[WARN] MiDaS load failed:", e)
            self.ok = False

    def infer_norm(self, frame_bgr):
        """
        Returns normalized inverse-depth map in [0,1], shape (H,W).
        (MiDaS output is relative, not metric)
        """
        img_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        input_batch = self.transform(img_rgb).to(self.device)

        with torch.no_grad():
            prediction = self.midas(input_batch)
            prediction = F.interpolate(
                prediction.unsqueeze(1),
                size=img_rgb.shape[:2],
                mode="bicubic",
                align_corners=False
            ).squeeze(1).squeeze(0)

        depth = prediction.detach().cpu().numpy()
        dmin, dmax = float(depth.min()), float(depth.max())
        depth_norm = (depth - dmin) / (dmax - dmin + 1e-6)
        return depth_norm


def hough_lane_lines(edges, roi_mask,
                     rho=1, theta=np.pi/180, threshold=25,
                     min_line_len=30, max_line_gap=180):
    masked_edges = cv2.bitwise_and(edges, edges, mask=roi_mask)
    lines = cv2.HoughLinesP(masked_edges, rho, theta, threshold,
                            minLineLength=min_line_len, maxLineGap=max_line_gap)
    return lines


def fit_lane(lines, h, w, side="left"):
    """
    Fit single line from segments using slope/intercept averaging.
    side='left' expects negative slope, side='right' expects positive slope
    """
    if lines is None:
        return None

    slopes = []
    intercepts = []
    weights = []

    for l in lines:
        x1, y1, x2, y2 = l[0]
        if x2 == x1:
            continue
        m = (y2 - y1) / (x2 - x1)
        if abs(m) < 0.4:  # ignore near-horizontal
            continue

        # side filtering
        if side == "left" and m >= 0:
            continue
        if side == "right" and m <= 0:
            continue

        # also filter by position (helps avoid wrong picks)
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

    if len(slopes) == 0:
        return None

    m = np.average(slopes, weights=weights)
    b = np.average(intercepts, weights=weights)

    # Define line endpoints
    y1 = h - 1
    y2 = int(h * 0.62)

    x1 = int((y1 - b) / (m + 1e-6))
    x2 = int((y2 - b) / (m + 1e-6))

    # clamp
    x1 = max(-w, min(2*w, x1))
    x2 = max(-w, min(2*w, x2))

    return (x1, y1, x2, y2), (m, b)


def ema(prev, new, alpha=0.25):
    if prev is None:
        return new
    return alpha * new + (1 - alpha) * prev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="input video path")
    ap.add_argument("--out", required=True, help="output video path (.mp4)")
    ap.add_argument("--use_depth", type=int, default=1, help="1: use MiDaS depth if available")
    ap.add_argument("--depth_thr", type=float, default=0.35, help="depth norm threshold (inverse-depth): keep > thr in ROI")
    ap.add_argument("--stride", type=int, default=3, help="run depth every N frames (speed)")
    ap.add_argument("--debug", type=int, default=0, help="1: save debug videos (mask/edges/depth)")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.source)
    if not cap.isOpened():
        raise RuntimeError(f"VideoCapture open 실패: {args.source}")

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30.0

    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(args.out, fourcc, fps, (w, h))

    # Debug outputs
    if args.debug:
        debug_mask = cv2.VideoWriter(args.out.replace(".mp4", "_mask.mp4"), fourcc, fps, (w, h))
        debug_edges = cv2.VideoWriter(args.out.replace(".mp4", "_edges.mp4"), fourcc, fps, (w, h))
        debug_depth = cv2.VideoWriter(args.out.replace(".mp4", "_depth.mp4"), fourcc, fps, (w, h))

    roi_mask, roi_pts = make_roi_mask(h, w)

    depth_model = None
    use_depth = bool(args.use_depth)
    if use_depth:
        depth_model = MiDaSDepth(device="cuda")
        if not depth_model.ok:
            print("[WARN] depth 사용 요청했는데 MiDaS 준비 실패 -> depth 없이 진행")
            use_depth = False
    else:
        use_depth = False

    prev_left = None   # (m,b)
    prev_right = None  # (m,b)

    depth_cache = None
    frame_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        # 1) ROI + Color mask
        lane_color = color_lane_mask_bgr(frame)
        combined_mask = cv2.bitwise_and(lane_color, roi_mask)

        # 2) Optional Depth mask (Road-ish)
        if use_depth:
            if (frame_idx % max(1, args.stride)) == 0 or depth_cache is None:
                depth_norm = depth_model.infer_norm(frame)
                depth_cache = depth_norm
            else:
                depth_norm = depth_cache

            # inverse-depth: closer = larger
            depth_keep = (depth_norm > args.depth_thr).astype(np.uint8) * 255

            # apply ROI again
            depth_keep = cv2.bitwise_and(depth_keep, roi_mask)

            # combine: color & depth
            combined_mask = cv2.bitwise_and(combined_mask, depth_keep)

            if args.debug:
                # depth visualize
                depth_vis = (depth_norm * 255).astype(np.uint8)
                depth_vis = cv2.applyColorMap(depth_vis, cv2.COLORMAP_PLASMA)
                debug_depth.write(depth_vis)

        # 3) Edges on masked gray
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        masked_gray = cv2.bitwise_and(gray, gray, mask=combined_mask)
        edges = cv2.Canny(masked_gray, 60, 160)

        # 4) Hough + fit
        lines = hough_lane_lines(edges, roi_mask)

        left_fit = fit_lane(lines, h, w, side="left")
        right_fit = fit_lane(lines, h, w, side="right")

        if left_fit is not None:
            _, (m, b) = left_fit
            prev_left = (ema(prev_left[0], m) if prev_left else m,
                         ema(prev_left[1], b) if prev_left else b)
        if right_fit is not None:
            _, (m, b) = right_fit
            prev_right = (ema(prev_right[0], m) if prev_right else m,
                          ema(prev_right[1], b) if prev_right else b)

        # 5) render overlay
        overlay = np.zeros_like(frame)

        def line_from_mb(mb):
            if mb is None:
                return None
            m, b = mb
            y1 = h - 1
            y2 = int(h * 0.62)
            x1 = int((y1 - b) / (m + 1e-6))
            x2 = int((y2 - b) / (m + 1e-6))
            return (x1, y1, x2, y2)

        L = line_from_mb(prev_left)
        R = line_from_mb(prev_right)

        if L is not None:
            cv2.line(overlay, (L[0], L[1]), (L[2], L[3]), (0, 255, 255), 10)  # yellow-ish
        if R is not None:
            cv2.line(overlay, (R[0], R[1]), (R[2], R[3]), (255, 255, 255), 10)  # white-ish

        if L is not None and R is not None:
            poly = np.array([[
                (L[0], L[1]),
                (L[2], L[3]),
                (R[2], R[3]),
                (R[0], R[1]),
            ]], dtype=np.int32)
            cv2.fillPoly(overlay, poly, (0, 200, 0))

        out_frame = cv2.addWeighted(frame, 1.0, overlay, 0.35, 0)
        out.write(out_frame)

        if args.debug:
            mask_vis = cv2.cvtColor(combined_mask, cv2.COLOR_GRAY2BGR)
            edge_vis = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
            debug_mask.write(mask_vis)
            debug_edges.write(edge_vis)

        frame_idx += 1

    cap.release()
    out.release()
    if args.debug:
        debug_mask.release()
        debug_edges.release()
        debug_depth.release()

    print(f"saved: {args.out}")
    if args.debug:
        print("saved debug:", args.out.replace(".mp4", "_mask.mp4"),
              args.out.replace(".mp4", "_edges.mp4"),
              args.out.replace(".mp4", "_depth.mp4"))


if __name__ == "__main__":
    main()
