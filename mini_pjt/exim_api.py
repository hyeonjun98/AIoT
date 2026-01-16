import os, requests
from datetime import datetime, timedelta

BASE_URL = "https://oapi.koreaexim.go.kr/site/program/financial/exchangeJSON"

def _yyyymmdd(d: datetime) -> str:
    return d.strftime("%Y%m%d")

def fetch_rates_for_date(authkey: str, date_yyyymmdd: str):
    params = {"authkey": authkey, "searchdate": date_yyyymmdd, "data": "AP01"}
    r = requests.get(BASE_URL, params=params, timeout=5)
    r.raise_for_status()
    return r.json()

def fetch_latest_businessday_rates(authkey: str, max_back_days: int = 10):
    today = datetime.now()
    for i in range(max_back_days + 1):
        d = today - timedelta(days=i)
        data = fetch_rates_for_date(authkey, _yyyymmdd(d))
        if isinstance(data, list) and len(data) > 0:
            return _yyyymmdd(d), data
    return None, []

def pick_currency_rate(rates: list, cur_unit: str):
    cur_unit = cur_unit.strip().upper()
    for row in rates:
        if str(row.get("cur_unit", "")).upper() == cur_unit:
            return row
    return None
