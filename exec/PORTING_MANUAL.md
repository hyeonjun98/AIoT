# 포팅 매뉴얼 (EC2 배포)

## 1. 개요
본 프로젝트는 SSAFY 제공 EC2(Ubuntu) 환경에서 Flask 기반 웹 대시보드를 구동합니다.  
Nginx(80번 포트)가 Reverse Proxy로 Flask 서버(127.0.0.1:18000)로 요청을 전달합니다.  
외부 장비(Jetson 등)에서 UDP로 상태 데이터를 전송하면 서버가 이를 수신하여 웹에서 표시합니다.

---

## 2. 사용 환경 및 버전

| 항목 | 내용 |
|------|------|
| OS | Ubuntu (SSAFY EC2) |
| Web Server | Nginx |
| Language | Python 3 |
| Framework | Flask |
| Process Manager | PM2 (Python 프로세스 상시 실행) |

---

## 3. 방화벽(UFW) 설정

UFW는 반드시 활성화 상태를 유지해야 합니다.

### 허용 포트
- 22/tcp : SSH 접속
- 80/tcp : 웹 접속 (Nginx)
- 15106/udp : 장비 상태 수신

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 15106/udp
sudo ufw enable
sudo ufw status
```

---

## 4. 서버 배포 절차

### 4.1 필수 패키지 설치

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y nginx git curl unzip python3-venv python3-pip
```

### 4.2 PM2 사용을 위한 Node 설치

```bash
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs
sudo npm install -g pm2
```

설치 확인:

```bash
node -v
npm -v
pm2 -v
```

---

### 4.3 프로젝트 디렉토리 구성

```bash
mkdir -p ~/c102_web/templates
```

디렉토리 구조 예시:

```
~/c102_web/
  app.py
  templates/
    index.html
```

---

### 4.4 Python 가상환경 설정

```bash
cd ~/c102_web
python3 -m venv venv
source venv/bin/activate
pip install flask
```

---

### 4.5 Flask 포트 설정

- 웹 서비스 포트: **18000**
- UDP 수신 포트: **15106**

코드 내 설정 예시:

```python
sock.bind(("0.0.0.0", 15106))
app.run(host="0.0.0.0", port=18000)
```

---

### 4.6 Nginx Reverse Proxy 설정

```bash
sudo nano /etc/nginx/sites-available/default
```

아래 내용으로 설정:

```nginx
server {
    listen 80;
    server_name i14c102.p.ssafy.io;

    location / {
        proxy_pass http://127.0.0.1:18000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

적용:

```bash
sudo nginx -t
sudo systemctl restart nginx
```

---

### 4.7 서버 실행 (PM2 사용)

```bash
cd ~/c102_web
pm2 start "venv/bin/python app.py" --name c102-web
pm2 save
pm2 startup
```

`pm2 startup` 실행 후 출력되는 `sudo ...` 명령어를 한 번 더 실행해야 재부팅 시 자동 실행됩니다.

실행 상태 확인:

```bash
pm2 list
```

---

## 5. 외부 장비(송신 측) 연동

외부 장비는 서버로 UDP 데이터를 전송합니다.

| 항목 | 값 |
|------|----|
| 서버 주소 | i14c102.p.ssafy.io |
| UDP 포트 | 15106 |

장비 코드 설정 예시:

```python
RPI_IP = "i14c102.p.ssafy.io"
RPI_UDP_PORT = 15106
```

---

## 6. 서비스 접속 확인

웹 접속:

```
http://i14c102.p.ssafy.io
```

서버 내부 확인:

```bash
curl -I http://127.0.0.1:18000
sudo ufw status
sudo systemctl status nginx
pm2 list
```

---

## 7. 주의 사항

- UFW 비활성화 금지
- 시스템 디렉토리 권한 임의 변경 금지
- 기본 포트(5000, 8080 등) 사용 지양
- 민감 정보(.pem, 비밀번호 등) 외부 유출 금지
