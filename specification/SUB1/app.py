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
