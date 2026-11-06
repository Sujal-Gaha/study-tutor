"""Print the API's OpenAPI schema as JSON. Used by `make api-types`."""

import json

from study_tutor.main import create_app

if __name__ == "__main__":
    print(json.dumps(create_app().openapi(), indent=2))
