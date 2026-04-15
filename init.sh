#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
REQUIREMENTS_FILE="${SCRIPT_DIR}/requirements.txt"
IS_SOURCED=0

if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  IS_SOURCED=1
fi

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  printf 'Python was not found in PATH.\n' >&2
  exit 1
fi

if [[ ! -f "${VENV_DIR}/bin/activate" ]]; then
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi

# shellcheck disable=SC1091
source "${VENV_DIR}/bin/activate"

python -m pip install --upgrade pip
python -m pip install -r "${REQUIREMENTS_FILE}"

if [[ $# -gt 0 ]]; then
  if [[ "${IS_SOURCED}" -eq 1 ]]; then
    "$@"
    return $?
  fi
  exec "$@"
fi

if [[ "${IS_SOURCED}" -eq 1 ]]; then
  return 0
fi

printf 'Virtual environment is ready at %s\n' "${VENV_DIR}"
printf 'Opening a shell with the environment activated. Exit that shell when finished.\n'
exec "${SHELL:-/bin/bash}" -i
