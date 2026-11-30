# TestExplain development shortcuts

.PHONY: test run-cli run-cli-fake run-api clean m3-score

# Run all tests
test:
	uv run pytest -v

# Run the CLI against the sample report (needs LLM_* configuration)
run-cli:
	uv run testexplain analyze tests/fixtures/sample_report.json

# Run the CLI with the fake gateway (no API key needed)
run-cli-fake:
	uv run testexplain analyze tests/fixtures/sample_report.json --fake

# Run the FastAPI server; then open http://127.0.0.1:8000/docs
run-api:
	uv run uvicorn testexplain.api:app --reload

# Score saved human labels and predictions offline; both paths are explicit
m3-score:
	uv run testexplain m3 score "$(REVIEWS)" "$(PREDICTIONS)"

# Remove caches and build artifacts
clean:
	rm -rf __pycache__ dist/ .pytest_cache/
