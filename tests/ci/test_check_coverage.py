"""Testes unitários do verificador de cobertura ``.github/scripts/check_coverage.py``.

Rodar: ``uvx --with pytest pytest tests/ci -q``
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "check_coverage.py"

spec = importlib.util.spec_from_file_location("check_coverage", SCRIPT)
assert spec is not None and spec.loader is not None
cc = importlib.util.module_from_spec(spec)
sys.modules["check_coverage"] = cc
spec.loader.exec_module(cc)


# --------------------------------------------------------------------------------------
# Amostras reais pequenas dos dois formatos suportados
# --------------------------------------------------------------------------------------


def istanbul_sample(root: str = "/workspace/app") -> dict:
    return {
        "total": {
            "lines": {"total": 120, "covered": 103, "skipped": 0, "pct": 85.83},
        },
        f"{root}/packages/split-core/src/calc.ts": {
            "lines": {"total": 60, "covered": 56, "skipped": 0, "pct": 93.33},
        },
        f"{root}/packages/split-core/src/round.ts": {
            "lines": {"total": 40, "covered": 35, "skipped": 0, "pct": 87.5},
        },
        f"{root}/apps/api/src/routes.ts": {
            "lines": {"total": 20, "covered": 12, "skipped": 0, "pct": 60.0},
        },
    }


def coveragepy_sample() -> dict:
    return {
        "meta": {"format": 3, "version": "7.6.0"},
        "files": {
            ".github/hooks/scripts/guard.py": {
                "summary": {
                    "covered_lines": 95,
                    "num_statements": 100,
                    "percent_covered": 95.0,
                }
            },
            "scripts/setup-github.py": {
                "summary": {
                    "covered_lines": 80,
                    "num_statements": 100,
                    "percent_covered": 80.0,
                }
            },
        },
        "totals": {
            "covered_lines": 175,
            "num_statements": 200,
            "percent_covered": 87.5,
        },
    }


# --------------------------------------------------------------------------------------
# Parsing e normalização de caminhos
# --------------------------------------------------------------------------------------


def test_parse_istanbul_normalizes_absolute_and_windows_paths():
    data = {
        "total": {"lines": {"total": 30, "covered": 25, "pct": 83.33}},
        "/repo/packages/split-core/calc.ts": {"lines": {"total": 20, "covered": 18, "pct": 90.0}},
        r"apps\web\page.tsx": {"lines": {"total": 10, "covered": 7, "pct": 70.0}},
    }
    files = cc.parse_istanbul(data, root="/repo")

    assert [(f.path, f.covered, f.total) for f in files] == [
        ("packages/split-core/calc.ts", 18, 20),
        ("apps/web/page.tsx", 7, 10),
    ]


def test_parse_coveragepy_normalizes_relative_dot_paths():
    data = {
        "files": {
            "./.github/hooks/scripts/guard.py": {
                "summary": {"covered_lines": 9, "num_statements": 10, "percent_covered": 90.0}
            },
            "/repo/scripts/setup-github.py": {
                "summary": {"covered_lines": 7, "num_statements": 10, "percent_covered": 70.0}
            },
        },
        "totals": {"covered_lines": 16, "num_statements": 20, "percent_covered": 80.0},
    }
    files = cc.parse_coveragepy(data, root="/repo")

    assert [(f.path, f.covered, f.total) for f in files] == [
        (".github/hooks/scripts/guard.py", 9, 10),
        ("scripts/setup-github.py", 7, 10),
    ]


def test_auto_detect_both_formats():
    ist_files = cc.parse_coverage_data(istanbul_sample("/repo"), root="/repo")
    assert len(ist_files) == 3

    py_files = cc.parse_coverage_data(coveragepy_sample(), root=".")
    assert len(py_files) == 2

    # Istanbul sem chave 'total'
    no_total = {"src/a.ts": {"lines": {"total": 10, "covered": 8, "pct": 80.0}}}
    assert cc.parse_coverage_data(no_total, root=".") == [cc.FileCoverage("src/a.ts", 8, 10)]


# --------------------------------------------------------------------------------------
# Agregação de linhas (soma, não média) e fronteira de prefixo
# --------------------------------------------------------------------------------------


def test_aggregate_sums_lines_instead_of_averaging_percentages():
    # Arquivo pequeno 1/1 (100%) + arquivo grande 50/100 (50%):
    # Média simples daria 75%, mas a cobertura real agregada é 51/101 = 50.495...%
    files = [
        cc.FileCoverage("packages/split-core/tiny.ts", 1, 1),
        cc.FileCoverage("packages/split-core/big.ts", 50, 100),
        cc.FileCoverage("packages/split-core-extra/other.ts", 10, 10),
    ]
    total, core, rest = cc.aggregate(files, core_path="./packages/split-core/")

    assert core is not None
    assert (core.covered, core.total, core.files) == (51, 101, 2)
    assert core.pct == pytest.approx(51 / 101 * 100.0)
    # packages/split-core-extra NÃO deve cair no núcleo packages/split-core
    assert (rest.covered, rest.total, rest.files) == (10, 10, 1)
    assert (total.covered, total.total, total.files) == (61, 111, 3)


def test_aggregate_without_core_path_uses_single_general_group():
    files = [
        cc.FileCoverage("a.py", 8, 10),
        cc.FileCoverage("b.py", 6, 10),
    ]
    total, core, rest = cc.aggregate(files, core_path=None)

    assert core is None
    assert rest.name == "Geral"
    assert (rest.covered, rest.total) == (14, 20)
    assert (total.covered, total.total) == (14, 20)


# --------------------------------------------------------------------------------------
# Limiares exatos e grupos vazios
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("covered", "total", "threshold", "expected_passed"),
    [
        (9000, 10000, 90.0, True),    # exatamente 90.00% passa
        (8999, 10000, 90.0, False),   # 89.99% falha
        (7000, 10000, 70.0, True),    # exatamente 70.00% passa
        (6999, 10000, 70.0, False),   # 69.99% falha
        (57, 100, 57.0, True),        # sem bug de ponto flutuante (57/100 * 100 em IEEE 754)
    ],
)
def test_evaluate_exact_thresholds(covered, total, threshold, expected_passed):
    files = [
        cc.FileCoverage("packages/split-core/a.ts", covered, total),
        cc.FileCoverage("apps/api/b.ts", 10, 10),
    ]
    report = cc.evaluate(
        files,
        default_min=70.0,
        core_path="packages/split-core",
        core_min=threshold,
    )
    assert report.core is not None
    assert report.core.passed is expected_passed
    assert report.passed is expected_passed


def test_evaluate_empty_core_fails_explicitly():
    files = [cc.FileCoverage("apps/api/a.ts", 90, 100)]
    report = cc.evaluate(
        files,
        default_min=70.0,
        core_path="packages/split-core",
        core_min=90.0,
    )

    assert report.core is not None
    assert report.core.passed is False
    assert report.core.status == "FALHA"
    assert report.rest.passed is True
    assert report.passed is False


def test_evaluate_empty_rest_is_na_ok():
    files = [cc.FileCoverage("packages/split-core/a.ts", 95, 100)]
    report = cc.evaluate(
        files,
        default_min=70.0,
        core_path="packages/split-core",
        core_min=90.0,
    )

    assert report.core is not None
    assert report.core.passed is True
    assert report.rest.passed is True
    assert report.rest.status == "n/a (ok)"
    assert report.passed is True


def test_evaluate_empty_general_without_core_path_is_na_ok():
    report = cc.evaluate([], default_min=70.0, core_path=None)
    assert report.core is None
    assert report.rest.status == "n/a (ok)"
    assert report.passed is True


# --------------------------------------------------------------------------------------
# CLI end-to-end via main(argv): exit codes, --summary-file, --output-file e erros
# --------------------------------------------------------------------------------------


def test_main_coveragepy_passes_and_appends_summary_and_output(tmp_path, capsys):
    cov_file = tmp_path / "coverage.json"
    cov_file.write_text(json.dumps(coveragepy_sample()), encoding="utf-8")

    summary_file = tmp_path / "summary.md"
    summary_file.write_text("# Cabeçalho prévio\n", encoding="utf-8")

    output_file = tmp_path / "github_output.txt"
    output_file.write_text("prev=1\n", encoding="utf-8")

    rc = cc.main(
        [
            "--file",
            str(cov_file),
            "--core-path",
            ".github/hooks/scripts",
            "--core-min",
            "90",
            "--default-min",
            "70",
            "--root",
            str(tmp_path),
            "--summary-file",
            str(summary_file),
            "--output-file",
            str(output_file),
        ]
    )
    stdout = capsys.readouterr().out

    assert rc == 0
    assert "Núcleo (.github/hooks/scripts)" in stdout
    assert "95.00%" in stdout
    assert "80.00%" in stdout
    assert "87.50%" in stdout

    summary_content = summary_file.read_text(encoding="utf-8")
    assert summary_content.startswith("# Cabeçalho prévio\n")
    assert "| Grupo |" in summary_content
    assert "95.00%" in summary_content

    output_content = output_file.read_text(encoding="utf-8")
    assert "prev=1\n" in output_content
    assert "coverage=87.50\n" in output_content
    assert "core-coverage=95.00\n" in output_content


def test_main_istanbul_fails_with_exit_1_when_rest_below_threshold(tmp_path, capsys):
    # Na amostra Istanbul: núcleo = (56+35)/(60+40) = 91/100 (91% >= 90%),
    # resto = 12/20 = 60% (< 70%) -> deve falhar com exit 1 mas ainda gravar outputs/summary.
    cov_file = tmp_path / "coverage-summary.json"
    cov_file.write_text(json.dumps(istanbul_sample(str(tmp_path))), encoding="utf-8")
    summary_file = tmp_path / "summary.md"
    output_file = tmp_path / "output.txt"

    rc = cc.main(
        [
            "--file",
            str(cov_file),
            "--core-path",
            "packages/split-core",
            "--core-min",
            "90",
            "--default-min",
            "70",
            "--root",
            str(tmp_path),
            "--summary-file",
            str(summary_file),
            "--output-file",
            str(output_file),
        ]
    )
    stdout = capsys.readouterr().out

    assert rc == 1
    assert "FALHA" in stdout
    assert "Motivos de reprovação:" in stdout
    assert "FALHA" in summary_file.read_text(encoding="utf-8")
    out_text = output_file.read_text(encoding="utf-8")
    assert "coverage=85.83\n" in out_text
    assert "core-coverage=91.00\n" in out_text


def test_main_without_core_path_outputs_na_for_core_coverage(tmp_path):
    cov_file = tmp_path / "coverage.json"
    cov_file.write_text(json.dumps(coveragepy_sample()), encoding="utf-8")
    output_file = tmp_path / "output.txt"

    rc = cc.main(
        [
            "--file",
            str(cov_file),
            "--default-min",
            "70",
            "--output-file",
            str(output_file),
        ]
    )

    assert rc == 0
    out_text = output_file.read_text(encoding="utf-8")
    assert "coverage=87.50\n" in out_text
    assert "core-coverage=n/a\n" in out_text


def test_main_missing_file_returns_2(tmp_path, capsys):
    rc = cc.main(["--file", str(tmp_path / "nao-existe.json"), "--default-min", "70"])
    err = capsys.readouterr().err

    assert rc == 2
    assert "[ERRO]" in err


@pytest.mark.parametrize(
    "payload",
    [
        "{json quebrado",
        json.dumps([]),
        json.dumps({}),
        json.dumps({"desconhecido": 123}),
        json.dumps({"files": {"a.py": {"sem_summary": {}}}}),
        json.dumps({"files": {"a.py": {"summary": {"covered_lines": 15, "num_statements": 10}}}}),
        json.dumps({"total": {"lines": {"total": -1, "covered": 0}}}),
        json.dumps({"total": {"lines": {"total": 10, "covered": 12}}}),
        json.dumps({"total": {"lines": {"total": 10, "covered": 5}}, "a.ts": {"sem_lines": {}}}),
    ],
)
def test_main_invalid_json_or_schema_returns_2(tmp_path, payload, capsys):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text(payload, encoding="utf-8")

    rc = cc.main(["--file", str(bad_file), "--default-min", "70"])
    err = capsys.readouterr().err

    assert rc == 2
    assert "[ERRO]" in err


def test_cli_help_renders_without_error(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cc.main(["--help"])

    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--core-min" in out
    assert "--default-min" in out
    assert "(%)" in out


def test_main_core_below_threshold_returns_1(tmp_path, capsys):
    data = {
        "files": {
            ".github/hooks/scripts/guard.py": {
                "summary": {"covered_lines": 85, "num_statements": 100, "percent_covered": 85.0}
            },
            "scripts/setup-github.py": {
                "summary": {"covered_lines": 80, "num_statements": 100, "percent_covered": 80.0}
            },
        }
    }
    cov_file = tmp_path / "coverage.json"
    cov_file.write_text(json.dumps(data), encoding="utf-8")

    rc = cc.main(
        [
            "--file",
            str(cov_file),
            "--core-path",
            ".github/hooks/scripts",
            "--core-min",
            "90",
            "--default-min",
            "70",
        ]
    )
    out = capsys.readouterr().out

    assert rc == 1
    assert "Núcleo (.github/hooks/scripts)" in out
    assert "abaixo do limiar mínimo de 90.00%" in out


def test_normalize_path_and_direct_parser_errors():
    assert cc.normalize_path("", root="/repo") == ""
    assert cc.normalize_path("/outro/arquivo.py", root="/repo") == "outro/arquivo.py"

    with pytest.raises(ValueError):
        cc.parse_istanbul({})
    with pytest.raises(ValueError):
        cc.parse_coveragepy({})


def test_aggregate_multiple_comma_separated_core_paths():
    files = [
        cc.FileCoverage(".github/hooks/scripts/guard.py", 95, 100),
        cc.FileCoverage(".factory/scripts/policy.py", 95, 100),
        cc.FileCoverage(".factory/scripts-extra/other.py", 10, 10),
        cc.FileCoverage("scripts/setup-github.py", 80, 100),
    ]
    total, core, rest = cc.aggregate(
        files,
        core_path=" .github/hooks/scripts , ./.factory/scripts/ , .github/hooks/scripts ",
    )

    assert core is not None
    assert core.name == "Núcleo (.github/hooks/scripts, .factory/scripts)"
    assert (core.covered, core.total, core.files) == (190, 200, 2)
    assert (rest.covered, rest.total, rest.files) == (90, 110, 2)
    assert (total.covered, total.total, total.files) == (280, 310, 4)


def test_main_accepts_multiple_core_paths_separated_by_comma(tmp_path, capsys):
    data = {
        "files": {
            ".github/hooks/scripts/guard.py": {
                "summary": {"covered_lines": 92, "num_statements": 100, "percent_covered": 92.0}
            },
            ".factory/scripts/policy.py": {
                "summary": {"covered_lines": 94, "num_statements": 100, "percent_covered": 94.0}
            },
            "scripts/setup-github.py": {
                "summary": {"covered_lines": 75, "num_statements": 100, "percent_covered": 75.0}
            },
        }
    }
    cov_file = tmp_path / "coverage.json"
    cov_file.write_text(json.dumps(data), encoding="utf-8")
    out_file = tmp_path / "out.txt"

    rc = cc.main(
        [
            "--file",
            str(cov_file),
            "--core-path",
            ".github/hooks/scripts,.factory/scripts",
            "--core-min",
            "90",
            "--default-min",
            "70",
            "--output-file",
            str(out_file),
        ]
    )
    stdout = capsys.readouterr().out

    assert rc == 0
    assert "Núcleo (.github/hooks/scripts, .factory/scripts)" in stdout
    assert "core-coverage=93.00\n" in out_file.read_text(encoding="utf-8")
