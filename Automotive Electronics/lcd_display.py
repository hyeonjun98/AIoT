from RPLCD.i2c import CharLCD
from threading import Lock

_lock = Lock()

class LcdWriter:
    def __init__(self, i2c_addr=0x27, cols=16, rows=2):
        self.lcd = CharLCD('PCF8574', i2c_addr, cols=cols, rows=rows)

    def show_two_lines(self, line1: str, line2: str):
        # LCD는 동시 접근 시 깨질 수 있어 락
        with _lock:
            self.lcd.clear()
            self.lcd.cursor_pos = (0, 0)
            self.lcd.write_string(line1[:16])
            self.lcd.cursor_pos = (1, 0)
            self.lcd.write_string(line2[:16])
