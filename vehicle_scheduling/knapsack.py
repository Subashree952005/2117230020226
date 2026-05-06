"""
0/1 Knapsack — Vehicle Maintenance Scheduler
============================================
Maximize total Impact score without exceeding MechanicHours budget.
Each task (vehicle) has:
  - Duration  : hours required  (weight)
  - Impact    : importance score (value)
  - TaskID    : UUID string      (identifier)
"""

from dataclasses import dataclass


@dataclass
class Task:
    task_id: str
    duration: int
    impact: int


@dataclass
class ScheduleResult:
    depot_id: int
    capacity: int
    used_hours: int
    total_impact: int
    selected_task_ids: list[str]


def knapsack(capacity: int, tasks: list[Task]) -> ScheduleResult:
    """
    Standard 0/1 Knapsack using a 1-D DP table (space-optimised).
    Time:  O(n * capacity)
    Space: O(n * capacity) for backtracking, O(capacity) for DP table
    """
    n = len(tasks)

    # dp[w] = best impact achievable with exactly w hours used
    dp = [0] * (capacity + 1)

    # keep[i][w] = True if item i was included when budget is w
    keep = [[False] * (capacity + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        task = tasks[i - 1]
        # iterate backwards to avoid using the same item twice
        for w in range(capacity, task.duration - 1, -1):
            new_val = dp[w - task.duration] + task.impact
            if new_val > dp[w]:
                dp[w] = new_val
                keep[i][w] = True

    # ── backtrack to find selected tasks ──────────────────────────────────────
    selected: list[Task] = []
    w = capacity
    for i in range(n, 0, -1):
        if keep[i][w]:
            selected.append(tasks[i - 1])
            w -= tasks[i - 1].duration

    return ScheduleResult(
        depot_id=0,          # caller fills this in
        capacity=capacity,
        used_hours=sum(t.duration for t in selected),
        total_impact=dp[capacity],
        selected_task_ids=[t.task_id for t in selected],
    )