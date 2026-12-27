#
# Helper module (no execute): cron expressions for api_schedule and api_scheduler
# (docs/core-ai-preparation.md, 5; docs/ai-agent.md, 4.8.4). Encapsulates croniter.
# Besides cron expressions there are the sun events $sunrise and $sunset (api_lib_sun).
#
# Times of the scheduler are wall-clock times of the instance time zone
# (api_setting core.scheduler.timezone). In the database they are stored without
# time zone (naive, local time).
#
import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter

import api_lib_sun

DEFAULT_TIMEZONE="Europe/Berlin"
SETTING_TIMEZONE="core.scheduler.timezone"

# limits for min_interval_minutes
_MAX_RUNS=2000
_MAX_DAYS=400

_MINUTES_PER_DAY=1440


def timezone(name=None):
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError) as err:
        raise ValueError(f"unknown time zone: {name}") from err


def instance_timezone(api):
    return timezone(api.setting.get_value(SETTING_TIMEZONE, DEFAULT_TIMEZONE))


def now(tz):
    return datetime.datetime.now(tz)


#
# Sun event like $sunset-30 instead of a cron expression
#
def is_sun_event(expr):
    return api_lib_sun.parse(expr)!=None


#
# (latitude, longitude) for prev and next, None for a cron expression.
# ValueError if the expression needs the location and it is not set.
#
def location(api, expr):
    return api_lib_sun.location(api) if is_sun_event(expr) else None


#
# Only the usual five fields (minute hour day month weekday) or a sun event
#
def is_valid(expr):
    if is_sun_event(expr):
        return True
    if not isinstance(expr, str) or len(expr.split())!=5:
        return False
    return croniter.is_valid(expr)


def _check(expr):
    if not is_valid(expr):
        raise ValueError(f"invalid cron expression: {expr}")


#
# Latest date of the expression at or before now (the current minute counts).
# now: datetime with time zone. In a skipped hour (start of summer time) the
# date moves to the first valid time, so it runs once.
# location: result of location(), only needed for sun events.
#
def prev(expr, now, location=None):
    _check(expr)
    if is_sun_event(expr):
        return api_lib_sun.prev(expr, now, location)
    start=now.replace(second=0, microsecond=0)+datetime.timedelta(minutes=1)
    return croniter(expr, start).get_prev(datetime.datetime)


#
# First date of the expression after now
#
def next(expr, now, location=None):
    _check(expr)
    if is_sun_event(expr):
        return api_lib_sun.next(expr, now, location)
    return croniter(expr, now).get_next(datetime.datetime)


#
# Smallest distance of two dates of the expression in minutes (wall clock),
# looked at over at most _MAX_RUNS dates or _MAX_DAYS days. A sun event counts as
# once a day, although the real distance differs by some minutes.
#
def min_interval_minutes(expr, start=None):
    _check(expr)
    if is_sun_event(expr):
        return _MINUTES_PER_DAY
    start=start or datetime.datetime(2000, 1, 1)
    end=start+datetime.timedelta(days=_MAX_DAYS)
    it=croniter(expr, start)
    last=it.get_next(datetime.datetime)
    smallest=None
    for _ in range(_MAX_RUNS):
        current=it.get_next(datetime.datetime)
        gap=(current-last).total_seconds()/60
        if smallest==None or gap<smallest:
            smallest=gap
        if smallest<=1 or current>end:
            break
        last=current
    return int(smallest) if smallest!=None else None


#
# Wall-clock time without time zone, as stored in the database
#
def to_db(value):
    return value.replace(tzinfo=None, microsecond=0)


#
# Value of a datetime column (datetime, text or empty) as naive datetime, None if empty
#
def from_db(value):
    if value in (None, ''):
        return None
    if isinstance(value, datetime.datetime):
        return value.replace(tzinfo=None)
    return datetime.datetime.fromisoformat(str(value)).replace(tzinfo=None)
