"""Command-line interface for AILDV."""

import argparse
import json
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from aildv.results import envelope

LOGGER = logging.getLogger("aildv")

from aildv.component_classifier import classify_components
from aildv.config_reader import read_package_json
from aildv.feature import feature_context, feature_plan
from aildv.inspector import inspect_repository
from aildv.onboarding import make_agent_documents, make_documents, write_documents
from aildv.project_reader import read_projects
from aildv.redaction import redact_data
from aildv.verification import execute_plan, verification_plan


def get_version() -> str:
    """Return the installed AILDV version."""
    try:
        return version("aildv")
    except PackageNotFoundError:
        return "0.9.0"


def _inspect(root: Path) -> dict:
    info = inspect_repository(root)
    package_config = read_package_json(root)
    projects = read_projects(root)
    classification = classify_components(info, projects)
    output = info.to_dict()
    output["classification"] = classification
    if package_config:
        output["project_config"] = package_config
    if projects:
        output["projects"] = projects
    return redact_data(output)


def _print_inspection(output: dict) -> None:
    print(f"\nAILDV Repository Inspector v{get_version()}")
    print(f"Repository: {output['path']}")
    print(f"Files inspected: {output['files_scanned']}")
    for title, field in (
        ("Languages", "languages"),
        ("Build tools", "build_tools"),
        ("Infrastructure", "infrastructure"),
        ("Test tooling", "test_tools"),
    ):
        print(f"\n{title}:")
        print("\n".join(f"  - {entry}" for entry in output[field]) or "  (none detected)")

    config = output.get("project_config")
    if config:
        print("\nProject configuration:")
        for key in ("name", "package_manager", "frameworks", "test_tools"):
            value = config.get(key)
            if value:
                print(f"  {key.replace('_', ' ').title()}: {', '.join(value) if isinstance(value, list) else value}")
        if config.get("error"):
            print(f"  Warning: {config['error']}")
        if config.get("scripts"):
            print("\nDeclared scripts:")
            for name, command in config["scripts"].items():
                print(f"  {name}: {command}")

    if output.get("projects"):
        print("\nDetected project configurations:")
        for project in output["projects"]:
            print(f"  Language: {project['language']}")
            for key, value in project.items():
                if key == "language" or value is None or value == []:
                    continue
                if key == "project_details":
                    for detail in value:
                        framework = ", ".join(detail.get("frameworks", [])) or "unspecified"
                        label = "web" if detail.get("is_web_project") else (
                            "test" if detail.get("is_test_project") else (
                                "executable" if detail.get("is_executable") else "library/unknown"
                            )
                        )
                        print(f"    - {detail['path']} [{framework}; {label}]")
                    continue
                if isinstance(value, list) and all(isinstance(item, str) for item in value):
                    value = ", ".join(value)
                elif isinstance(value, (list, dict)):
                    value = json.dumps(value, ensure_ascii=False)
                print(f"    {key.replace('_', ' ').title()}: {value}")

    classification = output["classification"]
    print("\nRepository components:")
    primary = classification["primary_project"]
    if primary:
        languages = ", ".join(primary["languages"])
        print(f"  Primary: {primary['path']} ({languages})")
    else:
        print("  Primary: Not determined")
    print("\nProject boundaries (from manifests):")
    project_map = classification.get("project_map", [])
    if not project_map:
        print("  No project manifests identified")
    for boundary in project_map:
        marker = " [PRIMARY]" if boundary["primary"] else ""
        manifests = ", ".join(boundary["manifests"])
        owned = len(boundary["component_paths"])
        print(f"  {boundary['path']}{marker}: {manifests} ({owned} component directories)")

    print("\nNon-application components:")
    supporting = [
        component for component in classification["components"]
        if component["role"] != "application"
    ]
    for component in supporting:
        print(f"  {component['path']}: {', '.join(component['roles'])}")
    if not supporting:
        print("  (none detected)")
    if output["truncated"]:
        print("\nWARNING: Scan limit reached; results are incomplete.")


