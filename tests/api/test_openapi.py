from pathlib import Path

import yaml
from fastapi.openapi.utils import get_openapi
from fastapi.testclient import TestClient

from codemusic import __version__
from codemusic.api.app import create_app


def test_swagger_serves_the_canonical_contract_for_the_registered_operations():
    app = create_app()
    client = TestClient(app)
    assert "/openapi.json" in client.get("/docs").text
    schema = client.get("/openapi.json").json()
    contract = Path(__file__).resolve().parents[2] / "docs/openapi.yaml"
    assert schema == yaml.safe_load(contract.read_text(encoding="utf-8"))
    assert schema["info"]["version"] == __version__

    def operations(document):
        return {
            (path, method, operation["operationId"])
            for path, methods in document["paths"].items()
            for method, operation in methods.items()
        }

    registered = get_openapi(title=app.title, version=app.version, routes=app.routes)
    assert operations(schema) == operations(registered)

    for path, response_type in (
        ("tracks", "audio/wav"), ("analyze", "application/json"), ("midi", "audio/midi"),
    ):
        operation = schema["paths"][f"/api/v1/{path}"]["post"]
        body = operation["requestBody"]["$ref"].split("/")[-1]
        request = schema["components"]["requestBodies"][body]
        assert request["required"] and "text/plain" in request["content"]
        assert set(operation["responses"]["200"]["content"]) == {response_type}
