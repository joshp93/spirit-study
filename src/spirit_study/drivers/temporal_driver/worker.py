"""Worker construction for the Temporal driver."""

from __future__ import annotations

import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from spirit_study.drivers.temporal_driver.activities import (
    LLMFactory,
    create_activities,
    default_llm_factory,
)
from spirit_study.drivers.temporal_driver.workflow import StudyWorkflow

DEFAULT_SERVER_TARGET = "localhost:7233"
DEFAULT_TASK_QUEUE = "spirit-study"


def build_worker(
    client: Client,
    *,
    task_queue: str = DEFAULT_TASK_QUEUE,
    llm_factory: LLMFactory | None = None,
    max_concurrent_activities: int | None = None,
) -> Worker:
    """Create a worker registered with the study workflow and activities.

    Args:
        client: Connected Temporal client.
        task_queue: Task queue the worker polls.
        llm_factory: Creates the model client bound to the activities.
        max_concurrent_activities: Optional cap on concurrent activities.

    Returns:
        A worker that has not been started yet.
    """
    return Worker(
        client,
        task_queue=task_queue,
        workflows=[StudyWorkflow],
        activities=create_activities(llm_factory or default_llm_factory),
        max_concurrent_activities=max_concurrent_activities,
    )


async def amain() -> None:
    """Run a standalone worker until cancelled."""
    target = os.environ.get("TEMPORAL_ADDRESS", DEFAULT_SERVER_TARGET)
    client = await Client.connect(target)
    worker = build_worker(client)
    await worker.run()


def main() -> None:
    """Run the standalone worker entry point."""
    asyncio.run(amain())


if __name__ == "__main__":
    main()
