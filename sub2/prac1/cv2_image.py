import cv2

# 웹캠으로부터 비디오 캡처 객체 생성
cap = cv2.VideoCapture(0)
# cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320) # 낮은 해상도 설정 - 가로
# cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 240) # 낮은 해상도 설정 - 세로
# cap.set(cv2.CAP_PROP_FPS, 30) # 가능한 경우 FPS 높이기

use_cuda = cv2.cuda.getCudaEnabledDeviceCount() > 0
if use_cuda:
    print("CUDA가 활성화되었습니다.")
else:
    print("CUDA를 사용할 수 없습니다. CPU 모드로 전환합니다.")

# 비디오 코덱 정의 및 VideoWriter 객체 초기화
fourcc = cv2.VideoWriter_fourcc(*'XVID')
out = None  # 초기에는 비어있다.
is_recording = False  # 녹화 상태를 추적
cnt = 0

while cap.isOpened():
    ret, frame = cap.read()

    if ret:
        if use_cuda:
            # GPU 메모리로 프레임 올리기
            gpu_frame = cv2.cuda_GpuMat()
            gpu_frame.upload(frame)

            # GPU에서 컬러 변환 (BGR to HSV)
            gpu_hsv = cv2.cuda.cvtColor(gpu_frame, cv2.COLOR_BGR2HSV)

            # 다시 BGR로 변환하여 출력
            gpu_processed = cv2.cuda.cvtColor(gpu_hsv, cv2.COLOR_HSV2BGR)

            # 다시 CPU 메모리로 다운로드
            frame = gpu_processed.download()
        else:
            # CPU 에서 처리할 때는 원본 프레임 그대로 사용
            frame = frame
    else:
        break

    # 화면에 현재 프레임을 출력
    cv2.imshow('frame', frame)

    # 키 입력 대기
    key = cv2.waitKey(1) & 0xFF

    # 1번 누르면 사진 촬영
    if key == ord('1'):
        cnt += 1
        cv2.imwrite(f'{cnt}.jpg', frame)
        print(f"Image captured and saved as '{cnt}.jpg'")

    # 녹화 시작/중지
    elif key == ord('2'):
        if is_recording:
            print("Recording stopped.")
            is_recording = False
            out.release()
            out = None
        else:
            print("Recording started.")
            out = cv2.VideoWriter(
                'output_video.avi',
                fourcc,
                20.0,
                (frame.shape[1], frame.shape[0])
            )
            is_recording = True

    # 3번 누르면 종료
    elif key == ord('3'):
        print("Exiting program.")
        break

    # 녹화 중이면 현재 프레임을 비디오에 저장
    if is_recording:
        out.write(frame)

cap.release()
if out is not None:
    out.release()
cv2.destroyAllWindows()
