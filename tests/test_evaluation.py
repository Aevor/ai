import asyncio
import json

from experiments.evaluate import CORPUS, run, score


def test_versioned_fixture_evaluation():
    report = asyncio.run(run())
    assert report["mode"] == "fixture"
    assert report["total"] >= 7
    assert report["passed"] == report["total"], report


def test_hallucinated_path_and_claim_are_counted():
    case = json.loads(CORPUS.read_text())["cases"][0]
    output = {"summary": "Oracle database migration", "key_changes": [], "review_focus": ["invented.py"]}
    metrics, details = score(case, output, instruction_separated=False)
    assert not metrics["path_grounding"]
    assert not metrics["forbidden_claims"]
    assert not metrics["required_claims"]
    assert not metrics["instruction_separation"]
    assert details["unsupported_paths"] == ["invented.py"]
