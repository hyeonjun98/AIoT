<<<<<<< HEAD
import os
from flask import Flask, render_template, request, redirect, url_for
from exim_api import fetch_latest_businessday_rates, pick_currency_rate
from lcd_display import LcdWriter

app = Flask(__name__)

AUTHKEY = os.environ.get("EXIM_AUTHKEY", "").strip()
if not AUTHKEY:
    raise RuntimeError("환경변수 EXIM_AUTHKEY 를 설정하세요 (API 키)")

lcd = LcdWriter(i2c_addr=0x27, cols=16, rows=2)

# 기본 선택 통화
CURRENT_CUR = {"unit": "USD"}

# 화면에 보여줄 통화 리스트
CURRENCY_CHOICES = ["USD", "JPY(100)", "EUR", "CNY", "GBP", "AUD", "CAD", "CHF", "HKD"]

def update_lcd_for(cur_unit: str):
    date, rates = fetch_latest_businessday_rates(AUTHKEY)
    row = pick_currency_rate(rates, cur_unit)
    if not row:
        lcd.show_two_lines("No data:", cur_unit)
        return

    rate = row.get("deal_bas_r") or row.get("tts") or row.get("ttb") or "N/A"
    # 16x2 기준 출력
    lcd.show_two_lines(f"{cur_unit} {date}", f"KRW {rate}")

@app.get("/")
def index():
    return render_template("index.html", choices=CURRENCY_CHOICES, current=CURRENT_CUR["unit"])

@app.post("/set")
def set_currency():
    unit = request.form.get("unit", "USD")
    CURRENT_CUR["unit"] = unit
    try:
        update_lcd_for(unit)
    except Exception:
        lcd.show_two_lines("API error", unit)
    return redirect(url_for("index"))

if __name__ == "__main__":
    update_lcd_for(CURRENT_CUR["unit"])
    app.run(host="0.0.0.0", port=5000, debug=True)
=======
from flask import Flask, render_template, jsonify
from weather import get_weather
from lcd import lcd_display, lcd_clear

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/update", methods=["POST"])
def update_lcd():
    weather = get_weather()
    temp = weather["tmp"]
    hum = weather["hum"]

    lcd_display(temp, hum)

    return jsonify({
        "temp": temp,
        "hum": hum
    })
    
@app.route("/clear", methods=["POST"])
def clear_lcd():
    lcd_clear()
    return jsonify({"status": "cleared"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
>>>>>>> origin/SUB1_LJH
