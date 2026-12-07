"""Testes unitários do preparador de release ``.github/scripts/release_prep.py``.

Rodar: ``uvx --with pytest pytest tests/ci/test_release_prep.py -q``
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "release_prep.py"

spec = importlib.util.spec_from_file_location("release_prep", SCRIPT)
assert spec is not None and spec.loader is not None
rp = importlib.util.module_from_spec(spec)
sys.modules["release_prep"] = rp
spec.loader.exec_module(rp)

SAMPLE_SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"


# --------------------------------------------------------------------------------------
# resolve_version (SemVer explícito, tag, pré-release gerada e erros)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("explicit", "expected_version", "expected_pre"),
    [
        ("v1.2.3", "v1.2.3", False),
        ("v0.0.1", "v0.0.1", False),
        ("v1.2.3-rc.1", "v1.2.3-rc.1", True),
        ("v2.0.0-alpha.1+build.42", "v2.0.0-alpha.1+build.42", True),
        ("v1.0.0+20261205", "v1.0.0+20261205", False),
        ("  v1.2.3  ", "v1.2.3", False),
    ],
)
def test_resolve_version_explicit_valid(explicit, expected_version, expected_pre):
    version, prerelease = rp.resolve_version(explicit, "main", SAMPLE_SHA, "20261205")
    assert version == expected_version
    assert prerelease is expected_pre


@pytest.mark.parametrize(
    "invalid",
    [
        "1.2.3",
        "v1.2",
        "v1",
        "latest",
        "v01.2.3",
        "v1.02.3",
        "v1.2.3-",
        "v1.2.3-rc..1",
        "v1.2.3+",
        "V1.2.3",
        "v1.2.3 rc1",
    ],
)
def test_resolve_version_explicit_invalid_raises(invalid):
    with pytest.raises(ValueError, match="SemVer"):
        rp.resolve_version(invalid, "main", SAMPLE_SHA, "20261205")


def test_resolve_version_uses_semver_ref_name():
    res_stable = rp.resolve_version("", "v1.4.0", SAMPLE_SHA, "20261205")
    assert res_stable == ("v1.4.0", False)
    assert res_stable.version == "v1.4.0"
    assert res_stable.prerelease is False

    res_pre = rp.resolve_version(None, "v1.4.0-beta.2", SAMPLE_SHA, "20261205")
    assert res_pre == ("v1.4.0-beta.2", True)


def test_resolve_version_generates_sim_prerelease_from_date_and_sha():
    version, prerelease = rp.resolve_version("", "main", SAMPLE_SHA.upper(), "20261205")
    assert version == "v0.0.0-sim.20261205.3d3c42e"
    assert prerelease is True


def test_resolve_version_defaults_to_utc_today_when_date_omitted():
    version, prerelease = rp.resolve_version("", "t0.7-deploy", SAMPLE_SHA, None)
    assert prerelease is True
    assert re.fullmatch(r"v0\.0\.0-sim\.\d{8}\.3d3c42e", version)


@pytest.mark.parametrize("bad_sha", ["", "abc123", "not-a-hex-sha", "g" * 40])
def test_resolve_version_invalid_sha_raises(bad_sha):
    with pytest.raises(ValueError, match="SHA"):
        rp.resolve_version("", "main", bad_sha, "20261205")


@pytest.mark.parametrize("bad_date", ["2026-12-05", "202612", "20261399", "20260230"])
def test_resolve_version_invalid_date_raises(bad_date):
    with pytest.raises(ValueError, match="Data"):
        rp.resolve_version("", "main", SAMPLE_SHA, bad_date)


# --------------------------------------------------------------------------------------
# collect_artifacts (globs, ordenação, deduplicação, escapes e symlinks)
# --------------------------------------------------------------------------------------


def test_collect_artifacts_sorts_deduplicates_and_supports_multiline_commas(tmp_path):
    dist = tmp_path / "dist"
    (dist / "sub").mkdir(parents=True)
    f_b = dist / "b.tar.gz"
    f_a = dist / "a.zip"
    f_sub = dist / "sub" / "c.txt"
    f_ign = dist / "ignore.log"
    for f, content in [(f_b, "b"), (f_a, "a"), (f_sub, "c"), (f_ign, "x")]:
        f.write_text(content, encoding="utf-8")

    files = rp.collect_artifacts(dist, ["*.tar.gz, *.zip\nsub/*.txt", "./a.zip"])
    rel_names = [p.relative_to(dist.resolve()).as_posix() for p in files]
    assert rel_names == ["a.zip", "b.tar.gz", "sub/c.txt"]

    # Glob recursivo ignora diretórios e retorna todos os arquivos ordenados
    all_files = rp.collect_artifacts(dist, "**/*")
    assert [p.relative_to(dist.resolve()).as_posix() for p in all_files] == [
        "a.zip",
        "b.tar.gz",
        "ignore.log",
        "sub/c.txt",
    ]


def test_collect_artifacts_missing_dir_or_empty_patterns_or_no_match(tmp_path):
    with pytest.raises(ValueError, match="não encontrado"):
        rp.collect_artifacts(tmp_path / "inexistente", "**/*")

    dist = tmp_path / "dist"
    dist.mkdir()
    with pytest.raises(ValueError, match="Nenhum padrão"):
        rp.collect_artifacts(dist, "  , \n ")

    with pytest.raises(ValueError, match="Padrão de artefato inválido"):
        rp.collect_artifacts(dist, "./")

    with pytest.raises(ValueError, match="Nenhum artefato encontrado"):
        rp.collect_artifacts(dist, "*.tar.gz")


@pytest.mark.parametrize(
    "bad_pattern",
    [
        "../secret.txt",
        "sub/../../secret.txt",
        "/etc/passwd",
        "~/secret.txt",
        "C:/Windows/win.ini",
    ],
)
def test_collect_artifacts_rejects_path_escape_and_absolute_patterns(tmp_path, bad_pattern):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "ok.txt").write_text("ok", encoding="utf-8")
    with pytest.raises(ValueError):
        rp.collect_artifacts(dist, bad_pattern)


def test_collect_artifacts_rejects_symlink_pointing_outside(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("segredo", encoding="utf-8")

    (dist / "leak.txt").symlink_to(outside)
    with pytest.raises(ValueError, match="escapa"):
        rp.collect_artifacts(dist, "**/*")


def test_collect_artifacts_rejects_symlinked_dir_pointing_outside(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "secret.txt").write_text("segredo", encoding="utf-8")

    (dist / "linkdir").symlink_to(outside_dir, target_is_directory=True)
    with pytest.raises(ValueError, match="escapa"):
        rp.collect_artifacts(dist, "**/*")


def test_collect_artifacts_allows_internal_symlink_and_rejects_broken_internal(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    real = dist / "real.txt"
    real.write_text("conteudo", encoding="utf-8")
    (dist / "alias.txt").symlink_to(real)

    files = rp.collect_artifacts(dist, "**/*")
    rel_names = [p.relative_to(dist.resolve()).as_posix() for p in files]
    assert rel_names == ["alias.txt", "real.txt"]

    (dist / "broken.txt").symlink_to(dist / "nao-existe.txt")
    with pytest.raises(ValueError, match="Symlink quebrado"):
        rp.collect_artifacts(dist, "**/*")


# --------------------------------------------------------------------------------------
# sha256_file, write_checksums e stage_artifacts
# --------------------------------------------------------------------------------------


def test_sha256_file_and_write_checksums_match_hashlib(tmp_path):
    dist = tmp_path / "dist"
    (dist / "nested").mkdir(parents=True)
    big_bytes = b"fabrica-de-agentes-" * 5000  # > 64KB para cobrir múltiplos chunks
    f1 = dist / "app.tar.gz"
    f2 = dist / "nested" / "manifest.json"
    f1.write_bytes(big_bytes)
    f2.write_text('{"ok": true}\n', encoding="utf-8")

    expected1 = hashlib.sha256(big_bytes).hexdigest()
    expected2 = hashlib.sha256(b'{"ok": true}\n').hexdigest()
    assert rp.sha256_file(f1) == expected1

    out_with_base = tmp_path / "meta" / "SHA256SUMS"
    pairs = rp.write_checksums([f1, f2], out_with_base, base_dir=dist)
    assert pairs == [("app.tar.gz", expected1), ("nested/manifest.json", expected2)]
    assert out_with_base.read_text(encoding="utf-8") == (
        f"{expected1}  app.tar.gz\n{expected2}  nested/manifest.json\n"
    )

    # Sem base_dir usa basename
    out_flat = tmp_path / "SHA256SUMS.flat"
    rp.write_checksums([f2], out_flat)
    assert out_flat.read_text(encoding="utf-8") == f"{expected2}  manifest.json\n"

    # stage_artifacts preserva estrutura relativa
    stage = tmp_path / "staged"
    staged = rp.stage_artifacts([f1, f2], dist, stage)
    assert [p.relative_to(stage).as_posix() for p in staged] == [
        "app.tar.gz",
        "nested/manifest.json",
    ]
    assert (stage / "app.tar.gz").read_bytes() == big_bytes


# --------------------------------------------------------------------------------------
# render_release_notes
# --------------------------------------------------------------------------------------


def test_render_release_notes_contains_metadata_table_and_sim_warning():
    entries = [
        rp.ArtifactInfo("small.txt", 42, "a" * 64),
        ("medium.tar.gz", 2048, "b" * 64),
        {"name": "large.bin", "size": 2 * 1024 * 1024, "sha256": "c" * 64},
        ("nosize.dat", "d" * 64),
    ]
    md = rp.render_release_notes(
        version="v1.2.3",
        sha=SAMPLE_SHA,
        repo="KleberSouza/github-fabrica-template",
        run_url="https://github.com/KleberSouza/github-fabrica-template/actions/runs/12345",
        files_with_hashes=entries,
        approver_note="Aprovado no environment `production-sim`.",
    )
    assert "v1.2.3" in md
    assert "deploy simulado: nenhum site publicado" in md
    assert f"https://github.com/KleberSouza/github-fabrica-template/commit/{SAMPLE_SHA}" in md
    assert "actions/runs/12345" in md
    assert "Aprovado no environment `production-sim`." in md
    assert "| `small.txt` | 42 B |" in md
    assert "| `medium.tar.gz` | 2.0 KB (2048 B) |" in md
    assert "| `large.bin` | 2.00 MB (2097152 B) |" in md
    assert "| `nosize.dat` | - |" in md
    assert "sha256sum -c SHA256SUMS" in md

    # Sem repo nem run_url
    md_minimal = rp.render_release_notes("v0.1.0", SAMPLE_SHA, "", "", [("x.zip", 10, "e" * 64)])
    assert f"`{SAMPLE_SHA}`" in md_minimal
    assert "- **Workflow run**: n/a" in md_minimal

    with pytest.raises(ValueError, match="Entrada de artefato inválida"):
        rp.render_release_notes("v0.1.0", SAMPLE_SHA, "", "", [123])


# --------------------------------------------------------------------------------------
# should_release (todos os ramos)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dry_run", "event_name", "ref", "default_branch", "expected_ok", "reason_sub"),
    [
        (False, "pull_request", "refs/heads/main", "main", False, "PR nunca publica"),
        (True, "pull_request", "refs/pull/7/merge", "main", False, "PR nunca publica"),
        (False, "pull_request_target", "refs/heads/main", "main", False, "PR nunca publica"),
        (True, "push", "refs/heads/main", "main", False, "dry-run"),
        (True, "workflow_dispatch", "refs/tags/v1.0.0", "main", False, "dry-run"),
        (False, "release", "refs/tags/v1.0.0", "main", False, "ignorado"),
        (False, "schedule", "refs/heads/main", "main", False, "não libera"),
        (False, "", "refs/heads/main", "main", False, "desconhecido"),
        (False, "push", "refs/heads/feature-x", "main", False, "não autorizada"),
        (False, "push", "refs/tags/beta-1", "main", False, "deploy só a partir da main; tags não publicam — política do production-sim"),
        (False, "push", "refs/tags/v", "main", False, "deploy só a partir da main; tags não publicam — política do production-sim"),
        (False, "push", "refs/tags/v1.2.3", "main", False, "deploy só a partir da main; tags não publicam — política do production-sim"),
        (False, "workflow_dispatch", "refs/tags/v2.0.0-rc.1", "main", False, "deploy só a partir da main; tags não publicam — política do production-sim"),
        (False, "push", "refs/heads/main", "main", True, "Publicação liberada"),
        (False, "push", "refs/heads/trunk", "trunk", True, "Publicação liberada"),
        (False, "workflow_dispatch", "refs/heads/main", "main", True, "Publicação liberada"),
    ],
)
def test_should_release_all_branches(
    dry_run, event_name, ref, default_branch, expected_ok, reason_sub
):
    ok, reason = rp.should_release(dry_run, event_name, ref, default_branch)
    assert ok is expected_ok
    assert reason_sub in reason


# --------------------------------------------------------------------------------------
# CLI end-to-end in-process via main(argv)
# --------------------------------------------------------------------------------------


def test_main_dry_run_writes_outputs_heredoc_summary_checksums_notes_and_stage(tmp_path, capsys):
    dist = tmp_path / "dist"
    dist.mkdir()
    bundle = dist / "fabrica-template.tar.gz"
    bundle.write_bytes(b"tarball-simulado")
    extra = dist / "extra.txt"
    extra.write_text("extra\n", encoding="utf-8")

    meta = tmp_path / "meta"
    stage = tmp_path / "stage"
    checksums_file = meta / "SHA256SUMS"
    notes_file = meta / "release-notes.md"
    output_file = tmp_path / "github_output.txt"
    summary_file = tmp_path / "github_summary.md"

    rc = rp.main(
        [
            "--artifacts-dir",
            str(dist),
            "--pattern",
            "*.tar.gz",
            "--pattern",
            "extra.txt",
            "--ref-name",
            "main",
            "--sha",
            SAMPLE_SHA,
            "--repo",
            "KleberSouza/github-fabrica-template",
            "--run-url",
            "https://github.com/KleberSouza/github-fabrica-template/actions/runs/99",
            "--checksums-file",
            str(checksums_file),
            "--notes-file",
            str(notes_file),
            "--stage-dir",
            str(stage),
            "--output-file",
            str(output_file),
            "--summary-file",
            str(summary_file),
            "--date",
            "20261205",
            "--dry-run",
            "--event-name",
            "push",
            "--ref",
            "refs/heads/main",
            "--default-branch",
            "main",
            "--approver-note",
            "Aprovação no production-sim.",
        ]
    )
    stdout = capsys.readouterr().out

    assert rc == 0
    assert "v0.0.0-sim.20261205.3d3c42e" in stdout
    assert "dry-run: release NÃO criado; environment não acionado" in stdout

    # Confere outputs com delimitador heredoc seguro
    out_text = output_file.read_text(encoding="utf-8")
    assert "version=v0.0.0-sim.20261205.3d3c42e\n" in out_text
    assert "prerelease=true\n" in out_text
    assert f"checksums-file={checksums_file}\n" in out_text
    assert f"notes-file={notes_file}\n" in out_text
    assert "release=false\n" in out_text
    match = re.search(r"files<<(EOF_[0-9a-f]+)\n(.*?)\n\1\n", out_text, re.DOTALL)
    assert match is not None
    assert match.group(2).splitlines() == ["extra.txt", "fabrica-template.tar.gz"]

    # Confere summary, checksums, notas e staging
    summary_text = summary_file.read_text(encoding="utf-8")
    assert "dry-run: release NÃO criado; environment não acionado" in summary_text
    assert "fabrica-template.tar.gz" in summary_text

    expected_hash = hashlib.sha256(b"tarball-simulado").hexdigest()
    assert f"{expected_hash}  fabrica-template.tar.gz" in checksums_file.read_text(encoding="utf-8")
    notes_text = notes_file.read_text(encoding="utf-8")
    assert "deploy simulado: nenhum site publicado" in notes_text
    assert (stage / "fabrica-template.tar.gz").read_bytes() == b"tarball-simulado"


def test_main_real_release_with_explicit_version_and_default_paths(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "app.zip").write_bytes(b"zip-bytes")
    output_file = tmp_path / "out.txt"

    rc = rp.main(
        [
            "--artifacts-dir",
            str(dist),
            "--pattern",
            "*.zip",
            "--version",
            "v1.2.3",
            "--ref-name",
            "main",
            "--sha",
            SAMPLE_SHA,
            "--output-file",
            str(output_file),
            "--dry-run",
            "false",
            "--event-name",
            "push",
            "--ref",
            "refs/heads/main",
        ]
    )

    assert rc == 0
    assert (dist / "SHA256SUMS").is_file()
    assert (dist / "release-notes.md").is_file()
    out_text = output_file.read_text(encoding="utf-8")
    assert "version=v1.2.3\n" in out_text
    assert "prerelease=false\n" in out_text
    assert "release=true\n" in out_text


def test_main_validation_errors_return_1(tmp_path, capsys):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "a.txt").write_text("ok", encoding="utf-8")

    # Versão inválida
    rc1 = rp.main(
        [
            "--artifacts-dir",
            str(dist),
            "--pattern",
            "*.txt",
            "--version",
            "latest",
            "--ref-name",
            "main",
            "--sha",
            SAMPLE_SHA,
        ]
    )
    assert rc1 == 1
    assert "[ERRO]" in capsys.readouterr().err

    # Nenhum arquivo casa
    rc2 = rp.main(
        [
            "--artifacts-dir",
            str(dist),
            "--pattern",
            "*.tar.gz",
            "--ref-name",
            "main",
            "--sha",
            SAMPLE_SHA,
        ]
    )
    assert rc2 == 1
    assert "[ERRO]" in capsys.readouterr().err


def test_main_usage_error_exits_2_and_help_renders(capsys):
    assert rp._parse_bool_flag("true") is True
    assert rp._parse_bool_flag("false") is False

    with pytest.raises(SystemExit) as bad_exc:
        rp.main(["--dry-run", "talvez"])
    assert bad_exc.value.code == 2

    with pytest.raises(SystemExit) as help_exc:
        rp.main(["--help"])
    assert help_exc.value.code == 0
    help_out = capsys.readouterr().out
    assert "--artifacts-dir" in help_out
    assert "--pattern" in help_out
    assert "--dry-run" in help_out
