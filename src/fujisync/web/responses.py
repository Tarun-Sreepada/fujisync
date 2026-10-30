"""What a route returns; the server knows how to send each kind."""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator


@dataclass
class Response:
    status: int = 200
    body: bytes = b""
    content_type: str = "application/json"


@dataclass
class FileResponse:
    path: Path
    content_type: str | None = None


@dataclass
class StreamResponse:
    """multipart/x-mixed-replace (MJPEG): each chunk is one JPEG."""
    frames: Callable[[], Iterator[bytes]]
    boundary: str = field(default="frame")


def json_response(data, status=200):
    return Response(status, json.dumps(data, default=str).encode())


def error(message, status=400):
    return json_response({"error": message}, status)
