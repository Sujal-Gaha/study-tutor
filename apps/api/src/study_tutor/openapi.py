"""Print the API's OpenAPI schema as JSON. Used by `pnpm api-types`."""

import json
from typing import Any

from pydantic import SecretStr

from study_tutor.config import Settings
from study_tutor.main import create_app


def build_schema() -> dict[str, Any]:
    settings = Settings(_env_file=None, jwt_secret=SecretStr("openapi-generation-placeholder-0000"))
    return create_app(settings).openapi()


if __name__ == "__main__":
    print(json.dumps(build_schema(), indent=2))
