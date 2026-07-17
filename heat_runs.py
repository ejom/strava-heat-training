"""Log Strava runs that started in 100F+ heat to a CSV.

Usage:
    python heat_runs.py              # check the last 30 days
    python heat_runs.py --days 90    # check the last 90 days
    python heat_runs.py --backfill   # check everything, from the beginning
"""

import argparse
import csv
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

THRESHOLD_F = 100.0
CSV_PATH = Path(__file__).parent / "hot_runs.csv"
RUN_TYPES = {"Run", "TrailRun"}

# ERA5 reanalysis trails real time by roughly five days, so anything more recent
# has to come from the forecast model instead. Six for margin.
ARCHIVE_LAG_DAYS = 6

FIELDS = [
    "activity_id",
    "start_local",
    "name",
    "distance_mi",
    "duration_min",
    "temp_f",
    "lat",
    "lon",
    "url",
]


def get_access_token():
    resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": os.environ["STRAVA_CLIENT_ID"],
            "client_secret": os.environ["STRAVA_CLIENT_SECRET"],
            "refresh_token": os.environ["STRAVA_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_activities(token, after=None):
    """Yield summary activities, one page at a time."""
    page = 1
    while True:
        params = {"per_page": 200, "page": page}
        if after is not None:
            params["after"] = int(after.timestamp())
        resp = requests.get(
            "https://www.strava.com/api/v3/athlete/activities",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            return
        yield from batch
        page += 1


def temp_at(lat, lon, when):
    """Air temp in F at the hour nearest `when`, which must be UTC-aware."""
    hour = (when + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    age = datetime.now(timezone.utc) - when

    if age > timedelta(days=ARCHIVE_LAG_DAYS):
        url = "https://archive-api.open-meteo.com/v1/archive"
        params = {
            "start_date": hour.date().isoformat(),
            "end_date": hour.date().isoformat(),
        }
    else:
        url = "https://api.open-meteo.com/v1/forecast"
        params = {"past_days": max(1, age.days + 1), "forecast_days": 1}

    params.update(
        {
            "latitude": lat,
            "longitude": lon,
            "hourly": "temperature_2m",
            "temperature_unit": "fahrenheit",
            "timezone": "UTC",
        }
    )
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    hourly = resp.json()["hourly"]

    try:
        i = hourly["time"].index(hour.strftime("%Y-%m-%dT%H:00"))
    except ValueError:
        return None
    return hourly["temperature_2m"][i]


def already_logged():
    """Activity IDs already in the CSV. The CSV is the only state we keep."""
    if not CSV_PATH.exists():
        return set()
    with CSV_PATH.open(newline="") as f:
        return {row["activity_id"] for row in csv.DictReader(f)}


def append_rows(rows):
    exists = CSV_PATH.exists()
    with CSV_PATH.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerows(rows)


def build_row(activity, temp_f):
    return {
        "activity_id": activity["id"],
        "start_local": activity["start_date_local"],
        "name": activity["name"],
        "distance_mi": round(activity["distance"] / 1609.344, 2),
        "duration_min": round(activity["moving_time"] / 60),
        "temp_f": temp_f,
        "lat": round(activity["start_latlng"][0], 4),
        "lon": round(activity["start_latlng"][1], 4),
        "url": f"https://www.strava.com/activities/{activity['id']}",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--backfill", action="store_true")
    args = parser.parse_args()

    load_dotenv()
    try:
        token = get_access_token()
    except KeyError as e:
        sys.exit(f"Missing {e.args[0]} in .env. See .env.example.")

    after = None if args.backfill else datetime.now(timezone.utc) - timedelta(days=args.days)
    seen = already_logged()
    new_rows = []
    checked = no_gps = 0

    for activity in fetch_activities(token, after=after):
        if activity.get("sport_type") not in RUN_TYPES:
            continue
        if str(activity["id"]) in seen:
            continue
        if not activity.get("start_latlng"):
            no_gps += 1
            continue

        started = datetime.fromisoformat(activity["start_date"].replace("Z", "+00:00"))
        temp_f = temp_at(activity["start_latlng"][0], activity["start_latlng"][1], started)
        checked += 1
        if temp_f is None:
            print(f"  no weather data for {activity['name']} ({started:%Y-%m-%d})")
            continue

        if temp_f >= THRESHOLD_F:
            row = build_row(activity, temp_f)
            new_rows.append(row)
            print(f"  {temp_f:.0f}F  {row['start_local'][:10]}  {row['name']}")

    if new_rows:
        new_rows.sort(key=lambda r: r["start_local"])
        append_rows(new_rows)

    print(f"\nChecked {checked} runs, logged {len(new_rows)} at {THRESHOLD_F:.0f}F+.")
    if no_gps:
        print(f"Skipped {no_gps} without GPS (treadmill?).")
    print(f"-> {CSV_PATH}")


if __name__ == "__main__":
    main()
