from flask import Flask, render_template, jsonify
import socket, json, threading

app = Flask(__name__)

# 젯슨 나노의 상태 저장
latest_status = {"mode": "OFFLINE", "throttle": 0.0, "steer": 0.0, "detected": False}

def udp_listener():
    global latest_status
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 5006))
    while True:
        try:
            data, _ = sock.recvfrom(1024)
            latest_status = json.loads(data.decode())
        except: pass

@app.route('/')
def index():
    # ==========================================
    # [설정] 젯슨 나노의 실제 IP를 입력하세요
    # ==========================================
    return render_template('index.html', jetson_ip="192.168.100.216")

@app.route('/api/status')
def get_status():
    return jsonify(latest_status)

if __name__ == '__main__':
    threading.Thread(target=udp_listener, daemon=True).start()
    app.run(host='0.0.0.0', port=8000)