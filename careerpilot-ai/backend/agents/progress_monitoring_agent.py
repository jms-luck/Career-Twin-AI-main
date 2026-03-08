from __future__ import annotations


class ProgressMonitoringAgent:
    def should_regenerate_roadmap(self, tasks_completed: int, tasks_planned: int, accuracy: float) -> bool:
        if tasks_planned == 0:
            return False
        completion = tasks_completed / tasks_planned
        return completion < 0.7 or accuracy < 65.0
