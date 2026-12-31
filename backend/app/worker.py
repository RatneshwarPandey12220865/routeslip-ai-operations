from concurrent.futures import ThreadPoolExecutor

from celery import Celery

from app.config import get_settings

settings = get_settings()
celery_app = Celery("routeslip", broker=settings.redis_url)
# Late acknowledgement: if a worker dies, Redis hands the job to another one.
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={"resume-stalled": {"task": "routeslip.resume_stalled", "schedule": 60.0}},
)

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="run")


@celery_app.task(name="routeslip.advance")
def advance_task(run_id: str) -> None:
    from app.engine.runner import advance

    advance(run_id)


@celery_app.task(name="routeslip.resume_stalled")
def resume_stalled() -> None:
    """Pick up runs whose worker died. They continue from their last checkpoint."""
    from app.engine.runner import stalled_runs

    for run_id in stalled_runs():
        dispatch(run_id)


def dispatch(run_id: str) -> None:
    from app.engine.runner import advance

    match get_settings().queue:
        case "celery":
            advance_task.delay(run_id)
        case "inline":
            _pool.submit(advance, run_id)
        case "sync":
            advance(run_id)
