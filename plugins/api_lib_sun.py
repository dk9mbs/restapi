#
# Helper module (no execute): sunrise and sunset for api_schedule, used by
# api_lib_cron (docs/plugins.md, "Sonnenaufgang und Sonnenuntergang").
# Encapsulates astral.
#
# Expressions: $sunrise, $sunset, optionally with an offset in minutes,
# e.g. $sunset-30 or $sunrise+15.
#
import datetime
import math
import re

SETTING_LATITUDE="core.location.latitude"
SETTING_LONGITUDE="core.location.longitude"

MAX_OFFSET_MINUTES=720

_EXPRESSION=re.compile(r"\$(sunrise|sunset)([+-][0-9]{1,3})?")

# beyond the polar circles the sun does not rise or set for months
_MAX_DAYS=370


#
# ("sunrise"|"sunset", offset in minutes), None if expr is no sun event
#
def parse(expr):
    match=_EXPRESSION.fullmatch(expr) if isinstance(expr, str) else None
    if match==None:
        return None
    offset=int(match.group(2) or 0)
    if abs(offset)>MAX_OFFSET_MINUTES:
        return None
    return (match.group(1), offset)


def _coordinate(api, setting, limit):
    value=api.setting.get_value(setting, '')
    if value==None or str(value).strip()=="":
        raise ValueError(f"setting {setting} is empty")
    try:
        number=float(str(value).strip().replace(',', '.'))
    except ValueError:
        number=math.nan
    if not abs(number)<=limit:
        raise ValueError(f"setting {setting} is invalid: {value}")
    return number


#
# (latitude, longitude) of the instance from api_setting, ValueError if missing or invalid
#
def location(api):
    return (_coordinate(api, SETTING_LATITUDE, 90), _coordinate(api, SETTING_LONGITUDE, 180))


#
# Time of the event on this day with offset, full minute in UTC.
# None if the sun does not rise or set on this day.
# astral is imported here: schedules with a cron expression run without it.
#
def _event(name, offset, day, tz, location):
    try:
        from astral import Observer
        from astral.sun import sunrise, sunset
    except ImportError as err:
        raise ValueError("python package astral is missing, rebuild the venv") from err

    fn=sunrise if name=="sunrise" else sunset
    try:
        value=fn(Observer(*location), date=day, tzinfo=tz)
    except ValueError:
        return None
    value=value.astimezone(datetime.timezone.utc)+datetime.timedelta(minutes=offset)
    return value.replace(second=0, microsecond=0)


def _search(expr, now, location, days, matches):
    parsed=parse(expr)
    if parsed==None:
        raise ValueError(f"invalid sun event: {expr}")
    if location==None:
        raise ValueError(f"no location for {expr}")

    for day in days:
        value=_event(*parsed, now.date()+datetime.timedelta(days=day), now.tzinfo, location)
        if value!=None and matches(value):
            return value.astimezone(now.tzinfo)
    raise ValueError(f"no date for {expr} at this location")


#
# Latest date of the event at or before now (the current minute counts).
# One day ahead because of the offset: $sunrise-720 is on the evening before.
#
def prev(expr, now, location):
    utc=now.astimezone(datetime.timezone.utc)
    return _search(expr, now, location, range(1, -_MAX_DAYS, -1), lambda value: value<=utc)


#
# First date of the event after now
#
def next(expr, now, location):
    utc=now.astimezone(datetime.timezone.utc)
    return _search(expr, now, location, range(-1, _MAX_DAYS), lambda value: value>utc)
