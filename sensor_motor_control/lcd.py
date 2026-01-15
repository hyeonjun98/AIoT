import time

from RPLCD.12c import CharLCD

I2C_ADDR = 0x27
lcd = CHarLCD('PCF8574', I2C_ADDR, port=1)
lcd.wrtie_string('Hello, World!')
time.sleep(5)
lcd.cursor_pos = (1, 4)
lcd.write_string('Raspberry Pi')
time.sleep(5)
lcd.clear()