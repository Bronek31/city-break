"""Free-time windows: weekends and Polish public holidays, around work hours."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import holidays


@dataclass(frozen=True)
class Window:
    first_free: date          # first free day (Sat or a holiday)
    last_free: date           # last free day
    leave_home: datetime      # earliest moment to leave home
    back_home: datetime       # latest moment to be back home
    holiday_names: tuple[str, ...] = ()

    @property
    def free_days(self) -> int:
        return (self.last_free - self.first_free).days + 1

    @property
    def is_long(self) -> bool:
        return self.free_days > 2


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def free_windows(start: date, weeks: int, work_start: str, work_end: str,
                 now: datetime | None = None, back_home_by: str | None = None) -> list[Window]:
    """Blocks of consecutive free days that begin after `start` and within `weeks`.

    `now` clamps the earliest departure of a window that has already begun.
    """
    end = start + timedelta(weeks=weeks)
    pl = holidays.country_holidays("PL", years=range(start.year, end.year + 2))

    def free(d: date) -> bool:
        return d.weekday() >= 5 or d in pl

    out: list[Window] = []
    d = start
    while free(d) and free(d - timedelta(days=1)):  # started inside a free block: go to its first day
        d -= timedelta(days=1)
    while d <= end:
        if free(d) and not free(d - timedelta(days=1)):
            last = d
            while free(last + timedelta(days=1)):
                last += timedelta(days=1)
            names = tuple(dict.fromkeys(pl.get(x) for x in _days(d, last) if x in pl))  # in date order
            out.append(Window(
                first_free=d,
                last_free=last,
                leave_home=max(datetime.combine(d - timedelta(days=1), _hm(work_end)),
                               now or datetime.min),
                back_home=(datetime.combine(last, _hm(back_home_by)) if back_home_by
                           else datetime.combine(last + timedelta(days=1), _hm(work_start))),
                holiday_names=names,
            ))
            d = last
        d += timedelta(days=1)
    return out


def _days(a: date, b: date):
    while a <= b:
        yield a
        a += timedelta(days=1)
