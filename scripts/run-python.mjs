import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";

const venvPy =
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python";
const python = existsSync(venvPy) ? venvPy : "python";

const r = spawnSync(python, process.argv.slice(2), {
  stdio: "inherit",
  shell: false,
});
process.exit(r.status ?? 1);