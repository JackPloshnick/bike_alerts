# imports
import os
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv
from garminconnect import Garmin

# GARMINTOKENS env var holds the contents of garmin_tokens.json (see get_garmin_token.py).
# garminconnect reads it automatically and refreshes the access token as needed.
# Each refresh also replaces the refresh token, so the new pair has to be saved or the
# next run starts from a dead token. When GARMIN_TOKEN_OUT is set, the current tokens are
# written there after every fetch, and the workflow copies them back into the secret.
load_dotenv(".env")

VIRTUAL_TYPES = {"virtual_ride", "indoor_cycling"}


def get_activities_since_date(start_date_local):
    """
    Fetch all Garmin cycling activities from a given date through today.

    Parameters:
        start_date_local (str or datetime): 'YYYY-MM-DD' string or datetime.

    Returns:
        List of activity dictionaries.
    """
    if not isinstance(start_date_local, str):
        start_date_local = start_date_local.strftime("%Y-%m-%d")

    client = Garmin()
    try:
        client.login()  # uses GARMINTOKENS
        return client.get_activities_by_date(
            start_date_local, datetime.now().strftime("%Y-%m-%d"), activitytype="cycling"
        )
    finally:
        # save even on failure: login may have refreshed the tokens before something else broke
        save_tokens(client)


def save_tokens(client):
    out_path = os.environ.get("GARMIN_TOKEN_OUT")
    if not out_path or not client.client.di_refresh_token:
        return
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(client.client.dumps())


# turn garmin activities response into a dataframe with the same columns the strava pipeline used
def build_activities_dataframe(activities):
    df = pd.json_normalize(activities)

    if df.empty:
        return df  # do nothing if empty

    out = pd.DataFrame()
    out["id"] = df["activityId"]
    out["name"] = df.get("activityName")
    out["type"] = df["activityType.typeKey"].map(
        lambda t: "VirtualRide" if t in VIRTUAL_TYPES else "Ride"
    )
    out["gear_id"] = None  # all rides count; gear is not tracked in garmin
    out["distance"] = df["distance"]
    out["distance_miles"] = df["distance"] / 1609.34
    out["moving_time_min"] = df.get("movingDuration", df["duration"]) / 60
    out["elapsed_time_min"] = df.get("elapsedDuration", df["duration"]) / 60
    out["average_speed_mph"] = df["averageSpeed"] * 2.23694
    out["max_speed_mph"] = df["maxSpeed"] * 2.23694

    # Strava labeled local time as UTC; keep the same convention so old and new rows line up
    out["start_date"] = pd.to_datetime(df["startTimeGMT"]).dt.tz_localize("UTC")
    out["start_date_local"] = pd.to_datetime(df["startTimeLocal"]).dt.tz_localize("UTC")
    out["excel_date"] = out["start_date_local"].dt.date

    return out
