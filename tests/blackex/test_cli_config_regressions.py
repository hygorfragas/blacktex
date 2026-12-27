from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from blackex_cli.cli_init_mixin import _gateway_launch
from blackex_cli.config_migrations import plan_migrations
from blackex_cli.gateway_session_store import _creation_policy
from scripts.build.launchers import write_launchers


def test_cli_sends_configured_custom_model_and_provider_without_model_flag():
    model = "zai-org/glm-5.3-flash"
    cli = SimpleNamespace(
        model=model,
        provider="custom",
        _explicit_model_override=False,
        _typed_provider=None,
        _resumed=False,
        _default_alias_route=None,
    )

    launch = _gateway_launch(cli)
    request = _creation_policy(launch)

    assert request["model"] == model
    assert request["provider"] == "custom"


def test_generated_posix_launcher_has_clean_lf_shebang(tmp_path):
    commands = write_launchers(
        tmp_path,
        {"blackex": "blackex_cli.main:main"},
        python="venv/bin/python",
        repo="src",
        site="venv/lib/python/site-packages",
        target="linux-x86_64",
    )

    launcher = (tmp_path / commands["blackex"]).read_bytes()
    assert launcher.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in launcher

    runner = Path(__file__).parents[2] / "scripts/run-in-blackex-env"
    runner_bytes = runner.read_bytes()
    assert runner_bytes.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in runner_bytes


def test_legacy_hermes_attachment_storage_migrates_to_blackex_home():
    plan = plan_migrations(
        {"attachments": {"storage": "hermes-home"}},
        current_ver=61,
        check_mcp=False,
    )

    assert plan.document["attachments"]["storage"] == "blackex-home"
    assert not plan.warnings


def test_attachment_storage_workspace_is_preserved_by_migration():
    plan = plan_migrations(
        {"attachments": {"storage": "workspace"}},
        current_ver=61,
        check_mcp=False,
    )

    assert plan.document["attachments"]["storage"] == "workspace"
