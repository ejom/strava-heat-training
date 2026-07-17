# strava-heat-training

Logs every public outdoor run that **started** in 100°F+ heat to `hot_runs.csv`.

Temperature is the air temp Open-Meteo reports for the hour nearest your run's
start, at the run's start coordinates. No API key needed for weather.

## Setup

1. Create an app at <https://www.strava.com/settings/api>. Set **Authorization
   Callback Domain** to `localhost`. Note the Client ID and Client Secret.

2. Install and configure:

   ```sh
   uv sync
   cp .env.example .env       # then fill in the client ID and secret
   uv run authorize.py        # approve in the browser, paste the token into .env
   ```

## Use

```sh
uv run heat_runs.py              # check the last 30 days
uv run heat_runs.py --days 90    # check the last 90 days
uv run heat_runs.py --backfill   # check everything, from the beginning
```

Run `--backfill` once to seed the file, then let the default 30-day window handle
new runs. Daily via cron:

```
0 22 * * *  cd /path/to/strava-heat-training && ~/.local/bin/uv run heat_runs.py >> heat.log 2>&1
```

The full path to `uv` matters — cron's `PATH` won't find it otherwise. Run
`which uv` to confirm yours.

## Notes

- **`hot_runs.csv` is the state.** Activity IDs already in it are skipped, so
  re-running is safe and duplicates aren't possible. Delete a row and the next
  run puts it back. Lower `THRESHOLD_F` and `--backfill` re-evaluates everything
  against the new threshold.
- **Private runs are invisible.** The OAuth scope is `activity:read`, which only
  returns activities visible to Everyone. Private ones are silently absent — not
  skipped-with-a-warning, just never returned by the API. Switch the scope in
  `authorize.py` to `activity:read_all` and re-authorize if you want them.
- **Two weather endpoints.** ERA5 reanalysis is the accurate source but trails
  ~5 days behind, so runs newer than that come from Open-Meteo's forecast model
  instead. The two can disagree slightly on the same hour.
- Treadmill and virtual runs are skipped (no GPS, or `sport_type` isn't a real
  outdoor run). The script reports the count so you notice.
- Times are handled in UTC end to end; `start_local` in the CSV is for reading.
