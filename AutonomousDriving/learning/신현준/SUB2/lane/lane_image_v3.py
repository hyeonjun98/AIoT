import os
import argparse
from pathlib import Path
import urllib.request

import cv2
import numpy as np

SAMPLES = {
    "white": [
        "https://raw.githubusercontent.com/udacity/CarND-LaneLines-P1/master/test_images/solidWhiteRight.jpg",
        "https://github.com/udacity/CarND-LaneLines-P1/raw/master/test_images/solidWhiteRight.jpg",
    ],
    "yellow": [
        "https://raw.githubusercontent.com/udacity/CarND-LaneLines-P1/master/test_images/solidYellowLeft.jpg",
        "https://github.com/udacity/CarND-LaneLines-P1/raw/master/test_images/solidYellowLeft.jpg",
    ],
}

def download_first_working(urls, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    last_err = None
    for url in urls:
        try:
            print(f"downloading: {url}")
            urllib.request.urlretrieve(url, dst.as_posix())
            if dst.exists() and dst.stat().st_size > 0:
                print("downloaded ->", dst)
                return
        except Exception as e:
            last_err = e
    raise RuntimeError(f"다운로드 실패. 마지막 에러: {last_err}")

def color_mask_white_yellow(bgr):
    """
    HLS 기반 흰색/노란색 마스크.
    조명에 따라 임계값 튜닝하면 성능 확 올라감.
    """
    hls = cv2.cvtColor(bgr, cv2.COLOR_BGR2HLS)

    # yellow
    lower_y = np.array([15, 30, 80], dtype=np.uint8)
    upper_y = np.array([35, 204, 255], dtype=np.uint8)
    mask_y = cv2.inRange(hls, lower_y, upper_y)

    # white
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
        return (x1, y1, x2, y2)

    return make_line(left), make_line(right)

def draw_lane_overlay(frame, lane_lines, fill=True):
    overlay = frame.copy()
    if lane_lines is None:
        return frame

    left, right = lane_lines

    for line in [left, right]:
        if line is None:
            continue
        x1, y1, x2, y2 = line
        cv2.line(overlay, (x1, y1), (x2, y2), (0, 255, 0), 7)

    if fill and (left is not None) and (right is not None):
        lx1, ly1, lx2, ly2 = left
        rx1, ry1, rx2, ry2 = right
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
    ap.add_argument("--sample", choices=["white", "yellow"], default="white")
    ap.add_argument("--img", default="")
    ap.add_argument("--w", type=int, default=960)
    ap.add_argument("--h", type=int, default=540)
    ap.add_argument("--out", default="output/out_v3.png")
    args = ap.parse_args()

    data_dir = Path("data")
    out_dir = Path("output")
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.img:
        img_path = Path(args.img)
    else:
        img_path = data_dir / f"{args.sample}.jpg"
        if not img_path.exists():
            download_first_working(SAMPLES[args.sample], img_path)

    image = cv2.imread(img_path.as_posix())
    if image is None:
        raise FileNotFoundError(f"이미지 로드 실패: {img_path}")
    image = cv2.resize(image, (args.w, args.h))

    # ✅ 색상 마스크로 차선 후보만 남기기
    mask = color_mask_white_yellow(image)
    masked = cv2.bitwise_and(image, image, mask=mask)

    # 마스크된 영상으로 엣지 추출
    gray = cv2.cvtColor(masked, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)

    roi_edges = region_of_interest(edges)
    lines = hough_lines(roi_edges)
    lane_lines = average_lane_lines(image, lines)

    result = draw_lane_overlay(image, lane_lines, fill=True)

    # 저장(중간 결과)
    cv2.imwrite(args.out, result)
    cv2.imwrite((out_dir / "mask_v3.png").as_posix(), mask)
    cv2.imwrite((out_dir / "masked_v3.png").as_posix(), masked)
    cv2.imwrite((out_dir / "edges_v3.png").as_posix(), edges)
    cv2.imwrite((out_dir / "roi_v3.png").as_posix(), roi_edges)
    print("saved:", args.out, "+ mask_v3.png, masked_v3.png, edges_v3.png, roi_v3.png")

    if os.environ.get("DISPLAY"):
        cv2.imshow("result_v3", result)
        cv2.imshow("mask_v3", mask)
        cv2.imshow("roi_v3", roi_edges)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
