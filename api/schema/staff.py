from enum import Enum
import math


class StaffRank(str, Enum):
    ANC = "ANC"
    SSNI = "SSNI"
    SSNII = "SSNII"
    SNI = "SNI"
    SNII = "SNII"
    PEN = "PEN"
    ENI = "ENI"
    ENII = "ENII"
    HCA = "HCA"
    BCA = "BCA"


SSN_AND_ABOVE_RANKS = {StaffRank.ANC, StaffRank.SSNI, StaffRank.SSNII}
RN_RANKS = {
    StaffRank.ANC,
    StaffRank.SSNI,
    StaffRank.SSNII,
    StaffRank.SNI,
    StaffRank.SNII,
}
EN_RANKS = {StaffRank.PEN, StaffRank.ENI, StaffRank.ENII}


def _parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"yes", "true", "1", "y"}


def _parse_hours(value, default: float = 160.0) -> float:
    if value is None:
        return float(default)
    if isinstance(value, float) and math.isnan(value):
        return float(default)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return float(default)
        return float(cleaned)
    return float(value)


def _parse_rank(value):
    if isinstance(value, StaffRank):
        return value
    cleaned = str(value).strip()
    try:
        return StaffRank(cleaned)
    except ValueError:
        return cleaned


class Staff:
    ward_sn: str
    name: str
    designation: StaffRank | str
    is_chinese_speaking: bool
    is_clinical_instructor: bool
    has_picc: bool
    has_grn: bool
    has_hlip: bool
    is_paeds_enabled: bool
    is_ssn_and_above: bool
    is_rn: bool
    is_en: bool
    is_probation: bool
    hours_per_month: float

    def __init__(
        self,
        ward_sn,
        name,
        designation,
        is_chinese_speaking,
        is_clinical_instructor,
        has_picc,
        has_grn,
        has_hlip,
        is_paeds_enabled,
        hours_per_month=160,
        is_probation=False,
        default_hours_per_month=160,
    ):
        self.ward_sn = str(ward_sn).strip()
        self.name = str(name).strip()
        self.designation = _parse_rank(designation)
        self.is_chinese_speaking = _parse_bool(is_chinese_speaking)
        self.is_clinical_instructor = _parse_bool(is_clinical_instructor)
        self.has_picc = _parse_bool(has_picc)
        self.has_grn = _parse_bool(has_grn)
        self.has_hlip = _parse_bool(has_hlip)
        self.is_paeds_enabled = _parse_bool(is_paeds_enabled)
        self.is_probation = _parse_bool(is_probation)
        self.is_ssn_and_above = self.designation in SSN_AND_ABOVE_RANKS
        self.is_rn = self.designation in RN_RANKS
        self.is_en = self.designation in EN_RANKS
        self.hours_per_month = _parse_hours(
            hours_per_month, default=default_hours_per_month
        )

