import { existsSync } from "node:fs";
import { spawn } from "node:child_process";

const venvPy =
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python";
const python = existsSync(venvPy) ? venvPy : "python";

spawn(
  python,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
  { stdio: "inherit", shell: false },
);