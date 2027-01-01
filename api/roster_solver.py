import calendar
import datetime
import math
import re
import time
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd
from ortools.sat.python import cp_model

from api.loader import RosterConfig
from api.schema.shift import Shift, ShiftKind, ShiftPeriod
from api.schema.staff import Staff


# Built-in high-priority anchor codes that can appear in Requests even if not listed in Shifts tab.
# Format: CODE -> (shift_type, duration_hours, is_post_leave_protected)
BUILTIN_ANCHOR_CODES: dict[str, tuple[str, float, bool]] = {
    "AL": ("LEAVE", 8.0, True),
    "AL2": ("LEAVE", 8.0, True),
    "ML": ("LEAVE", 8.0, True),
    "ML2": ("LEAVE", 8.0, True),
    "CCL": ("LEAVE", 8.0, False),
    "CCL2": ("LEAVE", 8.0, False),
    "TL": ("TRAINING", 8.0, False),
    "TL2": ("TRAINING", 8.0, False),
    "PH": ("PUBLIC_HOLIDAY", 8.0, False),
    "Z": ("UNAVAILABLE", 0.0, False),
}

ANCHOR_SHIFT_TYPES = {"LEAVE", "TRAINING", "PUBLIC_HOLIDAY", "UNAVAILABLE"}
PAID_ANCHOR_TYPES = {"LEAVE", "TRAINING", "PUBLIC_HOLIDAY"}
POST_LEAVE_PROTECTED_CODES = {"AL", "AL2", "ML", "ML2"}

_REQUEST_TOKEN_RE = re.compile(r"^([A-Za-z0-9/ ]+?)(?::(\d+))?$")


@dataclass(frozen=True)
class ConstraintLayer:
    name: str
    priority: int
    mandatory: bool
    apply_hard: Callable
    apply_soft: Callable | None = None
    description: str = ""


@dataclass
class RosterModelContext:
    model: cp_model.CpModel
    staff: list
    year: int
    month: int
    num_days: int
    requests_df: pd.DataFrame
    shift_hours: dict[str, int]
    work_shifts: list[str]
    off_shifts: list[str]
    leave_shifts: list[str]
    training_shifts: list[str]
    ph_shifts: list[str]
    unavailable_shifts: list[str]
    assignable_shifts: list[str]
    am_shifts: list[str]
    pm_shifts: list[str]
    night_shift_id: str | None
    recovery_shift_id: str | None
    regular_off_shift_id: str | None
    shifts_map: dict
    is_n_start: dict
    fixed_assignments: dict[tuple, str] = field(default_factory=dict)
    soft_requests: list[tuple] = field(default_factory=list)
    soft_penalties: list = field(default_factory=list)
    slack_trackers: dict[str, list[tuple[str, object]]] = field(default_factory=dict)
    hours_target: float = 160.0
    hours_variance: float = 0.0
    ward_mode: bool = False
    occasional_shift_ids: tuple[str, ...] = ("A1", "A10")
    request_priority_higher_is_more_important: bool = True
    min_am_staff: int = 6
    min_pm_staff: int = 6
    min_nd_staff: int = 4
    max_nd_staff: int = 5
    min_rn_per_shift: int = 3

    @property
    def anchor_shifts(self) -> list[str]:
        return (
            self.leave_shifts
            + self.training_shifts
            + self.ph_shifts
            + self.unavailable_shifts
        )

    @property
    def paid_anchor_shifts(self) -> list[str]:
        return self.leave_shifts + self.training_shifts + self.ph_shifts

    @property
    def paid_shifts(self) -> list[str]:
        return self.work_shifts + self.paid_anchor_shifts

    @property
    def non_working_shifts(self) -> list[str]:
        return self.off_shifts + self.unavailable_shifts

    def add_slack_penalty(self, layer_name: str, label: str, var, weight: int = 10000):
        self.soft_penalties.append(-weight * var)
        self.slack_trackers.setdefault(layer_name, []).append((label, var))


@dataclass
class RosterSolveResult:
    dataframe: pd.DataFrame | None
    applied_groups: list[str]
    failed_group: str | None
    relaxed_groups: list[str] = field(default_factory=list)
    skipped_groups: list[str] = field(default_factory=list)
    violations: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _duration_to_minutes(duration) -> int:
    return int(round(float(duration) * 60))


def _shift_type_str(shift) -> str:
    raw = getattr(shift, "shift_type", "")
    return raw.value if hasattr(raw, "value") else str(raw).strip().upper()


def _shift_kind(shift) -> ShiftKind:
    kind = getattr(shift, "kind", None)
    if isinstance(kind, ShiftKind):
        return kind
    if kind:
        try:
            return ShiftKind(str(kind).strip().upper())
        except ValueError:
            pass
    return ShiftKind.REGULAR


def _shift_period(shift) -> ShiftPeriod:
    period = getattr(shift, "period", None)
    if isinstance(period, ShiftPeriod):
        return period
    st = _shift_type_str(shift)
    if st == "OFF":
        return ShiftPeriod.OFF
    if st == "LEAVE":
        return ShiftPeriod.LEAVE
    if st == "TRAINING":
        return ShiftPeriod.TRAINING
    if st == "PUBLIC_HOLIDAY":
        return ShiftPeriod.PUBLIC_HOLIDAY
    if st == "UNAVAILABLE":
        return ShiftPeriod.UNAVAILABLE
    if _shift_kind(shift) == ShiftKind.NIGHT:
        return ShiftPeriod.NIGHT
    start_time = getattr(shift, "start_time", None)
    end_time = getattr(shift, "end_time", None)
    if start_time is not None and end_time is not None and end_time < start_time:
        return ShiftPeriod.NIGHT
    if start_time is not None and start_time < datetime.time(12, 0):
        return ShiftPeriod.AM
    sid = str(getattr(shift, "shift_id", "")).strip().upper()
    if sid.startswith("A"):
        return ShiftPeriod.AM
    if sid.startswith("P"):
        return ShiftPeriod.PM
    if sid.startswith("N"):
        return ShiftPeriod.NIGHT
    return ShiftPeriod.AM


def _extract_request_code_and_priority(raw_val) -> tuple[str, int | None] | None:
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return None
    cleaned = str(raw_val).strip()
    if not cleaned:
        return None
    # Strip trailing non-alphanumeric annotation footnotes (e.g. "A8:1#" or "AL2!&" from FTO exports)
    base_token = cleaned.splitlines()[0].strip()
    match = _REQUEST_TOKEN_RE.match(base_token)
    if match:
        code = match.group(1).strip()
        prio = int(match.group(2)) if match.group(2) is not None else None
        return code, prio
    # Fallback: strip trailing punctuation symbols after code[:prio]
    m2 = re.match(r"^([A-Za-z0-9/ ]+?)(?::(\d+))?[^A-Za-z0-9]*$", base_token)
    if m2:
        code = m2.group(1).strip()
        prio = int(m2.group(2)) if m2.group(2) is not None else None
        return code, prio
    return base_token, None


def _discover_dynamic_anchors(
    requests_df: pd.DataFrame | None,
    num_days: int,
    existing_shift_ids: set[str],
) -> list[tuple[str, str, float]]:
    """Find built-in anchor codes (ML2, TL2, CCL2, PH, Z, etc.) used in Requests but absent from Shifts."""
    if requests_df is None or requests_df.empty:
        return []
    existing_upper = {sid.upper() for sid in existing_shift_ids}
    found: dict[str, tuple[str, str, float]] = {}

    for day in range(1, num_days + 1):
        col = str(day) if str(day) in requests_df.columns else (day if day in requests_df.columns else None)
        if col is None:
            continue
        for raw_val in requests_df[col].tolist():
            parsed = _extract_request_code_and_priority(raw_val)
            if parsed is None:
                continue
            code, _ = parsed
            upper = code.upper()
            if upper in BUILTIN_ANCHOR_CODES and upper not in existing_upper and upper not in found:
                st, hrs, _ = BUILTIN_ANCHOR_CODES[upper]
                found[upper] = (upper, st, hrs)

    return list(found.values())