def _print_feature(report: dict, command: str) -> None:
    print(f"\nAILDV feature {command} (deterministic; not a requirements document)")
    print(f"Request: {report['request']}")
    if command == "context":
        print("\nRead first:")
        print("\n".join(f"  - {path}" for path in report["read_first"]) or "  (nothing matched)")
    else:
        print("\nLikely components:")
        for component in report["likely_components"]:
            languages = ", ".join(component["languages"]) or "unknown"
            print(f"  - {component['path']} ({component['role']}; {languages})")
        if not report["likely_components"]:
            print("  (none matched)")
        for title, field in (
            ("Relevant source files", "relevant_source_files"),
            ("Tests", "tests"),
            ("Config", "config"),
            ("API definitions", "api_definitions"),
            ("Docs", "docs"),
            ("Contracts to preserve", "contracts_to_preserve"),
        ):
            print(f"\n{title}:")
            print("\n".join(f"  - {path}" for path in report[field]) or "  (none detected)")
    print("\nVerification commands (not executed):")
    for step in report["verification_commands"]:
        print(f"  [{step['status']}] {step['name']}: {' '.join(step['argv'])} ({step['category']})")
    if not report["verification_commands"]:
        print("  (no supported local command detected)")
    notes = report.get("unknowns") if command == "plan" else report.get("notes")
    if notes:
        print("\nUnknowns:")
        print("\n".join(f"  - {note}" for note in notes))


def _print_env(report: dict) -> None:
    interpreter = report["interpreter"]
    print("\nAILDV environment (read-only; nothing installed)")
    print(f"Interpreter: {interpreter['path']} ({interpreter['source']})")
    print("\nTest frameworks:")
    for framework in report["test_frameworks"]:
        state = "available" if framework["available"] is True else (
            "unknown" if framework["available"] is None else "missing"
        )
        detail = f" — {framework['reason']}" if framework.get("reason") else ""
        print(f"  - {framework['name']}: {state}{detail}")
    if not report["test_frameworks"]:
        print("  (none detected)")
    docker = report["docker"]
    print(f"\nDocker: {'available' if docker['available'] else 'not available'}")
    if docker["compose_files"]:
        print(f"  Compose files: {', '.join(docker['compose_files'])}")
        services = ", ".join(docker["services"]) or "(none declared)"
        print(f"  Services: {services}")
    print("\nManifests:")
    print("\n".join(f"  - {item}" for item in report["manifests"]) or "  (none detected)")
    print("\nEnvironment variable names (values never read):")
    print("\n".join(f"  - {name}" for name in report["env_var_names"]) or "  (none detected)")
    if report["blocked"]:
        print("\nBlocked:")
        print("\n".join(f"  - {item}" for item in report["blocked"]))
    if report["setup_recommendations"]:
        print("\nSetup recommendations (not performed):")
        print("\n".join(f"  - {item}" for item in report["setup_recommendations"]))


def _print_services(report: dict, actions: list[dict]) -> None:
    print("\nAILDV services (read-only unless --start/--stop --approve)")
    if not report["compose_files"]:
        print("  No Docker Compose file detected.")
        return
    print(f"Compose files: {', '.join(report['compose_files'])}")
    print(f"Docker available: {'yes' if report['docker_available'] else 'no'}")
    print("\nServices:")
    for service in report["services"]:
        state = "running" if service["running"] else "not running"
        endpoints = ", ".join(service["endpoints"]) or "(no published ports)"
        depends = ", ".join(service["depends_on"]) or "-"
        print(f"  - {service['name']}: {state}; {endpoints}; depends_on: {depends}")
    if not report["services"]:
        print("  (none declared)")
    if report["already_running"]:
        print("\nAlready running (will not be started again): " + ", ".join(report["already_running"]))
    print("\nStart plan (not executed):")
    for plan in report["start_plan"]:
        print(f"  - {' '.join(plan['argv'])}")
    if not report["start_plan"]:
        print("  (nothing pending)")
    for action in actions:
        print(f"\n[{action['status']}] {' '.join(action['argv'])}")
        if action.get("reason"):
            print(f"    {action['reason']}")


