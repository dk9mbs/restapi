import builtins
import datetime
import unittest
from unittest import mock

import api_lib_cron as cron
import api_lib_sun as sun

#
# Sun events $sunrise/$sunset for api_schedule (docs/plugins.md, "Zeitplan mit Cron"),
# no database. Location: 51.0 N, 10.0 E.
#
TZ=cron.timezone("Europe/Berlin")
LOCATION=(51.0, 10.0)
NORTH=(78.2, 15.6)      # polar day and polar night


def local(*args):
    return datetime.datetime(*args, tzinfo=TZ)


class FakeApi:
    def __init__(self, latitude, longitude):
        self._values={sun.SETTING_LATITUDE: latitude, sun.SETTING_LONGITUDE: longitude}
        self.setting=self

    def get_value(self, name, default_value=''):
        value=self._values.get(name)
        return default_value if value==None else value


class TestApiLibSun(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(sun.parse("$sunrise"), ("sunrise", 0))
        self.assertEqual(sun.parse("$sunset"), ("sunset", 0))
        self.assertEqual(sun.parse("$sunset-30"), ("sunset", -30))
        self.assertEqual(sun.parse("$sunrise+15"), ("sunrise", 15))
        self.assertEqual(sun.parse("$sunrise+720"), ("sunrise", 720))

    def test_invalid(self):
        for expr in ("sunset", "@sunset", "$noon", "$sunset30", "$sunset -30", "$sunset-", "$sunset+721",
                "$sunset+1000", "$sunset\n", "$sunset * * * *", "", None, 5):
            self.assertIsNone(sun.parse(expr), expr)
            self.assertFalse(cron.is_valid(expr), expr)

    def test_prev_and_next(self):
        # sunrise 08:23:13, sunset 16:18:56 on 27.12.2026
        now=local(2026, 12, 27, 12, 0)
        self.assertEqual(cron.prev("$sunrise", now, LOCATION), local(2026, 12, 27, 8, 23))
        self.assertEqual(cron.next("$sunset", now, LOCATION), local(2026, 12, 27, 16, 18))
        self.assertEqual(cron.next("$sunset-30", now, LOCATION), local(2026, 12, 27, 15, 48))
        self.assertEqual(cron.prev("$sunrise+15", now, LOCATION), local(2026, 12, 27, 8, 38))
        self.assertEqual(cron.prev("$sunset", now, LOCATION).date(), datetime.date(2026, 12, 26))
        self.assertEqual(cron.next("$sunrise", now, LOCATION).date(), datetime.date(2026, 12, 28))

    def test_current_minute_is_due(self):
        self.assertEqual(cron.prev("$sunset", local(2026, 12, 27, 16, 18, 0), LOCATION), local(2026, 12, 27, 16, 18))
        self.assertEqual(cron.prev("$sunset", local(2026, 12, 27, 16, 17, 59), LOCATION).day, 26)
        self.assertEqual(cron.next("$sunset", local(2026, 12, 27, 16, 18, 5), LOCATION).day, 28)

    def test_offset_over_midnight(self):
        # sunset 21:37 on 21.06.2027, +180 minutes: 00:37 on the next day
        self.assertEqual(cron.prev("$sunset+180", local(2027, 6, 22, 1, 0), LOCATION), local(2027, 6, 22, 0, 37))
        self.assertEqual(cron.next("$sunset+180", local(2027, 6, 22, 0, 10), LOCATION), local(2027, 6, 22, 0, 37))
        # sunrise 05:05, -360 minutes: 23:05 on the day before
        self.assertEqual(cron.prev("$sunrise-360", local(2027, 6, 20, 23, 30), LOCATION), local(2027, 6, 20, 23, 5))

    def test_summer_time(self):
        self.assertEqual(cron.next("$sunrise", local(2027, 3, 27, 12, 0), LOCATION), local(2027, 3, 28, 7, 5))
        self.assertEqual(cron.next("$sunrise", local(2027, 10, 30, 12, 0), LOCATION), local(2027, 10, 31, 7, 10))

    def test_one_date_per_day(self):
        now=local(2027, 1, 1, 0, 0)
        for i in range(365):
            date=cron.next("$sunset", now, LOCATION)
            self.assertEqual(date.date(), datetime.date(2027, 1, 1)+datetime.timedelta(days=i))
            self.assertEqual(cron.prev("$sunset", date, LOCATION), date)
            now=date

    def test_polar_night(self):
        self.assertEqual(cron.prev("$sunset", local(2026, 12, 27, 12, 0), NORTH).month, 10)
        self.assertEqual(cron.next("$sunrise", local(2026, 12, 27, 12, 0), NORTH).month, 2)

    def test_min_interval(self):
        self.assertEqual(cron.min_interval_minutes("$sunset-30"), 1440)

    def test_location(self):
        self.assertEqual(cron.location(FakeApi("51.0", " 10,5 "), "$sunset"), (51.0, 10.5))
        self.assertEqual(cron.location(FakeApi("0", "0"), "$sunset"), (0.0, 0.0))
        for latitude, longitude in (("", "10"), (None, "10"), ("51", ""), ("x", "10"), ("91", "10"), ("51", "181"), ("nan", "10")):
            with self.assertRaises(ValueError):
                cron.location(FakeApi(latitude, longitude), "$sunset")
        # a cron expression needs no location
        self.assertIsNone(cron.location(FakeApi("", ""), "0 7 * * *"))

    def test_without_location(self):
        with self.assertRaises(ValueError):
            cron.next("$sunset", local(2027, 1, 1, 0, 0))

    def test_without_astral(self):
        original=builtins.__import__
        def no_astral(name, *args, **kwargs):
            if name.startswith("astral"):
                raise ImportError(name)
            return original(name, *args, **kwargs)
        with mock.patch.object(builtins, '__import__', side_effect=no_astral):
            with self.assertRaisesRegex(ValueError, "astral"):
                cron.next("$sunset", local(2027, 1, 1, 0, 0), LOCATION)
            self.assertEqual(cron.next("0 7 * * *", local(2027, 1, 1, 0, 0)), local(2027, 1, 1, 7, 0))


if __name__ == '__main__':
    unittest.main()