def _build_shift_catalog(shifts, requests_df: pd.DataFrame | None = None, num_days: int = 31):
    shift_hours: dict[str, int] = {}
    work_shifts: list[str] = []
    off_shifts: list[str] = []
    leave_shifts: list[str] = []
    training_shifts: list[str] = []
    ph_shifts: list[str] = []
    unavailable_shifts: list[str] = []
    am_shifts: list[str] = []
    pm_shifts: list[str] = []
    night_shift_id: str | None = None
    recovery_shift_id: str | None = None
    regular_off_shift_id: str | None = None

    for shift in shifts:
        sid = shift.shift_id
        shift_hours[sid] = _duration_to_minutes(shift.duration)
        st = _shift_type_str(shift)
        kind = _shift_kind(shift)
        period = _shift_period(shift)

        if st == "SHIFT":
            work_shifts.append(sid)
            if kind == ShiftKind.NIGHT or period == ShiftPeriod.NIGHT:
                if night_shift_id is None:
                    night_shift_id = sid
            elif period == ShiftPeriod.AM:
                am_shifts.append(sid)
            elif period == ShiftPeriod.PM:
                pm_shifts.append(sid)
        elif st == "OFF":
            off_shifts.append(sid)
            if kind == ShiftKind.RECOVERY and recovery_shift_id is None:
                recovery_shift_id = sid
            elif kind != ShiftKind.RECOVERY and regular_off_shift_id is None:
                regular_off_shift_id = sid
        elif st == "LEAVE":
            leave_shifts.append(sid)
        elif st == "TRAINING":
            training_shifts.append(sid)
        elif st == "PUBLIC_HOLIDAY":
            ph_shifts.append(sid)
        elif st == "UNAVAILABLE":
            unavailable_shifts.append(sid)

    # Register any built-in anchor codes (ML2, TL2, CCL2, PH, Z) referenced in Requests
    for code, st, hrs in _discover_dynamic_anchors(requests_df, num_days, set(shift_hours)):
        shift_hours[code] = _duration_to_minutes(hrs)
        if st == "LEAVE":
            leave_shifts.append(code)
        elif st == "TRAINING":
            training_shifts.append(code)
        elif st == "PUBLIC_HOLIDAY":
            ph_shifts.append(code)
        elif st == "UNAVAILABLE":
            unavailable_shifts.append(code)

    if regular_off_shift_id is None and off_shifts:
        regular_off_shift_id = off_shifts[0]

    assignable_shifts = (
        work_shifts
        + off_shifts
        + leave_shifts
        + training_shifts
        + ph_shifts
        + unavailable_shifts
    )
    return (
        shift_hours,
        work_shifts,
        off_shifts,
        leave_shifts,
        training_shifts,
        ph_shifts,
        unavailable_shifts,
        assignable_shifts,
        am_shifts,
        pm_shifts,
        night_shift_id,
        recovery_shift_id,
        regular_off_shift_id,
    )


def _staff_key(person):
    return getattr(person, "ward_sn", person)


def _staff_name(person) -> str:
    return str(getattr(person, "name", str(person))).strip()


def _person_hours_target(person, default_hours: float = 160.0) -> float:
    raw = getattr(person, "hours_per_month", None)
    if raw is None:
        return float(default_hours)
    if isinstance(raw, float) and math.isnan(raw):
        return float(default_hours)
    if isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned:
            return float(default_hours)
        return float(cleaned)
    return float(raw)


def _is_named(person, keyword: str) -> bool:
    pattern = r"\b" + re.escape(keyword.strip()).replace(r"\ ", r"\s+") + r"\b"
    return bool(re.search(pattern, _staff_name(person), flags=re.IGNORECASE))


def _parse_requests(
    staff,
    num_days: int,
    requests_df: pd.DataFrame | None,
    assignable_shifts: list[str],
    am_shifts: list[str],
    pm_shifts: list[str],
    night_shift_id: str | None,
    recovery_shift_id: str | None,
    regular_off_shift_id: str | None,
    anchor_shifts: list[str],
    request_priority_higher_is_more_important: bool = True,
):
    """Parse Requests into high-priority fixed anchors (AL2/ML2/TL/TL2/CCL2/PH/Z) and weighted soft requests."""
    fixed_assignments: dict[tuple, str] = {}
    soft_requests: list[tuple] = []

    if requests_df is None or requests_df.empty or "Name of Staff" not in requests_df.columns:
        return fixed_assignments, soft_requests

    cleaned_df = requests_df.copy()
    cleaned_df["Name of Staff"] = cleaned_df["Name of Staff"].astype(str).str.strip()
    cleaned_df = cleaned_df[cleaned_df["Name of Staff"] != ""]
    req_lookup = (
        cleaned_df.drop_duplicates(subset=["Name of Staff"])
        .set_index("Name of Staff")
        .to_dict("index")
    )

    assignable_set = set(assignable_shifts)
    assignable_upper = {s.upper(): s for s in assignable_shifts}
    anchor_set = set(anchor_shifts)

    for person in staff:
        person_name = _staff_name(person)
        person_key = _staff_key(person)
        request = req_lookup.get(person_name)
        if not request:
            continue

        for day in range(1, num_days + 1):
            raw_val = request.get(str(day))
            if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
                raw_val = request.get(day)
            parsed = _extract_request_code_and_priority(raw_val)
            if parsed is None:
                continue

            code, prio = parsed
            if prio is None:
                weight = 1000
            elif request_priority_higher_is_more_important:
                weight = 1000 + min(prio, 10) * 100
            else:
                weight = 1000 + max(0, 10 - prio) * 100

            if code in assignable_set:
                if code in anchor_set:
                    fixed_assignments[(person_key, day)] = code
                else:
                    soft_requests.append((person_key, day, [code], weight))
                continue

            upper = code.upper()
            if upper in assignable_upper:
                matched = assignable_upper[upper]
                if matched in anchor_set:
                    fixed_assignments[(person_key, day)] = matched
                else:
                    soft_requests.append((person_key, day, [matched], weight))
                continue

            if upper in {"DO", "RD", "OFF", "DO/RD"} and regular_off_shift_id:
                soft_requests.append((person_key, day, [regular_off_shift_id], weight))
            elif upper == "SD" and recovery_shift_id:
                soft_requests.append((person_key, day, [recovery_shift_id], weight))
            elif upper in {"A", "AM"} and am_shifts:
                soft_requests.append((person_key, day, list(am_shifts), weight))
            elif upper in {"P", "PM"} and pm_shifts:
                soft_requests.append((person_key, day, list(pm_shifts), weight))
            elif upper in {"N", "ND"} and night_shift_id:
                soft_requests.append((person_key, day, [night_shift_id], weight))

    return fixed_assignments, soft_requests


def _create_boolean_variables(model, staff, num_days, assignable_shifts):
    shifts_map = {}
    is_n_start = {}

    for person in staff:
        person_key = _staff_key(person)
        for day in range(1, num_days + 1):
            is_n_start[(person_key, day)] = model.new_bool_var(
                f"n_start_{person_key}_{day}"
            )
            for shift_id in assignable_shifts:
                shifts_map[(person_key, day, shift_id)] = model.new_bool_var(
                    f"shift_{person_key}_{day}_{shift_id}"
                )

    return shifts_map, is_n_start


def _create_model_context(
    staff,
    shifts,
    year: int,
    month: int,
    num_days: int,
    requests_df,
    hours_target: float = 160.0,
    hours_variance: float = 0.0,
    ward_mode: bool = False,
    occasional_shift_ids: tuple[str, ...] = ("A1", "A10"),
    request_priority_higher_is_more_important: bool = True,
    min_am_staff: int = 6,
    min_pm_staff: int = 6,
    min_nd_staff: int = 4,
    max_nd_staff: int = 5,
    min_rn_per_shift: int = 3,
) -> RosterModelContext:
    (
        shift_hours,
        work_shifts,
        off_shifts,
        leave_shifts,
        training_shifts,
        ph_shifts,
        unavailable_shifts,
        assignable_shifts,
        am_shifts,
        pm_shifts,
        night_shift_id,
        recovery_shift_id,
        regular_off_shift_id,
    ) = _build_shift_catalog(shifts, requests_df=requests_df, num_days=num_days)

    model = cp_model.CpModel()
    shifts_map, is_n_start = _create_boolean_variables(
        model, staff, num_days, assignable_shifts
    )
    anchor_shifts = leave_shifts + training_shifts + ph_shifts + unavailable_shifts
    fixed_assignments, soft_requests = _parse_requests(
        staff,
        num_days,
        requests_df,
        assignable_shifts,
        am_shifts,
        pm_shifts,
        night_shift_id,
        recovery_shift_id,
        regular_off_shift_id,
        anchor_shifts,
        request_priority_higher_is_more_important=request_priority_higher_is_more_important,
    )
    return RosterModelContext(
        model=model,
        staff=staff,
        year=year,
        month=month,
        num_days=num_days,
        requests_df=requests_df,
        shift_hours=shift_hours,
        work_shifts=work_shifts,
        off_shifts=off_shifts,
        leave_shifts=leave_shifts,
        training_shifts=training_shifts,
        ph_shifts=ph_shifts,
        unavailable_shifts=unavailable_shifts,
        assignable_shifts=assignable_shifts,
        am_shifts=am_shifts,
        pm_shifts=pm_shifts,
        night_shift_id=night_shift_id,
        recovery_shift_id=recovery_shift_id,
        regular_off_shift_id=regular_off_shift_id,
        shifts_map=shifts_map,
        is_n_start=is_n_start,
        fixed_assignments=fixed_assignments,
        soft_requests=soft_requests,
        hours_target=hours_target,
        hours_variance=hours_variance,
        ward_mode=ward_mode,
        occasional_shift_ids=tuple(occasional_shift_ids),
        request_priority_higher_is_more_important=request_priority_higher_is_more_important,
        min_am_staff=min_am_staff,
        min_pm_staff=min_pm_staff,
        min_nd_staff=min_nd_staff,
        max_nd_staff=max_nd_staff,
        min_rn_per_shift=min_rn_per_shift,
    )


# ---------------------------------------------------------------------------
# Constraint Layers (Fine-Grained, Priority-Ordered, with Soft Degradation)
# ---------------------------------------------------------------------------


