import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";

const venvPy =
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python") || "python";
const python = existsSync(venvPy) ? venvPy : "python";

function run(args) {
  const r = spawnSync(python, args, { stdio: "inherit", shell: false });
  if (r.status !== 0) process.exit(r.status ?? 1);
}

run(["-m", "compileall", "-q", "app", "alembic"]);
run(["-c", "from app.main import app; print('import ok')"]);