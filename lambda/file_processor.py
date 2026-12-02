"""AWS Lambda FileUploadProcessor for S3 uploads/ validation, DynamoDB logging, and SNS alerts."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
from typing import Any
import urllib.parse
import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

AWS_REGION = os.environ.get("AWS_REGION", "ap-south-1")
S3_UPLOAD_PREFIX = os.environ.get("S3_UPLOAD_PREFIX", "uploads/")
DYNAMODB_TABLE_NAME = os.environ.get("DYNAMODB_TABLE_NAME", "FileMetadata")
SNS_TOPIC_NAME = os.environ.get("SNS_TOPIC_NAME", "FileUploadNotifications")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

ALLOWED_EXTENSIONS = {".pdf", ".csv", ".png", ".jpg", ".jpeg"}

s3_client = boto3.client("s3", region_name=AWS_REGION)
dynamodb_resource = boto3.resource("dynamodb", region_name=AWS_REGION)
sns_client = boto3.client("sns", region_name=AWS_REGION)


def _resolve_sns_topic_arn() -> str:
    """Return configured SNS_TOPIC_ARN or resolve FileUploadNotifications topic ARN."""
    if SNS_TOPIC_ARN:
        return SNS_TOPIC_ARN
    response = sns_client.create_topic(Name=SNS_TOPIC_NAME)
    return response["TopicArn"]


def _extract_file_metadata(bucket_name: str, object_key: str, event_size: int) -> tuple[int, str]:
    """Fetch object size and content type via S3 HeadObject, falling back to event size."""
    try:
        head = s3_client.head_object(Bucket=bucket_name, Key=object_key)
        file_size = int(head.get("ContentLength", event_size))
        content_type = str(head.get("ContentType", ""))
        return file_size, content_type
    except (ClientError, BotoCoreError) as exc:
        logger.warning("head_object failed for s3://%s/%s: %s", bucket_name, object_key, exc)
        return int(event_size), ""


def _publish_notification(
    topic_arn: str,
    *,
    file_id: str,
    file_name: str,
    file_size: int,
    status: str,
    upload_time: str,
    bucket_name: str,
    object_key: str,
) -> None:
    """Publish a structured processing/rejection notification to SNS."""
    if status == "Processed":
        subject = f"[CloudVault AWS] File Processed: {file_name}"
        summary = "File passed format validation and was recorded in DynamoDB."
    else:
        subject = f"[CloudVault AWS] ALERT - Unsupported File Rejected: {file_name}"
        summary = (
            "Unsupported file format uploaded to S3. Allowed extensions: "
            + ", ".join(sorted(ALLOWED_EXTENSIONS))
        )

    message_lines = [
        summary,
        "",
        f"File ID     : {file_id}",
        f"File Name   : {file_name}",
        f"Status      : {status}",
        f"File Size   : {file_size} bytes",
        f"S3 Location : s3://{bucket_name}/{object_key}",
        f"Upload Time : {upload_time}",
        f"Region      : {AWS_REGION}",
    ]

    sns_client.publish(
        TopicArn=topic_arn,
        Subject=subject[:100],
        Message="\n".join(message_lines),
    )


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle S3 ObjectCreated events for uploads/ and update DynamoDB + SNS."""
    table = dynamodb_resource.Table(DYNAMODB_TABLE_NAME)
    topic_arn = _resolve_sns_topic_arn()
    results: list[dict[str, Any]] = []

    for record in event.get("Records", []):
        s3_info = record.get("s3", {})
        bucket_name = s3_info.get("bucket", {}).get("name", "")
        raw_key = s3_info.get("object", {}).get("key", "")
        object_key = urllib.parse.unquote_plus(raw_key)
        event_size = int(s3_info.get("object", {}).get("size", 0))

        # Ignore folder placeholders or keys outside the uploads/ prefix
        if not object_key or object_key.endswith("/") or not object_key.startswith(S3_UPLOAD_PREFIX):
            logger.info("Skipping non-upload object key: %s", object_key)
            continue

        file_name = os.path.basename(object_key)
        ext = os.path.splitext(file_name)[1].lower()
        file_size, content_type = _extract_file_metadata(bucket_name, object_key, event_size)

        status = "Processed" if ext in ALLOWED_EXTENSIONS else "Rejected"
        file_id = str(uuid.uuid4())
        upload_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        item = {
            "file_id": file_id,
            "file_name": file_name,
            "file_type": ext or content_type or "unknown",
            "file_size": file_size,
            "status": status,
            "upload_time": upload_time,
        }

        table.put_item(Item=item)
        logger.info("Saved metadata to %s: %s", DYNAMODB_TABLE_NAME, json.dumps(item))

        _publish_notification(
            topic_arn,
            file_id=file_id,
            file_name=file_name,
            file_size=file_size,
            status=status,
            upload_time=upload_time,
            bucket_name=bucket_name,
            object_key=object_key,
        )
        logger.info("Published SNS notification for %s (%s)", file_name, status)

        results.append(item)

    return {
        "statusCode": 200,
        "body": json.dumps({"processed_records": len(results), "items": results}),
    }