def _print_api(report: dict) -> None:
    print("\nAILDV API discovery (read-only)")
    print("\nOpenAPI definitions:")
    for definition in report["definitions"]:
        title = definition["title"] or "(untitled)"
        print(f"  - {definition['path']}: {title} v{definition['version']} ({definition['endpoint_count']} endpoints)")
    if not report["definitions"]:
        print("  (none detected)")
    print("\nEndpoints:")
    for endpoint in report["endpoints"]:
        print(f"  - {endpoint['method']} {endpoint['path']}")
    if not report["endpoints"]:
        print("  (none)")
    if report["affected_endpoints"]:
        print("\nAffected endpoints:")
        for endpoint in report["affected_endpoints"]:
            print(f"  - {endpoint['method']} {endpoint['path']} (matched: {', '.join(endpoint['matched_keywords'])})")
    print("\nNewman collections:")
    print("\n".join(f"  - {path}" for path in report["newman_collections"]) or "  (none detected)")


def _print_contract_diff(result: dict) -> None:
    print("\nAILDV contract diff (base -> head)")
    print("\nBreaking changes:")
    for change in result["breaking"]:
        detail = change.get("path") or change.get("schema", "")
        print(f"  - {change['change']}: {detail}")
    if not result["breaking"]:
        print("  (none)")
    print("\nAdditive changes:")
    for change in result["additive"]:
        print(f"  - {change['change']}: {change.get('path', '')}")
    if not result["additive"]:
        print("  (none)")


def _print_db(report: dict) -> None:
    print("\nAILDV database discovery (local only; never remote/production)")
    print("\nTechnologies:")
    print("\n".join(f"  - {name}" for name in report["technologies"]) or "  (none detected)")
    print("\nMigrations:")
    for marker in report["migrations"]:
        print(f"  - {marker['path']} ({marker['tool']})")
    if not report["migrations"]:
        print("  (none detected)")
    print("\nLocal database services:")
    for service in report["local_services"]:
        state = "reachable" if service["reachable"] else "not reachable"
        ports = ", ".join(str(port) for port in service["local_ports"]) or "no published ports"
        print(f"  - {service['name']} ({service['image']}): {state}; ports: {ports}")
    if not report["local_services"]:
        print("  (none declared)")


def _print_diagnosis(report: dict) -> None:
    print("\nAILDV diagnosis (from saved results; nothing executed)")
    if not report["failures"]:
        print("  No failed steps in the results file.")
        return
    for failure in report["failures"]:
        print(f"\n[{failure['kind']}] {failure['name']}")
        if failure["cause"]:
            print(f"  Cause: {failure['cause']}")
        if failure["failing_tests"]:
            print(f"  Failing tests: {', '.join(failure['failing_tests'][:10])}")
        if failure["files"]:
            print(f"  Files: {', '.join(failure['files'][:10])}")
        recovery = failure["recovery"]
        for command in recovery["targeted"]:
            print(f"  Targeted re-run: {' '.join(command)}")
        print(f"  Full suite: {' '.join(recovery['full'])}")
    if report["grouped_by_component"]:
        print("\nGrouped by component:")
        for component, tests in report["grouped_by_component"].items():
            print(f"  - {component}: {', '.join(tests)}")
    if report["retry_loop_detected"]:
        print("\nWARNING: the same failure signature repeated (possible retry loop).")


