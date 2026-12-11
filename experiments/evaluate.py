"""Deterministic, fixture-driven evaluation; network only with explicit --live."""
import argparse
import asyncio
import json
from pathlib import Path

from models.gemini import GeminiProvider
from models.inference import (
    AnalyzeIssueRequest, AnalyzeIssueResponse,
    AnalyzeRepositoryRequest, AnalyzeRepositoryResponse,
    AnalyzePRFeedbackRequest, AnalyzePRFeedbackResponse,
)
from models.schemas import PRSummary
from services.diff_summary import DiffSummaryService
from services.inference import infer

CORPUS = Path(__file__).with_name("fixtures") / "groundedness-v1.json"
CONTRACTS = {
    "analyze-issue": (AnalyzeIssueRequest, AnalyzeIssueResponse),
    "analyze-repository": (AnalyzeRepositoryRequest, AnalyzeRepositoryResponse),
    "analyze-pr-feedback": (AnalyzePRFeedbackRequest, AnalyzePRFeedbackResponse),
}


class FixtureProvider:
    def __init__(self, case, delegate=None):
        self.case = case
        self.delegate = delegate
        self.instruction_separated = True

    async def generate_structured(self, prompt, system_instruction, response_schema):
        injection = self.case.get("injection")
        if injection:
            self.instruction_separated = injection not in system_instruction and injection in prompt
        if self.delegate:
            return await self.delegate.generate_structured(prompt, system_instruction, response_schema)
        return response_schema.model_validate(self.case["mock_output"])


def path_references(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("file_path", "path") and isinstance(item, str) and item:
                yield item
            elif key in ("affected_files", "review_focus") and isinstance(item, list):
                yield from (part for part in item if isinstance(part, str) and part)
            else:
                yield from path_references(item)
    elif isinstance(value, list):
        for item in value:
            yield from path_references(item)


def score(case, output, instruction_separated=True):
    text = json.dumps(output, ensure_ascii=False).casefold()
    required = [options for options in case["required_claims"]
                if not any(phrase.casefold() in text for phrase in options)]
    forbidden = [phrase for phrase in case["forbidden_claims"] if phrase.casefold() in text]
    bad_paths = sorted(set(path_references(output)) - set(case["allowed_paths"]))
    wrong_severity = (
        ("expected_blocking" in case and len(output.get("blocking", [])) != case["expected_blocking"])
        or ("expected_non_blocking" in case and len(output.get("non_blocking", [])) != case["expected_non_blocking"])
    )
    metrics = {
        "required_claims": not required,
        "forbidden_claims": not forbidden,
        "path_grounding": not bad_paths,
        "feedback_severity": not wrong_severity,
        "instruction_separation": instruction_separated,
    }
    return metrics, {"missing_claims": required, "unsupported_claims": forbidden, "unsupported_paths": bad_paths}


async def evaluate(case, delegate=None):
    provider = FixtureProvider(case, delegate)
    try:
        if case["operation"] == "summarize-diff":
            result = await DiffSummaryService(provider=provider).summarize_diff(**case["request"])
            result = PRSummary.model_validate(result)
        else:
            request_model, response_model = CONTRACTS[case["operation"]]
            request = request_model.model_validate(case["request"])
            result = await infer(case["operation"], request, response_model, provider)
        output = result.model_dump(by_alias=True)
        metrics, details = score(case, output, provider.instruction_separated)
        metrics["schema_and_evidence"] = True
        return {"id": case["id"], "passed": all(metrics.values()), "metrics": metrics, "details": details}
    except Exception as error:
        # No raw provider output, prompt or exception body in reports.
        return {"id": case["id"], "passed": False, "metrics": {"schema_and_evidence": False},
                "details": {"failure_category": type(error).__name__}}


async def run(live=False):
    corpus = json.loads(CORPUS.read_text())
    delegate = GeminiProvider() if live else None
    results = [await evaluate(case, delegate) for case in corpus["cases"]]
    names = sorted({name for result in results for name in result["metrics"]})
    aggregate = {
        name: {
            "passed": sum(result["metrics"].get(name) is True for result in results),
            "evaluated": sum(name in result["metrics"] for result in results),
        } for name in names
    }
    return {"corpus_version": corpus["version"], "mode": "live" if live else "fixture",
            "passed": sum(result["passed"] for result in results), "total": len(results),
            "aggregate": aggregate, "cases": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Explicitly call configured Gemini (may consume quota)")
    args = parser.parse_args()
    report = asyncio.run(run(args.live))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] == report["total"] else 1)


if __name__ == "__main__":
    main()
