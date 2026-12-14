import datetime
import unittest

import api_lib_cron as cron

#
# Helper module api_lib_cron (docs/core-ai-preparation.md, 5), no database
#
TZ=cron.timezone("Europe/Berlin")

def local(*args):
    return datetime.datetime(*args, tzinfo=TZ)


class TestApiLibCron(unittest.TestCase):
    def test_is_valid(self):
        for expr in ("* * * * *", "0 7 * * 1-5", "*/15 6-22 * * *", "30 2 1 1 *"):
            self.assertTrue(cron.is_valid(expr), expr)
        for expr in ("", "61 * * * *", "* * * *", "* * * * * *", "abc", None, "0 25 * * *"):
            self.assertFalse(cron.is_valid(expr), expr)

    def test_prev_and_next(self):
        now=local(2027, 1, 13, 18, 0, 30)    # Wednesday
        self.assertEqual(cron.prev("0 7 * * 1-5", now), local(2027, 1, 13, 7, 0))
        self.assertEqual(cron.next("0 7 * * 1-5", now), local(2027, 1, 14, 7, 0))
        # the current minute counts as due
        self.assertEqual(cron.prev("0 18 * * *", now), local(2027, 1, 13, 18, 0))
        self.assertEqual(cron.prev("* * * * *", now), local(2027, 1, 13, 18, 0))
        # weekend: last Friday
        self.assertEqual(cron.prev("0 7 * * 1-5", local(2027, 1, 16, 12, 0)), local(2027, 1, 15, 7, 0))

    def test_invalid_raises(self):
        for fn in (cron.prev, cron.next):
            with self.assertRaises(ValueError):
                fn("61 * * * *", local(2027, 1, 1, 0, 0))
        with self.assertRaises(ValueError):
            cron.min_interval_minutes("x")
        with self.assertRaises(ValueError):
            cron.timezone("Mars/Olympus")

    def test_min_interval(self):
        self.assertEqual(cron.min_interval_minutes("* * * * *"), 1)
        self.assertEqual(cron.min_interval_minutes("*/5 * * * *"), 5)
        self.assertEqual(cron.min_interval_minutes("0,10 * * * *"), 10)
        self.assertEqual(cron.min_interval_minutes("0 * * * *"), 60)
        self.assertEqual(cron.min_interval_minutes("0 7 * * 1-5"), 1440)
        self.assertEqual(cron.min_interval_minutes("0 7,8 * * *"), 60)

    def test_summer_time_start(self):
        # 28.03.2027: 02:00 -> 03:00, a date in the skipped hour runs once at 03:00
        self.assertEqual(cron.next("30 2 * * *", local(2027, 3, 27, 12, 0)), local(2027, 3, 28, 3, 0))
        due=cron.prev("30 2 * * *", local(2027, 3, 28, 3, 10))
        self.assertEqual(cron.to_db(due), datetime.datetime(2027, 3, 28, 3, 0))
        # the day before and after as usual
        self.assertEqual(cron.to_db(cron.prev("30 2 * * *", local(2027, 3, 29, 3, 0))), datetime.datetime(2027, 3, 29, 2, 30))

    def test_summer_time_end(self):
        # 31.10.2027: 03:00 -> 02:00, the wall-clock date 02:30 occurs twice,
        # in the database both are the same value, so the scheduler runs once
        first=cron.prev("30 2 * * *", datetime.datetime(2027, 10, 31, 2, 40, tzinfo=TZ, fold=0))
        second=cron.prev("30 2 * * *", datetime.datetime(2027, 10, 31, 2, 40, tzinfo=TZ, fold=1))
        self.assertEqual(cron.to_db(first), cron.to_db(second))

    def test_db_values(self):
        self.assertIsNone(cron.from_db(None))
        self.assertIsNone(cron.from_db(''))
        value=datetime.datetime(2027, 1, 13, 7, 0)
        self.assertEqual(cron.from_db(value), value)
        self.assertEqual(cron.from_db("2027-01-13 07:00:00"), value)
        self.assertEqual(cron.to_db(local(2027, 1, 13, 7, 0, 5, 300)), datetime.datetime(2027, 1, 13, 7, 0, 5))


if __name__ == '__main__':
    unittest.main()
