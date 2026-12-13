# Incident triage lab instructions

Use Python 3.12 and run commands from the project root. Keep the incident fixture, independent gold file, model ID, prompt and scoring rule fixed across capstone treatments. Keep tool execution read-only. Read the API key only from the environment or the ignored .env file. Never print it, pass it to the worker, or write it, raw prompts or raw provider payloads to traces. Run python -m unittest discover -s tests -v before submission; the tests run offline.
