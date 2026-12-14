# Troubleshooting

Find the message you see in the left column. **Always read the last line of an error first:** Python prints the most useful part at the bottom, including the file name and line number where the problem is.

## Setup problems

| What you see | Why | Fix |
|---|---|---|
| `command not found: python3.12` (Mac) | Python 3.12 isn't installed, or the terminal was open before you installed it | Install it (Step 0.2), then close and reopen the terminal |
| `py: command not found` or `No suitable Python runtime found` (Windows) | Python 3.12 isn't installed | Install it from python.org and tick **Add python.exe to PATH** |
| `running scripts is disabled on this system` (Windows) | PowerShell blocks the activation script | Run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once, then activate again |
| The prompt doesn't start with `(.venv)` | The environment isn't active in this terminal | Mac: `source .venv/bin/activate`. Windows: `.\.venv\Scripts\Activate.ps1` |
| `No such file or directory: .venv/bin/activate` | You're not in `learner-harness`, or the env was never created | `cd` into `implementation/learner-harness`, then create it (Step 0.6) |
| `code: command not found` | The VS Code shell command isn't installed | Mac: Command Palette → **Shell Command: Install 'code' command in PATH**. Windows: reopen PowerShell. Or use **File → Open Folder…** |
| The Windows VS Code terminal shows `C:\...>` without `PS` | It's running *cmd*, not PowerShell | Terminal drop-down (next to **+**) → **PowerShell** |

## Running the code

| What you see | Why | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'triage'` | The terminal isn't in `learner-harness` (maybe it's in `triage/`) | `cd` back to `learner-harness`. Check with `pwd` (Mac) or `Get-Location` (Windows) |
| `ModuleNotFoundError: No module named 'triage.xxx'` | The file `triage/xxx.py` doesn't exist yet, is misspelled, or is in the wrong folder | Check the Explorer: it must be inside `triage/`, with the exact name |
| `IndentationError` or `unexpected indent` | The spaces at the start of a line don't match | Go to the line named in the error and compare its indentation with the guide (4 spaces per level) |
| `SyntaxError: invalid syntax` | A typo: often a missing `:`, `)`, `]`, `}` or quote, on the named line **or the line before it** | Compare that line and the one above it with the guide |
| `NameError: name 'xxx' is not defined` | A misspelled name, or a missing import | Compare the imports at the top of the file with the guide |
| `FileNotFoundError: ... data/incidents.json` | The data wasn't copied | Repeat the copy command in Module 1, Step 1.4 |
| `FileNotFoundError: ... data/gold.json` | The gold file wasn't copied | Repeat the copy command in Module 5, Step 5.1 |
| `[FAIL] ... file not found` in the checker | Wrong name or folder, or not saved | Check the spelling and folder, and save (Cmd+S / Ctrl+S) |
| The checker shows a difference you can't see | Often a space, a quote style (`'` vs `"`) or a similar-looking letter | Run `python ../check.py N --diff` and look at the `yours:` / `expected:` lines character by character |
| You changed a file but nothing changed | The file isn't saved | Look for ● on the tab; save, or turn on **File → Auto Save** |

## The model and the API key

| What you see | Why | Fix |
|---|---|---|
| `OPENAI_API_KEY is not set` | `.env` is missing, empty, or in the wrong folder | `.env` must be in `learner-harness`, next to `.env.example`, with `OPENAI_API_KEY=sk-...` saved. Or add `--model replay-v1` |
| `Model error: provider returned HTTP 401` | The key is wrong or revoked | Create a new key and paste it again; no spaces or quotes |
| `Model error: provider returned HTTP 404` or `400` | Your account can't use that model ID | Check `TRIAGE_MODEL` in `.env`; check the model's availability on your OpenAI account |
| `Model error: provider returned HTTP 429` | Rate limit, or no credit | Wait a minute and retry. In the benchmark, add `--jobs 2`. Check your billing |
| `Model error: provider unreachable` | No internet, or a firewall or proxy | Reconnect, or use `--model replay-v1` |
| `CERTIFICATE_VERIFY_FAILED` (Mac) | Python's certificates aren't installed | Run **Install Certificates.command** in `Applications/Python 3.12` |
| Live answers differ slightly from the guide | A live model varies between runs | Normal. That's why Module 5 runs three trials |

## Modules 3 to 5

| What you see | Why | Fix |
|---|---|---|
| A trace has more events than expected | Traces are appended to | Use a new trace file name for each run |
| `State error: choose a new run directory or use --resume` | The run folder already exists | Use a new name, or delete it (Mac: `rm -rf runs/recovery`; Windows: `Remove-Item -Recurse -Force runs\recovery`) |
| `State error: run directory does not exist` | You resumed before starting a run | Run the `--pause-after-read` command first |
| `State error: incident, configuration, benchmark or model changed` | You resumed with a different variant or model | Intended in Module 4 step 2; otherwise resume with the same settings you started with |
| The benchmark says `FileExistsError` | The `--out` folder already exists | Use a new `--out` folder each time |
| A healthy incident times out | Your computer is busy | Close other apps and run again. Don't change `TOOL_DEADLINE` |
| Tests fail with `Ran 13 tests ... FAILED` | A typo somewhere in Modules 1–5 | Run `python ../check.py all` to find the file and line |

## Still stuck?

1. Run `python ../check.py N --diff` (N = the module) and fix the first difference.
2. Compare your file with the reference in `project/triage/` (open both in VS Code, right-click one tab → **Select for Compare**, then right-click the other → **Compare with Selected**).
3. Copy that module's reference files: `python ../../build_stage.py N .` (Mac) or `python ..\..\build_stage.py N .` (Windows). It won't overwrite a file you've changed: rename or delete your broken file first if you want it replaced.
