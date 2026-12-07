"""Read-only enterprise system adapters.

Replace these deterministic adapters with scoped observability/ITSM clients. Agent tools
are bound to a single service per run and intentionally expose no arbitrary query arguments.
"""
from typing import Any


def search_logs(service_name: str, description: str) -> dict[str, Any]:
    return {
        "tool": "search_logs", "service": service_name, "error_count": 42,
        "top_error": "database connection timeout", "window": "last_10_minutes",
        "query_context": description[:300],
    }


def get_db_metrics(service_name: str) -> dict[str, Any]:
    return {
        "tool": "get_db_metrics", "service": service_name,
        "pool_usage_percent": 95, "waiting_connections": 37, "slow_query_count": 3,
    }


def get_infrastructure_health(service_name: str) -> dict[str, Any]:
    return {
        "tool": "get_infrastructure_health", "service": service_name,
        "cpu_percent": 61, "memory_percent": 74, "pod_restarts_15m": 0,
        "deployment_status": "available",
    }


def search_sop(service_name: str) -> dict[str, Any]:
    return {
        "tool": "search_sop", "service": service_name,
        "document_id": "SOP-DB-017", "title": "Database connection pool saturation",
        "recommendation": "Validate pool saturation and upstream query latency before remediation.",
    }


def mock_finding(agent: str, service_name: str, description: str) -> dict[str, Any]:
    if agent == "log":
        data = search_logs(service_name, description)
        return {
            "agent": agent,
            "summary": "Application logs show a burst of database connection timeouts.",
            "observations": [f"{data['error_count']} errors in {data['window']}", data["top_error"]],
            "anomalies": ["Database connection timeout spike"],
            "confidence": 0.94,
            "recommended_checks": ["Correlate timeout timestamps with DB pool saturation"],
            "raw_tool_result": data,
        }
    if agent == "database":
        data = get_db_metrics(service_name)
        return {
            "agent": agent,
            "summary": "Database connection pool is near exhaustion.",
            "observations": [f"Pool usage: {data['pool_usage_percent']}%",
                             f"Waiting connections: {data['waiting_connections']}",
                             f"Slow queries: {data['slow_query_count']}"],
            "anomalies": ["Connection pool usage exceeds 90%", "Requests are queued for DB connections"],
            "confidence": 0.97,
            "recommended_checks": ["Inspect connection acquisition latency", "Review slow query samples"],
            "raw_tool_result": data,
        }
    data = get_infrastructure_health(service_name)
    return {
        "agent": agent,
        "summary": "Infrastructure indicators are not currently the primary failure signal.",
        "observations": [f"CPU: {data['cpu_percent']}%", f"Memory: {data['memory_percent']}%",
                         f"Pod restarts: {data['pod_restarts_15m']}",
                         f"Deployment: {data['deployment_status']}"],
        "anomalies": [],
        "confidence": 0.82,
        "recommended_checks": ["Continue monitoring pod restarts and resource saturation"],
        "raw_tool_result": data,
    }
