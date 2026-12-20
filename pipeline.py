# imports
import logging
from functions import alert_logic, gsheets, email, garmin_api
import pandas as pd
from dotenv import load_dotenv
import os
import sys

# ------------------- Setup Logging -------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

# ------------------- Load Environment -------------------
load_dotenv()
GOOGLE_SHEETS_URL_KEY = os.environ["GOOGLE_SHEETS_URL_KEY"]
GMAIL = os.environ["GMAIL"]
GMAIL_APP_PASSWORD = os.environ["GMAIL_APP_PASSWORD"]



logger.info("Environment variables loaded.")

# Every step records its failures here instead of stopping, so later steps still run
# (e.g. a Garmin outage shouldn't block alerts from the rides already in the sheet).
# Any failure makes the script exit non-zero at the end, which turns the GitHub run red.
errors = []
sheets_df = None
combined_df = None
form_responses_df = None

# ------------------- Get Activities -------------------
try:
    logger.info("Reading existing activities from Google Sheets...")
    sheets_df = gsheets.read_from_gsheets("Activities", GOOGLE_SHEETS_URL_KEY)
    sheets_df["start_date_local"] = pd.to_datetime(sheets_df["start_date_local"])
    logger.info(f"Loaded {len(sheets_df)} existing activities.")

    last_date = sheets_df["start_date_local"].max()
    logger.info(f"Getting new activities since {last_date}...")
    new_activities = garmin_api.get_activities_since_date(last_date)
    new_activities_df = garmin_api.build_activities_dataframe(new_activities)
    if not new_activities_df.empty:
        # garmin fetches whole days, so drop rides already in the sheet
        new_activities_df = new_activities_df[new_activities_df["start_date_local"] > last_date]
    logger.info(f"Retrieved {len(new_activities_df)} new activities.")

    # Combine and deduplicate
    combined_df = pd.concat([sheets_df, new_activities_df], ignore_index=True)
    combined_df = combined_df.drop_duplicates(subset="id", keep="last")
    combined_df = combined_df.sort_values(by="start_date_local").reset_index(drop=True)
    logger.info(
        f"Combined dataframe now has {len(combined_df)} rows after deduplication."
    )

    # Write back to Google Sheets
    gsheets.write_to_gsheets(combined_df, "Activities", GOOGLE_SHEETS_URL_KEY)
    logger.info("Updated Activities sheet successfully.")

except Exception as e:
    logger.exception(f"Error fetching or updating activities: {e}")
    errors.append(f"Fetching or updating activities: {e!r}")
    if combined_df is None and sheets_df is not None:
        logger.warning("Falling back to activities already in the sheet for alerts.")
        combined_df = sheets_df

# ------------------- Get Form Responses -------------------
try:
    logger.info("Reading form responses from Google Sheets...")
    form_responses_df = gsheets.read_from_gsheets(
        "Form Responses", GOOGLE_SHEETS_URL_KEY
    )
    form_responses_df["datetime"] = pd.to_datetime(
        form_responses_df["Date of Action"] + " " + form_responses_df["Time of Action"],
        format="%m/%d/%Y %I:%M:%S %p",
    )
    logger.info(f"Loaded {len(form_responses_df)} form responses.")
except Exception as e:
    logger.exception(f"Error reading form responses: {e}")
    errors.append(f"Reading form responses: {e!r}")
    form_responses_df = None

# ------------------- Create Alert -------------------
try:
    if combined_df is None or form_responses_df is None:
        raise RuntimeError("skipped: activities or form responses could not be loaded")
    if combined_df.empty or form_responses_df.empty:
        raise RuntimeError(
            f"no data to check: {len(combined_df)} activities, "
            f"{len(form_responses_df)} form responses"
        )

    logger.info("Checking if thresholds are met...")
    alert_df = alert_logic.maintenance_alert(combined_df, form_responses_df, gear_id=None)
    if alert_df.empty:
        raise RuntimeError("maintenance_alert returned no rows")

    gsheets.append_alerts_to_sheet(alert_df=alert_df, GOOGLE_SHEETS_URL_KEY=GOOGLE_SHEETS_URL_KEY)
    logger.info("Alert row appended to Google Sheets.")

    if alert_df["issue_alert"].any():
        logger.info("Alert needed! Sending Email notification...")

        alert_df = alert_df[alert_df["issue_alert"] == True]
        email.send_email_notification(
            alert_df=alert_df,
            sender_email=GMAIL,
            sender_password=GMAIL_APP_PASSWORD,
            recipient_email=GMAIL
        )
        logger.info("Email notification sent.")
    else:
        logger.info("No issue alert. Only logging alert row.")

except Exception as e:
    logger.exception(f"Error creating or sending alert: {e}")
    errors.append(f"Creating or sending alert: {e!r}")

# ------------------- Report Failures -------------------
if errors:
    logger.error(f"Script finished with {len(errors)} error(s).")
    try:
        email.send_failure_email(
            errors=errors,
            sender_email=GMAIL,
            sender_password=GMAIL_APP_PASSWORD,
            recipient_email=GMAIL,
        )
        logger.info("Failure email sent.")
    except Exception as e:
        logger.exception(f"Could not send failure email either: {e}")
    sys.exit(1)

logger.info("Script finished.")