def _apply_daily_group(context: RosterModelContext):
    has_night_shift = context.night_shift_id in context.assignable_shifts
    restricted_only_when_requested = set(context.anchor_shifts)

    for person in context.staff:
        person_key = _staff_key(person)
        for day in range(1, context.num_days + 1):
            context.model.add(
                sum(
                    context.shifts_map[(person_key, day, shift_id)]
                    for shift_id in context.assignable_shifts
                )
                == 1
            )

            fixed_shift = context.fixed_assignments.get((person_key, day))
            if fixed_shift is not None:
                context.model.add(
                    context.shifts_map[(person_key, day, fixed_shift)] == 1
                )
            else:
                for restricted_sid in restricted_only_when_requested:
                    context.model.add(
                        context.shifts_map[(person_key, day, restricted_sid)] == 0
                    )

            if has_night_shift:
                if day == 1:
                    context.model.add(
                        context.shifts_map[(person_key, day, context.night_shift_id)]
                        == context.is_n_start[(person_key, day)]
                    )
                else:
                    context.model.add(
                        context.shifts_map[(person_key, day, context.night_shift_id)]
                        == context.is_n_start[(person_key, day)]
                        + context.is_n_start[(person_key, day - 1)]
                    )
            else:
                context.model.add(context.is_n_start[(person_key, day)] == 0)

        # In ward mode, avoid an orphan 1-night shift on the final day of the month.
        if has_night_shift and context.ward_mode:
            context.model.add(context.is_n_start[(person_key, context.num_days)] == 0)


def _apply_night_recovery_group(context: RosterModelContext):
    if not {context.night_shift_id, context.recovery_shift_id}.issubset(
        context.assignable_shifts
    ):
        return False

    post_sd_off = (
        context.regular_off_shift_id
        if context.ward_mode and context.regular_off_shift_id in context.assignable_shifts
        else context.recovery_shift_id
    )
    requested_sd = {
        (pk, d)
        for pk, d, sids, _ in context.soft_requests
        if context.recovery_shift_id in sids
    }

    for person in context.staff:
        person_key = _staff_key(person)
        if context.ward_mode:
            # 2 nights (d, d+1) -> SD on d+2 (when in month) and DO/RD on d+3 (when in month)
            for day in range(1, context.num_days - 1):
                context.model.add(
                    context.shifts_map[(person_key, day + 2, context.recovery_shift_id)]
                    == 1
                ).OnlyEnforceIf(context.is_n_start[(person_key, day)])
                if day + 3 <= context.num_days:
                    context.model.add(
                        context.shifts_map[(person_key, day + 3, post_sd_off)] == 1
                    ).OnlyEnforceIf(context.is_n_start[(person_key, day)])

            # Day 1 carryover SD (from prior month's night shift) -> Day 2 DO/RD if unfixed
            if (
                (person_key, 1) in requested_sd
                and context.num_days >= 2
                and (person_key, 2) not in context.fixed_assignments
            ):
                context.model.add(
                    context.shifts_map[(person_key, 2, post_sd_off)] == 1
                ).OnlyEnforceIf(
                    context.shifts_map[(person_key, 1, context.recovery_shift_id)]
                )

            # Restrict SD to actual post-night sleep days (or Day 1 carryover if requested)
            if (
                context.regular_off_shift_id
                and context.regular_off_shift_id != context.recovery_shift_id
            ):
                for day in range(1, context.num_days + 1):
                    if day >= 3:
                        context.model.add(
                            context.shifts_map[
                                (person_key, day, context.recovery_shift_id)
                            ]
                            == context.is_n_start[(person_key, day - 2)]
                        )
                    elif (person_key, day) not in requested_sd:
                        context.model.add(
                            context.shifts_map[
                                (person_key, day, context.recovery_shift_id)
                            ]
                            == 0
                        )
        else:
            for day in range(1, context.num_days - 2):
                context.model.add(
                    context.shifts_map[(person_key, day + 2, context.recovery_shift_id)]
                    == 1
                ).OnlyEnforceIf(context.is_n_start[(person_key, day)])
                context.model.add(
                    context.shifts_map[(person_key, day + 3, context.recovery_shift_id)]
                    == 1
                ).OnlyEnforceIf(context.is_n_start[(person_key, day)])

    return True


def _apply_monthly_hours_group(context: RosterModelContext):
    paid_shifts = context.paid_shifts
    unavail_set = set(context.unavailable_shifts)
    variance_minutes = _duration_to_minutes(context.hours_variance)

    for person in context.staff:
        person_key = _staff_key(person)
        default_hours = context.hours_target
        if context.ward_mode and _is_named(person, "jan"):
            default_hours = min(default_hours, 128.0)
        hours_target = _person_hours_target(person, default_hours=default_hours)
        if context.ward_mode and _is_named(person, "jan"):
            hours_target = min(hours_target, 128.0)

        # Proportionally scale hours target if staff has Z (unavailable) days
        z_days = sum(
            1
            for d in range(1, context.num_days + 1)
            if context.fixed_assignments.get((person_key, d)) in unavail_set
        )
        if z_days > 0:
            hours_target = hours_target * (context.num_days - z_days) / context.num_days

        fixed_paid_minutes = sum(
            context.shift_hours[context.fixed_assignments[(person_key, d)]]
            for d in range(1, context.num_days + 1)
            if (person_key, d) in context.fixed_assignments
            and context.fixed_assignments[(person_key, d)] in paid_shifts
        )

        target_minutes = max(fixed_paid_minutes, _duration_to_minutes(hours_target))
        total_minutes = sum(
            context.shifts_map[(person_key, day, shift_id)]
            * context.shift_hours[shift_id]
            for day in range(1, context.num_days + 1)
            for shift_id in paid_shifts
        )

        if variance_minutes > 0:
            lower_bound = max(fixed_paid_minutes, target_minutes - variance_minutes)
            context.model.add(total_minutes >= lower_bound)
            context.model.add(total_minutes <= target_minutes)
        else:
            context.model.add(total_minutes == target_minutes)


def _countable_staff(context: RosterModelContext):
    return [
        person
        for person in context.staff
        if not getattr(person, "is_probation", False)
    ]


def _apply_ward_staffing_group(context: RosterModelContext):
    countable = _countable_staff(context)
    if not countable:
        return False

    rn_staff = [p for p in countable if getattr(p, "is_rn", False)]
    min_rn_am_pm = min(context.min_rn_per_shift, len(rn_staff))
    min_rn_nd = min(context.min_rn_per_shift, len(rn_staff))

    for day in range(1, context.num_days + 1):
        if context.am_shifts:
            am_total = sum(
                context.shifts_map[(_staff_key(p), day, sid)]
                for p in countable
                for sid in context.am_shifts
            )
            context.model.add(am_total >= context.min_am_staff)
            if len(countable) >= 18:
                context.model.add(am_total <= 16)
            if min_rn_am_pm > 0:
                am_rn = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in rn_staff
                    for sid in context.am_shifts
                )
                context.model.add(am_rn >= min_rn_am_pm)

        if context.pm_shifts:
            pm_total = sum(
                context.shifts_map[(_staff_key(p), day, sid)]
                for p in countable
                for sid in context.pm_shifts
            )
            context.model.add(pm_total >= context.min_pm_staff)
            if len(countable) >= 18:
                context.model.add(pm_total <= 16)
            if min_rn_am_pm > 0:
                pm_rn = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in rn_staff
                    for sid in context.pm_shifts
                )
                context.model.add(pm_rn >= min_rn_am_pm)

        if context.night_shift_id:
            nd_total = sum(
                context.shifts_map[(_staff_key(p), day, context.night_shift_id)]
                for p in countable
            )
            context.model.add(nd_total >= context.min_nd_staff)
            context.model.add(nd_total <= context.max_nd_staff)
            if min_rn_nd > 0:
                nd_rn = sum(
                    context.shifts_map[(_staff_key(p), day, context.night_shift_id)]
                    for p in rn_staff
                )
                context.model.add(nd_rn >= min_rn_nd)

    return True


def _apply_skill_mix_group(context: RosterModelContext):
    countable = _countable_staff(context)
    if not countable:
        return False

    skill_groups = [
        ("ssn", [p for p in countable if getattr(p, "is_ssn_and_above", False)]),
        ("chinese", [p for p in countable if getattr(p, "is_chinese_speaking", False)]),
        ("paeds", [p for p in countable if getattr(p, "is_paeds_enabled", False)]),
        ("picc", [p for p in countable if getattr(p, "has_picc", False)]),
        ("hlip", [p for p in countable if getattr(p, "has_hlip", False)]),
    ]
    shift_buckets = [
        bucket
        for bucket in [
            context.am_shifts,
            context.pm_shifts,
            [context.night_shift_id] if context.night_shift_id else [],
        ]
        if bucket
    ]
    if not shift_buckets:
        return False

    for day in range(1, context.num_days + 1):
        for bucket in shift_buckets:
            for _, qualified_staff in skill_groups:
                if not qualified_staff:
                    continue
                context.model.add(
                    sum(
                        context.shifts_map[(_staff_key(p), day, sid)]
                        for p in qualified_staff
                        for sid in bucket
                    )
                    >= 1
                )

    return True


