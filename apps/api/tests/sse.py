import json
from typing import Any


def parse_sse(body: str) -> list[dict[str, Any]]:
    """Decode `data:` lines of a text/event-stream body. Comments (keep-alives) are ignored."""
    events = []
    for block in body.strip().split("\n\n"):
        data = [line.removeprefix("data:").strip() for line in block.splitlines() if line.startswith("data:")]
        if data:
            events.append(json.loads("\n".join(data)))
    return events
