# Local run viewer

This viewer displays one logger run folder in a browser at `localhost`. It only reads `run.json`, `frames.csv` and
`serial.log`; it never changes raw measurement data.

## Set up

From the repository root, install the viewer dependencies into the project virtual environment:

```bash
./.venv/bin/python -m pip install -r viewer/requirements.txt
```

On Windows, use `.venv/Scripts/python.exe` in place of `./.venv/bin/python`.

## Start

Run from the repository root:

```bash
./.venv/bin/python -m streamlit run viewer/viewer/app.py
```

The page opens at a local Streamlit address, normally `http://localhost:8501`.

The sidebar discovers runs under `data/runs/`. A run folder can also be selected by entering an absolute path. The
page refreshes every two seconds while the logger writes. Rejected frames are not displayed as sensor readings.

## Replay

For a finished run, enable **Replay recorded run** in the sidebar. The replay follows each frame's `rx_time` and can
run at 1x, 2x, 5x or 10x speed. Use **Restart replay** to begin at the start again. Replay changes no data.

## Demo run

For a board-free demonstration, start the viewer and select **Demo run** in the sidebar. The committed example is at
`viewer/demo_run/` and contains `run.json`, `frames.csv`, and `serial.log`.

Enable **Replay recorded run** to play the demonstration frames over `rx_time`. Replay is read-only and never changes
these demo files.

## Tests

```bash
./.venv/bin/python -m pytest viewer/tests
```
