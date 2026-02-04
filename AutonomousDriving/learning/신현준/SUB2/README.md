# Lane Detection (Jetson / OpenCV) - v6 ~ v7 Final 정리

Jetson(SSH) 환경에서 OpenCV 기반 차선 검출을 수행하고, 결과 영상을 mp4로 저장하는 프로젝트 README야.  
우리가 최종적으로 잘 됐던 흐름은 **(1) 입력 영상 준비 → (2) lane_video_v6/v7 실행 → (3) output mp4 확인/재생 → (4) 파라미터 튜닝** 순서였어.

---

## 0) 프로젝트 구조 (예시)

```
pjt/
└─ lane/
   ├─ lane_video_v6.py
   ├─ lane_video_v7.py
   ├─ data/
   │  └─ videos/
   │     ├─ challenge.mp4
   │     ├─ solidWhiteRight.mp4
   │     └─ solidYellowLeft.mp4
   └─ output/
      ├─ out_challenge_v6.mp4
      ├─ out_challenge_v7.mp4
      ├─ out_challenge_v7_mask.mp4      (debug 옵션 켰을 때)
      ├─ out_challenge_v7_edges.mp4     (debug 옵션 켰을 때)
      └─ ...
```

> 핵심: `data/videos`에 입력 mp4, `output`에 결과 mp4 저장.

---

## 1) 실행 환경

- OS: Ubuntu (Jetson) / SSH 원격 개발
- Python: `python3`
- 주요 라이브러리: `opencv-python (cv2)`, `numpy`
- (선택) Torch/MiDaS depth: 인터넷 다운로드/모델 로딩 이슈가 있을 수 있어서 **기본은 depth 없이도 돌아가게 구성** 가능

---

## 2) 입력 영상 준비

### (A) 샘플 영상(추천)
Udacity LaneLines 샘플 영상들을 `data/videos`에 넣어서 테스트함.

예시:
- `data/videos/challenge.mp4`
- `data/videos/solidWhiteRight.mp4`
- `data/videos/solidYellowLeft.mp4`

### (B) “실제 주행 mp4 업로드가 어려울 때” 대안
- **샘플 영상으로 먼저 알고리즘 검증**(우리가 했던 방식)
- 로컬(Windows)에서 재생/검증만 하고 Jetson에는 샘플로 동일하게 재현
- 또는 “프레임 이미지 몇 장만” 옮겨서 이미지 기반(`lane_image_*.py`)으로 디버깅

---

## 3) 실행 방법 (v6 / v7)

작업 위치가 `~/lane`이라고 가정 (네 환경에 맞게 `cd` 수정).

```bash
cd /home/ssafy/lane
mkdir -p output
```

### 3-1) v6 실행 (가장 잘 됐던 버전)
```bash
python3 lane_video_v6.py --source data/videos/challenge.mp4 --out output/out_challenge_v6.mp4
```

### 3-2) v7 실행 (v6 기반 보강 버전)
```bash
python3 lane_video_v7.py --source data/videos/challenge.mp4 --out output/out_challenge_v7.mp4
```

### 3-3) debug 출력(마스크/엣지 등 확인용)
```bash
python3 lane_video_v7.py --source data/videos/challenge.mp4 --out output/out_challenge_v7.mp4 --debug 1
```

디버그 켜면 보통 이런 파일들이 추가로 나옴:
- `output/out_challenge_v7_mask.mp4`
- `output/out_challenge_v7_edges.mp4`
- (depth 옵션 켰을 때) `output/out_challenge_v7_depth.mp4`

---

## 4) 결과 확인(영상 보는 법)

### 4-1) VSCode(SSH)에서 mp4가 “로딩 오류” 나는 경우
VSCode 원격 탐색기에서 mp4 미리보기가 안 될 수 있음(정상).

✅ 해결: **로컬로 다운로드해서 Windows 미디어 플레이어로 보기**
- VSCode 파일 탐색기에서 `output/*.mp4` 우클릭 → **Download**
- 로컬에서 재생

