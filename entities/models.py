"""
Strict Pydantic models for Quest, Bid, Audit, and BugReport objects.
Ensures data integrity and prevents hallucinated or missing data in the Shack economy.
"""
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, root_validator, constr, conint, confloat


NonEmptyIdentifier = constr(strip_whitespace=True, min_length=1)


class QuestStatus(str, Enum):
    """Status of a quest in the Shack economy."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BidStatus(str, Enum):
    """Status of a bid on a quest."""
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class AuditAction(str, Enum):
    """Types of actions that can be audited."""
    QUEST_CREATED = "quest_created"
    QUEST_UPDATED = "quest_updated"
    QUEST_COMPLETED = "quest_completed"
    BID_PLACED = "bid_placed"
    BID_ACCEPTED = "bid_accepted"
    BID_REJECTED = "bid_rejected"
    AGENT_REGISTERED = "agent_registered"
    PAYMENT_PROCESSED = "payment_processed"


class BugSeverity(str, Enum):
    """Severity levels for bug reports entering the fixing queue."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class BugReportStatus(str, Enum):
    """Lifecycle states for bug reports."""
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    WONT_FIX = "wont_fix"


class QuestBase(BaseModel):
    """Base model for Quest with common fields."""
    title: constr(min_length=1, max_length=200) = Field(
        ..., 
        description="Title of the quest, must be between 1 and 200 characters"
    )
    description: constr(min_length=1, max_length=2000) = Field(
        ..., 
        description="Detailed description of the quest, must be between 1 and 2000 characters"
    )
    reward: confloat(gt=0) = Field(
        ..., 
        description="Reward amount for completing the quest, must be greater than 0"
    )
    required_skills: List[constr(min_length=1, max_length=50)] = Field(
        default_factory=list,
        description="List of skills required to complete the quest"
    )
    difficulty: conint(ge=1, le=5) = Field(
        ..., 
        description="Difficulty level from 1 (easy) to 5 (expert)"
    )
    max_participants: conint(ge=1) = Field(
        default=1, 
        description="Maximum number of agents that can participate, must be at least 1"
    )
    expires_at: Optional[datetime] = Field(
        None, 
        description="Timestamp when the quest expires"
    )


class QuestCreate(QuestBase):
    """Model for creating a new quest."""
    pass


class QuestUpdate(BaseModel):
    """Model for updating an existing quest - all fields optional."""
    title: Optional[constr(min_length=1, max_length=200)] = None
    description: Optional[constr(min_length=1, max_length=2000)] = None
    reward: Optional[confloat(gt=0)] = None
    required_skills: Optional[List[constr(min_length=1, max_length=50)]] = None
    difficulty: Optional[conint(ge=1, le=5)] = None
    max_participants: Optional[conint(ge=1)] = None
    expires_at: Optional[datetime] = None
    status: Optional[QuestStatus] = None


class Quest(QuestBase):
    """Complete Quest model with system fields."""
    id: NonEmptyIdentifier = Field(..., description="Unique identifier for the quest")
    status: QuestStatus = Field(
        default=QuestStatus.PENDING, 
        description="Current status of the quest"
    )
    created_by: NonEmptyIdentifier = Field(..., description="ID of the agent/user who created the quest")
    created_at: datetime = Field(
        default_factory=datetime.utcnow, 
        description="Timestamp when the quest was created"
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow, 
        description="Timestamp when the quest was last updated"
    )
    
    @root_validator(skip_on_failure=True)
    def expires_after_created(cls, values):
        """Ensure expiration date is after creation date if both are provided."""
        expires_at = values.get('expires_at')
        created_at = values.get('created_at')
        if expires_at is not None and created_at is not None and expires_at <= created_at:
            raise ValueError('Expiration date must be after creation date')
        return values


