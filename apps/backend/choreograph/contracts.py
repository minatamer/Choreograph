from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .mcp.customer import AppointmentWindow
from .parse_document import MAX_PDF_BYTES


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True,
                             json_schema_serialization_defaults_required=True)


class Health(Contract):
    status: Literal["ok"] = "ok"
    profile: Literal["fake", "live"] = "fake"


class VerificationView(Contract):
    enabled:bool
    site_key:str|None=None
    required:bool


class Problem(Contract):
    code: str
    message: str


class StartSession(Contract):
    timezone: str = Field(min_length=1, max_length=80)
    restart: bool = False


class ResetSession(StartSession):
    generation: int = Field(ge=1)


ServiceName = Literal['regular','deep','move-out']


class DraftView(Contract):
    service: ServiceName | None = None
    bedrooms: int | None = Field(default=None,ge=1,le=3)
    oven: bool = False
    preferred_at: datetime | None = None


class QuoteItem(Contract):
    name: str
    cents: int
    minutes: int


class QuoteView(Contract):
    currency: Literal['USD']
    cents: int
    minutes: int
    revision: int
    items: list[QuoteItem]


class Scenario(Contract):
    busy_date: date | None = None
    alternative_date: date | None = None
    week_start: date | None = None
    requested_date: date | None = None
    requested_time: str | None = None


class BookingView(Contract):
    id: UUID
    enquiry_id: UUID | None
    staff_id: str
    starts_at: datetime
    ends_at: datetime
    state: Literal['blocked','confirmed','completed','cancelled']
    label: str


class RequestView(Contract):
    id: UUID
    revision: int
    status: Literal['awaiting_review','confirmed','cancelled','completed']
    fields: DraftView
    quote: QuoteView
    preferred_at: datetime
    booking: BookingView | None = None
    crm_state: str = 'not_connected'
    crm_links:dict[str,str]=Field(default_factory=dict)
    crm_receipt:dict[str,str]|None=None


class Summary(Contract):
    requests_count: int = 0
    awaiting_count: int = 0
    confirmed_count: int = 0
    booked_cents: int = 0


class DocumentView(Contract):
    id: UUID
    slot: str
    title: str
    version: str
    pages: int
    media_type: str
    private: bool


class PassageView(Contract):
    id: UUID
    page: int
    section: str
    content: str


class DocumentDetail(Contract):
    document: DocumentView
    passages: list[PassageView]


class SourceClaim(Contract):
    version_id: UUID
    passage_id: UUID
    title: str
    version: str
    page: int
    section: str
    media_type: str
    excerpt: str


class Suggestion(Contract):
    label: str
    text: str


class ChatMessage(Contract):
    id: UUID
    role: Literal['user','assistant']
    text: str
    claims: list[SourceClaim] = Field(default_factory=list)
    cards: list[Literal['services','clarify','quote','week','reserve','review','booking','manage']] = Field(default_factory=list)
    request_id: UUID | None = None
    suggestions: list[Suggestion] = Field(default_factory=list)
    requested_date: date | None = None
    requested_period: Literal['morning','afternoon'] | None = None
    revision: int


class CRMStage(Contract):
    id: str
    label: str


class CRMDestination(CRMStage):
    stages: list[CRMStage]


class CRMConnectionView(Contract):
    id: UUID
    label: str
    provider: Literal['fake','hubspot']
    state: str
    consented: bool
    can_uninstall: bool
    contact_name: str
    contact_email: str
    cleanup_state: str = 'not_requested'
    uninstall_state: str = 'not_requested'
    destinations: list[CRMDestination] = Field(default_factory=list)
    destination_label: str | None = None


class OAuthChallenge(Contract):
    state: str
    authorize_url: str | None
    simulated: bool


class McpGrantView(Contract):
    id: str
    client: str
    expires_at: datetime
    allow_direct_booking: bool = False


class McpGuidePassage(Contract):
    title: str
    page: int
    section: str
    excerpt: str
    href: str
    version_id: UUID


class McpGuideResult(Contract):
    kind: Literal['guides']
    passages: list[McpGuidePassage]


class McpQuoteResult(Contract):
    kind: Literal['quote']
    quote: QuoteView


class McpAppointmentResult(Contract):
    kind: Literal['appointments']
    window: AppointmentWindow


class McpReviewView(Contract):
    ref: UUID
    status: Literal['pending_review', 'confirmed', 'dismissed', 'stale', 'expired']
    revision: int
    quote: QuoteView
    start: datetime
    end: datetime
    expires_at: datetime
    request_id: UUID | None = None


McpBusinessAction = Literal['approve', 'decline', 'reschedule', 'cancel', 'complete']


