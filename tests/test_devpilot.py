from app.devpilot import (
    list_project_files,
    read_file,
    search_code,
)


def test_list_project_files():
    files = list_project_files()

    assert isinstance(files, str)
    assert "app" in files
    assert "devpilot.py" in files


def test_read_devpilot_file():
    content = read_file("app/devpilot.py")

    assert isinstance(content, str)
    assert "DevPilot" in content
    assert "ollama" in content


def test_search_code():
    results = search_code("ollama")

    assert isinstance(results, str)
    assert "devpilot.py" in results


def test_read_missing_file():
    result = read_file("does_not_exist.py")

    assert "File not found" in result