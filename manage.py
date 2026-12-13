"""Small local runner. No network downloads or automatic package installs."""

import os
import secrets
import signal
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)


def main():
    parser = ArgumentParser(prog="python manage.py")
    parser.add_argument("command", choices=["init", "run", "demo"])
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if args.command == "init":
        f = Path(".env")
        if f.exists():
            raise SystemExit(".env already exists. Existing values left intact.")
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as out:
            print("POSTGRES_PASSWORD=" + secrets.token_hex(24), file=out)
            print("FICUSPULSE_SETUP_KEY=" + secrets.token_hex(24), file=out)
            print("SECURE_COOKIE=0", file=out)
        print("Created .env. Use FICUSPULSE_SETUP_KEY for first sign-in.")
        return
    from dotenv import load_dotenv

    load_dotenv()
    if not Path("apps/web/dist/index.html").exists():
        raise SystemExit("Build apps/web first. See README.")
    demo = args.command == "demo"
    os.environ["FICUSPULSE_DEMO"] = "1" if demo else "0"

    def run(*cmd):
        subprocess.run([sys.executable, "-m", *cmd], check=True)

    worker = None
    if demo:
        os.environ["DATABASE_URL"] = "sqlite:///ficuspulse-demo.db"
        run("apps.api.demo")
    else:
        if not os.getenv("FICUSPULSE_SETUP_KEY"):
            raise SystemExit("Run python manage.py init before first launch.")
        run("alembic", "upgrade", "head")
        worker = subprocess.Popen([sys.executable, "-m", "apps.worker.main"])

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        import uvicorn

        uvicorn.run(
            "apps.api.main:app", host="127.0.0.1", port=args.port or (8411 if demo else 8410)
        )
    except KeyboardInterrupt:
        pass
    finally:
        if worker:
            worker.terminate()
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                worker.kill()


if __name__ == "__main__":
    main()