### 4-2) Jetson 터미널에서 `ffplay`가 안 되는 오류
오류 예시:
- `Could not initialize SDL - No available video device (Did you set the DISPLAY variable?)`

원인:
- SSH 환경은 디스플레이(화면)가 없어서 SDL이 초기화 못 함.

✅ 해결:
- **로컬로 다운로드해서 보기(추천)**
- Jetson에 모니터/GUI 세션이 붙어있는 경우에만 `ffplay`가 정상 동작할 수 있음

---

## 5) 우리가 겪었던 대표 이슈 & 해결

### 5-1) VideoCapture open 실패 / GStreamer 관련 경고
증상:
- `VideoCapture open 실패: source 확인`
- `Error opening bin: no element "data"`
- `No such file or directory`

원인:
- `--source` 경로에 실제 파일이 없음

해결:
```bash
ls -al data
ls -al data/videos
ls -al data/videos/challenge.mp4
```

---

## 6) v6 / v7 차이(개념 정리)

### v6
- 기본 차선 검출 파이프라인(ROI → 색/엣지 → 허프 → 왼/오른쪽 라인 피팅 → overlay)
- **네 환경에서 가장 안정적으로 잘 나온 버전**

### v7
- v6 기반 “안정화/보강” 목적:
  - ROI/필터링 조건 개선으로 오검출 줄이기
  - smoothing(EMA) 등으로 끊김 줄이기
  - (옵션) depth/세그 느낌 overlay 시도 가능
- 결론: **결과가 제일 좋으면 그 버전이 Final**  
  너 케이스는 v6가 더 좋았으면 v6를 Final로 쓰면 됨.

---

## 7) 튜닝 포인트(오른쪽 흰 차선이 안 잡히는 문제)

주요 원인:
1) ROI가 너무 좁아서 오른쪽 차선이 ROI 밖으로 빠짐  
2) 흰색 마스크 기준(L/S 임계)이 너무 빡세서 흰 차선이 마스크에서 사라짐  
3) 허프 파라미터(minLineLength, maxLineGap, threshold) 때문에 선분이 검출이 안 됨  
4) slope 필터링이 너무 빡세서 오른쪽 후보를 다 버림  

만져볼 값:
- ROI: `top_y_ratio`, `top_half_width_ratio`, `bottom_margin_ratio`
- White/Yellow mask(HLS): `L >= ?`, `S <= ?`, `H range`, `S >= ?`
- HoughLinesP: `threshold`, `min_line_len`, `max_line_gap`
- slope 필터: `abs(m) < 0.4` 같은 조건

---

## 8) nano 편집기 저장/종료(우리가 했던 것)

- 저장: `Ctrl + O` → Enter
- 종료: `Ctrl + X`

---

## 9) 실행 예시 모음(복붙용)

### challenge
```bash
python3 lane_video_v6.py --source data/videos/challenge.mp4 --out output/out_challenge_v6.mp4
python3 lane_video_v7.py --source data/videos/challenge.mp4 --out output/out_challenge_v7.mp4
```

### solidWhiteRight / solidYellowLeft
```bash
python3 lane_video_v7.py --source data/videos/solidWhiteRight.mp4 --out output/out_solidWhiteRight_v7.mp4
python3 lane_video_v7.py --source data/videos/solidYellowLeft.mp4 --out output/out_solidYellowLeft_v7.mp4
```

### 디버그 포함
```bash
python3 lane_video_v7.py --source data/videos/challenge.mp4 --out output/out_challenge_v7.mp4 --debug 1
```

---

## Reference
- Udacity CarND LaneLines (샘플 영상/기본 아이디어)
- OpenCV Hough Transform / ROI Trapezoid Lane Detection
- (선택) MiDaS Monocular Depth Estimation (torch hub, intel-isl/MiDaS)
