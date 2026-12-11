# Contributing to Aevor AI

Use Python 3.11 or 3.12. From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

On Windows, activate with .venv\Scripts\activate. Tests mock model providers; no live API key or private repository is needed. See [README](README.md) for configuration, local startup and the Docker health check. Never commit a populated .env.

## Code layout

- models/base.py: provider-independent interface.
- models/gemini.py: concrete Gemini provider; keep authentication and HTTP details here.
- models/schemas.py: validated request/response schemas.
- prompts/: trusted system instructions and prompt builders; caller data remains untrusted.
- services/: business logic; no GitHub, filesystem, subprocess or publication side effects.
- services/api/v1/endpoints/: HTTP routing and deliberate error mapping.
- services/core/: configuration and logging.
- tests/: unit and HTTP tests using mocks and synthetic fixtures.

## Adding an operation

1. Agree on the exact versioned API contract with [Platform](https://github.com/Aevor/platform).
2. Define bounded Pydantic request/response schemas, including failure and uncertainty behavior.
3. Keep system instructions separate from caller-supplied content; build prompts in prompts/ and orchestration in services/.
4. Use BaseModelProvider via dependency injection. A new provider implements generate_structured and validates generated data before returning it.
5. Register the handler in the v1 router; authenticate inference calls and return generic errors without raw source, credentials, or provider response bodies.
6. Test success, empty or malformed data, limits, upstream failures and injection-like content without contacting a live model.
7. Update the README and TODO only after verifying the change.

Keep branches focused, link the issue from the PR, report the exact test commands/results, and disclose skipped or failing checks. CI runs the suite on both supported Python versions and builds/starts a Docker image. Do not commit secrets, raw private code or large model artifacts.
