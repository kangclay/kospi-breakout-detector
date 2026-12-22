"""Resolve KRX Open API sessions, published on the next business day at 08:00 KST."""
import argparse
import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
PRIMARY = "7 23 * * 0-4"       # 08:07 KST, Mon–Fri
RETRY = "37 23 * * 0-4"       # 08:37 KST, Mon–Fri
FINAL_RETRY = "17 4 * * 1-5"  # 13:17 KST, Mon–Fri


def session_day(now: datetime, event_schedule: str, requested: str = "") -> date | None:
    import exchange_calendars

    local = now.astimezone(KST)
    today = local.date()
    calendar = exchange_calendars.get_calendar("XKRX")
    if requested:
        target = date.fromisoformat(requested)
        if target >= today:
            raise ValueError("KRX 당일 또는 미래 거래일 종가는 조회할 수 없습니다.")
        return target if calendar.is_session(target.isoformat()) else None
    if event_schedule and event_schedule not in (PRIMARY, RETRY, FINAL_RETRY):
        raise ValueError("알 수 없는 스크리너 일정입니다.")
    # On holidays and weekends the preceding session has not been published
    # for that day's morning cycle. Never treat a calendar yesterday as a session.
    if local.hour < 8 or not calendar.is_session(today.isoformat()):
        return None
    return calendar.previous_session(today.isoformat()).date()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--schedule", default="")
    parser.add_argument("--date", default="")
    parser.add_argument("--failure-notice", default="true", choices=("true", "false"))
    args = parser.parse_args()
    now = datetime.now(KST)
    target = session_day(now, args.schedule, args.date)
    values = {
        "day": target.strftime("%Y%m%d") if target else "",
        "session": str(target is not None).lower(),
        "final": str(args.schedule == FINAL_RETRY or (
            not args.schedule and args.failure_notice == "true"
        )).lower(),
    }
    print(" ".join(f"{key}={value}" for key, value in values.items()))
    if path := os.getenv("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as output:
            output.writelines(f"{key}={value}\n" for key, value in values.items())


if __name__ == "__main__":
    main()
