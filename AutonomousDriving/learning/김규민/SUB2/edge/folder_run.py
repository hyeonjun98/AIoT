import os
import glob
import time
import cv2
from ultralytics import YOLO

from .config import MODEL_PATH, FRAME_W, FRAME_H
from .light_state import classify_light_color


# ✅ 여기만 네 폴더로 맞춰줘
SOURCE_DIR = r"01.원천데이터/Clip_0000/Camera/Camera_Front"


def main():
    model = YOLO(MODEL_PATH)
    print("[INIT] MODEL_PATH =", MODEL_PATH)
    print("[INIT] SOURCE_DIR =", SOURCE_DIR)

    exts = ("*.jpg", "*.jpeg", "*.png")
    files = []
    for e in exts:
        files += glob.glob(os.path.join(SOURCE_DIR, e))
    files = sorted(files)

    if not files:
        raise RuntimeError(f"No images found in: {SOURCE_DIR}")

    for i, path in enumerate(files, 1):
        frame = cv2.imread(path)
        if frame is None:
            print("[SKIP] cannot read:", path)
            continue

        frame = cv2.resize(frame, (FRAME_W, FRAME_H))

        results = model.predict(frame, conf=0.35, verbose=False)[0]
        num_boxes = 0 if results.boxes is None else len(results.boxes)

        best = None
        best_area = 0

        if results.boxes is not None:
            for box in results.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                name = model.names.get(cls_id, str(cls_id))

                if ("traffic" not in name) and ("signal" not in name) and ("light" not in name):
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])
                area = max(0, (x2 - x1)) * max(0, (y2 - y1))
                if area > best_area:
                    best_area = area
                    best = (x1, y1, x2, y2, conf, name)

        state = "unknown"
        if best is not None:
            x1, y1, x2, y2, conf, name = best
            roi = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
            state = classify_light_color(roi)

            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(frame, f"{name} {state} {conf:.2f}", (x1, max(0, y1 - 10)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        cv2.putText(frame, f"{i}/{len(files)} boxes={num_boxes} state={state}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

        cv2.imshow("folder-run", frame)
        key = cv2.waitKey(0)  # 한 장씩 넘김
        if key == ord("q"):
            break

        print("[IMG]", os.path.basename(path), "boxes=", num_boxes, "state=", state)

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
