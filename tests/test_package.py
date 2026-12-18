import importlib


def test_package_imports() -> None:
    assert importlib.import_module("pilot_status_matrix").__name__ == "pilot_status_matrix"
