import time
import cv2
from ultralytics import YOLO

from .config import (
    MODEL_PATH,
    CAMERA_INDEX,
    SERVER_URL,
    DEVICE_ID,
    SEGMENT_SECONDS,
    FPS,
    FRAME_W,
    FRAME_H,
    REQUIRE_STOP,
    STOP_MOTION_THRESHOLD,
    CHANGE_DEBOUNCE_SEC,
)
from .light_state import classify_light_color
from .motion_stop import StopDetector
from .segment_writer import SegmentWriter
from .uploader import UploadWorker


def beep():
    print("🚨 SIGNAL CHANGED!")
    try:
        import winsound
        winsound.Beep(1200, 300)
    except Exception:
        pass


def main():
    cap = cv2.VideoCapture(CAMERA_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
    cap.set(cv2.CAP_PROP_FPS, FPS)

    if not cap.isOpened():
        raise RuntimeError(f"Camera open failed. CAMERA_INDEX={CAMERA_INDEX}")

    model = YOLO(MODEL_PATH)
    print("[INIT] MODEL_PATH =", MODEL_PATH)
    print("[INIT] model loaded")

    # ✅ StopDetector 생성자 인자 이름이 다를 수 있어서 안전하게 처리
    # - 대부분의 구현은 StopDetector(threshold) 또는 StopDetector(stop_threshold=...) 형태라
    #   keyword로 넣지 말고 positional로 넣는 게 안전함.
    stop_detector = StopDetector(STOP_MOTION_THRESHOLD)

    writer = SegmentWriter(
        "segments", fps=FPS, w=FRAME_W, h=FRAME_H, segment_seconds=SEGMENT_SECONDS
    )

    uploader = UploadWorker(SERVER_URL, DEVICE_ID)
    uploader.start()

    last_state = "unknown"
    last_change_ts = 0.0

    frame_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            print("[WARN] cap.read() failed")
            break

        frame = cv2.resize(frame, (FRAME_W, FRAME_H))

        # 1) 정지 판정
        is_stop, motion = stop_detector.update(frame)

        # 2) YOLO 추론
        results = model.predict(frame, conf=0.35, verbose=False)[0]

        # 디버그: 지금 프레임에서 YOLO가 몇 개 잡는지
        num_boxes = 0 if results.boxes is None else len(results.boxes)

        # 3) 신호등 후보 1개 선택(가장 큰 bbox)
        best = None
        best_area = 0

        if results.boxes is not None:
            for box in results.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                name = model.names.get(cls_id, str(cls_id))

                # 모델 클래스명이 traffic_light가 아닐 수도 있어서 느슨하게 체크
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

            # 화면 표시(디버그)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(
                frame,
                f"{name} {state} {conf:.2f}",
                (x1, max(0, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )

        # 4) "정지 중" + "신호 변화" 알람
        now = time.time()
        allow = (not REQUIRE_STOP) or is_stop
        if allow and state != "unknown" and last_state != "unknown" and state != last_state:
            if now - last_change_ts >= CHANGE_DEBOUNCE_SEC:
                beep()
                last_change_ts = now

        last_state = state

        # 5) 1분 영상 세그먼트 저장 → 완료되면 업로드 큐에 넣기
        finished_path = writer.write(frame)
        if finished_path:
            meta = {
                "created_ts": str(int(time.time())),
                "last_light_state": last_state,
                "is_stop": str(int(is_stop)),
            }
            uploader.enqueue(finished_path, meta)
            print("[SEGMENT] saved:", finished_path)

        # 디버그 UI (항상 표시)
        cv2.putText(
            frame,
            f"STOP={is_stop} motion={motion:.2f}  YOLO_boxes={num_boxes}  state={state}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (255, 255, 255),
            2,
        )
        cv2.imshow("edge", frame)

        # 1초에 한 번 살아있는지 로그
        if frame_idx % int(max(1, FPS)) == 0:
            print("[LOOP] alive", frame.shape, "boxes=", num_boxes, "state=", state)

        frame_idx += 1

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    writer.close()
    uploader.stop()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
