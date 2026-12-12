# Run viewer

Streamlit page for watching a frame-logger run live on a projector or replaying a recorded run. It reads run folders
(`run.json`, `frames.csv`, `serial.log`) written by the [gateway logger](../gateway-logger/README.md) without modifying
or locking them.

## What it shows

- **Status banner:** overall network state — red on alarm (naming every alarming node, its active flags and readings),
  amber on dry air (fire danger, not an alarm), or green when all nodes are normal — together with the viewer mode
  badge (`LIVE`, `REPLAY`, or `FINISHED`).
- **Node cards:** one card per node with state (or `Silent` if unheard for more than 65 minutes), age of the last
  accepted frame, temperature, humidity, gas resistance, battery voltage and last RSSI.
- **Network path:** the routes from `run.json`'s `topology` field, coloured by node state with the last RSSI under each
  node.
- **Charts over time:** accepted frames per node on a 24-hour UTC time axis (distinct colour-blind-friendly colours per
  node) for temperature, humidity, gas resistance, RSSI and SNR.
- **Data quality:** counts of received frames, accepted frames, rejected frames (with breakdown by `reject_reason`),
  estimated lost frames from counter gaps, and node restarts.
- **Details expanders:** `Run details` (`run.json`), `Serial log` (last 200 lines; in replay mode only up to the replay
  time), and `Warnings` reported while reading the run.

## Starting the viewer

`pip` and `streamlit` below are those of `.venv` (created by `scripts/setup.sh`); activate it first in every new
terminal, from the repository root: `source .venv/bin/activate` (Git Bash on Windows: `source .venv/Scripts/activate`).

Install the viewer dependencies once:

```bash
pip install -r viewer/requirements.txt
```

Start the page from the repository root:

```bash
streamlit run viewer/app.py --theme.base light --server.address localhost
```

`--theme.base light` forces Streamlit's light theme, which is easier to read on a projector in a lit room than a dark
background. `--server.address localhost` keeps the page on this computer; without it, Streamlit also serves it to
every device on the same network.

By default the sidebar opens `data/runs/` if it contains at least one run, and otherwise falls back to the committed
demo run in `viewer/demo_runs/20261205T1430Z_lab_01/`. You can point the **Runs folder** input at any folder of logger
runs. In **Live** mode an unfinished run refreshes automatically every 2 seconds.

## Replay mode and the demo run

Switch **Mode** to **Replay** in the sidebar to step through a recorded run from its start time at **1×**, **10×**, or
**60×** speed. Replay restarts automatically when switched back on, when another run is selected, or when **Restart
replay** is pressed.

The committed demo run (`viewer/demo_runs/20261205T1430Z_lab_01/`) is a deterministic 30-minute bench scenario (120 s
heartbeat) with two nodes showing dry air, a temperature and gas alarm (with regular heartbeats continuing during the
alarm), one lost frame, two rejected frames (`length` and `msg_type`) and one node restart. To regenerate it from the
repository root:

```bash
PYTHONPATH=gateway-logger:viewer python viewer/make_demo_run.py
```

## Running the tests

The reader, summary, page-helper and demo-run tests have no Streamlit dependency and run as part of `bash scripts/test.sh`
and CI. `viewer/tests/test_charts.py` tests the Altair charts and `viewer/tests/test_app.py` smoke-tests the Streamlit
page with `AppTest`; both are skipped automatically when Streamlit/Altair are not installed (as in CI).

To run the full test suite including `test_charts.py` and `test_app.py`:

```bash
pip install -r viewer/requirements.txt
pytest viewer/tests
```

Or run all repository checks with `bash scripts/test.sh`.
