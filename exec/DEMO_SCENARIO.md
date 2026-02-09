# 시연 시나리오

## 0. 시연 목적
본 시연은 다음 3개 시스템이 함께 동작하는 전체 흐름을 보여주는 것을 목표로 한다.

1. **EC2 웹 대시보드 서버** (Flask + Nginx)
2. **Jetson 자율주행 시스템** (카메라 + YOLO + 모터/조향 제어) :contentReference[oaicite:0]{index=0}
3. **노트북 조이스틱 제어 프로그램** (수동 조종 및 AUTO/MANUAL 토글) :contentReference[oaicite:1]{index=1}

---

## 1. 시연 전체 구조

노트북(조이스틱) → Jetson → EC2 서버 → 웹 대시보드

- 조이스틱 값은 노트북에서 Jetson으로 UDP 전송
- Jetson은 카메라 영상 기반 주행 + YOLO 객체 인식 수행
- Jetson은 현재 상태(mode, throttle, steer, detected)를 EC2 서버로 UDP 전송
- EC2 웹 서버는 해당 상태를 수신하여 웹 화면에 표시

---

## 2. 사전 준비

### 2.1 EC2 서버 실행 확인

1. EC2 접속
```bash
ssh -i <KEY>.pem ubuntu@i14c102.p.ssafy.io
```

2. 웹 서버 프로세스 확인
```bash
pm2 list
```
- `c102-web` 가 `online` 상태인지 확인

3. Nginx 상태 확인
```bash
sudo systemctl status nginx
```

---

### 2.2 Jetson 자율주행 프로그램 실행

Jetson에서 아래 프로그램 실행 :contentReference[oaicite:2]{index=2}

```bash
python3 jetson_driver.py
```

Jetson 프로그램 주요 기능:

- 카메라 영상 입력
- 차선 인식 기반 조향 계산
- YOLOv8으로 객체 인식 (suitcase 감지 시 정지)
- 모터 및 서보 제어
- 현재 상태를 UDP로 EC2 서버에 전송

---

### 2.3 노트북 조이스틱 프로그램 실행

조이스틱이 연결된 노트북에서 실행 :contentReference[oaicite:3]{index=3}

```bash
python3 joystick_client.py
```

기능:

- 조이스틱 입력을 Jetson으로 UDP 전송
- B 버튼으로 AUTO ↔ MANUAL 모드 전환
- 트리거/스틱으로 throttle, steer 제어

---

## 3. 웹 대시보드 시연

### Step 1. 웹 접속

브라우저에서 접속

```
http://i14c102.p.ssafy.io
```

대시보드 화면에 현재 상태 정보가 표시된다.

---

### Step 2. MANUAL 모드 시연

1. 조이스틱 프로그램에서 B 버튼을 눌러 MANUAL 모드로 전환
2. 조이스틱으로 차량을 직접 조작
3. 웹 대시보드에서 다음 값이 변화하는지 확인

| 항목 | 설명 |
|------|------|
| mode | MANUAL 표시 |
| throttle | 조이스틱 입력에 따라 값 변화 |
| steer | 좌우 조향 값 변화 |

---

### Step 3. AUTO 모드 시연

1. B 버튼을 다시 눌러 AUTO 모드 전환
2. Jetson이 차선 인식 기반 자율 주행 수행
3. 웹 대시보드에서 mode = AUTO 로 표시되는지 확인

---

### Step 4. 객체 인식 기반 정지 시연

1. 카메라 앞에 **가방(suitcase)** 또는 해당 클래스 물체 제시
2. YOLO가 객체를 감지하면 Jetson이 정지 동작 수행 :contentReference[oaicite:4]{index=4}
3. 웹 대시보드에서 다음 변화 확인

| 항목 | 변화 |
|------|------|
| detected | True 로 변경 |
| throttle | 0 에 가까워짐 |

---

## 4. 시연 성공 기준

- 웹 페이지 정상 접속 가능
- 조이스틱 조작 시 웹의 throttle, steer 값 실시간 반영
- AUTO 모드 전환 시 mode 값 변경
- 객체 감지 시 detected 값 True로 변경

---

## 5. 트러블슈팅

### 웹 접속 불가
```bash
sudo ufw status
sudo systemctl restart nginx
```

### 상태 값이 갱신되지 않음
```bash
lsof -i :15106
sudo ufw status
```

### Jetson 동작 이상
- 카메라 연결 확인
- YOLO 모델 파일 존재 여부 확인
