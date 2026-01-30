from RPLCD.i2c import CharLCD
import time

lcd = CharLCD(
    i2c_expander="PCF8574",
    address=0x27,
    port=1,
    cols=16,
    rows=2,
    charmap="A00",
)

def lcd_display(temp, hum):
    lcd.clear()

    line1 = "Gwangsan-gu"
    line2 = f"T:{temp}C H:{hum}%"

    lcd.write_string(line1[:16])
    lcd.cursor_pos = (1, 0)
    lcd.write_string(line2[:16])

def lcd_clear():
    lcd.clear()