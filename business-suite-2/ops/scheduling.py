"""#54 Appointment/booking system (salons, clinics, tutors) and #55 staff
scheduling with geofenced attendance — grouped together since both are
"assign a person to a time slot, then verify/remind" problems."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class Appointment:
    customer_name: str
    service: str
    start_time: datetime
    duration_minutes: int

    @property
    def end_time(self) -> datetime:
        return self.start_time + timedelta(minutes=self.duration_minutes)


def has_conflict(appointments: list[Appointment], new_appt: Appointment) -> bool:
    return any(new_appt.start_time < a.end_time and a.start_time < new_appt.end_time for a in appointments)


def upcoming_reminders(appointments: list[Appointment], within_minutes: int = 60,
                        now: datetime | None = None) -> list[Appointment]:
    now = now or datetime.now()
    return [a for a in appointments if now <= a.start_time <= now + timedelta(minutes=within_minutes)]


@dataclass
class Shift:
    employee: str
    start_time: datetime
    end_time: datetime


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def verify_geofenced_checkin(employee_lat: float, employee_lon: float,
                              site_lat: float, site_lon: float, radius_meters: float = 150.0) -> dict:
    distance = haversine_meters(employee_lat, employee_lon, site_lat, site_lon)
    return {"distance_meters": round(distance, 1), "within_geofence": distance <= radius_meters}


def attendance_summary(shifts: list[Shift], scheduled_hours_per_shift: float = 8.0) -> dict[str, float]:
    by_employee: dict[str, float] = {}
    for s in shifts:
        hours = (s.end_time - s.start_time).total_seconds() / 3600
        by_employee[s.employee] = by_employee.get(s.employee, 0.0) + hours
    return {emp: round(hrs, 2) for emp, hrs in by_employee.items()}
