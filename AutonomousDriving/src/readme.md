# 🚗 SSAFY Penetration Project  
### **YOLO 기반 객체 인식 + 차선 인식 자율주행 RC카 시스템**

> 수동 조종과 자율주행 모드를 자유롭게 전환하며  
> **차선을 따라 주행하고, 장애물을 인식해 정지하는 AI RC카 플랫폼**

---

## 🎥 시연 영상

👉 YouTube 링크 추가 예정  
👉 GIF 데모 추가 예정  

| 기능 | 설명 |
|------|------|
| 수동 주행 | 조이스틱으로 실시간 RC카 제어 |
| 자율 주행 | 차선 인식 기반 자동 조향 |
| 객체 인식 정지 | 가방 탐지 시 차량 정지 |
| 모드 전환 | 버튼으로 AUTO ↔ MANUAL 전환 |

---

## 📌 프로젝트 개요

본 프로젝트는 **Jetson 기반 엣지 AI 시스템**을 활용하여  
RC카에 **자율주행 기능과 원격 수동 제어 기능**을 동시에 구현한 통합 프로젝트입니다.

카메라 영상으로부터

- 차선을 인식해 스티어링을 제어하고  
- YOLO 객체 탐지를 통해 특정 물체(가방)를 인식하면 정지하며  
- 조이스틱을 통해 언제든 수동 조작으로 전환할 수 있는  

**실시간 AI 자율주행 시스템**을 개발했습니다.

---

## 🎯 주요 기능

### 🕹 수동 조종 모드
- 노트북 조이스틱 입력을 UDP로 Jetson에 전송  
- 스로틀 / 스티어링 실시간 제어  
- 버튼으로 **자율 ↔ 수동 모드 토글**

### 🤖 자율주행 모드

#### 🛣 차선 인식 기반 조향 제어
- HSV 색공간 기반 흰색 차선 마스킹  
- Canny Edge + Hough Line Transform으로 차선 검출  
- 차선 중심 오차를 이용한 **비례 제어(P-Control)**  
- EMA(지수 이동 평균) 적용으로 조향 안정화  

#### 🎒 YOLO 객체 인식 정지 기능
- YOLOv8 모델 사용  
- 특정 클래스(가방) 감지 시 차량 정지  
- 일정 confidence 이상일 때만 STOP 동작  

---

## 🧠 시스템 아키텍처

```
[노트북 조이스틱]
        │ UDP
        ▼
[Jetson Driver Server]
 ├── Flask 영상 스트리밍
 ├── YOLO 객체 탐지
 ├── 차선 인식 알고리즘
 ├── 주행 모드 관리 (AUTO / MANUAL)
 └── 모터 & 서보 제어 로직
        │ I2C
        ▼
[PCA9685 PWM Driver + Servo]
        ▼
     RC Car
```

---

## 🛠 사용 기술 스택

### 🧠 AI / Vision
![YOLO](https://img.shields.io/badge/YOLOv8-111111?style=for-the-badge)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)

### 🖥 서버 / 통신
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask)
![UDP](https://img.shields.io/badge/UDP-Network-blue?style=for-the-badge)

### ⚙️ 하드웨어 제어
![I2C](https://img.shields.io/badge/I2C-Embedded-orange?style=for-the-badge)
![PWM](https://img.shields.io/badge/PWM-Control-red?style=for-the-badge)

### 💻 사용 언어
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)

---

## ⚙️ 실행 방법

### 1️⃣ Jetson 서버 실행

```bash
python3 jetson_driver_server.py
```

웹 스트리밍 확인  
```
http://JETSON_IP:5000
```

---

### 2️⃣ 노트북 조이스틱 클라이언트 실행

```bash
python3 joystick_client.py
```

| 조작 | 기능 |
|------|------|
| 스틱 좌우 | 조향 |
| 스틱 앞뒤 | 가속 / 후진 |
| B 버튼 | AUTO ↔ MANUAL 전환 |

---

## 🔥 프로젝트 핵심 구현 포인트

✔ 실시간 영상 스트리밍 + AI 추론 + 모터 제어 **동시 처리**  
✔ 자율주행 중에도 언제든 **수동 개입 가능하도록 설계**  
✔ 노이즈 환경에서도 안정적인 조향을 위한 **EMA 필터 적용**  
✔ 엣지 디바이스(Jetson)에서 동작하는 **경량 실시간 AI 시스템 구현**

---

## 🧩 향후 개선 아이디어

- PID 제어 적용으로 조향 안정성 향상  
- 다중 객체 인식 (사람, 차량 등)  
- 거리 추정을 통한 속도 제어  
- SLAM 기반 경로 추종 기능 확장  

---

## 👨‍💻 개발자

**SSAFY AIoT Track – AI 기반 임베디드 자율주행 시스템 프로젝트**

