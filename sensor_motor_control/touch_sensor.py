import RPi.GPIO as GPIO
from time import sleep

pir_pin = 17

GPIO.setmode(GPIO.BCM)
GPIO.setup(pir_pin, GPIO.IN)

while True:
    motion_detected = GPIO.input(pir_pin)
    print(motion_detected)
    sleep(0.1)
