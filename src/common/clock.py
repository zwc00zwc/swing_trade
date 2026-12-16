from datetime import datetime, time
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")


def milliseconds(day):
    return int(datetime.combine(day, time.min, TZ).timestamp()) * 1000