def _apply_staff_restrictions(context: RosterModelContext, soft: bool = False):
    layer = "staff_restrictions"
    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)

        # All nurses: max 3 night shift cycles per roster
        if context.night_shift_id:
            n_cycles = sum(
                context.is_n_start[(person_key, day)]
                for day in range(1, context.num_days + 1)
            )
            if not soft:
                context.model.add(n_cycles <= 3)
            else:
                excess = context.model.new_int_var(0, 10, f"nd_gt3_{person_key}")
                context.model.add(n_cycles <= 3 + excess)
                context.add_slack_penalty(layer, f"{name}: ND cycles > 3", excess, 10000)

        # Komalatha: Only AM and ND shifts (no PM)
        if _is_named(person, "komalatha") and context.pm_shifts:
            pm_total = sum(
                context.shifts_map[(person_key, day, sid)]
                for day in range(1, context.num_days + 1)
                for sid in context.pm_shifts
            )
            if not soft:
                context.model.add(pm_total == 0)
            else:
                context.add_slack_penalty(layer, f"{name}: PM shifts assigned", pm_total, 10000)

        # Wei Loon: Max 3 PM shifts, max 1 round of ND shift (documented fallback: up to 2 ND, 4 PM)
        if _is_named(person, "wei loon"):
            if context.pm_shifts:
                pm_total = sum(
                    context.shifts_map[(person_key, day, sid)]
                    for day in range(1, context.num_days + 1)
                    for sid in context.pm_shifts
                )
                if not soft:
                    context.model.add(pm_total <= 3)
                else:
                    pm_over_3 = context.model.new_int_var(0, context.num_days, f"wl_pm3_{person_key}")
                    context.model.add(pm_total <= 3 + pm_over_3)
                    context.add_slack_penalty(layer, f"{name}: PM shifts > 3", pm_over_3, 2000)
                    pm_over_4 = context.model.new_int_var(0, context.num_days, f"wl_pm4_{person_key}")
                    context.model.add(pm_total <= 4 + pm_over_4)
                    context.add_slack_penalty(layer, f"{name}: PM shifts > 4", pm_over_4, 10000)
            if context.night_shift_id:
                wl_cycles = sum(
                    context.is_n_start[(person_key, day)]
                    for day in range(1, context.num_days + 1)
                )
                if not soft:
                    context.model.add(wl_cycles <= 1)
                else:
                    nd_over_1 = context.model.new_int_var(0, 10, f"wl_nd1_{person_key}")
                    context.model.add(wl_cycles <= 1 + nd_over_1)
                    context.add_slack_penalty(layer, f"{name}: ND cycles > 1 (fallback up to 2)", nd_over_1, 2000)
                    nd_over_2 = context.model.new_int_var(0, 10, f"wl_nd2_{person_key}")
                    context.model.add(wl_cycles <= 2 + nd_over_2)
                    context.add_slack_penalty(layer, f"{name}: ND cycles > 2", nd_over_2, 10000)

        # Jan: Fixed off days on Fri / Sat / Sun (Friday off can be sleep day)
        if _is_named(person, "jan") and context.non_working_shifts:
            for day in range(1, context.num_days + 1):
                weekday = datetime.date(context.year, context.month, day).weekday()
                if weekday in {4, 5, 6} and (person_key, day) not in context.fixed_assignments:
                    is_off = sum(
                        context.shifts_map[(person_key, day, sid)]
                        for sid in context.non_working_shifts
                    )
                    if not soft:
                        context.model.add(is_off == 1)
                    else:
                        viol = context.model.new_bool_var(f"jan_fri_sun_{day}")
                        context.model.add(is_off + viol >= 1)
                        context.add_slack_penalty(layer, f"{name}: working on Fri-Sun day {day}", viol, 10000)

        # Babylyn: Max 2 rounds of ND shift per roster
        if _is_named(person, "babylyn") and context.night_shift_id:
            b_cycles = sum(
                context.is_n_start[(person_key, day)]
                for day in range(1, context.num_days + 1)
            )
            if not soft:
                context.model.add(b_cycles <= 2)
            else:
                excess = context.model.new_int_var(0, 10, f"babylyn_nd2_{person_key}")
                context.model.add(b_cycles <= 2 + excess)
                context.add_slack_penalty(layer, f"{name}: ND cycles > 2", excess, 10000)

        # Christina: Weekend no PM shift (can be AM, ND, or OFF)
        if _is_named(person, "christina") and context.pm_shifts:
            for day in range(1, context.num_days + 1):
                weekday = datetime.date(context.year, context.month, day).weekday()
                if weekday in {5, 6}:
                    pm_day = sum(
                        context.shifts_map[(person_key, day, sid)]
                        for sid in context.pm_shifts
                    )
                    if not soft:
                        context.model.add(pm_day == 0)
                    else:
                        context.add_slack_penalty(layer, f"{name}: weekend PM on day {day}", pm_day, 10000)

    return True


def _apply_staff_restrictions_hard(context: RosterModelContext):
    return _apply_staff_restrictions(context, soft=False)


def _apply_staff_restrictions_soft(context: RosterModelContext):
    return _apply_staff_restrictions(context, soft=True)


def _calendar_weeks_partition(year: int, month: int, num_days: int) -> list[list[int]]:
    """Partition the month into Mon-Sun calendar weeks (first/last may be partial)."""
    weeks: list[list[int]] = []
    current: list[int] = []
    for day in range(1, num_days + 1):
        wd = datetime.date(year, month, day).weekday()
        if wd == 0 and current:
            weeks.append(current)
            current = [day]
        else:
            current.append(day)
    if current:
        weeks.append(current)
    return weeks


def _full_calendar_weeks(year: int, month: int, num_days: int) -> list[list[int]]:
    """Return lists of day numbers for each full 7-day Mon-Sun week inside the month."""
    return [w for w in _calendar_weeks_partition(year, month, num_days) if len(w) == 7]


def _full_weekends(year: int, month: int, num_days: int) -> list[tuple[int, int]]:
    """Return (sat_day, sun_day) tuples for all full weekends inside the month."""
    weekends: list[tuple[int, int]] = []
    for day in range(1, num_days):
        if datetime.date(year, month, day).weekday() == 5:
            weekends.append((day, day + 1))
    return weekends


def _apply_weekly_off(context: RosterModelContext, soft: bool = False):
    if not context.off_shifts:
        return False

    layer = "weekly_off"
    all_weeks = _calendar_weeks_partition(context.year, context.month, context.num_days)
    non_work = context.non_working_shifts
    unavail_set = set(context.unavailable_shifts)

    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)

        # 1. Full calendar weeks: >= 2 off days; partial boundary weeks (>= 4 days): >= 1 off day
        for w_idx, week_days in enumerate(all_weeks):
            if len(week_days) == 7:
                base_req = 2
            elif len(week_days) >= 4:
                base_req = 1
            else:
                continue

            unfixed_or_z = [
                d
                for d in week_days
                if (person_key, d) not in context.fixed_assignments
                or context.fixed_assignments[(person_key, d)] in unavail_set
            ]
            required_off = min(base_req, len(unfixed_or_z))
            if required_off <= 0:
                continue

            off_sum = sum(
                context.shifts_map[(person_key, d, sid)]
                for d in week_days
                for sid in non_work
            )
            if not soft:
                context.model.add(off_sum >= required_off)
            else:
                shortfall = context.model.new_int_var(0, required_off, f"woff_{person_key}_{w_idx}")
                context.model.add(off_sum + shortfall >= required_off)
                context.add_slack_penalty(
                    layer,
                    f"{name}: week {week_days[0]}-{week_days[-1]} off-day shortfall",
                    shortfall,
                    10000,
                )

        # 2. Monthly minimum 8 off days (counting Z as non-working, scaled by unfixed days)
        unfixed_or_z_month = sum(
            1
            for d in range(1, context.num_days + 1)
            if (person_key, d) not in context.fixed_assignments
            or context.fixed_assignments[(person_key, d)] in unavail_set
        )
        required_monthly_off = min(8, unfixed_or_z_month)
        if required_monthly_off > 0:
            month_off_sum = sum(
                context.shifts_map[(person_key, d, sid)]
                for d in range(1, context.num_days + 1)
                for sid in non_work
            )
            if not soft:
                context.model.add(month_off_sum >= required_monthly_off)
            else:
                shortfall = context.model.new_int_var(0, required_monthly_off, f"moff_{person_key}")
                context.model.add(month_off_sum + shortfall >= required_monthly_off)
                context.add_slack_penalty(
                    layer,
                    f"{name}: monthly off-day shortfall (< {required_monthly_off})",
                    shortfall,
                    10000,
                )

        # 3. Max 6 consecutive working days (at least 1 off/Z day in every 7-day rolling window)
        for start_day in range(1, context.num_days - 5):
            window = range(start_day, start_day + 7)
            if any(
                (person_key, d) not in context.fixed_assignments
                or context.fixed_assignments[(person_key, d)] in unavail_set
                for d in window
            ):
                win_off = sum(
                    context.shifts_map[(person_key, d, sid)]
                    for d in window
                    for sid in non_work
                )
                if not soft:
                    context.model.add(win_off >= 1)
                else:
                    viol = context.model.new_bool_var(f"streak7_{person_key}_{start_day}")
                    context.model.add(win_off + viol >= 1)
                    context.add_slack_penalty(
                        layer,
                        f"{name}: 7 consecutive days worked starting day {start_day}",
                        viol,
                        10000,
                    )

    return True


def _apply_weekly_off_hard(context: RosterModelContext):
    return _apply_weekly_off(context, soft=False)


def _apply_weekly_off_soft(context: RosterModelContext):
    return _apply_weekly_off(context, soft=True)


