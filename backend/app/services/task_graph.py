"""Dependency rules for an experiment plan.

Everything here is a pure function of two inputs: the plan's dependency edges
and the set of tasks already completed. Nothing touches the database, so the
rules can be tested, measured, and explained on their own.

Only completion is ever stored. Whether a task is ready or locked is derived
from the graph each time it is asked for, which means the two can never
disagree with each other.
"""

from __future__ import annotations

from collections import Counter, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.schemas.task_board import TaskState


@dataclass(frozen=True)
class GraphProblem:
    """One reason a set of dependencies cannot be executed."""

    code: str
    task_id: str
    detail: str


class InvalidTaskGraphError(ValueError):
    """Raised when a plan's dependencies cannot be put in a valid order."""

    def __init__(self, problems: Sequence[GraphProblem]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(problem.detail for problem in problems))


class UnknownTaskError(LookupError):
    """Raised when a task id does not belong to the plan."""

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        super().__init__(f"Task {task_id} is not part of this plan")


class TaskLockedError(RuntimeError):
    """Raised when a task is completed before its prerequisites."""

    def __init__(self, task_id: str, blocked_by: Sequence[str]) -> None:
        self.task_id = task_id
        self.blocked_by = list(blocked_by)
        super().__init__(
            f"Task {task_id} is waiting for {len(blocked_by)} unfinished "
            "prerequisite(s)"
        )


class DependentTasksCompletedError(RuntimeError):
    """Raised when reopening a task that finished work already relies on."""

    def __init__(self, task_id: str, dependents: Sequence[str]) -> None:
        self.task_id = task_id
        self.dependents = list(dependents)
        super().__init__(
            f"Task {task_id} has {len(dependents)} completed dependent task(s)"
        )


def find_problems(
    task_ids: Sequence[str], dependencies: Mapping[str, Sequence[str]]
) -> list[GraphProblem]:
    """List every defect in a plan instead of stopping at the first one."""

    problems = [
        GraphProblem("duplicate_task", task_id, f"Task id {task_id} is repeated")
        for task_id, count in Counter(task_ids).items()
        if count > 1
    ]
    known = set(task_ids)
    for task_id in dict.fromkeys(task_ids):
        for dependency in dict.fromkeys(dependencies.get(task_id, ())):
            if dependency == task_id:
                problems.append(
                    GraphProblem(
                        "self_dependency", task_id, f"Task {task_id} requires itself"
                    )
                )
            elif dependency not in known:
                problems.append(
                    GraphProblem(
                        "unknown_dependency",
                        task_id,
                        f"Task {task_id} requires unknown task {dependency}",
                    )
                )
    if not problems:
        ordered = set(_topological_order(task_ids, dependencies))
        for task_id in task_ids:
            if task_id not in ordered:
                problems.append(
                    GraphProblem(
                        "cyclic_dependency",
                        task_id,
                        f"Task {task_id} is in, or waits on, a dependency cycle",
                    )
                )
    return problems


def _topological_order(
    task_ids: Sequence[str], dependencies: Mapping[str, Sequence[str]]
) -> list[str]:
    """Kahn's algorithm: O(tasks + edges), and short when a cycle exists."""

    waiting_for = {
        task_id: len(set(dependencies.get(task_id, ()))) for task_id in task_ids
    }
    dependents: dict[str, list[str]] = {task_id: [] for task_id in task_ids}
    for task_id in task_ids:
        for dependency in dict.fromkeys(dependencies.get(task_id, ())):
            dependents[dependency].append(task_id)

    queue = deque(task_id for task_id in task_ids if waiting_for[task_id] == 0)
    ordered: list[str] = []
    while queue:
        current = queue.popleft()
        ordered.append(current)
        for dependent in dependents[current]:
            waiting_for[dependent] -= 1
            if waiting_for[dependent] == 0:
                queue.append(dependent)
    return ordered


class TaskGraph:
    """A validated plan that answers what may be worked on next."""

    def __init__(
        self, task_ids: Sequence[str], dependencies: Mapping[str, Sequence[str]]
    ) -> None:
        problems = find_problems(task_ids, dependencies)
        if problems:
            raise InvalidTaskGraphError(problems)
        self._task_ids = list(task_ids)
        self._dependencies = {
            task_id: list(dict.fromkeys(dependencies.get(task_id, ())))
            for task_id in task_ids
        }
        self._dependents: dict[str, list[str]] = {task_id: [] for task_id in task_ids}
        for task_id, required in self._dependencies.items():
            for dependency in required:
                self._dependents[dependency].append(task_id)

    def order(self) -> list[str]:
        """One valid order in which the whole plan could be carried out."""

        return _topological_order(self._task_ids, self._dependencies)

    def blocked_by(self, task_id: str, completed: Iterable[str]) -> list[str]:
        """Direct prerequisites that are still unfinished."""

        self._require(task_id)
        done = set(completed)
        return [item for item in self._dependencies[task_id] if item not in done]

    def state_of(self, task_id: str, completed: Iterable[str]) -> TaskState:
        self._require(task_id)
        done = set(completed)
        if task_id in done:
            return TaskState.DONE
        return TaskState.LOCKED if self.blocked_by(task_id, done) else TaskState.READY

    def ready(self, completed: Iterable[str]) -> list[str]:
        done = set(completed)
        return [
            task_id
            for task_id in self._task_ids
            if self.state_of(task_id, done) is TaskState.READY
        ]

    def complete(self, task_id: str, completed: Iterable[str]) -> frozenset[str]:
        """Return the completed set after finishing a task, or refuse."""

        done = frozenset(completed)
        self._require(task_id)
        if task_id in done:
            return done
        blocked_by = self.blocked_by(task_id, done)
        if blocked_by:
            raise TaskLockedError(task_id, blocked_by)
        return done | {task_id}

    def reopen(self, task_id: str, completed: Iterable[str]) -> frozenset[str]:
        """Return the completed set after undoing a task, or refuse.

        Undoing a prerequisite underneath finished work would leave a completed
        task whose own requirement is open, so the dependents go first.
        """

        done = frozenset(completed)
        self._require(task_id)
        if task_id not in done:
            return done
        dependents = [item for item in self._dependents[task_id] if item in done]
        if dependents:
            raise DependentTasksCompletedError(task_id, dependents)
        return done - {task_id}

    def progress_percent(self, completed: Iterable[str]) -> int:
        """Share of tasks finished. An unfinished plan never rounds up to 100."""

        if not self._task_ids:
            return 0
        finished = len(set(completed) & set(self._task_ids))
        return finished * 100 // len(self._task_ids)

    def _require(self, task_id: str) -> None:
        if task_id not in self._dependencies:
            raise UnknownTaskError(task_id)
