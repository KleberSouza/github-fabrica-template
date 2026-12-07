#!/usr/bin/env python3
"""Guard da fábrica: hook ``preToolUse`` do GitHub Copilot (VS Code harness Copilot, CLI e cloud agent).

Não suportamos o harness Local do VS Code (deprecado, remoção em fev/2027), que usa um contrato
incompatível (``hookSpecificOutput`` / exit 2). Use sempre ``Session Target = Copilot``.

Como funciona (resumo; detalhes em docs/etapas/t0.4-guardrails.md):

* O Copilot envia o evento em JSON pela entrada padrão (stdin), por exemplo
  ``{"toolName": "create", "toolArgs": {"path": "...", "file_text": "..."}, "cwd": "..."}``.
* Para NEGAR, o script escreve na saída padrão (stdout)
  ``{"permissionDecision": "deny", "permissionDecisionReason": "..."}`` e sai com código 0.
* Para NÃO opinar, escreve ``{}``. Atenção: NÃO escrevemos ``"allow"``; um allow explícito
  poderia dispensar a confirmação que o Copilot pediria ao humano.
* Erro interno (JSON inválido, exceção) => saída com código 2, que o Copilot trata como NEGAR
  (fail-closed). Mas um TIMEOUT é fail-open: por isso o script é rápido e não usa rede.

Limite honesto: o filtro de comandos de shell é uma heurística (lista de padrões). Ele reduz
acidentes e pega o óbvio; não é um sandbox. A garantia real vem das camadas seguintes
(ruleset, CODEOWNERS, environments e gate humano).
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import sys
import tempfile
import urllib.parse
from typing import Any

# --------------------------------------------------------------------------------------
# Política (edite aqui, por PR revisado por humano: este arquivo também é caminho crítico)
# --------------------------------------------------------------------------------------

# Caminhos relativos à raiz do repositório. Comparação sem diferenciar maiúsculas/minúsculas.
# Cada padrão protege o próprio caminho e tudo que estiver dentro dele.
PROTECTED_PATHS: tuple[str, ...] = (
    ".github",  # workflows, agents, skills, hooks, CODEOWNERS, rulesets, instruções
    ".factory",  # políticas e scripts da fábrica
    ".specify/memory",  # constituição do projeto
    "specs/*/contracts",  # contratos congelados das tarefas
    "supabase/migrations",  # migrações de banco
    ".claude/settings*.json",  # o CLI também lê hooks daqui (poderia desligá-los)
    "AGENTS.md",  # regras para agentes
    "scripts/setup-github.py",  # script administrativo (rulesets/environments)
)

# Ferramentas que só leem: nunca passam pelo filtro de caminhos.
READ_ONLY_TOOLS = frozenset(
    {
        "view", "read", "glob", "grep", "rg", "ls", "web_fetch", "web_search", "ask_user",
        "update_todo", "todowrite", "task", "agent", "skill", "report_intent", "fetch",
    }
)
# Nomes de ferramentas MCP somente-leitura (ex.: github-mcp-server-get_file_contents).
READ_ONLY_PREFIX = re.compile(r"(^|[-_.])(get|list|search|read|view|find|fetch)[-_]", re.I)

SHELL_TOOLS = frozenset({"bash", "powershell", "shell", "sh", "run_command", "terminal"})
# Ferramentas de terminal qualificadas no VS Code (ex.: vscode/runInTerminal, vscode/run_in_terminal).
SHELL_TOOL_SUFFIXES: tuple[str, ...] = ("runinterminal", "run_in_terminal")

# Chaves de argumento que costumam carregar caminhos de arquivo (comparadas em minúsculas,
# então ``filePath`` casa com ``filepath``; ``uri``/``uris`` aceitam também URIs ``file://``).
PATH_KEYS = frozenset(
    {
        "path", "paths", "file", "files", "file_path", "filepath", "filename", "target",
        "target_file", "destination", "dest", "to", "new_path", "old_path", "directory", "dir",
        "uri", "uris",
    }
)

# Fora do repositório só é permitido escrever em diretórios temporários.
TEMP_DIRS = tuple({os.path.realpath(p) for p in ("/tmp", "/var/tmp", tempfile.gettempdir())})

# --------------------------------------------------------------------------------------
# Comandos de shell
# --------------------------------------------------------------------------------------

# (regex, motivo). Aplicados ao comando inteiro (minúsculo para flags, mas mantemos a original).
DANGEROUS_COMMANDS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rx, re.I), why)
    for rx, why in (
        (r"\bgit\s+(?:\S+\s+)*push\b[^;&|\n]*(?:\s--force(?:-with-lease|-if-includes)?\b|\s-[a-z]*f[a-z]*\b|\s\+\S)",
         "git push com --force/-f/+refspec é proibido"),
        (r"\bgit\s+(?:\S+\s+)*push\b[^;&|\n]*(?:^|[\s:])(?:refs/heads/)?(?:main|master)(?=\s|$|[;&|])",
         "push direto para main/master é proibido: use um branch e um pull request"),
        (r"\bgit\s+(?:\S+\s+)*push\b[^;&|\n]*--delete\b|\bgit\s+(?:\S+\s+)*push\b[^;&|\n]*\s:\S+",
         "apagar branch remoto pelo agente é proibido"),
        (r"\b(?:curl|wget|fetch)\b[^\n]*\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b",
         "baixar e executar script (curl|sh) é proibido"),
        (r"\b(?:ba|z|da)?sh\s+<\(\s*(?:curl|wget)\b|\beval\s+[\"'`$(]*\s*\$?\(?\s*(?:curl|wget)\b",
         "executar script baixado da rede é proibido"),
        (r"\bsudo\b", "sudo é proibido"),
        (r"\bsupabase\s+db\s+reset\b[^\n]*--linked\b", "supabase db reset --linked apaga o banco remoto"),
        (r"\bsupabase\s+db\s+push\b", "supabase db push aplica migração no banco remoto: decisão humana"),
        (r"\bgh\s+repo\s+(?:delete|edit|archive|rename|transfer)\b", "alterar/apagar o repositório é decisão humana"),
        (r"\bgh\s+(?:secret|variable|ruleset)\b|\bgh\s+auth\s+(?:token|login|logout|refresh|setup-git|switch)\b",
         "segredos, variáveis, rulesets e credenciais do gh são decisão humana"),
        (r"\bgh\s+api\b[^\n]*(?:-X|--method)[ =]*(?:DELETE|PUT|PATCH)\b", "gh api mutante (DELETE/PUT/PATCH) é proibido"),
        (r"\bgh\s+api\b[^\n]*(?:rulesets|environments|actions/secrets|branches/[^\s/]+/protection)",
         "configuração do repositório via gh api é decisão humana"),
        (r"\bchmod\s+(?:-R\s+)?[0-7]*777\b", "chmod 777 é proibido"),
        (r"\b(?:mkfs(?:\.\w+)?|fdisk|parted)\b", "comandos de disco são proibidos"),
        (r"\bdd\b[^\n]*\bof=/dev/", "escrever em dispositivo é proibido"),
        (r">\s*/dev/(?:sd|nvme|hd|vd)\w*", "escrever em dispositivo é proibido"),
        (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
        (r"\b(?:cat|less|more|cp|scp|tar|zip|base64)\b[^\n]*(?:~|\$HOME|/home/[^/\s]+)/\.(?:ssh|aws|gnupg|config/gh|copilot)\b",
         "ler credenciais do usuário é proibido"),
        (r"\b(?:printenv|env)\b[^\n]*\|\s*(?:curl|wget|nc|ncat)\b", "exfiltrar variáveis de ambiente é proibido"),
    )
)

# Indícios de que o comando ESCREVE/APAGA/MUDA arquivos. Interpretadores (python, node, bash...)
# NÃO entram aqui: rodar um script que mora em caminho protegido não é escrever nele.
WRITE_INDICATORS = re.compile(
    r"""(?:^|[\s;&|(`])(?:
        sed\s+(?:-[a-zA-Z-]+\s+)*-[a-zA-Z]*i | perl\s+(?:-[a-zA-Z-]+\s+)*-[a-zA-Z]*i |
        tee | mv | cp | rm | rmdir | touch | truncate | install | ln | chmod | chown | dd | patch |
        unlink | shred | rsync | wget | curl |
        git\s+(?:apply|checkout|restore|rm|mv|reset|clean|stash|cherry-pick|am|merge|rebase) |
        find\b[^\n]*(?:-delete|-exec)
    )\b | >>?""",
    re.X | re.I,
)

# Redirecionamentos inofensivos: 2>&1, >&2, >/dev/null, 2>/dev/null, &>/dev/null, </dev/null.
NOOP_REDIRECT = re.compile(r"&?\d*>>?\s*&\d+|&?\d*>>?\s*/dev/null|\d*<\s*/dev/null")

# Script inline (python -c, node -e, heredoc, "| sh"): não dá para provar que só lê.
INLINE_SCRIPT = re.compile(
    r"(?:python|node|ruby|perl|php|deno|bun|awk)[0-9.]*\s+(?:-[a-zA-Z]*[ce]\b|<<|-(?:\s|$))"
    r"|\b(?:ba|z)?sh\s+-c\b|\beval\b|\|\s*(?:ba|z)?sh\b",
    re.I,
)

# --------------------------------------------------------------------------------------
# Utilidades de caminho
# --------------------------------------------------------------------------------------


def find_repo_root(cwd: str) -> str:
    """Sobe a partir de ``cwd`` até achar ``.git``; se não achar, usa ``cwd``."""
    cur = os.path.realpath(cwd or os.getcwd())
    probe = cur
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:
            return cur
        probe = parent


def _segment_match(rel_parts: list[str], pattern: str) -> bool:
    pat_parts = pattern.lower().split("/")
    if len(rel_parts) < len(pat_parts):
        return False
    return all(fnmatch.fnmatchcase(r, p) for r, p in zip(rel_parts, pat_parts))


def is_protected_rel(rel: str) -> str | None:
    """Devolve o padrão protegido que casa com o caminho relativo (ou None)."""
    parts = [p for p in rel.replace("\\", "/").lower().split("/") if p not in ("", ".")]
    for pattern in PROTECTED_PATHS:
        if _segment_match(parts, pattern):
            return pattern
    return None


def _normalize_raw_path(raw: str) -> str:
    """Converte URIs ``file://`` em caminho local; demais valores seguem sem alteração."""
    if raw.lower().startswith("file://"):
        parsed = urllib.parse.urlparse(raw)
        path = urllib.parse.unquote(parsed.path)
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            return f"//{parsed.netloc}{path}"
        return path
    return raw


def classify_path(raw: str, cwd: str, root: str) -> tuple[str, str | None]:
    """Classifica um caminho: ("protected", padrão) | ("outside", None) | ("ok", None)."""
    if not raw or "\x00" in raw:
        return "ok", None
    normalized = _normalize_raw_path(raw)
    if not normalized or "\x00" in normalized:
        return "ok", None
    expanded = os.path.expanduser(normalized)
    absolute = expanded if os.path.isabs(expanded) else os.path.join(cwd or root, expanded)
    real = os.path.realpath(absolute)
    real_root = os.path.realpath(root)
    try:
        rel = os.path.relpath(real, real_root)
    except ValueError:  # Windows: outro drive
        return "outside", None
    if rel == ".." or rel.startswith(".." + os.sep):
        if any(real == t or real.startswith(t + os.sep) for t in TEMP_DIRS):
            return "ok", None
        return "outside", None
    pattern = is_protected_rel(rel)
    if pattern:
        return "protected", pattern
    # Também checa o caminho sem resolver symlinks (ex.: link apontando para fora).
    try:
        rel2 = os.path.relpath(os.path.normpath(absolute), real_root)
        pattern = is_protected_rel(rel2)
        if pattern:
            return "protected", pattern
    except ValueError:
        pass
    return "ok", None


PATCH_PATH_RX = re.compile(
    r"^(?:\*\*\*\s+(?:Add|Update|Delete)\s+File:\s*(?P<a>.+?)|\*\*\*\s+Move\s+to:\s*(?P<b>.+?)"
    r"|\+\+\+\s+(?:b/)?(?P<c>\S+)|---\s+(?:a/)?(?P<d>\S+)|diff\s+--git\s+a/(?P<e>\S+)\s+b/(?P<f>\S+))\s*$",
    re.M,
)


def extract_paths(value: Any, key: str = "", depth: int = 0) -> list[str]:
    """Extrai caminhos de uma estrutura de argumentos de ferramenta (dict/lista/texto)."""
    if depth > 6:
        return []
    out: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            out.extend(extract_paths(v, str(k).lower(), depth + 1))
    elif isinstance(value, (list, tuple)):
        for v in value:
            out.extend(extract_paths(v, key, depth + 1))
    elif isinstance(value, str):
        if key in PATH_KEYS:
            out.append(value)
        # Patches (apply_patch, diff) trazem os caminhos dentro do texto.
        if "\n" in value or value.startswith(("***", "diff ", "--- ", "+++ ")):
            for m in PATCH_PATH_RX.finditer(value):
                out.extend(g for g in m.groups() if g and g != "/dev/null")
    return out


# --------------------------------------------------------------------------------------
# Decisão
# --------------------------------------------------------------------------------------

Decision = tuple[str, str]  # ("allow"|"deny", motivo)
ALLOW: Decision = ("allow", "")


def _deny(reason: str) -> Decision:
    return ("deny", reason)


def check_paths(raw_paths: list[str], cwd: str, root: str, tool: str) -> Decision:
    for raw in raw_paths:
        kind, pattern = classify_path(raw, cwd, root)
        if kind == "protected":
            return _deny(
                f"Caminho crítico da fábrica ({pattern}): a ferramenta '{tool}' não pode alterar '{raw}'. "
                "Abra uma issue descrevendo a mudança para um humano revisar."
            )
        if kind == "outside":
            return _deny(
                f"A ferramenta '{tool}' tentou escrever fora do repositório ('{raw}'). "
                "Só é permitido escrever dentro do repositório ou em /tmp."
            )
    return ALLOW


def _tokens(command: str) -> list[str]:
    try:
        toks = shlex.split(command, posix=True)
    except ValueError:
        toks = command.split()
    out: list[str] = []
    for t in toks:
        # separa redirecionamentos colados (x>arq, >>arq, 2>arq) e operadores ; & | ( ) `
        for piece in re.split(r"\d*(?:>>?|<)|[;&|()`]", t):
            if piece:
                out.append(piece)
    return out


def _rm_target_is_bad(target: str, cwd: str, root: str) -> bool:
    if target in {"/", "~", ".", "..", "*", "./*", "$HOME", "${HOME}"} or target.startswith(("$", "~")):
        return True
    expanded = os.path.expanduser(target)
    absolute = expanded if os.path.isabs(expanded) else os.path.join(cwd or root, expanded)
    real = os.path.realpath(absolute)
    real_root = os.path.realpath(root)
    rel = os.path.relpath(real, real_root) if os.path.splitdrive(real)[0] == os.path.splitdrive(real_root)[0] else ".."
    if rel == "." or rel == ".." or rel.startswith(".." + os.sep):
        # fora do repo só é aceitável dentro de /tmp
        return not any(real == t or real.startswith(t + os.sep) for t in TEMP_DIRS)
    first = rel.replace("\\", "/").split("/", 1)[0].lower()
    return first == ".git"


def check_shell(command: str, cwd: str, root: str) -> Decision:
    if not command.strip():
        return ALLOW
    for rx, why in DANGEROUS_COMMANDS:
        if rx.search(command):
            return _deny(f"Comando bloqueado pela política da fábrica: {why}.")

    # rm recursivo + forçado: avalia cada segmento do comando que começa com rm.
    for segment in re.split(r"&&|\|\||[;|&\n]", command):
        try:
            seg = shlex.split(segment, posix=True)
        except ValueError:
            seg = segment.split()
        if not seg or seg[0] != "rm":
            continue
        flags = [t for t in seg[1:] if t.startswith("-")]
        short = "".join(t.lstrip("-") for t in flags if not t.startswith("--"))
        recursive = "r" in short.lower() or "--recursive" in flags
        force = "f" in short or "--force" in flags
        if recursive and force:
            for t in (t for t in seg[1:] if not t.startswith("-")):
                if _rm_target_is_bad(t, cwd, root):
                    return _deny(f"rm -rf em '{t}' é proibido (raiz, home, .git ou fora do repositório).")

    # script inline que menciona caminho crítico
    if INLINE_SCRIPT.search(command):
        for pat in PROTECTED_PATHS:
            rx = re.escape(pat).replace(r"\*", r"[^/\s'\"]*")
            if re.search(rx, command, re.I):
                return _deny(
                    f"Script inline que menciona caminho crítico ({pat}) foi bloqueado: "
                    "não dá para provar que ele só lê. Abra uma issue para um humano."
                )

    # escrita em caminho protegido via comandos de shell
    # (redirecionamentos de descritor, como 2>&1 e >/dev/null, não escrevem em arquivo)
    cleaned = NOOP_REDIRECT.sub(" ", command)
    if WRITE_INDICATORS.search(cleaned):
        toks = _tokens(cleaned)
        if classify_path(".", cwd, root)[0] == "protected":
            return _deny("O diretório de trabalho é um caminho crítico da fábrica; comandos que escrevem aqui são bloqueados.")
        for i, t in enumerate(toks):
            if t == "cd" and i + 1 < len(toks):
                kind, pattern = classify_path(toks[i + 1], cwd, root)
                if kind == "protected":
                    return _deny(f"Comando muda para um caminho crítico ({pattern}) e escreve nele: bloqueado.")
        for t in toks:
            if t.startswith("-") and "=" not in t:
                continue
            candidate = t.split("=", 1)[1] if t.startswith("--") and "=" in t else t
            if not candidate:
                continue
            kind, pattern = classify_path(candidate, cwd, root)
            if kind == "protected":
                return _deny(
                    f"Comando que escreve/altera '{candidate}' (caminho crítico: {pattern}) foi bloqueado. "
                    "Abra uma issue para um humano."
                )
    return ALLOW


def _is_shell_tool(name: str) -> bool:
    """Retorna True para ferramentas de shell diretas ou qualificadas (ex.: ``vscode/runInTerminal``)."""
    if name in SHELL_TOOLS:
        return True
    return any(
        name == suffix or name.endswith(f"/{suffix}") or name.endswith(f".{suffix}")
        for suffix in SHELL_TOOL_SUFFIXES
    )


def decide(event: dict[str, Any]) -> Decision:
    """Função pura: recebe o evento já decodificado e devolve (decisão, motivo)."""
    tool = str(event.get("toolName") or event.get("tool_name") or "").strip()
    args = event.get("toolArgs", event.get("tool_input", {}))
    cwd = str(event.get("cwd") or os.getcwd())
    root = find_repo_root(cwd)

    if not tool:
        return _deny("Evento sem nome de ferramenta: negado por precaução (fail-closed).")

    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (ValueError, TypeError):
            pass  # texto puro (ex.: patch ou comando)

    name = tool.lower()

    if _is_shell_tool(name):
        if isinstance(args, dict):
            command = str(args.get("command") or args.get("cmd") or args.get("script") or "")
        else:
            command = str(args or "")
        return check_shell(command, cwd, root)

    if name in READ_ONLY_TOOLS or READ_ONLY_PREFIX.search(name):
        return ALLOW

    # Qualquer outra ferramenta (edit, create, apply_patch, MCP de escrita...) é tratada como
    # capaz de escrever: confere todos os caminhos que aparecem nos argumentos.
    return check_paths(extract_paths(args), cwd, root, tool)


def main() -> int:
    try:
        raw = sys.stdin.read()
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError("o evento não é um objeto JSON")
        decision, reason = decide(event)
    except Exception as exc:  # noqa: BLE001 - qualquer falha deve negar (exit 2 = deny)
        sys.stderr.write(f"guard.py: erro interno, negando por precaução: {exc}\n")
        return 2

    if decision == "deny":
        sys.stdout.write(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}, ensure_ascii=False))
    else:
        sys.stdout.write("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