class McpBusinessAppointmentTerms(Contract):
    start: datetime
    end: datetime
    staff_id: Literal['ada', 'noah'] | None = None


class McpBusinessReviewView(Contract):
    ref: UUID
    status: Literal['pending_review', 'confirmed', 'dismissed', 'stale', 'expired', 'failed']
    action: McpBusinessAction
    request_id: UUID
    request_revision: int
    service: ServiceName
    quote: QuoteView
    current: McpBusinessAppointmentTerms
    proposed: McpBusinessAppointmentTerms | None = None
    expires_at: datetime
    failure_message: str | None = None


class McpSessionView(Contract):
    endpoint: str
    grants: list[McpGrantView]
    result: McpGuideResult | McpQuoteResult | McpAppointmentResult | None = None
    review: McpReviewView | None = None
    business_endpoint: str | None = None
    business_grants: list[McpGrantView] = Field(default_factory=list)
    business_review: McpBusinessReviewView | None = None


class McpSyncView(Contract):
    workspace_id: UUID
    generation: int
    revision: int
    connected: bool
    business_connected: bool | None = None


class SessionView(Contract):
    workspace_id: UUID
    timezone: str
    expires_at: datetime
    generation: int
    revision: int
    csrf: str
    profile: Literal["fake", "live"] = "fake"
    crm_provider: Literal['fake', 'hubspot', 'disabled'] = 'fake'
    crm_mode: str
    draft: DraftView
    messages: list[ChatMessage]
    quote: QuoteView | None = None
    scenario: Scenario = Field(default_factory=Scenario)
    requests: list[RequestView] = Field(default_factory=list)
    calendar: list[BookingView] = Field(default_factory=list)
    calendar_week_start: date | None = None
    calendar_first_week_start: date | None = None
    calendar_last_week_start: date | None = None
    summary: Summary = Field(default_factory=Summary)
    documents: list[DocumentView] = Field(default_factory=list)
    uploads_left: int = 4
    upload_attempts_left: int = 8
    connection: CRMConnectionView | None = None
    crm_available: bool = True
    crm_schema_setup_allowed: bool = False
    mcp: McpSessionView | None = None


class Command(Contract):
    generation: int = Field(ge=1,strict=True)
    revision: int = Field(ge=1,strict=True)


class DraftCommand(Command):
    service: ServiceName | None = None
    bedrooms: int | None = Field(default=None,ge=1,le=3,strict=True)
    oven: bool = False
    preferred_at: datetime | None = None


class SubmitCommand(Command):
    accept_quote: Literal[True]


class ChatCommand(Command):
    text: str = Field(min_length=1,max_length=1200)


class OAuthCallback(Command):
    state: str = Field(min_length=32,max_length=100)
    code: str = Field(default='',max_length=600)
    denied: bool = False


class CRMConsent(Command):
    connection_id: UUID
    confirm: Literal[True]


class CRMFinish(CRMConsent):
    cleanup: bool = False
    uninstall: bool = False


class CRMSetup(CRMConsent):
    pipeline_id: str = Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    stage_id: str = Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    allow_schema: bool = False


class UploadDocument(Command):
    kind: Literal['pdf','text']
    filename: str = Field(min_length=1,max_length=255)
    data: str = Field(min_length=1,max_length=4*((MAX_PDF_BYTES+2)//3))


class ReplacementNotice(Contract):
    ready: bool
    code: str
    message: str


class BookingCommand(Command):
    request_revision: int = Field(ge=1,strict=True)
    confirm: Literal[True]
    staff_id: Literal['ada','noah'] | None = None
    preferred_at: datetime | None = None


class ActionReceipt(Contract):
    action: Literal['confirmed','rescheduled','cancelled','completed']
    status: Literal['accepted']
    booking_id: UUID | None
    enquiry_revision: int
    crm_state: str


class SlotView(Contract):
    start: datetime
    end: datetime
    staff_ids: list[str]


class OccupiedView(Contract):
    start: datetime
    end: datetime
    staff_id: str


class DayView(Contract):
    date: date
    weekday: str
    status: Literal['past','outside','closed','available','busy']
    slots: list[SlotView]
    occupied: list[OccupiedView]


class WeekView(Contract):
    week_start: date
    timezone: str
    minutes: int
    days: list[DayView]
    can_previous: bool
    can_next: bool
    preview: bool = False


class MutationView(Contract):
    state: SessionView
    request_id: UUID | None
    applied_revision: int
    replayed: bool
    receipt: ActionReceipt | None = None
    document_notice: ReplacementNotice | None = None
    oauth: OAuthChallenge | None = None
    crm_notice: str | None = None
