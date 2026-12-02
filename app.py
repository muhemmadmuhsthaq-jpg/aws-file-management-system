"""AWS Cloud-Based File Management and Automated Notification System."""

from __future__ import annotations

from decimal import Decimal
from functools import wraps
import hmac
import logging
import os
from typing import Any, Callable

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# Application & AWS Configuration
# ---------------------------------------------------------------------------
AWS_REGION = "ap-south-1"
S3_BUCKET_NAME = "intern-file-management-mushthaq2026"
S3_UPLOAD_PREFIX = "uploads/"
DYNAMODB_TABLE_NAME = "FileMetadata"

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


# ---------------------------------------------------------------------------
# AWS Clients (Default Credential Chain / EC2 IAM Role)
# ---------------------------------------------------------------------------
def get_s3_client():
    """Return a boto3 S3 client using the default AWS credential chain."""
    return boto3.client(
        "s3",
        region_name=AWS_REGION,
        config=Config(signature_version="s3v4"),
    )


def get_dynamodb_table():
    """Return the DynamoDB FileMetadata Table resource."""
    dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
    return dynamodb.Table(DYNAMODB_TABLE_NAME)


# ---------------------------------------------------------------------------
# Helpers & Template Filters
# ---------------------------------------------------------------------------
def login_required(view_func: Callable[..., Any]) -> Callable[..., Any]:
    """Redirect unauthenticated requests to the login page (401 JSON for API routes)."""

    @wraps(view_func)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def _normalize_size(raw_size: Any) -> int:
    """Convert DynamoDB Decimal or numeric file_size into an integer byte count."""
    if isinstance(raw_size, Decimal):
        return int(raw_size)
    if isinstance(raw_size, (int, float)):
        return int(raw_size)
    try:
        return int(str(raw_size))
    except (TypeError, ValueError):
        return 0


@app.template_filter("format_bytes")
def format_bytes(size_value: Any) -> str:
    """Format byte counts into a human-readable string alongside raw bytes."""
    size = _normalize_size(size_value)
    if size < 1024:
        return f"{size} B"
    units = ["KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        value /= 1024.0
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.2f} {unit} ({size:,} B)"
    return f"{size:,} B"


def fetch_file_metadata() -> list[dict[str, Any]]:
    """Scan the DynamoDB FileMetadata table and sort items newest-first."""
    table = get_dynamodb_table()
    items: list[dict[str, Any]] = []

    response = table.scan()
    items.extend(response.get("Items", []))

    while "LastEvaluatedKey" in response:
        response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))

    normalized_items = [
        {
            "file_id": str(item.get("file_id", "")),
            "file_name": str(item.get("file_name", "")),
            "file_type": str(item.get("file_type", "")),
            "file_size": _normalize_size(item.get("file_size", 0)),
            "status": str(item.get("status", "")),
            "upload_time": str(item.get("upload_time", "")),
        }
        for item in items
    ]

    normalized_items.sort(key=lambda record: record["upload_time"], reverse=True)
    return normalized_items