def _apply_weekend_off(context: RosterModelContext, soft: bool = False):
    if not context.off_shifts:
        return False

    weekends = _full_weekends(context.year, context.month, context.num_days)
    if len(weekends) < 2:
        return False

    layer = "weekend_off"
    non_work = context.non_working_shifts
    unavail_set = set(context.unavailable_shifts)

    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)
        weekend_off_vars = []
        available_weekends = 0

        for idx, (sat, sun) in enumerate(weekends):
            sat_anchor = context.fixed_assignments.get((person_key, sat))
            sun_anchor = context.fixed_assignments.get((person_key, sun))
            sat_blocked = sat_anchor is not None and sat_anchor not in unavail_set
            sun_blocked = sun_anchor is not None and sun_anchor not in unavail_set
            if not sat_blocked and not sun_blocked:
                available_weekends += 1

            w_off = context.model.new_bool_var(f"wknd_off_{person_key}_{idx}")
            sat_off = sum(
                context.shifts_map[(person_key, sat, sid)] for sid in non_work
            )
            sun_off = sum(
                context.shifts_map[(person_key, sun, sid)] for sid in non_work
            )
            context.model.add(sat_off == 1).OnlyEnforceIf(w_off)
            context.model.add(sun_off == 1).OnlyEnforceIf(w_off)
            weekend_off_vars.append(w_off)

        required_weekends = min(2, available_weekends)
        if required_weekends <= 0:
            continue

        if not soft:
            context.model.add(sum(weekend_off_vars) >= required_weekends)
        else:
            shortfall = context.model.new_int_var(0, required_weekends, f"wknd_short_{person_key}")
            context.model.add(sum(weekend_off_vars) + shortfall >= required_weekends)
            context.add_slack_penalty(
                layer,
                f"{name}: full weekends off shortfall (target {required_weekends})",
                shortfall,
                10000,
            )

    return True


def _apply_weekend_off_hard(context: RosterModelContext):
    return _apply_weekend_off(context, soft=False)


def _apply_weekend_off_soft(context: RosterModelContext):
    return _apply_weekend_off(context, soft=True)


def _apply_post_leave_no_nd(context: RosterModelContext, soft: bool = False):
    """Cannot assign ND immediately after returning from AL2 / ML2 (even across 1-3 intervening OFF days)."""
    if not context.night_shift_id or not context.leave_shifts:
        return False

    protected_leave_codes = {
        sid for sid in context.leave_shifts if sid.upper() in POST_LEAVE_PROTECTED_CODES
    }
    if not protected_leave_codes:
        return False

    layer = "post_leave_no_nd"
    any_applied = False

    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)

        for leave_day in range(1, context.num_days):
            if context.fixed_assignments.get((person_key, leave_day)) not in protected_leave_codes:
                continue
            # Only trigger at the END of a leave block (next day is not protected leave)
            if context.fixed_assignments.get((person_key, leave_day + 1)) in protected_leave_codes:
                continue

            any_applied = True
            # Direct next day (gap = 0) and after 1, 2, or 3 intervening OFF days
            for gap in range(0, 4):
                return_day = leave_day + 1 + gap
                if return_day > context.num_days:
                    break
                if (person_key, return_day) in context.fixed_assignments:
                    continue

                nd_on_return = context.shifts_map[
                    (person_key, return_day, context.night_shift_id)
                ]
                if gap == 0:
                    if not soft:
                        context.model.add(nd_on_return == 0)
                    else:
                        context.add_slack_penalty(
                            layer,
                            f"{name}: ND on day {return_day} right after leave day {leave_day}",
                            nd_on_return,
                            10000,
                        )
                else:
                    gap_days = list(range(leave_day + 1, return_day))
                    # If any gap day is fixed to a non-OFF shift, this gap chain can't be all OFF
                    if any((person_key, gd) in context.fixed_assignments for gd in gap_days):
                        break
                    all_gap_off = context.model.new_bool_var(
                        f"al_gap_{person_key}_{leave_day}_{gap}"
                    )
                    gap_off_sum = sum(
                        context.shifts_map[(person_key, gd, sid)]
                        for gd in gap_days
                        for sid in context.off_shifts
                    )
                    context.model.add(gap_off_sum == gap).OnlyEnforceIf(all_gap_off)
                    context.model.add(gap_off_sum <= gap - 1).OnlyEnforceIf(
                        all_gap_off.Not()
                    )
                    if not soft:
                        context.model.add(nd_on_return == 0).OnlyEnforceIf(all_gap_off)
                    else:
                        viol = context.model.new_bool_var(
                            f"post_al_viol_{person_key}_{leave_day}_{return_day}"
                        )
                        context.model.add(nd_on_return <= viol).OnlyEnforceIf(all_gap_off)
                        context.add_slack_penalty(
                            layer,
                            f"{name}: ND on return day {return_day} after leave ending day {leave_day}",
                            viol,
                            10000,
                        )

    return any_applied


def _apply_post_leave_no_nd_hard(context: RosterModelContext):
    return _apply_post_leave_no_nd(context, soft=False)


def _apply_post_leave_no_nd_soft(context: RosterModelContext):
    return _apply_post_leave_no_nd(context, soft=True)


def _apply_post_nd_pm(context: RosterModelContext, soft: bool = False):
    """After ND recovery (SD + DO/RD), next working day d+4 should be PM (not AM or ND)."""
    if not context.night_shift_id or not context.pm_shifts:
        return False

    layer = "post_nd_pm"
    requested_day1_sd = {
        pk
        for pk, d, sids, _ in context.soft_requests
        if d == 1 and context.recovery_shift_id in sids
    }

    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)
        if _is_named(person, "komalatha"):
            continue
        is_christina = _is_named(person, "christina")

        # Standard in-month 2-night block starting on day -> return on day + 4
        for day in range(1, context.num_days - 3):
            return_day = day + 4
            if (person_key, return_day) in context.fixed_assignments:
                continue
            return_wd = datetime.date(context.year, context.month, return_day).weekday()
            if is_christina and return_wd in {5, 6}:
                continue

            forbidden = sum(
                context.shifts_map[(person_key, return_day, sid)]
                for sid in [*context.am_shifts, context.night_shift_id]
            )
            if not soft:
                context.model.add(forbidden == 0).OnlyEnforceIf(
                    context.is_n_start[(person_key, day)]
                )
            else:
                viol = context.model.new_bool_var(f"post_nd_viol_{person_key}_{day}")
                context.model.add(forbidden <= viol).OnlyEnforceIf(
                    context.is_n_start[(person_key, day)]
                )
                context.add_slack_penalty(
                    layer,
                    f"{name}: AM/ND on post-ND day {return_day}",
                    viol,
                    10000,
                )

        # Carryover Day 1 SD -> Day 3 should not be AM or ND
        if (
            person_key in requested_day1_sd
            and context.num_days >= 3
            and (person_key, 3) not in context.fixed_assignments
            and context.recovery_shift_id
        ):
            day3_wd = datetime.date(context.year, context.month, 3).weekday()
            if not (is_christina and day3_wd in {5, 6}):
                forbidden_d3 = sum(
                    context.shifts_map[(person_key, 3, sid)]
                    for sid in [*context.am_shifts, context.night_shift_id]
                )
                sd_day1 = context.shifts_map[(person_key, 1, context.recovery_shift_id)]
                if not soft:
                    context.model.add(forbidden_d3 == 0).OnlyEnforceIf(sd_day1)
                else:
                    viol = context.model.new_bool_var(f"post_sd1_viol_{person_key}")
                    context.model.add(forbidden_d3 <= viol).OnlyEnforceIf(sd_day1)
                    context.add_slack_penalty(
                        layer, f"{name}: AM/ND on day 3 after carryover SD", viol, 10000
                    )

    return True


def _apply_post_nd_pm_hard(context: RosterModelContext):
    return _apply_post_nd_pm(context, soft=False)


def _apply_post_nd_pm_soft(context: RosterModelContext):
    return _apply_post_nd_pm(context, soft=True)


def _apply_no_pm_to_am(context: RosterModelContext, soft: bool = False):
    """Avoid PM -> AM turnaround (ends 21:00, starts 07:00 next morning)."""
    if not context.pm_shifts or not context.am_shifts:
        return False

    layer = "no_pm_to_am"
    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)
        for day in range(1, context.num_days):
            pm_today = sum(
                context.shifts_map[(person_key, day, sid)]
                for sid in context.pm_shifts
            )
            am_tomorrow = sum(
                context.shifts_map[(person_key, day + 1, sid)]
                for sid in context.am_shifts
            )
            if not soft:
                context.model.add(pm_today + am_tomorrow <= 1)
            else:
                viol = context.model.new_bool_var(f"pm_am_{person_key}_{day}")
                context.model.add(pm_today + am_tomorrow <= 1 + viol)
                context.add_slack_penalty(
                    layer, f"{name}: PM->AM turnaround days {day}->{day + 1}", viol, 10000
                )

    return True


def _apply_no_pm_to_am_hard(context: RosterModelContext):
    return _apply_no_pm_to_am(context, soft=False)


def _apply_no_pm_to_am_soft(context: RosterModelContext):
    return _apply_no_pm_to_am(context, soft=True)


