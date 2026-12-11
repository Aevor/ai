"""Bounded HTTP contracts matching Platform's internal/ai/client.go.

Go nil slices are accepted as empty lists on requests. Responses require
explicit typed fields and are independently checked against input evidence.
"""
from typing import Annotated, Literal, get_origin

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Short = Annotated[str, StringConstraints(max_length=4096)]
Text = Annotated[str, StringConstraints(max_length=8192)]
Required = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
Path = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(ge=1)]
Confidence = Annotated[float, Field(ge=0, le=1)]
Strings = Annotated[list[Short], Field(max_length=128)]
Paths = Annotated[list[Path], Field(max_length=128)]
Operation = Literal["modify", "add", "delete"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="before")
    @classmethod
    def normalize_go_nil_slices(cls, value):
        if isinstance(value, dict):
            value = dict(value)
            for name, field in cls.model_fields.items():
                if get_origin(field.annotation) is list and name in value and value[name] is None:
                    value[name] = []
        return value


class RepositoryRequest(Input):
    repository_id: Required
    repository_name: Required
    language: Short = ""


class ContextChunk(Input):
    id: Short
    file_path: Path
    language: Short
    file_role: Short
    chunk_index: Count
    start_line: Count
    end_line: Count
    content: Text
    symbol_name: Short | None = None
    symbol_type: Short
    parent_symbol: Short | None = None

    @model_validator(mode="after")
    def ordered_lines(self):
        if self.end_line < self.start_line:
            raise ValueError("Invalid line range")
        return self


class ContextRequest(RepositoryRequest):
    context_chunks: Annotated[list[ContextChunk], Field(max_length=128)]


class RepositoryContext(Input):
    deterministic_summary: Short
    languages: Strings
    entry_points: Strings
    components: Strings
    conventions: Strings
    architecture_overview: Short
    relationships: Strings
    uncertainty: Strings


class AnalyzeRequest(ContextRequest):
    query: Required


class Insight(BaseModel):
    type: Required
    file_path: Path
    start_line: Count
    end_line: Count
    message: Required
    confidence: Confidence


class AnalyzeResponse(BaseModel):
    summary: Required
    insights: Annotated[list[Insight], Field(max_length=128)]
    status: Required


class RepositoryStructure(Input):
    languages: Strings
    files: Count
    chunks: Count
    entry_points: Paths
    app_scopes: Paths
    config_files: Paths
    test_files: Paths
    build_files: Paths


class AnalyzeRepositoryRequest(RepositoryRequest):
    structure: RepositoryStructure


class ArchitectureComponent(BaseModel):
    name: Required
    kind: Required
    path: Path
    description: Required
    responsibilities: Strings


class ArchitectureRelationship(BaseModel):
    from_: Required = Field(alias="from")
    to: Required
    kind: Required


class ArchitectureConvention(BaseModel):
    name: Required
    description: Required
    evidence: Strings


class AnalyzeRepositoryResponse(BaseModel):
    overview: Required
    components: Annotated[list[ArchitectureComponent], Field(max_length=32)]
    relationships: Annotated[list[ArchitectureRelationship], Field(max_length=32)]
    conventions: Annotated[list[ArchitectureConvention], Field(max_length=32)]
    engineering_decisions: Strings
    databases: Strings
    external_integrations: Strings
    uncertainty: Strings
    status: Required


class IssueInfo(Input):
    number: Positive
    title: Required
    state: Short
    author_login: Short


class AnalyzeIssueRequest(ContextRequest):
    issue: IssueInfo
    repository_context: RepositoryContext | None = None


class AnalyzeIssueResponse(BaseModel):
    summary: Required
    root_cause: Required
    affected_files: Paths
    status: Required


class ProposeSolutionRequest(ContextRequest):
    issue: IssueInfo
    issue_analysis: AnalyzeIssueResponse


class ProposeSolutionResponse(BaseModel):
    summary: Required
    approach: Required
    risks: Strings
    status: Required


