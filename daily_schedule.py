"""Resolve the scheduled domestic screening session in Korea time."""
import argparse
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
EVENING = "37 11 * * 1-5"  # 20:37 KST, Mon–Fri
MORNING = "47 22 * * 1-5"  # 07:47 KST next day, Tue–Sat


def session_day(now: datetime, event_schedule: str, requested: str = "") -> date:
    local = now.astimezone(KST)
    today = local.date()
    if requested:
        target = date.fromisoformat(requested)
        if target > today or (target == today and local.hour < 18):
            raise ValueError("장 마감 전 또는 미래 거래일은 스크리닝할 수 없습니다.")
        return target
    if event_schedule and event_schedule not in (EVENING, MORNING):
        raise ValueError("알 수 없는 스크리너 일정입니다.")
    previous = event_schedule == MORNING or local.hour < 18
    return today - timedelta(days=int(previous))


def main():
    import exchange_calendars

    parser = argparse.ArgumentParser()
    parser.add_argument("--schedule", default="")
    parser.add_argument("--date", default="")
    args = parser.parse_args()
    now = datetime.now(KST)
    target = session_day(now, args.schedule, args.date)
    is_session = exchange_calendars.get_calendar("XKRX").is_session(target.isoformat())
    values = {
        "day": target.strftime("%Y%m%d"),
        "session": str(is_session).lower(),
        "final": str(args.schedule != EVENING).lower(),
    }
    print(" ".join(f"{key}={value}" for key, value in values.items()))
    if path := os.getenv("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as output:
            output.writelines(f"{key}={value}\n" for key, value in values.items())


if __name__ == "__main__":
    main()
