import io

import clamd

from app.core.config import get_settings


def scan_upload(content: bytes) -> str:
    settings = get_settings()
    if not settings.clamav_host:
        if settings.environment.lower() in {"production", "prod"}:
            raise RuntimeError("Virus scanning is required in production but is not configured.")
        return "not_configured"
    try:
        client = clamd.ClamdNetworkSocket(
            host=settings.clamav_host,
            port=settings.clamav_port,
            timeout=10,
        )
        client.ping()
        result = client.instream(io.BytesIO(content))
    except (clamd.ConnectionError, OSError, TimeoutError) as error:
        raise RuntimeError("The malware scanning service is unavailable.") from error
    status, signature = result.get("stream", ("ERROR", "No scanner result"))
    if status == "FOUND":
        raise ValueError(f"The upload was rejected by the malware scanner ({signature}).")
    if status != "OK":
        raise RuntimeError("The malware scanner could not validate the uploaded file.")
    return "clean"
