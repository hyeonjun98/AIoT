import RPi.GPIO as GPIO
from time import sleep

# GPIO 모드 설정 (BOARD 또는 BCM)
GPIO.setmode(GPIO.BOARD)

# 12번 핀을 출력으로 설정
GPIO.setup(12, GPIO.OUT)

# PWM 설정 (핀번호, 주파수 50Hz)
p = GPIO.PWM(12, 50)

# PWM 시작 (듀티사이클 0)
p.start(0)

# 0도
p.ChangeDutyCycle(5)
sleep(1)

# 180도
p.ChangeDutyCycle(10)
sleep(1)

# 90도
p.ChangeDutyCycle(7.5)
sleep(1)
