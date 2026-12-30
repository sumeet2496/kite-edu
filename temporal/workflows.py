"""Durable Temporal workflow for Kite's daily scheduled job (scripts/daily.py).

The workflow only awaits activities, so it stays deterministic. Network, file,
database and LLM calls belong in activities.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    import activities

TASK_QUEUE = "kite-daily"


@workflow.defn
class DailyMaintenanceWorkflow:
    @workflow.run
    async def run(self, day: str | None = None) -> dict:
        init = await workflow.execute_activity(
            activities.init_database,
            day,
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=RetryPolicy(maximum_attempts=5),
        )
        reminders = await workflow.execute_activity(
            activities.deliver_due_reminders,
            day,
            start_to_close_timeout=timedelta(hours=1),
            retry_policy=RetryPolicy(maximum_attempts=5),
        )
        autopilot = await workflow.execute_activity(
            activities.run_autopilot,
            day,
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RetryPolicy(maximum_attempts=5),
        )
        backup = await workflow.execute_activity(
            activities.backup_database,
            day,
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=RetryPolicy(maximum_attempts=5),
        )
        return {
            "init_database": init,
            "deliver_due_reminders": reminders,
            "run_autopilot": autopilot,
            "backup_database": backup,
        }
