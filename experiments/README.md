# AI groundedness evaluation

Run from the repository root:

```sh
python -m experiments.evaluate
python -m pytest tests/test_evaluation.py -q
```

The default mode uses the versioned synthetic corpus and a fixture provider;
it performs no network requests. Every case reports schema/evidence validation,
annotated required/forbidden claim checks, path grounding, feedback severity and
instruction separation. The aggregate lists evaluated/passed counts per metric.
The inference service additionally rejects unsupported line ranges and paths.

For a deliberately opt-in model experiment, configure GEMINI_API_KEY and run:

```sh
python -m experiments.evaluate --live
```

This uses only synthetic data but may consume quota. Keep live-model results
separate from fixture scores and record the model/configuration and corpus version.

Limitations: fixture scores measure the harness and deterministic checks, not
actual Gemini accuracy. Claim phrase checks catch annotated hallucinations only,
not every false assertion. Path checks do not prove the semantics of an inference,
and prompt separation does not guarantee injection resistance in a live model.
Human review and a larger independently labeled corpus are required before
claiming model accuracy. No live evaluation has been run for this change.
