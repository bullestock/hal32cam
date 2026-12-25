#!/usr/bin/env python3
"""Send a file to the S3-compatible endpoint using the firmware's signing scheme."""

import argparse
import base64
import hashlib
import hmac
import http.client
import os
import ssl
import sys
from datetime import datetime
from pathlib import Path


DEFAULT_HOST = "minio.hal9k.dk"
CONTENT_TYPE = "application/octet-stream"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="file to upload")
    parser.add_argument(
        "--instance", type=int, required=True, help="camera instance number"
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="upload server hostname")
    parser.add_argument("--port", type=int, default=443, help="HTTPS port")
    parser.add_argument(
        "--extension",
        choices=("cam", "jpg"),
        help="object extension (defaults to jpg for .jpg files, otherwise cam)",
    )
    parser.add_argument(
        "--access-key",
        default=os.environ.get("S3_ACCESS_KEY"),
        help="S3 access key (or set S3_ACCESS_KEY)",
    )
    parser.add_argument(
        "--secret-key",
        default=os.environ.get("S3_SECRET_KEY"),
        help="S3 secret key (or set S3_SECRET_KEY)",
    )
    args = parser.parse_args()

    if not args.access_key or not args.secret_key:
        parser.error("provide --access-key and --secret-key or set their environment variables")

    try:
        data = args.file.read_bytes()
    except OSError as exc:
        parser.error(f"cannot read {args.file}: {exc}")

    extension = args.extension or ("jpg" if args.file.suffix.lower() == ".jpg" else "cam")
    now = datetime.now().astimezone()
    timestamp = now.strftime("%Y%m%d%H%M%S")
    resource = f"/hal9kcam/{args.instance:02d}-{timestamp}.{extension}"
    date = now.strftime("%a, %d %b %Y %H:%M:%S %z")

    string_to_sign = f"PUT\n\n{CONTENT_TYPE}\n{date}\n{resource}".encode("utf-8")
    digest = hmac.new(
        args.secret_key.encode("utf-8"), string_to_sign, hashlib.sha1
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    headers = {
        "Date": date,
        "Content-Type": CONTENT_TYPE,
        "Authorization": f"AWS {args.access_key}:{signature}",
    }

    try:
        connection = http.client.HTTPSConnection(
            args.host, args.port, timeout=30, context=ssl.create_default_context()
        )
        try:
            connection.request("PUT", resource, body=data, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
        finally:
            connection.close()
    except (http.client.HTTPException, OSError) as exc:
        print(f"Upload failed: {exc}", file=sys.stderr)
        return 1

    print(f"Uploaded {args.file} to https://{args.host}:{args.port}{resource}")
    print(f"HTTPS status: {response.status} {response.reason}")
    if not 200 <= response.status < 300 and response_body:
        print("Response body:")
        print(response_body.decode("utf-8", errors="replace"))
    return 0 if 200 <= response.status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())
