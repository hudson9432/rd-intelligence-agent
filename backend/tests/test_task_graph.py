"""Dependency rules: what may start, what must wait, and what is refused."""

import random

import pytest

from app.schemas.task_board import TaskState
from app.services.task_graph import (
    DependentTasksCompletedError,
    InvalidTaskGraphError,
    TaskGraph,
    TaskLockedError,
    UnknownTaskError,
    find_problems,
)

# a -> b -> d, a -> c -> d
DIAMOND = {"b": ["a"], "c": ["a"], "d": ["b", "c"]}


def diamond() -> TaskGraph:
    return TaskGraph(["a", "b", "c", "d"], DIAMOND)


def test_only_tasks_without_prerequisites_can_start_first() -> None:
    graph = diamond()

    assert graph.ready([]) == ["a"]
    assert graph.state_of("d", []) is TaskState.LOCKED
    assert graph.blocked_by("d", []) == ["b", "c"]


def test_finishing_a_task_unlocks_every_branch_behind_it() -> None:
    assert diamond().ready(["a"]) == ["b", "c"]


def test_a_join_waits_for_all_of_its_prerequisites() -> None:
    graph = diamond()

    assert graph.blocked_by("d", ["a", "b"]) == ["c"]
    assert graph.state_of("d", ["a", "b", "c"]) is TaskState.READY


def test_completing_a_locked_task_is_refused_and_names_the_blockers() -> None:
    with pytest.raises(TaskLockedError) as caught:
        diamond().complete("d", ["a", "b"])

    assert caught.value.blocked_by == ["c"]


def test_reopening_a_task_under_finished_work_is_refused() -> None:
    with pytest.raises(DependentTasksCompletedError) as caught:
        diamond().reopen("a", ["a", "b"])

    assert caught.value.dependents == ["b"]


def test_complete_and_reopen_are_inverse_and_repeatable() -> None:
    graph = diamond()
    done = graph.complete("a", [])

    assert graph.complete("a", done) == done
    assert graph.reopen("a", done) == frozenset()
    assert graph.reopen("a", []) == frozenset()


def test_an_unknown_task_is_reported() -> None:
    with pytest.raises(UnknownTaskError):
        diamond().complete("missing", [])


def test_progress_reaches_100_only_when_everything_is_done() -> None:
    graph = TaskGraph([str(n) for n in range(300)], {})

    assert graph.progress_percent([]) == 0
    assert graph.progress_percent([str(n) for n in range(299)]) == 99
    assert graph.progress_percent([str(n) for n in range(300)]) == 100
    assert graph.progress_percent(["not-in-plan"]) == 0
    assert TaskGraph([], {}).progress_percent([]) == 0


@pytest.mark.parametrize(
    ("task_ids", "dependencies", "code"),
    [
        (["a"], {"a": ["a"]}, "self_dependency"),
        (["a"], {"a": ["ghost"]}, "unknown_dependency"),
        (["a", "a"], {}, "duplicate_task"),
        (["a", "b"], {"a": ["b"], "b": ["a"]}, "cyclic_dependency"),
    ],
)
def test_an_impossible_plan_is_rejected(task_ids, dependencies, code) -> None:
    assert code in {item.code for item in find_problems(task_ids, dependencies)}
    with pytest.raises(InvalidTaskGraphError):
        TaskGraph(task_ids, dependencies)


def test_every_problem_is_listed_not_only_the_first() -> None:
    problems = find_problems(["a", "b"], {"a": ["a"], "b": ["ghost"]})

    assert [item.code for item in problems] == ["self_dependency", "unknown_dependency"]


def test_random_plans_can_always_be_finished_in_ready_order() -> None:
    generator = random.Random(20261228)
    for _ in range(100):
        ids = [f"t{n}" for n in range(generator.randint(1, 12))]
        edges = {
            task: generator.sample(ids[:index], generator.randint(0, index))
            for index, task in enumerate(ids)
        }
        graph = TaskGraph(ids, edges)
        done: frozenset[str] = frozenset()
        while ready := graph.ready(done):
            choice = generator.choice(ready)
            assert set(edges[choice]) <= done
            done = graph.complete(choice, done)
        assert done == set(ids)
        position = {task: index for index, task in enumerate(graph.order())}
        assert all(
            position[dep] < position[task] for task in ids for dep in edges[task]
        )
