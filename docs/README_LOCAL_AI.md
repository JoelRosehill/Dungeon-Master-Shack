# Local AI Setup Guide

This guide shows how to install Dungeon Master Shack, create the project virtual environment, connect it to a local model provider, and run it on both macOS and Windows.

The repo is a plain Python script project. It does not use `pyproject.toml` or a package manager wrapper. The supported setup path is:

1. Install Python.
2. Create the virtual environment with `init.sh` or `init.bat`.
3. Install a local provider for live mode.
4. Run `main.py`.

## What You Need

- Python 3.10 or newer
- Git
- Internet access for the first dependency install
- A local model provider for live mode

Live mode currently works best with Ollama.

Important: this repo's `LocalLLM` client sends requests to `<endpoint>/api/generate`. That matches Ollama directly. If you use LM Studio, it must expose an Ollama-compatible endpoint or sit behind a compatible proxy.

## Included Setup Files

The repo now includes these setup files in the project root:

- `requirements.txt`
- `init.sh`
- `init.bat`

`requirements.txt` installs:

- `aiohttp`
- `pydantic<2`
- `pyperclip`
- `windows-curses` on Windows only

## Quick Start

### macOS

```bash
git clone <your-repo-url>
cd "Dungeon Master Shack"
chmod +x init.sh
./init.sh python main.py --mode demo
```

To run against Ollama instead of demo mode:

```bash
./init.sh python main.py --mode live --model llama3 --endpoint http://localhost:11434
```

### Windows

```bat
git clone <your-repo-url>
cd "Dungeon Master Shack"
init.bat python main.py --mode demo
```

To run against Ollama instead of demo mode:

```bat
init.bat python main.py --mode live --model llama3 --endpoint http://localhost:11434
```

## 1. Install Python

### macOS

Install Python with one of these options:

```bash
brew install python
```

Or install it from `https://www.python.org/downloads/`.

Verify it:

```bash
python3 --version
```

### Windows

Install Python from `https://www.python.org/downloads/windows/`.

During installation, enable `Add Python to PATH`.

Verify it in Command Prompt:

```bat
py -3 --version
```

If `py` is not available, try:

```bat
python --version
```

## 2. Clone The Repository

```bash
git clone <your-repo-url>
cd "Dungeon Master Shack"
```

If you downloaded a ZIP instead of using Git, extract it and open a terminal in the project root.

## 3. Create The Virtual Environment And Install Dependencies

### macOS

From the repo root:

```bash
chmod +x init.sh
./init.sh
```

What `init.sh` does:

- creates `.venv` if it does not exist
- activates the virtual environment
- upgrades `pip`
- installs everything from `requirements.txt`
- opens a shell with the environment activated

Useful variations:

```bash
source ./init.sh
./init.sh python main.py --mode demo
./init.sh python testing/test_pydantic_models.py
```

### Windows

From the repo root in Command Prompt:

```bat
init.bat
```

In PowerShell, run:

```powershell
.\init.bat
```

What `init.bat` does:

- creates `.venv` if it does not exist
- activates the virtual environment
- upgrades `pip`
- installs everything from `requirements.txt`
- opens a Command Prompt session with the environment activated

Useful variations:

```bat
init.bat python main.py --mode demo
init.bat python testing/test_pydantic_models.py
```

## 4. Manual Setup Alternative

If you do not want to use the helper scripts, you can set up the environment manually.

### macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Windows Command Prompt

```bat
py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation scripts, use `init.bat` or Command Prompt instead.

## 5. Install A Local Model Provider

### Ollama (Recommended)

Ollama is the simplest choice because this repo already speaks to the Ollama-style `/api/generate` endpoint.

### macOS

Install Ollama with Homebrew:

```bash
brew install ollama
```

You can also use the installer from `https://ollama.com/download`.

Start the service if needed:

```bash
ollama serve
```

Pull at least one model:

```bash
ollama pull llama3
```

Optional extra models:

```bash
ollama pull codellama
ollama pull mistral
ollama pull phi3
```

### Windows

Install Ollama from `https://ollama.com/download/windows`.

After installation, open Command Prompt and pull a model:

```bat
ollama pull llama3
```

If the Ollama service is not already running, start it:

```bat
ollama serve
```

### LM Studio (Advanced / Conditional)

LM Studio can be useful for local experimentation, but this project does not currently speak LM Studio's native API directly. The code sends requests to `<endpoint>/api/generate`.

Use LM Studio only if one of these is true:

1. LM Studio is configured to expose an Ollama-compatible endpoint.
2. You run a compatibility proxy that maps requests to `/api/generate`.

If you still want to try it:

