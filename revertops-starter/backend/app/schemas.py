from datetime import datetime
import ipaddress
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ---------------------------------------------------------------------------
# 1. ALLOWED VALUES
# "Literal" = the field can ONLY be one of these exact strings.
# Anything else is rejected automatically.
# ---------------------------------------------------------------------------

# Interfaces this API is allowed to touch (nothing else on the device)
AllowedInterface = Literal["eth1", "eth2", "Loopback100"]

# Final result of a whole change request
TransactionStatus = Literal["SUCCESS", "ROLLED_BACK", "FAILED_NO_CHANGE", "UNRESOLVED"]

# Did the email/notification about the change go out?
NotificationStatus = Literal["DISABLED", "PENDING", "SENT", "FAILED"]

# Result of ONE operation inside a change request
OperationStepStatus = Literal["PENDING", "APPLIED", "FAILED", "FAILED_VALIDATION"]


# ---------------------------------------------------------------------------
# 2. BASE CLASS
# extra="forbid" -> if a client sends a field we didn't define, reject it
# instead of silently ignoring it. Catches typos and sneaky extra data.
# ---------------------------------------------------------------------------
class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# 3. THE THREE KINDS OF CHANGES A CLIENT CAN REQUEST
# Each has a "type" label so the API knows which kind it is.
# ---------------------------------------------------------------------------

class SetDescriptionOp(StrictModel):
    """Change the description text on an interface."""
    type: Literal["set_description"]          # label for this operation
    interface: Literal["eth1", "eth2"]        # only these two are allowed
    description: str = Field(..., min_length=1, max_length=255)  # 1-255 chars

    @field_validator("description")
    @classmethod
    def description_not_blank(cls, v: str) -> str:
        # "   " passes min_length=1, so we check for blank-only text ourselves
        if not v.strip():
            raise ValueError("description must not be blank")
        return v.strip()  # also remove extra spaces at the start/end


class SetLoopbackOp(StrictModel):
    """Give the Loopback100 interface an IPv4 address."""
    type: Literal["set_loopback"]
    interface: Literal["Loopback100"]
    ipv4: str = Field(..., min_length=7, max_length=15)   # e.g. "1.1.1.1" .. "255.255.255.255"
    prefix_length: int = Field(..., ge=1, le=32)          # subnet size, 1 to 32

    @field_validator("ipv4")
    @classmethod
    def valid_ipv4(cls, v: str) -> str:
        # Length alone isn't enough ("999.999.999.999" is 15 chars),
        # so let Python's ipaddress module check it's a real IPv4 address.
        try:
            ipaddress.IPv4Address(v.strip())
        except ValueError as exc:
            raise ValueError("ipv4 must be a valid IPv4 address") from exc
        return v.strip()


class SetEnabledOp(StrictModel):
    """Turn an interface on (True) or off (False)."""
    type: Literal["set_enabled"]
    interface: Literal["eth1", "eth2"]
    enabled: bool


# One "operation" can be ANY of the three above. Pydantic reads the "type"
# field and picks the matching class (called a discriminated union).
ChangeOperation = Annotated[
    Union[SetDescriptionOp, SetLoopbackOp, SetEnabledOp],
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# 4. THE REQUEST A CLIENT SENDS
# ---------------------------------------------------------------------------
class ChangeRequestCreate(StrictModel):
    device_id: str = Field(..., min_length=1)             # which device to change
    actor: str = Field(..., min_length=1, max_length=120)  # who is asking
    reason: str = Field(..., min_length=1, max_length=500)  # why they're asking
    # Must contain exactly 3 operations (min = max = 3)
    operations: list[ChangeOperation] = Field(..., min_length=3, max_length=3)

    @field_validator("device_id", "actor", "reason")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        # Same blank-only check, applied to three fields at once
        if not v.strip():
            raise ValueError("field must not be blank")
        return v.strip()


# ---------------------------------------------------------------------------
# 5. RESPONSES THE API SENDS BACK
# These use BaseModel (not StrictModel) because we are building them
# ourselves, not validating outside input.
# from_attributes=True lets Pydantic read data straight from a database
# object (e.g. device.name) instead of requiring a dict.
# ---------------------------------------------------------------------------

class DeviceOut(BaseModel):
    """Basic info about a network device."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    host: str                       # IP or hostname
    port: int
    model: str
    reachable: bool | None = None   # None = not checked yet


class DeviceStatusOut(BaseModel):
    """Result of checking whether a device is reachable."""
    id: str
    reachable: bool | None = None
    checked_at: datetime | None = None
    error: str | None = None        # filled in if the check failed


class DeviceConfigOut(BaseModel):
    """The device's current configuration (as XML)."""
    device_id: str
    xml: str
    retrieved_at: datetime


class SnapshotMetaOut(BaseModel):
    """A saved backup of a config (summary only)."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    device_id: str
    created_at: datetime
    checksum: str                   # fingerprint to detect changes/corruption


class SnapshotDetailOut(SnapshotMetaOut):
    """Same as above, plus the actual backed-up XML."""
    managed_xml: str


class OperationResultOut(StrictModel):
    """Outcome of one operation (e.g. operation #2 -> APPLIED)."""
    index: int
    status: OperationStepStatus


class TransactionResultOut(BaseModel):
    """Full outcome of a change request."""
    id: str
    device_id: str
    actor: str
    reason: str
    status: TransactionStatus
    snapshot_id: str | None = None          # backup taken before changing
    created_at: datetime
    operations: list[OperationResultOut]    # result of each operation
    rollback_verified: bool | None = None   # if we rolled back, did it work?
    error: str | None = None
    notification_status: NotificationStatus


class AuditEventOut(BaseModel):
    """One line in the audit log: who/what happened and when."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    transaction_id: str | None = None
    device_id: str | None = None
    event: str
    created_at: datetime
    details: str