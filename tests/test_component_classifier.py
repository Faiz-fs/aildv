
"""Tests for repository component classification."""

from aildv.component_classifier import classify_components
from aildv.inspector import inspect_repository


def classify(tmp_path, files):
    """Create a synthetic repository and classify its components."""
    for filename in files:
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    return classify_components(inspect_repository(tmp_path))


def find_component(result, path, role):
    """Find a component with the specified path and role."""
    return next(
        (
            component
            for component in result["components"]
            if component["path"] == path and component["role"] == role
        ),
        None,
    )


def test_go_primary_application(tmp_path):
    result = classify(tmp_path, ["go.mod"])

    assert result["primary_project"] is not None
    assert result["primary_project"]["languages"] == ["Go"]
    assert result["primary_project"]["path"] == "."


def test_docker_compose_is_runtime_infrastructure(tmp_path):
    result = classify(tmp_path, ["go.mod", "docker-compose.yml"])

    component = find_component(result, ".", "application")

    assert component is not None
    assert "runtime-infrastructure" in component["roles"]
    assert "docker-compose.yml" in component["evidence"]


def test_documentation_not_classified_as_application(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", "docs/openapi.yml", "docs/Dockerfile"],
    )

    component = find_component(result, "docs", "documentation")

    assert component is not None
    assert len(component["evidence"]) == 2


def test_mixed_go_tests(tmp_path):
    result = classify(
        tmp_path,
        [
            "go.mod",
            "tests/handler_test.go",
            "tests/api_integration_test.go",
        ],
    )

    component = find_component(result, "tests", "tests")

    assert component is not None
    assert len(component["evidence"]) == 2


def test_maven_functionality_tests(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", "utilities/functionality_test/pom.xml"],
    )

    component = find_component(
        result,
        "utilities/functionality_test",
        "functional-tests",
    )

    assert component is not None
    assert component["languages"] == ["Java"]


def test_newman_smoke_tests(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", "utilities/smoke-test/api.postman_collection.json"],
    )

    component = find_component(
        result,
        "utilities/smoke-test",
        "smoke-tests",
    )

    assert component is not None
    assert component["tools"] == ["Postman/Newman"]


def test_jmeter_performance_tests(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", "utilities/load-test/load.jmx"],
    )

    component = find_component(
        result,
        "utilities/load-test",
        "performance-tests",
    )

    assert component is not None
    assert component["tools"] == ["JMeter"]


def test_no_primary_when_ambiguous(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", "service/pom.xml"],
    )

    assert result["primary_project"] is None


def test_no_primary_without_manifest(tmp_path):
    result = classify(tmp_path, ["docs/openapi.yml"])

    assert result["primary_project"] is None


def test_gitlab_ci_classification(tmp_path):
    result = classify(
        tmp_path,
        ["go.mod", ".gitlab-ci.yml"],
    )

    component = find_component(result, ".", "application")

    assert component is not None
    assert "ci-cd" in component["roles"]
    assert ".gitlab-ci.yml" in component["evidence"]
    

def test_flutter_with_android_gradle_is_primary(tmp_path):
    result = classify(
        tmp_path,
        [
            "pubspec.yaml",
            "android/build.gradle",
            "android/app/build.gradle",
            "lib/main.dart",
        ],
    )

    assert result["primary_project"] is not None
    assert result["primary_project"]["path"] == "."
    assert "Flutter/Dart" in result["primary_project"]["languages"]


def test_independent_nested_application_is_ambiguous(tmp_path):
    result = classify(
        tmp_path,
        [
            "go.mod",
            "services/worker/pom.xml",
            "app/main.go",
        ],
    )

    assert result["primary_project"] is None

    