def _apply_preceptor_pairing(context: RosterModelContext, soft: bool = False):
    """Louise & Nabillah follow Alicia (>= 3 days/full week), falling back to any Clinical Instructor if Alicia is away."""
    alicia = next((p for p in context.staff if _is_named(p, "alicia")), None)
    clinical_instructors = [
        p for p in context.staff if getattr(p, "is_clinical_instructor", False)
    ]
    if alicia is None and not clinical_instructors:
        return False

    students = [
        p
        for p in context.staff
        if _is_named(p, "louise") or _is_named(p, "nabillah")
    ]
    if not students:
        return False

    full_weeks = _full_calendar_weeks(context.year, context.month, context.num_days)
    if not full_weeks:
        return False

    layer = "preceptor_pairing"
    period_buckets = [
        bucket
        for bucket in [
            context.am_shifts,
            context.pm_shifts,
            [context.night_shift_id] if context.night_shift_id else [],
        ]
        if bucket
    ]

    for student in students:
        student_key = _staff_key(student)
        student_name = _staff_name(student)

        for week_idx, week_days in enumerate(full_weeks):
            student_unfixed = [
                d for d in week_days if (student_key, d) not in context.fixed_assignments
            ]
            # If student is unavailable / on leave most of the week, skip pairing requirement
            if len(student_unfixed) < 3:
                continue

            # Prefer Alicia when she has >= 4 unfixed days this week; otherwise fall back to Clinical Instructors
            active_preceptors = []
            if alicia is not None:
                alicia_key = _staff_key(alicia)
                alicia_unfixed = [
                    d for d in week_days if (alicia_key, d) not in context.fixed_assignments
                ]
                if len(alicia_unfixed) >= 4:
                    active_preceptors = [alicia]
            if not active_preceptors:
                active_preceptors = [
                    ci
                    for ci in clinical_instructors
                    if sum(
                        1
                        for d in week_days
                        if (_staff_key(ci), d) not in context.fixed_assignments
                    )
                    >= 3
                ]
            if not active_preceptors:
                continue

            required_pairs = min(3, max(0, len(student_unfixed) - 2))
            if required_pairs <= 0:
                continue

            paired_vars = []
            for day in week_days:
                day_paired = context.model.new_bool_var(
                    f"paired_{student_key}_{week_idx}_{day}"
                )
                bucket_matches = []
                for b_idx, bucket in enumerate(period_buckets):
                    b_match = context.model.new_bool_var(
                        f"pmatch_{student_key}_{day}_{b_idx}"
                    )
                    s_in_b = sum(
                        context.shifts_map[(student_key, day, sid)] for sid in bucket
                    )
                    p_in_b = sum(
                        context.shifts_map[(_staff_key(prec), day, sid)]
                        for prec in active_preceptors
                        for sid in bucket
                    )
                    context.model.add(s_in_b == 1).OnlyEnforceIf(b_match)
                    context.model.add(p_in_b >= 1).OnlyEnforceIf(b_match)
                    bucket_matches.append(b_match)

                context.model.add(sum(bucket_matches) >= day_paired)
                paired_vars.append(day_paired)

            if not soft:
                context.model.add(sum(paired_vars) >= required_pairs)
            else:
                shortfall = context.model.new_int_var(
                    0, required_pairs, f"pair_short_{student_key}_{week_idx}"
                )
                context.model.add(sum(paired_vars) + shortfall >= required_pairs)
                context.add_slack_penalty(
                    layer,
                    f"{student_name}: preceptor pairing shortfall in week {week_days[0]}-{week_days[-1]}",
                    shortfall,
                    10000,
                )

    return True


def _apply_preceptor_pairing_hard(context: RosterModelContext):
    return _apply_preceptor_pairing(context, soft=False)


def _apply_preceptor_pairing_soft(context: RosterModelContext):
    return _apply_preceptor_pairing(context, soft=True)


def _apply_prefer_standard_shifts(context: RosterModelContext, soft: bool = False):
    """Keep occasional shifts (default: A1, A10) request-only unless needed via soft fallback.

    Reversible via RosterConfig(prefer_standard_shifts=False) or occasional_shift_ids=().
    """
    occasional_upper = {sid.strip().upper() for sid in context.occasional_shift_ids if sid.strip()}
    if not occasional_upper:
        return False

    # Only restrict occasional shifts in periods that still have >= 1 standard shift available
    target_sids: list[str] = []
    for bucket in (context.am_shifts, context.pm_shifts):
        standard = [s for s in bucket if s.upper() not in occasional_upper]
        occasional = [s for s in bucket if s.upper() in occasional_upper]
        if standard and occasional:
            target_sids.extend(occasional)

    if not target_sids:
        return False

    layer = "prefer_standard_shifts"
    explicitly_requested = {
        (pk, d, sid)
        for pk, d, sids, _ in context.soft_requests
        if len(sids) == 1
        for sid in sids
    }

    for person in context.staff:
        person_key = _staff_key(person)
        name = _staff_name(person)
        for day in range(1, context.num_days + 1):
            for sid in target_sids:
                if (person_key, day, sid) in explicitly_requested:
                    continue
                var = context.shifts_map[(person_key, day, sid)]
                if not soft:
                    context.model.add(var == 0)
                else:
                    context.add_slack_penalty(
                        layer,
                        f"{name}: unrequested occasional shift {sid} on day {day}",
                        var,
                        2000,
                    )

    return True


def _apply_prefer_standard_shifts_hard(context: RosterModelContext):
    return _apply_prefer_standard_shifts(context, soft=False)


def _apply_prefer_standard_shifts_soft(context: RosterModelContext):
    return _apply_prefer_standard_shifts(context, soft=True)


# ---------------------------------------------------------------------------
# Objectives & 2-Phase Hinted Solving
# ---------------------------------------------------------------------------


def _apply_phase1_objective(context: RosterModelContext):
    """Phase 1 objective: minimize soft-degradation violations (if any) + maximize staff requests."""
    terms = list(context.soft_penalties)
    for person_key, day, shift_ids, weight in context.soft_requests:
        eff_weight = weight if context.ward_mode else 1
        terms.append(
            eff_weight
            * sum(context.shifts_map[(person_key, day, sid)] for sid in shift_ids)
        )
    if terms:
        context.model.maximize(sum(terms))
    return terms


