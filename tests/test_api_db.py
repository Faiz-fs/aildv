"""API and database discovery regression checks (v0.4.0)."""

import json

from aildv.api_db import diff_openapi, discover_api, discover_database
from aildv.cli import main
from aildv.diagnosis import classify_failure
from aildv.inspector import inspect_repository

OPENAPI = """openapi: 3.0.0
info:
  title: Orders API
  version: 1.0.0
paths:
  /orders:
    get:
      operationId: listOrders
      summary: List orders
    post:
      operationId: createOrder
  /health:
    get:
      operationId: healthCheck
"""


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_openapi_endpoints_and_affected(tmp_path):
    put(tmp_path, "openapi.yml", OPENAPI)
    info = inspect_repository(tmp_path)
    report = discover_api(tmp_path, info, "update the orders endpoint")
    assert report["definitions"][0]["title"] == "Orders API"
    assert report["definitions"][0]["endpoint_count"] == 3
    methods = {(endpoint["method"], endpoint["path"]) for endpoint in report["endpoints"]}
    assert ("GET", "/orders") in methods and ("POST", "/orders") in methods
    affected = {(endpoint["method"], endpoint["path"]) for endpoint in report["affected_endpoints"]}
    assert ("GET", "/orders") in affected
    assert ("GET", "/health") not in affected


def test_newman_collections_detected(tmp_path):
    put(tmp_path, "tests/api.postman_collection.json", "{}")
    info = inspect_repository(tmp_path)
    report = discover_api(tmp_path, info)
    assert report["newman_collections"] == ["tests/api.postman_collection.json"]


def test_contract_diff_reports_breaking_changes():
    base = {
        "paths": {"/a": {"get": {}}, "/b": {"post": {}}},
        "components": {"schemas": {"User": {"required": ["id"], "properties": {"id": {"type": "string"}}}}},
    }
    head = {
        "paths": {"/a": {"get": {}}},
        "components": {"schemas": {"User": {"required": ["id", "email"], "properties": {"id": {"type": "integer"}}}}},
    }
    result = diff_openapi(base, head)
    kinds = {change["change"] for change in result["breaking"]}
    assert "removed endpoint" in kinds
    assert "new required property" in kinds
    assert "changed property type" in kinds


def test_contract_diff_additive_only():
    base = {"paths": {"/a": {"get": {}}}}
    head = {"paths": {"/a": {"get": {}}, "/b": {"get": {}}}}
    result = diff_openapi(base, head)
    assert result["breaking"] == []
    assert result["additive"][0]["change"] == "added endpoint"


def test_database_tech_and_migrations(tmp_path):
    put(tmp_path, "docker-compose.yml",
        "services:\n  db:\n    image: postgres:15\n    ports:\n      - '5432:5432'\n")
    put(tmp_path, "migrations/0001_init.sql", "select 1;\n")
    put(tmp_path, "alembic.ini", "[alembic]\n")
    info = inspect_repository(tmp_path)
    report = discover_database(tmp_path, info, [])
    assert "PostgreSQL" in report["technologies"]
    tools = {marker["tool"] for marker in report["migrations"]}
    assert "generic migrations" in tools
    assert "Alembic" in tools
    assert report["local_services"][0]["image"] == "PostgreSQL"
    assert "never" in report["note"].lower() and "remote" in report["note"].lower()


def test_database_tech_from_python_dependencies(tmp_path):
    put(tmp_path, "pyproject.toml",
        '[project]\nname = "x"\ndependencies = ["sqlalchemy>=2", "psycopg2-binary"]\n')
    info = inspect_repository(tmp_path)
    report = discover_database(tmp_path, info, [])
    assert "SQLAlchemy" in report["technologies"]
    assert "PostgreSQL" in report["technologies"]


def test_database_tech_from_go_modules(tmp_path):
    put(tmp_path, "go.mod",
        "module example\n\nrequire (\n\tgo.mongodb.org/mongo-driver/v2 v2.5.0\n)\n")
    info = inspect_repository(tmp_path)
    report = discover_database(tmp_path, info, [])
    assert "MongoDB" in report["technologies"]


def test_classify_failure(tmp_path):
    assert classify_failure("Connection refused to localhost:5432") == "infrastructure"
    assert classify_failure("AssertionError: expected 200") == "integration"
    assert classify_failure("SyntaxError: invalid syntax") == "build"
    assert classify_failure("2 failed, 1 passed") == "test"
    assert classify_failure("") == "unknown"


def test_cli_api_json(tmp_path, capsys):
    put(tmp_path, "openapi.yml", OPENAPI)
    assert main(["api", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["definitions"][0]["title"] == "Orders API"


def test_cli_api_contract_diff_exit_code(tmp_path, capsys):
    put(tmp_path, "base.yml", "paths:\n  /a:\n    get: {}\n  /b:\n    get: {}\n")
    put(tmp_path, "head.yml", "paths:\n  /a:\n    get: {}\n")
    code = main(["api", str(tmp_path), "--base", str(tmp_path / "base.yml"),
                 "--head", str(tmp_path / "head.yml"), "--json"])
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["breaking"]


def test_cli_db_json(tmp_path, capsys):
    put(tmp_path, "docker-compose.yml", "services:\n  db:\n    image: mysql:8\n")
    assert main(["db", str(tmp_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "MySQL" in payload["technologies"]