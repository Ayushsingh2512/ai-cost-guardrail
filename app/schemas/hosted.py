from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class OrgInfo(BaseModel):
    id: int
    name: str
    role: str


class Identity(BaseModel):
    tenant_id: int
    user_id: int
    account_id: int
    email: str
    role: str
    organisations: list[OrgInfo]


class KeyInfo(BaseModel):
    id: int
    prefix: str
    last_used: datetime | None


class Usage(BaseModel):
    request_id: str
    operation: Literal["embed", "generate"]
    model: str
    status: Literal["completed", "reserved", "failed"]
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    total_tokens: int
    reserved_cost: str
    actual_cost: str
    created_at: datetime
    finalized_at: datetime | None


class UsagePage(BaseModel):
    total: int
    items: list[Usage]


class OperationCost(BaseModel):
    operation: str
    cost: str


class Daily(OperationCost):
    day: date


class Summary(BaseModel):
    budget: str
    spent: str
    reserved: str
    available: str
    active: int
    rag: int
    daily: list[Daily]
    breakdown: list[OperationCost]


class Billing(BaseModel):
    plan: str
    status: str
    used: int
    limit: int
    portal: bool
    billing_enabled: bool


class Plan(BaseModel):
    name: str
    limit: int
    price: str | None
