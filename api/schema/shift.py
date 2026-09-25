from datetime import date, datetime, time, timedelta


class Shift:
    def __init__(self, shift_id, start_time, end_time):
        self.shift_id = shift_id
        self.start_time = self._to_time(start_time)
        self.end_time = self._to_time(end_time)
        self.duration = self._calculate_duration()

    @staticmethod
    def _to_time(value):
        if isinstance(value, time):
            return value
        if isinstance(value, datetime):
            return value.time()
        return datetime.strptime(str(value), "%H:%M").time()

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