def _apply_request_objective(context: RosterModelContext):
    """Full quality objective (used in Phase 2 polish and legacy non-ward mode)."""
    objective_terms = list(context.soft_penalties)

    # 1. Highest non-slack priority: honor staff requests
    for person_key, day, shift_ids, weight in context.soft_requests:
        eff_weight = weight if context.ward_mode else 1
        objective_terms.append(
            eff_weight
            * sum(context.shifts_map[(person_key, day, sid)] for sid in shift_ids)
        )

    if context.ward_mode:
        countable = _countable_staff(context)
        en_staff = [p for p in countable if getattr(p, "is_en", False)]
        paid_shifts = context.paid_shifts

        # 2. Encourage full 5-pax ND coverage + balanced EN distribution across AM, PM, ND
        if context.night_shift_id:
            for day in range(1, context.num_days + 1):
                nd_count = sum(
                    context.shifts_map[(_staff_key(p), day, context.night_shift_id)]
                    for p in countable
                )
                objective_terms.append(50 * nd_count)

                if en_staff:
                    en_nd = sum(
                        context.shifts_map[(_staff_key(p), day, context.night_shift_id)]
                        for p in en_staff
                    )
                    has_1_en_nd = context.model.new_bool_var(f"en1_nd_{day}")
                    context.model.add(en_nd >= 1).OnlyEnforceIf(has_1_en_nd)
                    objective_terms.append(25 * has_1_en_nd)
                    if len(en_staff) >= 2:
                        has_2_en_nd = context.model.new_bool_var(f"en2_nd_{day}")
                        context.model.add(en_nd >= 2).OnlyEnforceIf(has_2_en_nd)
                        objective_terms.append(15 * has_2_en_nd)

        if en_staff and context.am_shifts:
            for day in range(1, context.num_days + 1):
                en_am = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in en_staff
                    for sid in context.am_shifts
                )
                has_en_am = context.model.new_bool_var(f"en_am_{day}")
                context.model.add(en_am >= 1).OnlyEnforceIf(has_en_am)
                objective_terms.append(15 * has_en_am)

        if en_staff and context.pm_shifts:
            for day in range(1, context.num_days + 1):
                en_pm = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in en_staff
                    for sid in context.pm_shifts
                )
                has_en_pm = context.model.new_bool_var(f"en_pm_{day}")
                context.model.add(en_pm >= 1).OnlyEnforceIf(has_en_pm)
                objective_terms.append(15 * has_en_pm)

        # 3. Balance daily AM and PM staffing peaks
        if context.am_shifts:
            max_am = context.model.new_int_var(0, len(countable), "max_am_daily")
            for day in range(1, context.num_days + 1):
                am_count = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in countable
                    for sid in context.am_shifts
                )
                context.model.add(max_am >= am_count)
            objective_terms.append(-30 * max_am)

        if context.pm_shifts:
            max_pm = context.model.new_int_var(0, len(countable), "max_pm_daily")
            for day in range(1, context.num_days + 1):
                pm_count = sum(
                    context.shifts_map[(_staff_key(p), day, sid)]
                    for p in countable
                    for sid in context.pm_shifts
                )
                context.model.add(max_pm >= pm_count)
            objective_terms.append(-30 * max_pm)

        # 4. Fair night-cycle distribution across staff
        if context.night_shift_id:
            for person in countable:
                pk = _staff_key(person)
                n_cycles = sum(
                    context.is_n_start[(pk, day)]
                    for day in range(1, context.num_days + 1)
                )
                has_at_least_1 = context.model.new_bool_var(f"nd_ge1_{pk}")
                context.model.add(n_cycles >= 1).OnlyEnforceIf(has_at_least_1)
                objective_terms.append(25 * has_at_least_1)
                if not _is_named(person, "wei loon"):
                    has_at_least_2 = context.model.new_bool_var(f"nd_ge2_{pk}")
                    context.model.add(n_cycles >= 2).OnlyEnforceIf(has_at_least_2)
                    objective_terms.append(15 * has_at_least_2)

        # 5. Prefer hitting exact target hours (160h / 128h) over under-scheduling
        if context.hours_variance > 0:
            for person in context.staff:
                pk = _staff_key(person)
                total_hours_approx = sum(
                    context.shifts_map[(pk, day, sid)]
                    * (context.shift_hours[sid] // 60)
                    for day in range(1, context.num_days + 1)
                    for sid in paid_shifts
                )
                objective_terms.append(2 * total_hours_approx)

    if objective_terms:
        context.model.maximize(sum(objective_terms))

    return objective_terms


def _solve_model(
    model: cp_model.CpModel,
    max_time_seconds: float = 25.0,
    stop_after_first_solution: bool = False,
):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_time_seconds
    # 8 workers enables CP-SAT's full portfolio (quick_restart, no_lp, and LNS subsolvers)
    solver.parameters.num_search_workers = 8
    if stop_after_first_solution:
        solver.parameters.stop_after_first_solution = True
    status = solver.Solve(model)
    return solver, status


def _solve_ward_two_phase(
    context: RosterModelContext,
    phase1_seconds: float = 45.0,
    phase2_seconds: float = 5.0,
):
    """Phase 1: fast feasibility + slack/request optimization. Phase 2: hinted quality polish."""
    _apply_phase1_objective(context)
    solver1, status1 = _solve_model(context.model, max_time_seconds=phase1_seconds)
    if status1 not in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        return solver1, status1

    _apply_request_objective(context)
    for var in context.shifts_map.values():
        context.model.AddHint(var, solver1.Value(var))
    for var in context.is_n_start.values():
        context.model.AddHint(var, solver1.Value(var))

    solver2, status2 = _solve_model(context.model, max_time_seconds=phase2_seconds)
    if status2 in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        return solver2, status2
    return solver1, status1


def _extract_violations(context: RosterModelContext, solver) -> list[dict]:
    violations: list[dict] = []
    for layer_name, trackers in context.slack_trackers.items():
        for label, var in trackers:
            val = solver.Value(var)
            if val > 0:
                violations.append(
                    {"layer": layer_name, "detail": label, "amount": int(val)}
                )
    return violations


def _build_solution_dataframe(
    staff, num_days, solver, shifts_map, assignable_shifts, shift_hours
) -> pd.DataFrame:
    output_rows = []

    for person in staff:
        row = {"Name of Staff": _staff_name(person)}
        h_count = 0

        for day in range(1, num_days + 1):
            for shift_id in assignable_shifts:
                if solver.Value(shifts_map[(_staff_key(person), day, shift_id)]):
                    row[str(day)] = shift_id
                    h_count += shift_hours[shift_id]

        row["TotalHours"] = round(h_count / 60, 2)
        output_rows.append(row)

    return pd.DataFrame(output_rows)


def _build_solution_summary(context: RosterModelContext, solver) -> dict:
    countable = _countable_staff(context)
    am_counts = []
    pm_counts = []
    nd_counts = []

    for day in range(1, context.num_days + 1):
        am_counts.append(
            sum(
                solver.Value(context.shifts_map[(_staff_key(p), day, sid)])
                for p in countable
                for sid in context.am_shifts
            )
        )
        pm_counts.append(
            sum(
                solver.Value(context.shifts_map[(_staff_key(p), day, sid)])
                for p in countable
                for sid in context.pm_shifts
            )
        )
        nd_counts.append(
            sum(
                solver.Value(
                    context.shifts_map[(_staff_key(p), day, context.night_shift_id)]
                )
                for p in countable
            )
            if context.night_shift_id
            else 0
        )

    matched_requests = sum(
        1
        for pk, day, sids, _ in context.soft_requests
        if any(solver.Value(context.shifts_map[(pk, day, sid)]) for sid in sids)
    )

    return {
        "year": context.year,
        "month": context.month,
        "num_days": context.num_days,
        "total_staff": len(context.staff),
        "countable_staff": len(countable),
        "am_daily_min": min(am_counts) if am_counts else 0,
        "am_daily_max": max(am_counts) if am_counts else 0,
        "pm_daily_min": min(pm_counts) if pm_counts else 0,
        "pm_daily_max": max(pm_counts) if pm_counts else 0,
        "nd_daily_min": min(nd_counts) if nd_counts else 0,
        "nd_daily_max": max(nd_counts) if nd_counts else 0,
        "soft_requests_total": len(context.soft_requests),
        "soft_requests_matched": matched_requests,
        "fixed_assignments": len(context.fixed_assignments),
    }


def _should_enable_ward_rules(staff, enable_ward_rules: bool | None) -> bool:
    if enable_ward_rules is not None:
        return enable_ward_rules
    return len(staff) >= 6 and all(isinstance(person, Staff) for person in staff)


def _ward_constraint_layers() -> list[ConstraintLayer]:
    return [
        ConstraintLayer("daily", 1, True, _apply_daily_group, None, "1 shift/day, leave/training/PH anchors, 2-night blocks"),
        ConstraintLayer("night_recovery", 2, True, _apply_night_recovery_group, None, "Post-night SD + DO/RD recovery"),
        ConstraintLayer("monthly_hours", 3, True, _apply_monthly_hours_group, None, "Monthly hours limits (160h general, 128h Jan)"),
        ConstraintLayer("ward_staffing", 4, True, _apply_ward_staffing_group, None, "Daily AM/PM >= 6 (>= 3 RN), ND 4-5 (>= 3 RN)"),
        ConstraintLayer("skill_mix", 5, True, _apply_skill_mix_group, None, "Per-shift SSN+, Chinese, Paeds, PICC, HLIP coverage"),
        ConstraintLayer("staff_restrictions", 6, False, _apply_staff_restrictions_hard, _apply_staff_restrictions_soft, "Individual staff shift/off/ND caps"),
        ConstraintLayer("weekly_off", 7, False, _apply_weekly_off_hard, _apply_weekly_off_soft, ">= 2 off/week, >= 8 off/month, max 6 consecutive work days"),
        ConstraintLayer("weekend_off", 8, False, _apply_weekend_off_hard, _apply_weekend_off_soft, ">= 2 full weekends off per roster"),
        ConstraintLayer("post_leave_no_nd", 9, False, _apply_post_leave_no_nd_hard, _apply_post_leave_no_nd_soft, "No ND immediately after returning from AL2/ML2"),
        ConstraintLayer("post_nd_pm", 10, False, _apply_post_nd_pm_hard, _apply_post_nd_pm_soft, "PM shift post-ND recovery (no AM/ND on d+4)"),
        ConstraintLayer("no_pm_to_am", 11, False, _apply_no_pm_to_am_hard, _apply_no_pm_to_am_soft, "No PM -> AM turnaround"),
        ConstraintLayer("preceptor_pairing", 12, False, _apply_preceptor_pairing_hard, _apply_preceptor_pairing_soft, "Louise & Nabillah paired >= 3 days/week with Alicia / CI"),
        ConstraintLayer("prefer_standard_shifts", 13, False, _apply_prefer_standard_shifts_hard, _apply_prefer_standard_shifts_soft, "Prefer standard shifts (A5/A8/P2/P7); keep A1/A10 request-only unless needed"),
    ]


def _resolve_ward_layers(config: RosterConfig | None) -> list[ConstraintLayer]:
    """Order, filter, and override mandatory flags on ward constraint layers from RosterConfig."""
    base_layers = _ward_constraint_layers()
    if config is None:
        return base_layers

    by_name = {layer.name: layer for layer in base_layers}
    disabled = set(config.disabled_layers)
    if not config.prefer_standard_shifts or not config.occasional_shift_ids:
        disabled.add("prefer_standard_shifts")

    ordered_names: list[str] = []
    for name in config.layer_order:
        if name in by_name and name not in ordered_names:
            ordered_names.append(name)
    for layer in base_layers:
        if layer.name not in ordered_names:
            ordered_names.append(layer.name)

    mandatory_override = (
        set(config.mandatory_layers) if config.mandatory_layers is not None else None
    )

    resolved: list[ConstraintLayer] = []
    for idx, name in enumerate(ordered_names, start=1):
        if name in disabled:
            continue
        layer = by_name[name]
        is_mandatory = (
            (name in mandatory_override)
            if mandatory_override is not None
            else layer.mandatory
        )
        resolved.append(
            ConstraintLayer(
                name=layer.name,
                priority=idx,
                mandatory=is_mandatory,
                apply_hard=layer.apply_hard,
                apply_soft=layer.apply_soft,
                description=layer.description,
            )
        )
    return resolved


def _apply_layers_to_context(
    context: RosterModelContext,
    layers_by_name: dict[str, ConstraintLayer],
    hard_names: list[str],
    soft_names: list[str],
):
    for name in hard_names:
        layers_by_name[name].apply_hard(context)
    for name in soft_names:
        soft_fn = layers_by_name[name].apply_soft
        if soft_fn is not None:
            soft_fn(context)


def solve_roster_detailed(
    staff: list[Staff],
    shifts: list[Shift],
    year: int,
    month: int,
    requests_df: pd.DataFrame,
    config: RosterConfig | None = None,
    enable_ward_rules: bool | None = None,
) -> RosterSolveResult:
    num_days = calendar.monthrange(year, month)[1]
    ward_mode = _should_enable_ward_rules(staff, enable_ward_rules)

    hours_target = config.hours_target if config is not None else 160.0
    hours_variance = (
        config.hours_variance
        if config is not None
        else (5.0 if ward_mode else 0.0)
    )
    # In short 28/29-day months (February), nurses have at most 20 working days (after 8 off days);
    # allowing 19x8h = 152h (variance >= 8h) prevents a solver cliff while Phase 2 still polishes up to 160h.
    if ward_mode and num_days <= 29 and hours_variance > 0:
        hours_variance = max(hours_variance, 8.0)
    occasional_shift_ids = (
        config.occasional_shift_ids if config is not None else ("A1", "A10")
    )
    higher_prio_wins = (
        config.request_priority_higher_is_more_important
        if config is not None
        else True
    )
    min_am_staff = config.min_am_staff if config is not None else 6
    min_pm_staff = config.min_pm_staff if config is not None else 6
    min_nd_staff = config.min_nd_staff if config is not None else 4
    max_nd_staff = config.max_nd_staff if config is not None else 5
    min_rn_per_shift = config.min_rn_per_shift if config is not None else 3

    def _new_context(for_ward: bool) -> RosterModelContext:
        return _create_model_context(
            staff,
            shifts,
            year,
            month,
            num_days,
            requests_df,
            hours_target=hours_target,
            hours_variance=hours_variance,
            ward_mode=for_ward,
            occasional_shift_ids=occasional_shift_ids,
            request_priority_higher_is_more_important=higher_prio_wins,
            min_am_staff=min_am_staff,
            min_pm_staff=min_pm_staff,
            min_nd_staff=min_nd_staff,
            max_nd_staff=max_nd_staff,
            min_rn_per_shift=min_rn_per_shift,
        )

    # Legacy 3-group path for minimal non-ward unit tests
    if not ward_mode:
        legacy_groups = [
            ("daily", _apply_daily_group, True),
            ("night_recovery", _apply_night_recovery_group, False),
            ("monthly_hours", _apply_monthly_hours_group, True),
        ]
        accepted_groups: list[str] = []
        last_solution = None
        failed_group: str | None = None

        for group_name, apply_group, mandatory in legacy_groups:
            candidate = _new_context(for_ward=False)
            for accepted_name, accepted_apply, _ in legacy_groups:
                if accepted_name in accepted_groups:
                    accepted_apply(candidate)

            if apply_group(candidate) is False:
                accepted_groups.append(group_name)
                continue

            _apply_request_objective(candidate)
            solver, status = _solve_model(candidate.model)
            if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
                accepted_groups.append(group_name)
                last_solution = (candidate, solver)
                continue

            failed_group = group_name
            if mandatory:
                return RosterSolveResult(None, accepted_groups, failed_group)
            break

        if last_solution is None:
            return RosterSolveResult(None, accepted_groups, failed_group)

        context, solver = last_solution
        dataframe = _build_solution_dataframe(
            context.staff,
            context.num_days,
            solver,
            context.shifts_map,
            context.assignable_shifts,
            context.shift_hours,
        )
        return RosterSolveResult(
            dataframe=dataframe,
            applied_groups=accepted_groups,
            failed_group=failed_group,
            summary=_build_solution_summary(context, solver),
        )

    # Ward mode: configurable priority-ordered incremental solver with soft degradation
    layers = _resolve_ward_layers(config)
    layers_by_name = {layer.name: layer for layer in layers}
    solve_deadline = time.monotonic() + 48.0

    # Fast path: attempt all enabled layers HARD in one 2-phase hinted solve
    full_context = _new_context(for_ward=True)
    for layer in layers:
        layer.apply_hard(full_context)
    solver, status = _solve_ward_two_phase(
        full_context, phase1_seconds=25.0, phase2_seconds=5.0
    )
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        dataframe = _build_solution_dataframe(
            full_context.staff,
            full_context.num_days,
            solver,
            full_context.shifts_map,
            full_context.assignable_shifts,
            full_context.shift_hours,
        )
        return RosterSolveResult(
            dataframe=dataframe,
            applied_groups=[layer.name for layer in layers],
            failed_group=None,
            relaxed_groups=[],
            skipped_groups=[],
            violations=[],
            summary=_build_solution_summary(full_context, solver),
        )

    # True incremental fallback: test layers in priority order; never break on optional conflicts.
    # Bounded by solve_deadline so serverless HTTP requests never hit gateway timeouts.
    hard_accepted: list[str] = []
    soft_relaxed: list[str] = []
    skipped_groups: list[str] = []
    first_failed: str | None = None
    last_solution = None

    for layer in layers:
        remaining = solve_deadline - time.monotonic()
        if remaining <= 2.0 and not layer.mandatory:
            skipped_groups.append(layer.name)
            continue
        probe_budget = max(3.0, min(8.0, remaining))

        # 1. Try adding this layer HARD
        candidate = _new_context(for_ward=True)
        _apply_layers_to_context(candidate, layers_by_name, hard_accepted, soft_relaxed)
        applied = layer.apply_hard(candidate)
        if applied is False:
            hard_accepted.append(layer.name)
            continue

        # Fast feasibility probe (no heavy objective during layer discovery)
        solver, status = _solve_model(
            candidate.model,
            max_time_seconds=probe_budget,
            stop_after_first_solution=True,
        )
        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            hard_accepted.append(layer.name)
            last_solution = (candidate, solver)
            continue

        if first_failed is None:
            first_failed = layer.name

        if layer.mandatory:
            return RosterSolveResult(
                dataframe=None,
                applied_groups=hard_accepted,
                failed_group=layer.name,
                relaxed_groups=soft_relaxed,
                skipped_groups=skipped_groups,
            )

        # 2. Optional layer failed HARD -> attempt SOFT degradation with minimum-violation slack
        if layer.apply_soft is not None:
            soft_remaining = solve_deadline - time.monotonic()
            if soft_remaining > 2.0:
                soft_candidate = _new_context(for_ward=True)
                _apply_layers_to_context(
                    soft_candidate, layers_by_name, hard_accepted, soft_relaxed
                )
                layer.apply_soft(soft_candidate)
                soft_solver, soft_status = _solve_model(
                    soft_candidate.model,
                    max_time_seconds=max(3.0, min(8.0, soft_remaining)),
                    stop_after_first_solution=True,
                )
                if soft_status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
                    soft_relaxed.append(layer.name)
                    last_solution = (soft_candidate, soft_solver)
                    continue

        skipped_groups.append(layer.name)

    if last_solution is None:
        return RosterSolveResult(
            dataframe=None,
            applied_groups=hard_accepted,
            failed_group=first_failed,
            relaxed_groups=soft_relaxed,
            skipped_groups=skipped_groups,
        )

    # Lexicographic Final Optimization on the assembled hard + soft-degraded model:
    # Step A: Minimize total soft-degradation slack purely (no competing dense polish terms).
    final_context = _new_context(for_ward=True)
    _apply_layers_to_context(final_context, layers_by_name, hard_accepted, soft_relaxed)
    prev_context, prev_solver = last_solution

    def _hint_from(src_ctx: RosterModelContext, src_solver, dst_ctx: RosterModelContext):
        for key, var in dst_ctx.shifts_map.items():
            if key in src_ctx.shifts_map:
                dst_ctx.model.AddHint(var, src_solver.Value(src_ctx.shifts_map[key]))
        for key, var in dst_ctx.is_n_start.items():
            if key in src_ctx.is_n_start:
                dst_ctx.model.AddHint(var, src_solver.Value(src_ctx.is_n_start[key]))

    _hint_from(prev_context, prev_solver, final_context)

    if final_context.soft_penalties:
        # Step A: pure slack minimization
        slack_vars = [
            var
            for trackers in final_context.slack_trackers.values()
            for _, var in trackers
        ]
        final_context.model.maximize(sum(final_context.soft_penalties))
        slack_solver, slack_status = _solve_model(
            final_context.model, max_time_seconds=12.0
        )
        if slack_status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            best_total_slack = sum(slack_solver.Value(v) for v in slack_vars)
            # Lock total slack so Step B polish can never worsen relaxed constraint violations
            final_context.model.add(sum(slack_vars) <= best_total_slack)
            final_context.model.ClearHints()
            _hint_from(final_context, slack_solver, final_context)
            used_context, used_solver = final_context, slack_solver
        else:
            used_context, used_solver = prev_context, prev_solver
    else:
        used_context, used_solver = prev_context, prev_solver

    # Step B: quality polish (requests + ND=5 + EN coverage + AM/PM balance + target hours)
    _apply_request_objective(final_context)
    final_solver, final_status = _solve_model(final_context.model, max_time_seconds=4.0)
    if final_status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        used_context, used_solver = final_context, final_solver

    dataframe = _build_solution_dataframe(
        used_context.staff,
        used_context.num_days,
        used_solver,
        used_context.shifts_map,
        used_context.assignable_shifts,
        used_context.shift_hours,
    )
    violations = _extract_violations(used_context, used_solver)
    return RosterSolveResult(
        dataframe=dataframe,
        applied_groups=hard_accepted,
        failed_group=first_failed,
        relaxed_groups=soft_relaxed,
        skipped_groups=skipped_groups,
        violations=violations,
        summary=_build_solution_summary(used_context, used_solver),
    )


def solve_roster(
    staff: list[Staff],
    shifts: list[Shift],
    year: int,
    month: int,
    requests_df: pd.DataFrame,
    config: RosterConfig | None = None,
    enable_ward_rules: bool | None = None,
):
    return solve_roster_detailed(
        staff,
        shifts,
        year,
        month,
        requests_df,
        config=config,
        enable_ward_rules=enable_ward_rules,
    ).dataframe
