from automate.run.api import (
    clear_registry,
    cmd,
    get_executor,
    get_registry,
    list_tasks,
    run_task,
    set_executor,
    task,
    watch,
)
from automate.run.context import RunContext, TaskEvent
from automate.run.dest import dest
from automate.run.errors import (
    CommandError,
    TaskCancelled,
    TaskCycleError,
    TaskError,
    TaskFailed,
    TaskTimeoutError,
)
from automate.run.integrations import (
    mapper_brief,
    mapper_run,
    mapper_skeleton,
    mapper_verify,
)
from automate.run.options import TaskOption, coerce_options, normalize_options
from automate.run.pipeline import PipeStream
from automate.run.series_parallel import parallel, series
from automate.run.src import src
from automate.run.transforms import filter, rename, replace, through
from automate.run.vinyl import VinylFile

__all__ = [
    "task",
    "src",
    "dest",
    "series",
    "parallel",
    "watch",
    "cmd",
    "run_task",
    "list_tasks",
    "PipeStream",
    "VinylFile",
    "RunContext",
    "TaskEvent",
    "TaskOption",
    "normalize_options",
    "coerce_options",
    "TaskError",
    "TaskFailed",
    "TaskCycleError",
    "TaskTimeoutError",
    "TaskCancelled",
    "CommandError",
    "mapper_run",
    "mapper_skeleton",
    "mapper_verify",
    "mapper_brief",
    "rename",
    "replace",
    "filter",
    "through",
    "get_registry",
    "clear_registry",
    "set_executor",
    "get_executor",
]