def _print_trace(report: dict) -> None:
    print("\nAILDV traceability (requirement -> files -> evidence)")
    print(f"Requirement: {report['requirement']}")
    print("\nFiles:")
    print("\n".join(f"  - {path}" for path in report["files"]) or "  (none matched)")
    print("\nEvidence (commands):")
    for command in report["evidence"]["commands"]:
        print(f"  [{command['status']}] {command['name']}: {' '.join(command['argv'])}")
    if not report["evidence"]["commands"]:
        print("  (no supported local command detected)")
    observed = report["evidence"]["observed"]
    if observed:
        print("\nObserved evidence (AILDV executed):")
        for item in observed:
            print(f"  [{item['status']}] {item['name']}")
    print("\nDocs that may need updating:")
    for impact in report["doc_impact"]:
        print(f"  - {impact['suggestion']}")
    if not report["doc_impact"]:
        print("  (none detected)")
    completion = report["completion"]
    print(f"\nCompletion: {completion['status']}")
    print(f"  {completion['note']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="aildv", description="AI-Assisted Local Development and Verification",
    )
    parser.add_argument("--version", action="version", version=f"AILDV {get_version()}")
    parser.add_argument("--verbose", action="store_true", help="Log progress to stderr")
    subparsers = parser.add_subparsers(dest="command")

    for name, description in (
        ("inspect", "Inspect a repository without modifying it"),
        ("init", "Generate concise AI onboarding files"),
        ("verify", "Plan existing local checks; execution is opt-in"),
        ("env", "Discover the local toolchain; never installs anything"),
        ("services", "Discover Compose services; start/stop only with approval"),
        ("api", "Discover OpenAPI endpoints; diff two contracts"),
        ("db", "Discover database tech and migrations (local only)"),
        ("history", "Show local run history"),
    ):
        command = subparsers.add_parser(name, help=description)
        command.add_argument("path", nargs="?", default=Path("."), type=Path)
        if name != "init":
            command.add_argument("--json", action="store_true", help="Machine-readable JSON")
        if name == "inspect":
            command.add_argument("--cache", action="store_true", help="Reuse a signature-validated local cache")
        if name == "init":
            command.add_argument("--dry-run", action="store_true", help="Preview files without writing")
            command.add_argument("--force", action="store_true", help="Replace existing target docs")
            command.add_argument(
                "--agents",
                help="Comma-separated thin per-agent pointer files "
                     "(claude,gemini,codex,cursor,antigravity)",
            )
        if name == "verify":
            command.add_argument("--run", action="store_true", help="Explicitly execute detected checks")
            command.add_argument("--timeout", type=int, default=300, help="Timeout per check in seconds")
            command.add_argument("--output", type=Path, help="Write machine-readable JSON results to a file")
            command.add_argument("--history", action="store_true", help="Append a record to .aildv/history.json")
        if name == "services":
            command.add_argument("--start", action="store_true", help="Start pending services (needs --approve)")
            command.add_argument("--stop", action="store_true", help="Stop services (needs --approve)")
            command.add_argument("--approve", action="store_true", help="Explicit approval for start/stop")
            command.add_argument("--timeout", type=int, default=60, help="Timeout per action in seconds")
        if name == "api":
            command.add_argument("--request", help="Feature request to match against endpoints")
            command.add_argument("--base", type=Path, help="Base OpenAPI file for a contract diff")
            command.add_argument("--head", type=Path, help="Head OpenAPI file for a contract diff")

    feature = subparsers.add_parser(
        "feature", help="Deterministic feature impact analysis (no network, no LLM)"
    )
    feature_sub = feature.add_subparsers(dest="feature_command")
    for name, description in (
        ("plan", "Structured impact report for a feature request"),
        ("context", "Compact, deterministic context bundle for an agent"),
    ):
        command = feature_sub.add_parser(name, help=description)
        command.add_argument("request", help="Feature request text")
        command.add_argument("path", nargs="?", default=Path("."), type=Path)
        command.add_argument("--json", action="store_true", help="Machine-readable JSON")

    trace = subparsers.add_parser(
        "trace", help="Requirement -> files -> evidence traceability"
    )
    trace.add_argument("request", help="Feature request text")
    trace.add_argument("path", nargs="?", default=Path("."), type=Path)
    trace.add_argument("--json", action="store_true", help="Machine-readable JSON")
    trace.add_argument("--results", type=Path, help="A verify --output results file")
    trace.add_argument("--claims", type=Path, help="Agent claims JSON (never treated as evidence)")

    diagnose = subparsers.add_parser(
        "diagnose", help="Diagnose a saved verification results file (no execution)"
    )
    diagnose.add_argument("results", type=Path, help="Path to a verify --output JSON file")
    diagnose.add_argument("--json", action="store_true", help="Machine-readable JSON")

    args = parser.parse_args(argv)
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG, stream=sys.stderr, format="%(levelname)s %(message)s")
    if args.command is None or (args.command == "feature" and args.feature_command is None):
        parser.print_help()
        return 0

    if args.command == "diagnose":
        from aildv.diagnosis import diagnose_results
        results_path = args.results.expanduser().resolve()
        if not results_path.is_file():
            parser.error(f"Results file not found: {results_path}")
        try:
            payload = json.loads(results_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            parser.error(f"Cannot read results file: {results_path}")
        report = diagnose_results(payload)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_diagnosis(report)
        return 1 if report["failures"] else 0
    root = args.path.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"Repository directory not found: {root}")
    if args.command == "verify" and not 1 <= args.timeout <= 3600:
        parser.error("--timeout must be between 1 and 3600 seconds")

    use_cache = bool(getattr(args, "cache", False))
    output = None
    if use_cache:
        from aildv.cache import read_cache
        output = read_cache(root, "inspect")
        LOGGER.debug("cache %s for %s", "hit" if output is not None else "miss", root)
    if output is None:
        output = _inspect(root)
        if use_cache:
            from aildv.cache import write_cache
            write_cache(root, "inspect", output)
    if args.command == "inspect":
        if args.json:
            print(json.dumps(output, indent=2))
        else:
            _print_inspection(output)
        return 0

    if args.command == "feature":
        from aildv.inspector import RepositoryInfo
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        projects = output.get("projects", [])
        package_config = output.get("project_config")
        if args.feature_command == "plan":
            report = feature_plan(
                root, args.request, info, projects, output["classification"], package_config
            )
        else:
            report = feature_context(
                root, args.request, info, projects, output["classification"], package_config
            )
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_feature(report, args.feature_command)
        return 0

    if args.command == "trace":
        from aildv.inspector import RepositoryInfo
        from aildv.traceability import completion_report, traceability
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        plan = feature_plan(
            root, args.request, info, output.get("projects", []),
            output["classification"], output.get("project_config"),
        )
        results = None
        if args.results:
            try:
                results = json.loads(args.results.expanduser().resolve().read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                parser.error(f"Cannot read results file: {args.results}")
        claims = None
        if args.claims:
            try:
                claims = json.loads(args.claims.expanduser().resolve().read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                parser.error(f"Cannot read claims file: {args.claims}")
        trace = traceability(root, args.request, plan, output["classification"], results)
        report = {**trace, "completion": completion_report(trace, claims)}
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_trace(report)
        return 0

    if args.command == "history":
        from aildv.traceability import read_history
        records = read_history(root)
        if args.json:
            print(json.dumps(records, indent=2))
        else:
            print("\nAILDV local history")
            if not records:
                print("  (no runs recorded; use `aildv verify --run --history`)")
            for record in records:
                print(f"  - {record.get('timestamp')} executed={record.get('executed')}")
                for step in record.get("steps", []):
                    print(f"      [{step.get('status')}] {step.get('name')}")
        return 0

    if args.command == "env":
        from aildv.environment import discover_environment
        from aildv.inspector import RepositoryInfo
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        report = discover_environment(
            root, info, output.get("projects", []), output.get("project_config")
        )
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_env(report)
        return 0

    if args.command == "services":
        from aildv.inspector import RepositoryInfo
        from aildv.orchestration import discover_services, start_services, stop_services
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        report = discover_services(root, info)
        actions: list[dict] = []
        if args.start or args.stop:
            if not args.approve:
                print("Refusing to start/stop services without --approve (explicit approval).")
                return 2
            if args.start:
                actions = start_services(report, args.timeout)
            if args.stop:
                actions = stop_services(report, args.timeout)
        if args.json:
            print(json.dumps({**report, "actions": actions}, indent=2))
        else:
            _print_services(report, actions)
        return 1 if any(a["status"] == "service-startup-failed" for a in actions) else 0

    if args.command == "api":
        from aildv.api_db import _read_document, diff_openapi, discover_api
        from aildv.inspector import RepositoryInfo
        if args.base or args.head:
            if not (args.base and args.head):
                parser.error("api --base and --head must be supplied together")
            result = diff_openapi(_read_document(args.base), _read_document(args.head))
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                _print_contract_diff(result)
            return 1 if result["breaking"] else 0
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        report = discover_api(root, info, args.request)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_api(report)
        return 0

    if args.command == "db":
        from aildv.api_db import discover_database
        from aildv.inspector import RepositoryInfo
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        report = discover_database(root, info, output.get("projects", []))
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_db(report)
        return 0

    if args.command == "init":
        from aildv.inspector import RepositoryInfo
        info = RepositoryInfo(**{key: output[key] for key in (
            "path", "languages", "build_tools", "infrastructure", "test_tools",
            "matched_files", "files_scanned", "truncated",
        )})
        documents = make_documents(
            root, info, output["classification"], output.get("projects", []),
            output.get("project_config"),
        )
        if args.agents:
            documents.update(make_agent_documents(args.agents.split(",")))
        if args.dry_run:
            print(f"AILDV onboarding dry run: {root}")
            for relative, content in documents.items():
                state = "exists (preserved)" if (root / relative).exists() and not args.force else "would write"
                print(f"  {relative}: {state} ({len(content)} chars)")
            return 0
        written = write_documents(root, documents, force=args.force)
        print(f"AILDV onboarding: created/updated {len(written)} file(s)")
        for name in written:
            print(f"  {name}")
        skipped = sorted(set(documents) - set(written))
        if skipped:
            print("Preserved existing files (use --force to replace): " + ", ".join(skipped))
        return 0

    from aildv.inspector import RepositoryInfo
    info = RepositoryInfo(**{key: output[key] for key in (
        "path", "languages", "build_tools", "infrastructure", "test_tools",
        "matched_files", "files_scanned", "truncated",
    )})
    plan = verification_plan(root, info, output.get("projects", []), output.get("project_config"))
    result = redact_data(execute_plan(plan, args.timeout) if args.run else plan)
    payload = envelope("verify", {"executed": args.run, "steps": result})
    if args.output:
        args.output.expanduser().resolve().write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
    if args.history:
        from aildv.traceability import record_history
        record_history(root, payload)
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print("AILDV verification " + ("results" if args.run else "plan (not executed)"))
        if not result:
            print("  No supported verification commands detected; review repository CI manually.")
        for step in result:
            print(f"  [{step['status']}] {step['name']}: {' '.join(step['argv'])}")
            source = step.get("source")
            if source:
                print(f"    Source: {source.get('file', '?')} / {source.get('job', '?')}")
                print(f"    Working directory: {step['cwd']}")
            if step.get("prerequisites"):
                print(f"    Setup statements (not executed automatically): {len(step['prerequisites'])}")
            if step.get("reason"):
                print(f"    {step['reason']}")
            if step.get("output"):
                print(step["output"])
        if not args.run:
            print("Run with --run to execute these commands locally (may invoke project scripts).")
    return 1 if args.run and any(step["status"] in {"failed", "timed-out"} for step in result) else 0


if __name__ == "__main__":
    raise SystemExit(main())