1. Install LM Studio from `https://lmstudio.ai/`.
2. Download and load a model.
3. Start the local server.
4. Point the app to that server with `--endpoint`.

Example:

```bash
python main.py --mode live --model mistral --endpoint http://localhost:1234
```

If requests fail immediately, switch to Ollama.

## 6. Run Dungeon Master Shack

Run commands from the project root while your virtual environment is active.

### Demo Mode

Demo mode does not require a live model provider.

```bash
python main.py --mode demo
```

### Auto Mode

Auto mode tries the live provider first and falls back to demo mode.

```bash
python main.py --mode auto --model llama3 --endpoint http://localhost:11434
```

### Live Mode With Ollama

These examples pass `--model llama3` on purpose. The current code default is `llama2`, so if you omit `--model`, make sure you have pulled `llama2` first.

```bash
python main.py --mode live --model llama3 --endpoint http://localhost:11434
```

### Live Mode With A Custom Quest

```bash
python main.py --mode live --model llama3 --endpoint http://localhost:11434 --master-quest "Build a robust asynchronous service toolkit with architecture planning, code generation, sandbox verification, bug recovery, and final project assembly."
```

### Custom Output Folder

```bash
python main.py --mode live --model llama3 --endpoint http://localhost:11434 --output-root runtime_output/my_run
```

### Suppress Bard Narration

```bash
python main.py --mode live --model llama3 --endpoint http://localhost:11434 --silent-bard
```

## 7. Command Line Reference

Current `main.py` options:

- `--master-quest`: master quest text to run
- `--mode`: `auto`, `live`, or `demo`
- `--endpoint`: provider base URL, default `http://localhost:11434`
- `--model`: model name to send to the provider, default `llama2`
- `--output-root`: directory for assembled output, default `runtime_output/final_package`
- `--silent-bard`: hide staged Bard narration in terminal output

Show the built-in help:

```bash
python main.py --help
```

Important: the code does not currently read `OLLAMA_BASE_URL` or `OLLAMA_MODEL` from environment variables. Use `--endpoint` and `--model` explicitly.

## 8. Verify Your Installation

The repo uses standalone script-based checks, not `pytest`.

Run these from the project root:

```bash
python testing/test_pydantic_models.py
python testing/test_markdown_utils.py
python testing/test_local_llm.py
python testing/test_high_concurrency.py
python testing/test_agent.py
python testing/test_quest_board.py
python testing/test_bard.py
```

Notes:

- `testing/test_local_llm.py` starts an in-process `aiohttp` server for deterministic checks.
- `testing/test_local_llm.py` also smoke-tests `http://localhost:11434` and `http://localhost:1234`.
- `testing/test_high_concurrency.py` verifies concurrent JSON-format calls against an embedded server.

If you only want to verify the environment and basic imports first, start with:

```bash
python testing/test_pydantic_models.py
python testing/test_markdown_utils.py
```

## 9. Recommended Models

If you are using Ollama, start simple:

- `llama3` for general use
- `codellama` for code-heavy runs
- `mistral` for lighter, faster runs
- `phi3` if you want a smaller alternative

If your machine is resource-constrained, choose a smaller model first and verify the full workflow before moving up to larger models.

## 10. Troubleshooting

### `Python was not found in PATH`

Install Python first and reopen your terminal.

On Windows, make sure Python was added to PATH during installation.

### `Permission denied` when running `init.sh`

Run:

```bash
chmod +x init.sh
```

Then run it again.

### `Connection refused` or provider timeout

Make sure your provider is actually running.

For Ollama:

```bash
ollama serve
```

Then retry:

```bash
python main.py --mode live --model llama3 --endpoint http://localhost:11434
```

### `model not found`

You asked Ollama for a model that has not been pulled yet.

Install it first:

```bash
ollama pull llama3
```

Then rerun the same `python main.py ...` command.

### LM Studio returns API errors

That usually means the server is not exposing an Ollama-compatible `/api/generate` route.

Use Ollama instead, or add a compatibility layer and keep the endpoint pointed at that layer.

### Windows PowerShell blocks script activation

Use `init.bat` from Command Prompt, or temporarily allow local PowerShell scripts if your system policy permits it.

### The install succeeded but live mode is slow

Try a smaller model, close other GPU-heavy apps, or use `--mode demo` while you validate the rest of the system.

## 11. Practical First Run

If you want the safest possible first run:

1. Run `python main.py --mode demo` to confirm the repo boots.
2. Install Ollama.
3. Run `ollama pull llama3`.
4. Run `python main.py --mode live --model llama3 --endpoint http://localhost:11434`.
5. Run the test scripts after that if you want a fuller verification pass.
