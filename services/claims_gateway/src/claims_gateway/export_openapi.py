"""Print the gateway's OpenAPI schema (used to generate the UI's TypeScript types)."""

import json
from typing import cast

from claims_gateway.app import create_app
from claims_gateway.service import ClaimsService

if __name__ == "__main__":
    # Route handlers are never invoked while generating the schema, so no service is needed.
    print(json.dumps(create_app(cast(ClaimsService, None), {}).openapi(), indent=2))
