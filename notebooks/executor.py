from dataclasses import dataclass


@dataclass
class ExecutionResult:
    status: str
    logs: str
    score: float | None = None


def run_notebook(container_image: str, notebook_path: str) -> ExecutionResult:
    """
    Placeholder for Docker-based execution.
    TODO: run container with:
    - no network access
    - strict CPU/memory/time limits
    - read-only dataset mounts
    - env DATASET_DIR set to the path where train.csv and transactions_datathon_ready.csv
      are mounted, so notebook code can pd.read_csv(DATASET_DIR + "/train.csv") with no download
    """
    return ExecutionResult(status="queued", logs="Execution queued.")
