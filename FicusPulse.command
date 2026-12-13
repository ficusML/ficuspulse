#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ -x .venv/bin/python ]]; then
  py=.venv/bin/python
elif [[ -x ../../work/venv/bin/python ]]; then
  py=../../work/venv/bin/python
else
  echo "Follow the Python setup in README.md first."
  exit 1
fi
if [[ ! -f apps/web/dist/index.html ]]; then
  echo "Build the web app first: cd apps/web && pnpm install && pnpm build"
  exit 1
fi
if [[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]]; then
  export CHROMIUM_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
fi
if [[ ! -f .env ]]; then
  "$py" manage.py init
fi
echo "FicusPulse · http://127.0.0.1:8410"
echo "Use FICUSPULSE_SETUP_KEY from .env for the first login. Press Ctrl-C to stop."
if [[ ! -f ficuspulse.db ]]; then
  grep '^FICUSPULSE_SETUP_KEY=' .env
fi
(
  for attempt in {1..40}; do
    if curl --silent --fail http://127.0.0.1:8410/api/v1/session >/dev/null; then
      open http://127.0.0.1:8410
      exit
    fi
    sleep 0.4
  done
) &
exec "$py" manage.py run