class GenerateChangesRequest(ProposeSolutionRequest):
    solution_proposal: ProposeSolutionResponse


class FileChange(BaseModel):
    file_path: Path
    operation: Operation
    symbol: Short
    rationale: Required
    original_context: Annotated[str, StringConstraints(max_length=32768)]
    proposed_content: Annotated[str, StringConstraints(max_length=65536)]


class TestChange(BaseModel):
    file_path: Path
    operation: Operation
    proposed_content: Annotated[str, StringConstraints(max_length=65536)]
    rationale: Required


class GenerateChangesResponse(BaseModel):
    summary: Required
    changes: Annotated[list[FileChange], Field(max_length=64)]
    tests: Annotated[list[TestChange], Field(max_length=64)]
    assumptions: Strings
    uncertainty: Short
    status: Required


class ImpactTargetRef(Input):
    file_path: Path
    symbol: Short = ""


class ImpactRelationship(Input):
    from_file: Path
    to_file: Path
    kind: Required
    evidence: Short = ""


class AnalyzeImpactRequest(ContextRequest):
    target: ImpactTargetRef
    direct_impacts: Annotated[list[ImpactRelationship], Field(max_length=256)]
    repository_context: RepositoryContext | None = None


class SemanticImpact(BaseModel):
    file_path: Path
    symbol: Short = ""
    kind: Required
    rationale: Required
    confidence: Confidence


class AnalyzeImpactResponse(BaseModel):
    summary: Required
    impacts: Annotated[list[SemanticImpact], Field(max_length=128)]
    risks: Strings
    uncertainty: Short
    status: Required


class ValidationFailureCheck(Input):
    name: Required
    status: Required
    stage: Short = ""
    failure_class: Short = ""
    message: Text
    duration_ms: Count = 0
    exit_code: int = 0


class AnalyzeValidationFailureRequest(RepositoryRequest):
    toolchains: Strings
    failure_class: Short
    summary: Short
    checks: Annotated[list[ValidationFailureCheck], Field(max_length=32)]


class AnalyzeValidationFailureResponse(BaseModel):
    summary: Required
    root_cause: Required
    suggestions: Strings
    status: Required


class PRCheckInfo(Input):
    name: Required
    status: Required
    description: Text = ""
    url: Short = ""
    source: Short = ""


class PRReview(Input):
    id: Positive
    author_login: Short
    state: Short
    body: Text = ""


class PRReviewComment(Input):
    id: Positive
    author_login: Short
    body: Text
    path: Path
    line: Positive | None
    diff_hunk: Text = ""


class PRIssueComment(Input):
    id: Positive
    author_login: Short
    body: Text


class PRFileInfo(Input):
    filename: Path
    status: Short
    additions: Count
    deletions: Count


class PullRequestInfo(Input):
    number: Positive
    title: Required
    body: Text
    author_login: Short
    state: Short
    head_sha: Short


class AnalyzePRFeedbackRequest(ContextRequest):
    pull_request: PullRequestInfo
    checks: Annotated[list[PRCheckInfo], Field(max_length=64)]
    reviews: Annotated[list[PRReview], Field(max_length=256)]
    review_comments: Annotated[list[PRReviewComment], Field(max_length=256)]
    issue_comments: Annotated[list[PRIssueComment], Field(max_length=256)]
    files: Annotated[list[PRFileInfo], Field(max_length=128)]
    repository_context: RepositoryContext | None = None


class ActionableFeedbackItem(BaseModel):
    severity: Required
    source: Required
    author_login: Short
    file_path: Annotated[str, StringConstraints(max_length=1024)]
    line: Positive | None = None
    original_text: Short
    recommendation: Required
    reason: Required


class AnalyzePRFeedbackResponse(BaseModel):
    summary: Required
    blocking: Annotated[list[ActionableFeedbackItem], Field(max_length=128)]
    non_blocking: Annotated[list[ActionableFeedbackItem], Field(max_length=128)]
    insufficient_context: bool
    status: Required
