import requests
from datetime import datetime
import xmltodict

SERVICE_KEY = "e7deab8288c1b8567b107f54708a71b45d7afdf8acb15bed473ccb58addac7ac"

NX = "58"   # 광주 광산구 수완동
NY = "75"

URL = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtFcst"

def get_base_datetime():
    now = datetime.now()
    base_date = now.strftime("%Y%m%d")

    if now.minute < 45:
        hour = now.hour - 1
        if hour < 0:
            hour = 23
    else:
        hour = now.hour

    base_time = f"{hour:02d}30"
    return base_date, base_time

def get_weather():
    base_date, base_time = get_base_datetime()

    params = {
        "serviceKey": SERVICE_KEY,
        "pageNo": "1",
        "numOfRows": "1000",
        "dataType": "XML",
        "base_date": base_date,
        "base_time": base_time,
        "nx": NX,
        "ny": NY,
    }

    res = requests.get(URL, params=params)
    data = xmltodict.parse(res.text)

    weather = {"tmp": None, "hum": None}

    for item in data["response"]["body"]["items"]["item"]:
        if item["category"] == "T1H":
            weather["tmp"] = item["fcstValue"]
        elif item["category"] == "REH":
            weather["hum"] = item["fcstValue"]

    return weather
