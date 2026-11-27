"""The one place the API asks what day it is.

Every rule that depends on the date (due dates, overdue, fines, hold expiry)
calls clock.today(), so the tests can pretend it is any day they like.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app import config


def today() -> date:
    return datetime.now(ZoneInfo(config.TIMEZONE)).date()
