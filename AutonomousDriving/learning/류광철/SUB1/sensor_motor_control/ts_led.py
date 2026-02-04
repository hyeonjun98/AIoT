import RPi.GPIO as GPIO
from time import sleep

GPIO.setmode(GPIO.BCM)

GPIO.setup(17, GPIO.IN)
GPIO.setup(2, GPIO.OUT)

while True:
    motion_detected = GPIO.input(17)
    print(motion_detected)

    if motion_detected == 1:
        GPIO.output(2, True)
    else:
        GPIO.output(2, False)

    sleep(0.1)
