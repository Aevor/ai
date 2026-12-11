"""Provider-independent inference and deterministic evidence checks."""
from collections import defaultdict

from pydantic import ValidationError

from models.gemini import GeminiResponseError
from prompts.inference import build_prompt


def _safe_path(path):
    return (
        bool(path) and not path.startswith("/") and "\\" not in path
        and ":" not in path and all(part not in ("", ".", "..", ".git") for part in path.split("/"))
        and not any(ord(char) < 32 for char in path)
    )


def _fail():
    raise GeminiResponseError("Structured output references unsupported repository evidence")


def validate_evidence(operation, request, result):
    chunks = defaultdict(list)
    for chunk in getattr(request, "context_chunks", []):
        chunks[chunk.file_path].append(chunk)

    if operation == "analyze":
        for insight in result.insights:
            if not _safe_path(insight.file_path) or not any(
                chunk.start_line <= insight.start_line <= insight.end_line <= chunk.end_line
                for chunk in chunks[insight.file_path]
            ):
                _fail()
    elif operation == "analyze-issue":
        if any(not _safe_path(path) or path not in chunks for path in result.affected_files):
            _fail()
    elif operation == "analyze-repository":
        structure = request.structure
        known = set(structure.entry_points + structure.app_scopes + structure.config_files + structure.test_files + structure.build_files)
        for component in result.components:
            if not _safe_path(component.path) or not any(
                component.path == path or path.startswith(component.path + "/") for path in known
            ):
                _fail()
        names = {component.name for component in result.components}
        if any(relation.from_ not in names or relation.to not in names for relation in result.relationships):
            _fail()
    elif operation == "generate-changes":
        seen = set()
        for change in [*result.changes, *result.tests]:
            path = change.file_path
            if not _safe_path(path) or path in seen or path.split("/")[-1].startswith(".env"):
                _fail()
            seen.add(path)
            if change.operation == "add" and path in chunks:
                _fail()
            if change.operation in ("modify", "delete") and path not in chunks:
                _fail()
            if hasattr(change, "original_context"):
                if change.operation in ("modify", "delete") and (
                    not change.original_context or not any(change.original_context in c.content for c in chunks[path])
                ):
                    _fail()
            if change.operation != "delete" and not change.proposed_content:
                _fail()
    elif operation == "analyze-impact":
        deterministic = {item.to_file for item in request.direct_impacts}
        for impact in result.impacts:
            if not _safe_path(impact.file_path) or impact.file_path not in chunks or impact.file_path in deterministic:
                _fail()
            # Platform labels all model-derived results as inferred.
            if not impact.rationale.startswith("Possible: "):
                impact.rationale = "Possible: " + impact.rationale
    elif operation == "analyze-pr-feedback":
        authors = {review.author_login for review in request.reviews}
        authors.update(item.author_login for item in request.review_comments + request.issue_comments)
        paths = {file.filename for file in request.files} | set(chunks)
        paths.update(item.path for item in request.review_comments)
        for item in [*result.blocking, *result.non_blocking]:
            if item.author_login and item.author_login not in authors:
                _fail()
            if item.file_path and (not _safe_path(item.file_path) or item.file_path not in paths):
                _fail()
            if item.line is not None and not (
                any(c.path == item.file_path and c.line == item.line for c in request.review_comments)
                or any(c.start_line <= item.line <= c.end_line for c in chunks[item.file_path])
            ):
                _fail()
            sources = [review.body for review in request.reviews] + [
                comment.body for comment in request.review_comments + request.issue_comments
            ] + [check.name + " " + check.status + " " + check.description for check in request.checks]
            if not item.original_text or not any(item.original_text in source for source in sources):
                _fail()
        if not (request.checks or request.reviews or request.review_comments or request.issue_comments):
            if result.blocking or result.non_blocking or not result.insufficient_context:
                _fail()


async def infer(operation, request, response_model, provider):
    instruction, payload = build_prompt(operation, request)
    try:
        output = await provider.generate_structured(
            prompt=payload, system_instruction=instruction, response_schema=response_model
        )
        result = response_model.model_validate(output.model_dump(by_alias=True) if hasattr(output, "model_dump") else output)
        validate_evidence(operation, request, result)
        if len(result.model_dump_json(by_alias=True).encode("utf-8")) > 4 * 1024 * 1024:
            raise GeminiResponseError("Structured output exceeds response budget")
        return result
    except ValidationError:
        raise GeminiResponseError("Invalid structured inference response") from None
