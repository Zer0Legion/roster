from datetime import date, datetime, time, timedelta
from enum import Enum
import logging


class ShiftKind(str, Enum):
    REGULAR = "REGULAR"
    NIGHT = "NIGHT"
    RECOVERY = "RECOVERY"


class ShiftPeriod(str, Enum):
    AM = "AM"
    PM = "PM"
    NIGHT = "NIGHT"
    OFF = "OFF"
    LEAVE = "LEAVE"
    TRAINING = "TRAINING"
    PUBLIC_HOLIDAY = "PUBLIC_HOLIDAY"
    UNAVAILABLE = "UNAVAILABLE"


class Shift:
    class SHIFT_TYPE(str, Enum):
        SHIFT = "SHIFT"
        TRAINING = "TRAINING"
        LEAVE = "LEAVE"
        OFF = "OFF"
        PUBLIC_HOLIDAY = "PUBLIC_HOLIDAY"
        UNAVAILABLE = "UNAVAILABLE"

    def __init__(
        self,
        shift_id,
        start_time,
        end_time,
        shift_type,
        kind: ShiftKind | str | None = None,
    ):
        logging.debug(
            "Initializing Shift: %s, %s, %s, %s",
            shift_id,
            start_time,
            end_time,
            shift_type,
        )

        self.shift_id = str(shift_id).strip()
        self.start_time = self._to_time(start_time or "00:00")
        self.end_time = self._to_time(end_time or "00:00")
        self.duration = self._calculate_duration()

        try:
            raw_type = (
                shift_type.value
                if isinstance(shift_type, Enum)
                else str(shift_type).strip()
            )
            self.shift_type = self.SHIFT_TYPE(raw_type)
        except ValueError:
            raise ValueError("Invalid shift type")

        self.kind = self._resolve_kind(kind)
        self.period = self._resolve_period()

    def _resolve_kind(self, kind: ShiftKind | str | None) -> ShiftKind:
        if isinstance(kind, ShiftKind):
            return kind
        if kind is not None and str(kind).strip():
            try:
                return ShiftKind(str(kind).strip().upper())
            except ValueError:
                raise ValueError("Invalid shift kind")

        if self.shift_type == self.SHIFT_TYPE.SHIFT and self.end_time < self.start_time:
            return ShiftKind.NIGHT
        if (
            self.shift_type == self.SHIFT_TYPE.OFF
            and self.shift_id.upper() == "SD"
        ):
            return ShiftKind.RECOVERY
        return ShiftKind.REGULAR

    def _resolve_period(self) -> ShiftPeriod:
        if self.shift_type == self.SHIFT_TYPE.OFF:
            return ShiftPeriod.OFF
        if self.shift_type == self.SHIFT_TYPE.LEAVE:
            return ShiftPeriod.LEAVE
        if self.shift_type == self.SHIFT_TYPE.TRAINING:
            return ShiftPeriod.TRAINING
        if self.shift_type == self.SHIFT_TYPE.PUBLIC_HOLIDAY:
            return ShiftPeriod.PUBLIC_HOLIDAY
        if self.shift_type == self.SHIFT_TYPE.UNAVAILABLE:
            return ShiftPeriod.UNAVAILABLE
        if self.kind == ShiftKind.NIGHT or self.end_time < self.start_time:
            return ShiftPeriod.NIGHT
        if self.start_time < time(12, 0):
            return ShiftPeriod.AM
        return ShiftPeriod.PM

    @staticmethod
    def _to_time(value):
        if isinstance(value, time):
            return value
        if isinstance(value, datetime):
            return value.time()
        cleaned = str(value).strip()
        if not cleaned:
            return time(0, 0)
        return datetime.strptime(cleaned, "%H:%M").time()

    def _calculate_duration(self):
        start = datetime.combine(date.min, self.start_time)
        end = datetime.combine(date.min, self.end_time)

        # Handle cases where the shift crosses midnight
        if end < start:
            end += timedelta(days=1)

        return (end - start).total_seconds() / 3600

    def __str__(self):
        start = self.start_time.strftime("%H:%M")
        end = self.end_time.strftime("%H:%M")
        return f"Shift({self.shift_id}: {start}-{end} ({self.duration}h))"

