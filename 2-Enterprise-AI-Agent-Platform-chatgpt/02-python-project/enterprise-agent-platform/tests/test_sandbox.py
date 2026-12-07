from types import SimpleNamespace

import pytest

from app.services.sandbox import (
    DockerPythonSandbox,
    SandboxConfigurationError,
    SandboxDisabledError,
)


DIGEST_IMAGE = "python:3.12-slim@sha256:" + "a" * 64


def settings(**overrides):
    values = {
        "sandbox_enabled": True,
        "sandbox_image": DIGEST_IMAGE,
        "sandbox_timeout_seconds": 8,
        "sandbox_memory_limit": "256m",
        "sandbox_cpu_limit": "1.0",
        "sandbox_pids_limit": 64,
        "sandbox_output_limit_bytes": 4096,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_sandbox_disabled_by_default():
    sandbox = DockerPythonSandbox(settings=sandbox_enabled_settings(False), docker_binary="docker")
    with pytest.raises(SandboxDisabledError):
        sandbox._command()


def sandbox_enabled_settings(enabled):
    return settings(sandbox_enabled=enabled)


def test_sandbox_requires_digest_pinned_image():
    sandbox = DockerPythonSandbox(settings=settings(sandbox_image="python:3.12-slim"),
                                  docker_binary="docker")
    with pytest.raises(SandboxConfigurationError, match="sha256"):
        sandbox._command()


def test_docker_command_has_defense_in_depth_flags():
    command = DockerPythonSandbox(settings=settings(), docker_binary="/usr/bin/docker")._command()
    joined = " ".join(command)
    for expected in (
        "--pull=never", "--network none", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true", "--pids-limit 64",
        "--memory 256m", "--cpus 1.0", "--user 65532:65532",
        "--tmpfs /tmp:rw,noexec,nosuid,size=16m",
        "--tmpfs /workspace:rw,noexec,nosuid,size=32m",
    ):
        assert expected in joined
    assert command[-6:] == [DIGEST_IMAGE, "python", "-I", "-S", "-B", "-"][-6:]
    assert "--privileged" not in command
    assert "-v" not in command


@pytest.mark.asyncio
async def test_source_size_is_validated_before_starting_process():
    sandbox = DockerPythonSandbox(settings=settings(), docker_binary="docker")
    with pytest.raises(ValueError, match="32 KB"):
        await sandbox.execute_python("x" * 32_001)


@pytest.mark.asyncio
async def test_empty_source_is_rejected():
    sandbox = DockerPythonSandbox(settings=settings(), docker_binary="docker")
    with pytest.raises(ValueError, match="non-empty"):
        await sandbox.execute_python("  ")


def test_settings_reject_unbounded_container_resource_values():
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError, match="SANDBOX_MEMORY_LIMIT"):
        Settings(sandbox_memory_limit="256m --privileged")
    with pytest.raises(ValidationError, match="SANDBOX_CPU_LIMIT"):
        Settings(sandbox_cpu_limit="999")


def test_sandbox_fails_closed_when_docker_cli_is_missing():
    sandbox = DockerPythonSandbox(settings=settings(), docker_binary=None)
    with pytest.raises(SandboxConfigurationError, match="Docker CLI"):
        sandbox._command()
