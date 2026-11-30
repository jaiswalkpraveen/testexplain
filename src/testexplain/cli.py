"""Command-line interface.

Usage:
    testexplain analyze ./report.json     # Run against a real Playwright report
    testexplain analyze ./report.json --fake  # Dry run with fake gateway (no API key)

The CLI is the integration point: it wires the ingress (report file),
the reasoning (core analysis), and the LLM (gateway) together, then
prints the explanations to the terminal.
"""

import json
from pathlib import Path

import typer
from dotenv import load_dotenv

from testexplain.core import analyze_report
from testexplain.gateway import FakeGateway, OpenAICompatibleGateway
from testexplain.ingestion.package import create_bundle
from testexplain.evaluation import (
    PredictionRecord,
    ReviewRecord,
    extract_review_records,
    predict_review_records,
    score_predictions,
)

# Read .env from the project root into os.environ (no-op if absent),
# so LLM_* vars work without exporting them in every shell.
load_dotenv()

app = typer.Typer()
m3_app = typer.Typer(help="Evaluate reviewed native Playwright failures locally.")
app.add_typer(m3_app, name="m3")


def _load_review_records(path: Path) -> list[ReviewRecord]:
    data = json.loads(path.read_text())
    if not isinstance(data, list):
        raise ValueError("Review file must contain a JSON list")
    return [ReviewRecord.model_validate(item) for item in data]


def _load_prediction_records(path: Path) -> list[PredictionRecord]:
    data = json.loads(path.read_text())
    if not isinstance(data, list):
        raise ValueError("Prediction file must contain a JSON list")
    return [PredictionRecord.model_validate(item) for item in data]


@m3_app.command()
def score(review_path: Path, prediction_path: Path):
    """Print an offline scorecard for saved M3 predictions; never call an LLM."""
    try:
        scorecard = score_predictions(
            _load_review_records(review_path), _load_prediction_records(prediction_path)
        )
    except (OSError, ValueError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(scorecard, indent=2, sort_keys=True))


@m3_app.command()
def predict(
    review_path: Path,
    output: Path = typer.Option(..., "--output", "-o"),
    fake: bool = False,
):
    """Generate saved predictions from reviewed M3 records (network unless --fake)."""
    try:
        if output.exists():
            raise ValueError(f"Output already exists: {output}; choose a new path")
        reviews = _load_review_records(review_path)
        gateway = FakeGateway() if fake else OpenAICompatibleGateway()
        predictions = predict_review_records(reviews, gateway)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x") as destination:
            destination.write(
                json.dumps([r.model_dump() for r in predictions], indent=2) + "\n"
            )
    except (OSError, ValueError, KeyError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Generated {len(predictions)} prediction(s) into {output}")


@m3_app.command()
def extract(report_path: str, output: Path = typer.Option(..., "--output", "-o")):
    """Create an unlabelled local review queue; never call an LLM."""
    try:
        if output.exists():
            raise ValueError(f"Output already exists: {output}; choose a new path")
        records = extract_review_records(report_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x") as destination:
            destination.write(
                json.dumps([r.model_dump() for r in records], indent=2) + "\n"
            )
    except (OSError, ValueError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Extracted {len(records)} review record(s) into {output}")


@app.callback()
def _main() -> None:
    """testExplain: explain why your tests failed."""


@app.command()
def analyze(report_path: str, fake: bool = False):
    """Analyze a Playwright report and explain each failure.

    Args:
        report_path: Path to the Playwright JSON report file.
        fake: Use a fake gateway (no network, no API key) for testing.
    """
    if fake:
        gateway = FakeGateway()
    else:
        try:
            gateway = OpenAICompatibleGateway()
        except KeyError as exc:
            typer.echo(
                f"Error: missing environment variable {exc}. "
                "Set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL "
                "(e.g. in a .env file), or run with --fake for a no-key dry run.",
                err=True,
            )
            raise typer.Exit(code=1)

    for analysis in analyze_report(report_path, gateway):
        print(f"\n### {analysis.test_title}")
        print(
            f"[{analysis.suspected_category}] (confidence: {analysis.confidence:.0%})"
        )
        print(analysis.summary)
        if analysis.evidence:
            print("Evidence:")
            for item in analysis.evidence:
                print(f"  - {item}")
        if analysis.next_steps:
            print("Next steps:")
            for step in analysis.next_steps:
                print(f"  - {step}")


@app.command()
def bundle(
    report_path: str,
    output: Path = typer.Option(..., "--output", "-o", help="Output ZIP bundle path"),
):
    """Package a Playwright report and its failure artifacts into one ZIP.

    Args:
        report_path: Path to the native Playwright JSON report file.
        output: Path of the ZIP bundle to write.
    """
    try:
        result = create_bundle(report_path, output)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)

    # Warnings describe artifacts we could not package; the bundle is still valid.
    for warning in result.warnings:
        typer.echo(f"Warning: {warning}", err=True)
    print(f"Bundled {result.artifact_count} artifacts into {result.output_path}")


if __name__ == "__main__":
    app()