def _summarize_records(records: list[dict[str, Any]]) -> dict[str, int]:
    """Compute total, processed, and rejected counts from metadata records."""
    processed = sum(1 for item in records if item.get("status") == "Processed")
    rejected = sum(1 for item in records if item.get("status") == "Rejected")
    return {
        "total": len(records),
        "processed": processed,
        "rejected": rejected,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    """Render and process the admin login form."""
    if session.get("logged_in"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        is_valid_user = hmac.compare_digest(username, ADMIN_USERNAME)
        is_valid_pass = hmac.compare_digest(password, ADMIN_PASSWORD)

        if is_valid_user and is_valid_pass:
            session.clear()
            session["logged_in"] = True
            session["username"] = username
            flash("Signed in successfully.", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")
        return render_template("login.html"), 401

    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    """Clear the active Flask session and redirect to login."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/", methods=["GET"])
@login_required
def dashboard():
    """Display the upload form, summary counts, and live DynamoDB metadata table."""
    records: list[dict[str, Any]] = []
    aws_error: str | None = None

    try:
        records = fetch_file_metadata()
    except NoCredentialsError:
        logger.exception("AWS credentials not found while scanning DynamoDB.")
        aws_error = (
            "AWS credentials were not detected. Ensure an EC2 IAM Role or AWS "
            "default credentials are configured."
        )
    except (ClientError, BotoCoreError) as exc:
        logger.exception("Failed to scan DynamoDB table %s.", DYNAMODB_TABLE_NAME)
        aws_error = f"Unable to load metadata from DynamoDB ({DYNAMODB_TABLE_NAME}): {exc}"

    if aws_error:
        flash(aws_error, "error")

    summary = _summarize_records(records)

    return render_template(
        "dashboard.html",
        records=records,
        summary=summary,
        username=session.get("username", ADMIN_USERNAME),
        aws_region=AWS_REGION,
        s3_bucket=S3_BUCKET_NAME,
        s3_prefix=S3_UPLOAD_PREFIX,
        dynamodb_table=DYNAMODB_TABLE_NAME,
    )


@app.route("/upload", methods=["POST"])
@login_required
def upload_file():
    """Upload a selected file directly to S3 under the uploads/ prefix."""
    if "file" not in request.files:
        flash("No file part found in the upload request.", "error")
        return redirect(url_for("dashboard"))

    uploaded_file = request.files["file"]
    if not uploaded_file or not uploaded_file.filename:
        flash("Please choose a file before uploading.", "error")
        return redirect(url_for("dashboard"))

    safe_name = secure_filename(uploaded_file.filename)
    if not safe_name:
        flash("Invalid filename. Please rename the file and try again.", "error")
        return redirect(url_for("dashboard"))

    s3_key = f"{S3_UPLOAD_PREFIX}{safe_name}"

    try:
        s3_client = get_s3_client()
        extra_args: dict[str, str] = {}
        if uploaded_file.content_type:
            extra_args["ContentType"] = uploaded_file.content_type

        if extra_args:
            s3_client.upload_fileobj(
                uploaded_file.stream,
                S3_BUCKET_NAME,
                s3_key,
                ExtraArgs=extra_args,
            )
        else:
            s3_client.upload_fileobj(uploaded_file.stream, S3_BUCKET_NAME, s3_key)

        flash(
            f"File '{safe_name}' uploaded to s3://{S3_BUCKET_NAME}/{s3_key}. "
            "Automated processing and notification will update the metadata shortly.",
            "success",
        )
    except NoCredentialsError:
        logger.exception("AWS credentials not found while uploading to S3.")
        flash(
            "Upload failed: AWS credentials were not detected on this host.",
            "error",
        )
    except (ClientError, BotoCoreError) as exc:
        logger.exception("S3 upload failed for key %s.", s3_key)
        flash(f"Failed to upload '{safe_name}' to S3: {exc}", "error")

    return redirect(url_for("dashboard"))


@app.route("/api/files", methods=["GET"])
@login_required
def api_files():
    """Return FileMetadata records sorted newest-first as JSON for live polling."""
    try:
        records = fetch_file_metadata()
    except NoCredentialsError:
        logger.exception("AWS credentials not found while fetching /api/files.")
        return (
            jsonify(
                {
                    "files": [],
                    "summary": {"total": 0, "processed": 0, "rejected": 0},
                    "error": (
                        "AWS credentials were not detected. Ensure an EC2 IAM Role "
                        "or AWS default credentials are configured."
                    ),
                }
            ),
            503,
        )
    except (ClientError, BotoCoreError) as exc:
        logger.exception("Failed to scan DynamoDB table %s.", DYNAMODB_TABLE_NAME)
        return (
            jsonify(
                {
                    "files": [],
                    "summary": {"total": 0, "processed": 0, "rejected": 0},
                    "error": f"Unable to load metadata from DynamoDB ({DYNAMODB_TABLE_NAME}): {exc}",
                }
            ),
            500,
        )

    enriched = [
        {**item, "file_size_formatted": format_bytes(item["file_size"])}
        for item in records
    ]
    return jsonify({"files": enriched, "summary": _summarize_records(records)})


@app.route("/download/<path:filename>", methods=["GET"])
@login_required
def download_file(filename: str):
    """Generate a 60-second S3 Presigned URL for uploads/<filename> and redirect."""
    raw_name = filename.strip()
    if raw_name.startswith(S3_UPLOAD_PREFIX):
        raw_name = raw_name[len(S3_UPLOAD_PREFIX):]

    clean_name = os.path.basename(raw_name)
    if not clean_name or clean_name in {".", ".."} or "/" in raw_name or "\\" in raw_name:
        flash("Invalid filename requested for download.", "error")
        return redirect(url_for("dashboard"))

    s3_key = f"{S3_UPLOAD_PREFIX}{clean_name}"

    try:
        s3_client = get_s3_client()
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": S3_BUCKET_NAME, "Key": s3_key},
            ExpiresIn=60,
        )
        return redirect(presigned_url)
    except NoCredentialsError:
        logger.exception("AWS credentials not found while generating presigned URL.")
        flash(
            "Download failed: AWS credentials were not detected on this host.",
            "error",
        )
    except (ClientError, BotoCoreError) as exc:
        logger.exception("Failed to generate presigned URL for key %s.", s3_key)
        flash(f"Failed to generate download link for '{clean_name}': {exc}", "error")

    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    debug_enabled = os.environ.get("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}
    app.run(host="0.0.0.0", port=5000, debug=debug_enabled)
