import runpy
from pathlib import Path
from unittest.mock import MagicMock, patch

RUN_MODULE = Path(__file__).resolve().parents[1] / "run.py"


def test_import_creates_app_without_starting_server() -> None:
    flask_app = MagicMock()

    with patch("app.create_app", return_value=flask_app) as create_app:
        namespace = runpy.run_path(str(RUN_MODULE), run_name="run")

    create_app.assert_called_once_with()
    assert namespace["app"] is flask_app
    flask_app.run.assert_not_called()


def test_running_as_main_starts_debug_server() -> None:
    flask_app = MagicMock()

    with patch("app.create_app", return_value=flask_app) as create_app:
        runpy.run_path(str(RUN_MODULE), run_name="__main__")

    create_app.assert_called_once_with()
    flask_app.run.assert_called_once_with(debug=True)