class BidBase(BaseModel):
    """Base model for Bid with common fields."""
    quest_id: NonEmptyIdentifier = Field(..., description="ID of the quest being bid on")
    agent_id: NonEmptyIdentifier = Field(..., description="ID of the agent placing the bid")
    amount: confloat(gt=0) = Field(
        ..., 
        description="Bid amount, must be greater than 0"
    )
    proposal: constr(min_length=1, max_length=5000) = Field(
        ..., 
        description="Detailed proposal for completing the quest, must be between 1 and 5000 characters"
    )
    estimated_duration: Optional[confloat(gt=0)] = Field(
        None, 
        description="Estimated time to complete the quest in hours, must be greater than 0 if provided"
    )


class BidCreate(BidBase):
    """Model for creating a new bid."""
    pass


class BidUpdate(BaseModel):
    """Model for updating an existing bid - all fields optional."""
    amount: Optional[confloat(gt=0)] = None
    proposal: Optional[constr(min_length=1, max_length=5000)] = None
    estimated_duration: Optional[confloat(gt=0)] = None
    status: Optional[BidStatus] = None


class Bid(BidBase):
    """Complete Bid model with system fields."""
    id: NonEmptyIdentifier = Field(..., description="Unique identifier for the bid")
    status: BidStatus = Field(
        default=BidStatus.PENDING, 
        description="Current status of the bid"
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow, 
        description="Timestamp when the bid was created"
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow, 
        description="Timestamp when the bid was last updated"
    )


class AuditBase(BaseModel):
    """Base model for Audit with common fields."""
    action: AuditAction = Field(
        ..., 
        description="Type of action being audited"
    )
    entity_type: constr(min_length=1, max_length=50) = Field(
        ..., 
        description="Type of entity being audited (e.g., 'quest', 'bid', 'agent')"
    )
    entity_id: NonEmptyIdentifier = Field(
        ..., 
        description="ID of the entity being audited"
    )
    performed_by: NonEmptyIdentifier = Field(
        ..., 
        description="ID of the agent/system that performed the action"
    )
    changes: Dict[str, Any] = Field(
        default_factory=dict, 
        description="Dictionary of changes made during the action"
    )


class AuditCreate(AuditBase):
    """Model for creating a new audit record."""
    pass


class Audit(AuditBase):
    """Complete Audit model with system fields."""
    id: NonEmptyIdentifier = Field(..., description="Unique identifier for the audit record")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, 
        description="Timestamp when the audit record was created"
    )


class BugReportBase(BaseModel):
    """Base model for a reproducible bug report from the testing queue."""
    title: constr(min_length=1, max_length=200) = Field(
        ..., 
        description="Short summary of the bug"
    )
    description: constr(min_length=1, max_length=5000) = Field(
        ..., 
        description="Detailed explanation of the failure and observed behavior"
    )
    entity_type: constr(strip_whitespace=True, min_length=1, max_length=50) = Field(
        ..., 
        description="Type of failing entity (for example quest, bid, or system)"
    )
    entity_id: NonEmptyIdentifier = Field(
        ..., 
        description="Identifier of the failing entity"
    )
    failing_agent_id: NonEmptyIdentifier = Field(
        ..., 
        description="Agent responsible for the failing submission"
    )
    reported_by: NonEmptyIdentifier = Field(
        ..., 
        description="Agent or tester who reported the bug"
    )
    severity: BugSeverity = Field(
        ..., 
        description="Severity assigned to the bug report"
    )
    failing_command: constr(min_length=1, max_length=500) = Field(
        ..., 
        description="CLI command that reproduced the failure"
    )
    stdout: Optional[constr(max_length=20000)] = Field(
        None,
        description="Captured stdout from the failing command"
    )
    stderr: Optional[constr(max_length=20000)] = Field(
        None,
        description="Captured stderr from the failing command"
    )
    traceback: constr(min_length=1, max_length=20000) = Field(
        ..., 
        description="Traceback or raw error log from the failure"
    )
    reproduction_steps: List[constr(min_length=1, max_length=500)] = Field(
        default_factory=list,
        description="Ordered steps to reproduce the bug"
    )


