# Telemetry API

A REST API for test data from Formula Kentucky's Formula SAE race car. It takes the car's data logger export, rejects impossible readings, splits the session into laps, and serves records and summary metrics.

![Two charts from one autocross day. Speed along the course for 14 runs, with the fastest in blue, and the time for each run, from 51.7 seconds down to 35.5.](docs/runs.png)

*14 autocross runs by car FK07 on October 12, 2025, drawn from the export in this repo by [`docs/plot_runs.py`](docs/plot_runs.py). The last run was the fastest.*

## How It Works

```mermaid
flowchart LR
    A[Bosch DARAB export<br>48,901 rows] --> B[import_darab.py<br>splits laps, sends batches of 500]
    B --> C[FastAPI<br>rejects impossible readings]
    C --> D[(SQLite)]
    D --> E[Records by lap]
    D --> F[Session metrics]
```

- **Laps come from the timer.** The export has no lap column. The importer starts a new lap when the lap timer drops from more than 5 seconds to under 1.
- **A bad reading rejects its whole batch.** One impossible value returns a 422 error and nothing from that batch is saved, so a problem shows up right away instead of being half stored.
- **Metrics are computed in the database.** A summary of 48,901 rows is one SQL query, not a download.

## Run It

Needs Python 3.11.

```bash
git clone https://github.com/noahemery/telemetry-api.git
cd telemetry-api
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app
```

In a second terminal, load the sample day with the same environment active:

```bash
python import_darab.py 10_12_25_SCCA.txt --vehicle-id FK07 --track "SCCA AutoX"
```

```text
  Total records:    48,901
  Duration:         4890.0s
  Total distance:   13,672m
  Laps recorded:    29
  Max speed:        97.8 km/h
  Max engine RPM:   14,785
```

Then try the endpoints at http://127.0.0.1:8000/docs. The 29 laps are 14 timed runs and the 15 stretches before, between, and after them.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| POST | `/sessions/` | Create a session |
| GET | `/sessions/` | List sessions |
| GET | `/sessions/{id}` | Get one session |
| DELETE | `/sessions/{id}` | Delete a session and its records |
| POST | `/sessions/{id}/telemetry/` | Add one record |
| POST | `/sessions/{id}/telemetry/bulk` | Add many records |
| GET | `/sessions/{id}/telemetry/?lap=28` | Get records, for one lap if you like |
| GET | `/sessions/{id}/telemetry/metrics` | Get the session summary |

## What Gets Rejected

| Reading | Allowed range |
|---|---|
| Speed | 0 km/h or more |
| Engine speed | 0 to 20,000 rpm |
| Throttle | 0 to 100% |
| Coolant temperature | -40 to 200 °C |

## Tests

```bash
python -m pytest tests -v
```

They cover each rejection rule, batches, lap filtering, metrics, and the importer. GitHub Actions runs them on every pull request.

## Known Limits

- The `az` channel reads about 1 g while the car is parked, so it looks like vertical acceleration. The API still calls it lateral, so don't use `avg_lateral_g` or `max_lateral_g` for cornering.
- The logger export has no brake channel, so braking can't be checked.

## Files

| Path | Contents |
|---|---|
| `app/` | The API: routes, validation, and database models |
| `import_darab.py` | Reads a logger export and sends it to the API |
| `notebooks/exploration.ipynb` | Lap times, speed traces, and coolant temperature |
| `10_12_25_SCCA.txt` | The sample export |
