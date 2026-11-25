"""Run the two development servers and stop both when either exits or Ctrl+C is pressed."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    python = ROOT / "backend" / ".venv" / "bin" / "python"
    vite = ROOT / "frontend" / "node_modules" / ".bin" / "vite"
    if not python.exists() or not vite.exists():
        print("Run make setup before make dev.", file=sys.stderr)
        return 1
    commands = [[str(python), "-m", "uvicorn", "backend.main:app", "--reload"],
                ["npm", "--prefix", "frontend", "run", "dev"]]
    processes = []
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        for command in commands:
            processes.append(subprocess.Popen(command, cwd=ROOT, start_new_session=True))
        print("Frontend: http://localhost:5173 | API: http://127.0.0.1:8000/api/docs | Ctrl+C stops both.", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(0.2)
        return next(process.returncode for process in processes if process.returncode is not None)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"Could not start development servers: {error}", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)
        # Own process groups include npm/Vite and uvicorn's reload worker.
        for process in processes:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
