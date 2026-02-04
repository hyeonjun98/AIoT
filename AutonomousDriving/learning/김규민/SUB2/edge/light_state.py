import cv2
import numpy as np


def classify_light_color(bgr_roi: np.ndarray) -> str:
    """
    bbox ROI에서 빨강/노랑/초록을 HSV로 대충 판정.
    반환: 'red'/'yellow'/'green'/'unknown'
    """
    if bgr_roi is None or bgr_roi.size == 0:
        return "unknown"

    hsv = cv2.cvtColor(bgr_roi, cv2.COLOR_BGR2HSV)

    # red는 hue가 양쪽(0 근처 + 180 근처)에 걸침
    red1 = cv2.inRange(hsv, (0, 80, 80), (10, 255, 255))
    red2 = cv2.inRange(hsv, (170, 80, 80), (180, 255, 255))
    red = cv2.bitwise_or(red1, red2)

    yellow = cv2.inRange(hsv, (18, 80, 80), (35, 255, 255))
    green = cv2.inRange(hsv, (40, 80, 80), (90, 255, 255))

    red_px = int(cv2.countNonZero(red))
    yel_px = int(cv2.countNonZero(yellow))
    grn_px = int(cv2.countNonZero(green))

    mx = max(red_px, yel_px, grn_px)
    if mx < 50:  # ROI 내 유효 픽셀 너무 적으면 unknown
        return "unknown"
    if mx == red_px:
        return "red"
    if mx == yel_px:
        return "yellow"
    return "green"
