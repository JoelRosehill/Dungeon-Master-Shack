#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
REQUIREMENTS_FILE="${SCRIPT_DIR}/requirements.txt"
VENV_PYTHON="${VENV_DIR}/bin/python"
ACTIVATE_SCRIPT="${VENV_DIR}/bin/activate"
IS_SOURCED=0

if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  IS_SOURCED=1
fi

fail() {
  printf '%s\n' "$1" >&2
  if [[ "${IS_SOURCED}" -eq 1 ]]; then
    return 1
  fi
  exit 1
}

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  fail 'Python was not found in PATH.'
fi

if [[ ! -f "${REQUIREMENTS_FILE}" ]]; then
  fail "requirements.txt was not found at ${REQUIREMENTS_FILE}."
fi

if [[ ! -f "${VENV_DIR}/bin/activate" ]]; then
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi

"${VENV_PYTHON}" -m pip install --upgrade pip
"${VENV_PYTHON}" -m pip install -r "${REQUIREMENTS_FILE}"

activate_current_shell() {
  # shellcheck disable=SC1091
  . "${ACTIVATE_SCRIPT}"
}

open_activated_shell() {
  local shell_bin shell_name rc_file rc_dir

  shell_bin="${SHELL:-/bin/bash}"
  shell_name="$(basename "${shell_bin}")"

  case "${shell_name}" in
    bash)
      rc_file="$(mktemp "${TMPDIR:-/tmp}/dms-init-bash.XXXXXX")"
      if [[ -f "${HOME}/.bashrc" ]]; then
        printf '. "%s"\n' "${HOME}/.bashrc" > "${rc_file}"
      elif [[ -f "${HOME}/.bash_profile" ]]; then
        printf '. "%s"\n' "${HOME}/.bash_profile" > "${rc_file}"
      fi
      printf '. "%s"\n' "${ACTIVATE_SCRIPT}" >> "${rc_file}"
      exec "${shell_bin}" --rcfile "${rc_file}" -i
      ;;
    zsh)
      rc_dir="$(mktemp -d "${TMPDIR:-/tmp}/dms-init-zsh.XXXXXX")"
      if [[ -f "${HOME}/.zshenv" ]]; then
        printf '. "%s"\n' "${HOME}/.zshenv" > "${rc_dir}/.zshenv"
      fi
      if [[ -f "${HOME}/.zshrc" ]]; then
        printf '. "%s"\n' "${HOME}/.zshrc" > "${rc_dir}/.zshrc"
      fi
      printf '. "%s"\n' "${ACTIVATE_SCRIPT}" >> "${rc_dir}/.zshrc"
      ZDOTDIR="${rc_dir}" exec "${shell_bin}" -i
      ;;
    *)
      printf 'Virtual environment is ready at %s\n' "${VENV_DIR}"
      printf 'Activate it with:\n  . "%s"\n' "${ACTIVATE_SCRIPT}"
      ;;
  esac
}

if [[ $# -gt 0 ]]; then
  if [[ "${IS_SOURCED}" -eq 1 ]]; then
    activate_current_shell
    "$@"
    return $?
  fi
  exec env \
    VIRTUAL_ENV="${VENV_DIR}" \
    PATH="${VENV_DIR}/bin:${PATH}" \
    "$@"
fi

if [[ "${IS_SOURCED}" -eq 1 ]]; then
  activate_current_shell
  printf 'Virtual environment activated in the current shell.\n'
  return 0
fi

printf 'Virtual environment is ready at %s\n' "${VENV_DIR}"
printf 'Opening a shell with the environment activated. Exit that shell when finished.\n'
open_activated_shell
