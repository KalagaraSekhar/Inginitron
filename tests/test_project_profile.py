"""The project profile reports facts from source, and never opens secrets or runs code."""
import json

from app.repo_intelligence.profile import build_project_profile

API = '''
import os
from fastapi import APIRouter, FastAPI
from app.store import Item

app = FastAPI()
router = APIRouter(prefix="/api/items")
KEY = os.getenv("SERVICE_KEY")
MODE = os.environ.get("RUN_MODE", "dev")
HOME = os.environ["DATA_HOME"]

@router.get("")
def listing(limit: int):
    """List items."""
    def helper(x):
        return x
    return [helper(limit)]

@router.delete("/{item_id}")
async def remove(item_id):
    # TODO: check the owner
    if item_id and item_id != "a" or item_id == "b":
        return 1
    return 0

@app.get("/health")
def _health():
    return {"note": "# TODO: not a comment"}

if __name__ == "__main__":
    print("run")
'''
STORE = '''
from sqlalchemy.orm import mapped_column

class Item(Base):
    __tablename__ = "items"
    id: int = mapped_column(primary_key=True)
    name: str = mapped_column()
'''


def write(root, files):
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())


def test_profile_describes_the_project(tmp_path):
    write(tmp_path, {
        "app/__init__.py": "", "app/api.py": API, "app/store.py": STORE,
        "requirements.txt": "fastapi==0.1\nstarlette==1\nSQLAlchemy>=2\nleft-pad\n".encode("utf-16"),
        "web/package.json": json.dumps({"dependencies": {"react": "19"}, "scripts": {"dev": "vite"}}),
        "web/src/a.ts": "const u = import.meta.env.VITE_URL; // FIXME later\nif (import.meta.env.DEV) {}\n",
        ".env.example": "SERVICE_KEY=\n# RUN_MODE=dev\n", "logo.png": b"\x89PNG\x00\x00",
        "node_modules/x/index.js": "// TODO: ignored",
    })
    profile = build_project_profile(str(tmp_path))
    surface = profile["surface"]

    assert {(row["detail"], row["name"]) for row in surface["routes"]} == {("GET", "/api/items"), ("DELETE", "/api/items/{item_id}"), ("GET", "/health")}
    assert [(row["name"], row["detail"]) for row in surface["tables"]] == [("items", "2 columns")]
    assert {(row["name"], row["default"]) for row in surface["settings"]} == {("SERVICE_KEY", False), ("RUN_MODE", True), ("DATA_HOME", False), ("VITE_URL", False)}
    assert {row["name"] for row in surface["entry_points"]} == {"FastAPI app", "app/api.py", "npm run dev"}
    assert [item["name"] for item in profile["stack"]] == ["FastAPI", "SQLAlchemy", "React"]
    assert profile["documented_settings"] == ["RUN_MODE", "SERVICE_KEY"]
    assert [(note["name"], note["detail"]) for note in profile["notes"]] == [("TODO", "check the owner"), ("FIXME", "later")]
    assert ("app/api.py", "app/store.py") in profile["imports"]
    facts = profile["files"]["app/api.py"]["python"]
    assert (facts["functions"], facts["public"], facts["documented"], facts["typed"]) == (4, 2, 1, 1)
    assert (facts["symbol"], facts["complexity"]) == ("remove", 4)
    assert profile["files"]["logo.png"] == {"lines": None}
    assert profile["files"]["requirements.txt"] == {"lines": 4}
    assert not any(path.startswith("node_modules") for path in profile["files"])


def test_profile_never_reports_secret_files_or_values(tmp_path):
    write(tmp_path, {".env": "SERVICE_KEY=hunter2secret", ".env.production": "A=hunter2secret", "certs/server.pem": "hunter2secret",
                     "run.py": "import os\nos.getenv('TOKEN', 'hunter2secret')\nraise SystemExit('never executed')\n"})
    (tmp_path / "link.txt").symlink_to(tmp_path / ".env")
    profile = build_project_profile(str(tmp_path))
    assert list(profile["files"]) == ["run.py"]
    assert "hunter2secret" not in json.dumps(profile)


def test_profile_survives_broken_files_and_finds_identical_ones(tmp_path):
    body = "VALUE = 1\n" * 40
    write(tmp_path, {"a/one.py": body, "b/two.py": body, "bad.py": "def (", "package.json": "{nope", "pyproject.toml": "= broken", "Cargo.toml": 'dependencies = "odd"'})
    profile = build_project_profile(str(tmp_path))
    assert profile["duplicates"] == [["a/one.py", "b/two.py"]]
    assert [error.split(":")[0] for error in profile["errors"]] == ["bad.py"]
    assert "python" not in profile["files"]["bad.py"]
