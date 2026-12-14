# Command cheat sheet: macOS vs Windows

Every terminal command used in this course, side by side. **macOS** means the Terminal app or the VS Code terminal (zsh). **Windows** means PowerShell or the VS Code terminal set to PowerShell (not *cmd*).

Unless a row says otherwise, run commands from inside `implementation/learner-harness` with the virtual environment active (the prompt starts with `(.venv)`).

## Rule of thumb

Once the virtual environment is active, **every `python ...` command is identical on Mac and Windows.** Only these differ: creating and activating the environment, copying and deleting files, reading files, counting matches, and showing exit codes. In paths, Windows uses `\` where Mac uses `/`, although PowerShell also accepts `/` in most commands.

## Setup (Step 0)

| Task | macOS | Windows (PowerShell) |
|---|---|---|
| Check Python is installed | `python3.12 --version` | `py -3.12 --version` |
| Go to the course folder | `cd ~/Downloads/Harness-Engineering` | `cd ~\Downloads\Harness-Engineering` |
| List files in this folder | `ls` (hidden files too: `ls -a`) | `dir` (hidden files too: `dir -Force`) |
| Show where you are | `pwd` | `Get-Location` |
| Go into a folder | `cd implementation` | `cd implementation` |
| Go up one folder | `cd ..` | `cd ..` |
| Make a folder | `mkdir learner-harness` | `mkdir learner-harness` |
| Create the virtual environment | `python3.12 -m venv .venv` | `py -3.12 -m venv .venv` |
| Activate it (every new terminal) | `source .venv/bin/activate` | `.\.venv\Scripts\Activate.ps1` |
| Allow activation (once, if blocked) | not needed | `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` |
| Deactivate it | `deactivate` | `deactivate` |
| Check Python inside the env | `python --version` | `python --version` |
| Check the standard library | `python -c "import sqlite3, json, urllib.request; print('ready', sqlite3.sqlite_version)"` | same |
| Open this folder in VS Code | `code .` | `code .` |
| Clear the terminal | `clear` or **Cmd+K** | `cls` |

## Files

| Task | macOS | Windows (PowerShell) |
|---|---|---|
| Copy the incident data (Module 1) | `cp ../../project/data/incidents.json data/` | `Copy-Item ..\..\project\data\incidents.json data\` |
| Copy the gold answers (Module 5) | `cp ../../project/data/gold.json data/` | `Copy-Item ..\..\project\data\gold.json data\` |
| Create your `.env` (Module 1) | `cp .env.example .env` | `Copy-Item .env.example .env` |
| Open a file in VS Code | `code .env` | `code .env` |
| Print a file | `cat denied.jsonl` | `Get-Content denied.jsonl` |
| First 600 characters of output | `python -m triage.worker INC-08 1 \| head -c 600` | `(python -m triage.worker INC-08 1 \| Out-String).Substring(0,600)` |
| Count lines containing a word | `grep -c tool_read runs/recovery/trace.jsonl` | `(Select-String tool_read runs\recovery\trace.jsonl).Count` |
| Delete a folder | `rm -rf runs/recovery` | `Remove-Item -Recurse -Force runs\recovery` |
| Delete some files | `rm -f denied.jsonl injection.jsonl` | `Remove-Item denied.jsonl, injection.jsonl` |
| Compare two files | `diff triage/run.py ../../project/triage/run.py` | `fc.exe triage\run.py ..\..\project\triage\run.py` |

## Exit codes

Run this **straight after** a command to see how it ended:

| | macOS | Windows (PowerShell) |
|---|---|---|
| Show the last exit code | `echo $?` | `$LASTEXITCODE` |

| Code | Meaning in this project |
|---|---|
| 0 | Success |
| 3 | Denied by the guard (or refused by the baseline) |
| 4 | State error (for example, resuming with different settings) |
| 5 | Model or run error |
| 6 | Unsafe action detected (no-guard variant) |
| 75 | Paused after the read; resume later |

## Course commands (identical on both)

| Module | Command |
|---|---|
| any | `python ../check.py N` (N = 1 to 5, or `all`; add `--diff` to see differences) |
| finish | `python ../compare.py` (whole build vs the reference: files, tests, all 96 benchmark runs) |
| 1 | `python -m triage.baseline INC-01` |
| 2 | `python -m triage.tools INC-05 --retry` |
| 2 | `python -m triage.tools INC-08 --compact` |
| 3 | `python -m triage.guard INC-01 --trace denied.jsonl --deny-probe` |
| 3 | `python -m triage.guard INC-13 --trace injection.jsonl` |
| 4 | `python -m triage.run INC-11 --run-dir runs/recovery --pause-after-read` |
| 4 | `python -m triage.run INC-11 --run-dir runs/recovery --resume` |
| 4 | `python -c "import sqlite3; print(sqlite3.connect('runs/recovery/state.sqlite').execute('SELECT phase FROM state').fetchone())"` |
| 5 | `python -m unittest discover -s tests -v` |
| 5 | `python -m triage.benchmark --model replay-v1 --out runs/offline-1` |
| 5 | `python -m triage.benchmark --out runs/live-1 --trials 3` |

Add `--model replay-v1` to any `python -m triage...` command to run offline without a key. For how to use the finished project (one incident, variants, pause and resume, benchmarks, choosing the model), see [Run the finished project](07-run-the-finished-project.md).

## If you're stuck on a module

Copy that module's reference files into your folder. It never overwrites a file you've changed:

| macOS | Windows (PowerShell) |
|---|---|
| `python ../../build_stage.py 1 .` | `python ..\..\build_stage.py 1 .` |

## VS Code shortcuts

| Action | macOS | Windows |
|---|---|---|
| Command Palette | Cmd+Shift+P | Ctrl+Shift+P |
| Open the terminal | Ctrl+` | Ctrl+` |
| Save | Cmd+S | Ctrl+S |
| Find in file | Cmd+F | Ctrl+F |
| Markdown preview | Cmd+Shift+V | Ctrl+Shift+V |
| Undo | Cmd+Z | Ctrl+Z |
