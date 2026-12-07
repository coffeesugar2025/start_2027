"""Docker-backed, deny-by-default executor for untrusted Python snippets.

This is a constrained container runner, not a claim of a perfect security boundary.
Production deployments should use a dedicated sandbox service with gVisor/Kata,
per-tenant quotas, image admission, and a separately isolated Docker/containerd host.
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import tempfile
import time
from pathlib import Path
from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.core.observability import METRICS, span

logger = logging.getLogger(__name__)
_DIGEST = re.compile(r"^.+@sha256:[0-9a-f]{64}$")


class SandboxDisabledError(RuntimeError):
    pass


class SandboxConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    truncated: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "timed_out": self.timed_out,
            "truncated": self.truncated,
        }


class DockerPythonSandbox:
    """Run Python source inside a networkless, resource-limited Docker container."""

    def __init__(self, settings=None, docker_binary: str | None = None):
        self.settings = settings or get_settings()
        self.docker_binary = docker_binary or shutil.which("docker")

    def _command(self) -> list[str]:
        s = self.settings
        if not s.sandbox_enabled:
            raise SandboxDisabledError("Sandbox execution is disabled")
        if not _DIGEST.fullmatch(s.sandbox_image):
            raise SandboxConfigurationError("Sandbox image must be pinned by sha256 digest")
        if not self.docker_binary:
            raise SandboxConfigurationError("Docker CLI is unavailable on this worker")
        return [
            self.docker_binary, "run", "--rm", "--pull=never", "--interactive",
            "--network", "none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true", "--pids-limit", str(s.sandbox_pids_limit),
            "--memory", s.sandbox_memory_limit, "--cpus", s.sandbox_cpu_limit,
            "--user", "65532:65532", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
            "--tmpfs", "/workspace:rw,noexec,nosuid,size=32m",
            "--workdir", "/workspace", "--env", "PYTHONDONTWRITEBYTECODE=1",
            s.sandbox_image, "python", "-I", "-S", "-B", "-",
        ]

    async def execute_python(self, source: str, *, timeout_seconds: int | None = None) -> SandboxResult:
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Python source must be a non-empty string")
        if len(source.encode("utf-8")) > 32_000:
            raise ValueError("Python source exceeds the 32 KB limit")
        command = self._command()
        cid_file = tempfile.NamedTemporaryFile(prefix="agent-sandbox-", delete=False)
        cid_path = cid_file.name
        cid_file.close()
        Path(cid_path).unlink(missing_ok=True)
        command[3:3] = ["--cidfile", cid_path]
        timeout = min(timeout_seconds or self.settings.sandbox_timeout_seconds,
                      self.settings.sandbox_timeout_seconds, 60)
        started = time.monotonic()
        with span("sandbox.python.execute", attributes={"sandbox.runtime": "docker"}):
            METRICS.inc("agent_sandbox_executions_total", labels={"outcome": "started"})
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout_b, stderr_b = await asyncio.wait_for(
                    process.communicate(source.encode("utf-8")), timeout=timeout
                )
                timed_out = False
            except asyncio.TimeoutError:
                try:
                    container_id = Path(cid_path).read_text(encoding="utf-8").strip()
                    if container_id:
                        killer = await asyncio.create_subprocess_exec(
                            self.docker_binary, "kill", container_id,
                            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                        )
                        await asyncio.wait_for(killer.wait(), timeout=2)
                except (OSError, asyncio.TimeoutError):
                    logger.exception("Unable to terminate timed-out sandbox container")
                process.kill()
                stdout_b, stderr_b = await process.communicate()
                timed_out = True
            finally:
                try:
                    Path(cid_path).unlink(missing_ok=True)
                except OSError:
                    logger.warning("Unable to remove sandbox cidfile")
            limit = self.settings.sandbox_output_limit_bytes
            combined_size = len(stdout_b) + len(stderr_b)
            truncated = combined_size > limit
            stdout_b = stdout_b[:limit]
            remaining = max(0, limit - len(stdout_b))
            stderr_b = stderr_b[:remaining]
            result = SandboxResult(
                exit_code=124 if timed_out else int(process.returncode or 0),
                stdout=stdout_b.decode("utf-8", errors="replace"),
                stderr=stderr_b.decode("utf-8", errors="replace"),
                timed_out=timed_out,
                truncated=truncated,
            )
            outcome = "timeout" if timed_out else ("success" if result.exit_code == 0 else "error")
            METRICS.inc("agent_sandbox_executions_total", labels={"outcome": outcome})
            METRICS.observe("agent_sandbox_duration_seconds", time.monotonic() - started,
                            labels={"outcome": outcome})
            logger.info("Sandbox execution completed", extra={"event": "sandbox_execution",
                        "operation": "python", "status_code": result.exit_code})
            return result
