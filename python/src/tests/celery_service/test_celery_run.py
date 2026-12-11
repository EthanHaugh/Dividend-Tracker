import runpy
from pathlib import Path
from unittest.mock import MagicMock, patch

CELERY_RUN_MODULE = (
    Path(__file__).resolve().parents[2] / "celery_service" / "celery_run.py"
)


def load_celery_run_module(run_name: str = "celery_run"):
    flask_app = MagicMock()
    celery = MagicMock()
    register_worker_init = MagicMock(side_effect=lambda handler: handler)

    with (
        patch("app.create_app", return_value=flask_app) as create_app,
        patch("celery_service.celery_app.celery", celery),
        patch("celery_service.celery_app.init_celery") as init_celery,
        patch(
            "celery.signals.worker_process_init.connect",
            register_worker_init,
        ),
    ):
        namespace = runpy.run_path(str(CELERY_RUN_MODULE), run_name=run_name)

    return namespace, flask_app, celery, create_app, init_celery, register_worker_init


def test_module_initializes_app_celery_and_worker_signal() -> None:
    namespace, flask_app, _, create_app, init_celery, register_worker_init = (
        load_celery_run_module()
    )

    create_app.assert_called_once_with()
    init_celery.assert_called_once_with(flask_app)
    register_worker_init.assert_called_once_with(namespace["init_worker"])


def test_worker_init_disposes_database_engine_in_app_context() -> None:
    namespace, flask_app, _, _, _, _ = load_celery_run_module()
    database = MagicMock()

    with patch("database.db.db", database):
        namespace["init_worker"]()

    flask_app.app_context.assert_called_once_with()
    database.engine.dispose.assert_called_once_with()


def test_running_as_main_starts_celery() -> None:
    _, _, celery, create_app, init_celery, _ = load_celery_run_module("__main__")

    create_app.assert_called_once_with()
    init_celery.assert_called_once_with(create_app.return_value)
    celery.start.assert_called_once_with()
