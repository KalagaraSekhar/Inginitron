import asyncio
from pathlib import Path

from app.projects.execution_context import ProjectExecutionContext, get_execution_root, use_execution_context


def make_context(tmp_path: Path, user: str, project: str) -> ProjectExecutionContext:
    root = tmp_path / user / project
    root.mkdir(parents=True)
    return ProjectExecutionContext(user, project, f"workspace-{project}", root)


def test_context_switches_to_selected_workspace_and_restores_fallback(tmp_path):
    fallback = tmp_path / "devpilot"
    fallback.mkdir()
    ctx = make_context(tmp_path, "user-a", "project-a")
    assert get_execution_root(fallback) == fallback.resolve()
    with use_execution_context(ctx):
        assert get_execution_root(fallback) == ctx.workspace_root
    assert get_execution_root(fallback) == fallback.resolve()


def test_concurrent_async_requests_do_not_share_workspace(tmp_path):
    a = make_context(tmp_path, "user-a", "project-a")
    b = make_context(tmp_path, "user-b", "project-b")

    async def read_inside(ctx):
        with use_execution_context(ctx):
            await asyncio.sleep(0)
            return get_execution_root()

    async def run():
        return await asyncio.gather(read_inside(a), read_inside(b))

    result_a, result_b = asyncio.run(run())
    assert result_a == a.workspace_root
    assert result_b == b.workspace_root
    assert result_a != result_b


def test_context_is_immutable(tmp_path):
    ctx = make_context(tmp_path, "user-a", "project-a")
    try:
        ctx.project_id = "project-b"
    except (AttributeError, TypeError):
        pass
    else:
        raise AssertionError("ProjectExecutionContext must be immutable")