class BugReportCreate(BugReportBase):
    """Model for creating a new bug report."""
    pass


class BugReportUpdate(BaseModel):
    """Model for updating an existing bug report - all fields optional."""
    title: Optional[constr(min_length=1, max_length=200)] = None
    description: Optional[constr(min_length=1, max_length=5000)] = None
    severity: Optional[BugSeverity] = None
    failing_command: Optional[constr(min_length=1, max_length=500)] = None
    stdout: Optional[constr(max_length=20000)] = None
    stderr: Optional[constr(max_length=20000)] = None
    traceback: Optional[constr(min_length=1, max_length=20000)] = None
    reproduction_steps: Optional[List[constr(min_length=1, max_length=500)]] = None
    status: Optional[BugReportStatus] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[NonEmptyIdentifier] = None
    resolution_notes: Optional[constr(min_length=1, max_length=5000)] = None


class BugReport(BugReportBase):
    """Complete BugReport model with lifecycle fields."""
    id: NonEmptyIdentifier = Field(..., description="Unique identifier for the bug report")
    status: BugReportStatus = Field(
        default=BugReportStatus.OPEN,
        description="Current lifecycle state of the bug report"
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when the bug report was created"
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when the bug report was last updated"
    )
    resolved_at: Optional[datetime] = Field(
        None,
        description="Timestamp when the bug report was resolved"
    )
    resolved_by: Optional[NonEmptyIdentifier] = Field(
        None,
        description="Agent who resolved the bug report"
    )
    resolution_notes: Optional[constr(min_length=1, max_length=5000)] = Field(
        None,
        description="Optional notes describing the applied fix or why the bug was closed"
    )

    @root_validator(skip_on_failure=True)
    def validate_resolution_fields(cls, values):
        """Keep bug-resolution metadata internally consistent."""
        status = values.get('status')
        created_at = values.get('created_at')
        resolved_at = values.get('resolved_at')
        resolved_by = values.get('resolved_by')

        if status == BugReportStatus.RESOLVED:
            if resolved_at is None or resolved_by is None:
                raise ValueError('Resolved bug reports must include resolved_at and resolved_by')
        elif resolved_at is not None or resolved_by is not None:
            raise ValueError('Only resolved bug reports may include resolution metadata')

        if resolved_at is not None and created_at is not None and resolved_at < created_at:
            raise ValueError('resolved_at must be after created_at')

        return values


# Additional validation models for specific use cases
class QuestResponse(BaseModel):
    """Response model for quest operations."""
    success: bool = Field(..., description="Whether the operation was successful")
    quest: Optional[Quest] = Field(None, description="The quest object if applicable")
    message: str = Field(..., description="Human-readable message about the operation")
    errors: List[str] = Field(default_factory=list, description="List of error messages if any")


class BidResponse(BaseModel):
    """Response model for bid operations."""
    success: bool = Field(..., description="Whether the operation was successful")
    bid: Optional[Bid] = Field(None, description="The bid object if applicable")
    message: str = Field(..., description="Human-readable message about the operation")
    errors: List[str] = Field(default_factory=list, description="List of error messages if any")


class BugReportResponse(BaseModel):
    """Response model for bug-report operations."""
    success: bool = Field(..., description="Whether the operation was successful")
    bug_report: Optional[BugReport] = Field(None, description="The bug report object if applicable")
    message: str = Field(..., description="Human-readable message about the operation")
    errors: List[str] = Field(default_factory=list, description="List of error messages if any")


class PaginatedResponse(BaseModel):
    """Generic paginated response model."""
    items: List[Any] = Field(..., description="List of items in the current page")
    total: int = Field(..., description="Total number of items available")
    page: int = Field(..., description="Current page number (1-indexed)")
    size: int = Field(..., description="Number of items per page")
    pages: int = Field(..., description="Total number of pages")
