import RPi.GPIO as GPIO
from time import sleep

GPIO.setmode(GPIO.BCM)

GPIO.setup(17, GPIO.OUT)
GPIO.setup(27, GPIO.OUT)
GPIO.setup(22, GPIO.OUT)

GPIO.output(17, True)
sleep(1)
GPIO.output(17, False)
sleep(1)

GPIO.output(27, True)
sleep(1)
GPIO.output(27, False)
sleep(1)

GPIO.output(22, True)
sleep(1)
GPIO.output(22, False)
sleep(1)

GPIO.cleanup()
