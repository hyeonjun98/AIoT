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
    raise RuntimeError(f"다운로드 실패. 인터넷/URL 확인 필요. 마지막 에러: {last_err}")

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
    return cv2.bitwise_and(edge_img, mask), poly

def hough_lines(roi_edges):
    return cv2.HoughLinesP(
        roi_edges, 1, np.pi/180,
        threshold=50,
        minLineLength=50,
        maxLineGap=150
    )

def average_lane_lines(frame, lines, slope_thresh=0.5):
    """허프 선들을 좌/우로 나눠 평균내서 2개 라인으로 안정화."""
    if lines is None:
        return None

    h, w = frame.shape[:2]
    left, right = [], []

    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        if x2 == x1:
            continue
        slope = (y2 - y1) / (x2 - x1)
        if abs(slope) < slope_thresh:  # 거의 수평 잡선 제거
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

    # 1) 라인 그리기
    for line in [left, right]:
        if line is None:
            continue
        x1, y1, x2, y2 = line
        cv2.line(overlay, (x1, y1), (x2, y2), (0, 255, 0), 7)

    # 2) 영역 채우기(왼쪽/오른쪽 둘 다 잡혔을 때)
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
    ap.add_argument("--img", default="", help="내 이미지 경로(있으면 이걸 우선 사용)")
    ap.add_argument("--w", type=int, default=960)
    ap.add_argument("--h", type=int, default=540)
    ap.add_argument("--out", default="output/out_v2.png")
    args = ap.parse_args()

    data_dir = Path("data")
    out_dir = Path("output")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 입력 이미지 준비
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

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)

    roi_edges, roi_poly = region_of_interest(edges)
    lines = hough_lines(roi_edges)
    lane_lines = average_lane_lines(image, lines)

    result = draw_lane_overlay(image, lane_lines, fill=True)

    # 저장(중간 결과도 같이)
    cv2.imwrite(args.out, result)
    cv2.imwrite((out_dir / "edges_v2.png").as_posix(), edges)
    cv2.imwrite((out_dir / "roi_v2.png").as_posix(), roi_edges)
    print("saved:", args.out, " + edges_v2.png, roi_v2.png")

    if os.environ.get("DISPLAY"):
        cv2.imshow("result_v2", result)
        cv2.imshow("roi_edges_v2", roi_edges)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
