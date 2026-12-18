"""Pydantic response models. Fields not listed here are stripped by FastAPI."""

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

_PII_PATTERN = re.compile(
    r"aadhar|aadhaar|pan_no|bank_account|ifsc|employee_name"
    r"|pf_number|pf_no|uan"
    r"|dob|date_of_birth|birth"
    r"|mobile|phone|email|address"
    r"|father|mother|spouse"
)


def is_pii_column(name: str) -> bool:
    return bool(_PII_PATTERN.search(name))


def strip_pii(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in row.items() if not is_pii_column(k)}


# --- /salary/all/{year} ---


class SalaryAllResponse(BaseModel):
    year: int
    total_records: int
    limit: int
    offset: int
    data: List[Dict[str, Any]]


# --- /employee/{person_no}/{personnel_area} ---


class EmployeeSafe(BaseModel):
    person_no: Optional[str] = None
    personnel_area: Optional[str] = None
    designation: Optional[str] = None
    month_year: Optional[Any] = None
    for_period: Optional[str] = None
    personnel_sub_area: Optional[str] = None
    employee_group: Optional[str] = None
    employee_sub_group: Optional[str] = None
    pay_scale_type: Optional[str] = None
    pay_scale_area: Optional[str] = None
    pay_scale_group: Optional[str] = None
    pay_scale_level: Optional[str] = None
    profit_center: Optional[str] = None
    cost_center: Optional[str] = None


class EmployeeResponse(BaseModel):
    status: str
    employee: EmployeeSafe


# --- /employee-master/stats ---


class EmployeeMasterStatsResponse(BaseModel):
    status: str
    total_employees: int
    unique_employees: int
    duplicates_found: int
