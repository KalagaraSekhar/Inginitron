import assert from "node:assert/strict";
import { test } from "node:test";
import { buildCodebase, findCycles, kindOf, type Profile } from "./codebase.ts";
import { squarify } from "./treemap.ts";

test("sorts files by what they are for", () => {
  const expected = {
    "app/api.py": "app", "scripts/run.ps1": "app", "src-tauri/src/main.rs": "app", "web/src/App.tsx": "ui", "web/src/lib/format.ts": "ui", "server/index.ts": "app",
    "web/src/lib/format.test.ts": "tests", "tests/data/users.json": "tests", "app/test_core.py": "tests", "migrations/versions/0001_x.py": "data", "report.sql": "data",
    "requirements.txt": "config", "docker/sandbox.Dockerfile": "config", ".gitignore": "config", "web/vite.config.ts": "config", "README.md": "docs", "notes.txt": "docs", "LICENSE": "docs",
    "icon.png": "assets", "web/package-lock.json": "generated", "Cargo.lock": "generated", "src-tauri/gen/schemas/x.json": "generated",
    "app/rag.py.day2-backup": "copies", "src/App.backup.tsx": "copies", "a.py.devpilot.bak.saved": "copies", "backup_before_fix/App.tsx": "copies",
    "app/backup_service.py": "app", "scripts/db-backup.sh": "app", "app/data.threshold.py": "app", "weird.xyz": "other",
  };
  for (const [path, kind] of Object.entries(expected)) assert.equal(kindOf(path, ["web/"]), kind, path);
});

test("finds import loops and leaves straight chains alone", () => {
  const graph = { a: ["b"], b: ["c"], c: ["a", "d"], d: ["e", "missing"], e: [], f: ["g"], g: ["f"] };
  assert.deepEqual(findCycles(Object.entries(graph).map(([path, uses]) => ({ path, uses }))), [["f", "g"], ["a", "b", "c"]]);
  const chain = Array.from({ length: 5000 }, (_, index) => ({ path: `f${index}`, uses: index < 4999 ? [`f${index + 1}`] : [] }));
  assert.deepEqual(findCycles(chain), []);
});

const python = (complexity: number) => ({ functions: 4, public: 2, documented: 1, typed: 2, complexity, symbol: "run", line: 3 });
const file = (path: string) => ({ path, name: path.split("/").at(-1)!, kind: "file", size: 100 });

test("ranks risk, counts only live dependents and merges settings", () => {
  const paths = ["app/core.py", "app/big.py", "app/api.py", "app/api.py.bak", "backup_old/api.py", "tests/test_core.py"];
  const profile: Profile = {
    files: { "app/core.py": { lines: 50, python: python(8) }, "app/big.py": { lines: 900, python: python(12) }, "app/api.py": { lines: 80, python: python(2) }, "app/api.py.bak": { lines: 70 }, "backup_old/api.py": { lines: 60, python: python(40) }, "tests/test_core.py": { lines: 20, python: python(1) } },
    imports: [["app/api.py", "app/core.py"], ["app/big.py", "app/core.py"], ["backup_old/api.py", "app/core.py"], ["tests/test_core.py", "app/core.py"]],
    findings: [{ source: "quality", severity: "medium", rule: "high_complexity", file: "app/big.py", line: 1 }, { source: "security", severity: "high", rule: "x", file: "app/big.py", line: 2 }],
    stack: [], surface: {
      routes: [{ name: "/a", detail: "GET", file: "app/api.py", line: 1 }, { name: "/a", detail: "GET", file: "backup_old/api.py", line: 1 }], tables: [], tools: [], entry_points: [],
      settings: [{ name: "KEY", default: true, file: "app/api.py", line: 1 }, { name: "KEY", default: false, file: "app/core.py", line: 2 }],
    },
    documented_settings: [], has_settings_template: false, notes: [], duplicates: [["app/api.py", "app/api.py.bak"]], truncated: false, errors: [],
  };
  const code = buildCodebase(paths.map(file), profile);
  const core = code.byPath.get("app/core.py")!;
  assert.deepEqual([core.usedBy, core.tests], [["app/api.py", "app/big.py"], ["tests/test_core.py"]]);
  assert.deepEqual(code.hotspots.map((item) => item.path), ["app/core.py", "app/big.py"]);
  assert.equal(code.liveLines, 1050);
  assert.equal(code.surface.routes.length, 1);
  assert.deepEqual(code.surface.settings.map((item) => [item.name, item.needed, item.detail]), [["KEY", true, "No default, read in 2 files"]]);
  assert.deepEqual(code.duplicates, []);
  assert.deepEqual(code.measures.map((item) => [item.done, item.total]), [[11, 12], [1, 3], [6, 6], [3, 6]]);
  assert.equal(code.byPath.get("app/big.py")!.severe, 1);
  // Before the server answers, files can still be sorted and counted.
  assert.deepEqual(buildCodebase(paths.map(file)).kinds.map((kind) => [kind.id, kind.files]), [["app", 3], ["tests", 1], ["copies", 2]]);
});

test("fills the treemap exactly without overlaps", () => {
  const weights = [60, 25, 10, 4, 1];
  const boxes = squarify(weights, { x: 10, y: 20, width: 400, height: 200 });
  boxes.forEach((box, index) => {
    assert.ok(Math.abs(box.width * box.height - weights[index] * 800) < 0.01);
    assert.ok(box.x >= 10 && box.y >= 20 && box.x + box.width <= 410.001 && box.y + box.height <= 220.001);
    for (const other of boxes.slice(index + 1)) assert.ok(box.x + box.width <= other.x + 0.001 || other.x + other.width <= box.x + 0.001 || box.y + box.height <= other.y + 0.001 || other.y + other.height <= box.y + 0.001);
  });
  assert.deepEqual(squarify([0, 0], { x: 0, y: 0, width: 10, height: 10 }).map((box) => box.width), [0, 0]);
});
