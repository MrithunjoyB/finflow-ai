"""Strict enumerations for the future FinFlow research core."""

from enum import Enum


class RunVariant(str, Enum):
    V0_DETERMINISTIC = "V0_DETERMINISTIC"
    V1_GENERIC = "V1_GENERIC"
    V2_ORACLE_SPECIALIST = "V2_ORACLE_SPECIALIST"
    V3_ROUTED = "V3_ROUTED"
    V4_ALL_SPECIALISTS = "V4_ALL_SPECIALISTS"
    V5_ROUTED_VERIFIED = "V5_ROUTED_VERIFIED"
    V6_RANDOM_ROUTING = "V6_RANDOM_ROUTING"


class RunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PARTIAL_SUCCESS = "partial_success"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PipelineStage(str, Enum):
    INGESTION = "ingestion"
    VALIDATION = "validation"
    PARSING = "parsing"
    FACT_EXTRACTION = "fact_extraction"
    EVIDENCE_MAPPING = "evidence_mapping"
    ROUTING = "routing"
    PROVIDER_REQUEST = "provider_request"
    ROLE_EXECUTION = "role_execution"
    VERIFICATION = "verification"
    SYNTHESIS = "synthesis"
    METRIC_COMPUTATION = "metric_computation"
    PERSISTENCE = "persistence"
    API_SERIALISATION = "api_serialisation"
    FRONTEND_PRESENTATION = "frontend_presentation"


class EvidenceKind(str, Enum):
    TEXT = "text"
    TABLE = "table"
    CELL = "cell"
    CALCULATION = "calculation"
    METADATA = "metadata"


class FactKind(str, Enum):
    MONETARY = "monetary"
    PERCENTAGE = "percentage"
    COUNT = "count"
    DATE = "date"
    TEXT = "text"
    CALCULATED = "calculated"


class ClaimKind(str, Enum):
    OBSERVATION = "observation"
    CALCULATION = "calculation"
    INTERPRETATION = "interpretation"
    RISK = "risk"
    RECOMMENDATION = "recommendation"


class VerificationVerdict(str, Enum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    UNVERIFIABLE = "unverifiable"


class FailureSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class DataClassification(str, Enum):
    PUBLIC = "public"
    SYNTHETIC = "synthetic"
    PRIVATE_CONSENTED = "private_consented"
    RESTRICTED = "restricted"


class RoleKey(str, Enum):
    FINANCIAL_ANALYST = "financial_analyst"
    RISK_CONTROLS_ANALYST = "risk_controls_analyst"
    OPERATIONS_ANALYST = "operations_analyst"
    MARKET_ANALYST = "market_analyst"
    EVIDENCE_VERIFIER = "evidence_verifier"
    SYNTHESIS_AGENT = "synthesis_agent"


class MetricFamily(str, Enum):
    OBJECTIVE = "objective"
    HUMAN_RUBRIC = "human_rubric"
    OPERATIONAL = "operational"
    CONSISTENCY = "consistency"
    HUMAN_EVALUATION = "human_evaluation"
