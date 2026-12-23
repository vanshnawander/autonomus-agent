# Troubleshooting

| Symptom | What to do |
|---|---|
| Dashboard missing or out of date | Run `npm run build` in `dashboard/`, restart the server, and hard-refresh the browser. |
| "CLI is not installed" when creating a run | Install the CLI, put it on `PATH`, or set `DEVIN_ORCH_<CLI>_COMMAND`. `GET /agent-clis` shows what the server sees. |
| Agent fails on its first reply | That CLI's own model or login is wrong. Set `DEVIN_ORCH_<CLI>_MODEL` or log in to the CLI again. With OpenCode the run pauses and shows the CLI's error under **Approvals**. |
| OpenCode says "This API key has expired" | Your OpenCode key (used by `opencode/...` models) has expired. Create a new one in the OpenCode console and run `opencode auth login`, or switch to another provider's model such as `openrouter/...`. |
| OpenCode ignores the model or permission settings | You are on OpenCode 2 with an old checkout. Update this repository: agents must start with `--standalone`, which current versions do automatically. |
| Devin won't start | Run `devin models list` and check that your configured model is available. |
| Autonomous run refused | Set the controller key in `.env`. |
| Search fails | Check SearXNG: `curl 'http://127.0.0.1:8080/search?q=test&format=json'`. |
| Run looks stuck | Look at **Approvals**. Otherwise check the terminal and the controller decisions on the agent page. |
| Creating a run returns 409 | The workspace already has a different brief. Reuse the exact brief or pick a new workspace. |
| Remote server inventory fails | Copy `servers.example.json` to `servers.json`, fill it in, then run `chmod 600 servers.json`. |
| Missing Python package | Run `conda run -n research-agents python -m pip install PACKAGE`. |
