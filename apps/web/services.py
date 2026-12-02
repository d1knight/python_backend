"""Рендер контента и запуск проверки кода для веб-интерфейса."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if os.name == "posix":
    import resource
    import signal

import markdown
from django.conf import settings
from django.utils.safestring import mark_safe

_MD_EXTENSIONS = ["fenced_code", "codehilite", "tables", "sane_lists", "nl2br"]
_MD_CONFIG = {"codehilite": {"guess_lang": False, "css_class": "codehilite"}}


def render_markdown(text: str):
    """Markdown -> HTML с подсветкой кода (Pygments). Контент пишут только админы."""
    html = markdown.markdown(text or "", extensions=_MD_EXTENSIONS, extension_configs=_MD_CONFIG)
    return mark_safe(html)


def highlight_python(code: str):
    return render_markdown(f"```python\n{code}\n```")


MAX_OUTPUT = 4000
TIMEOUT_SECONDS = 10  # задачи модуля 3 импортируют aiogram (~1,5 с)

# Запускающий скрипт. Проверочный файл может состоять из нескольких блоков, разделённых
# строкой `#---`. Для каждого блока код ученика выполняется заново; строки вида
# `# stdin: текст` задают, что вернёт input(). В тестах доступны переменные ученика
# и `output` — всё, что он напечатал. Так нельзя «вписать ответ вручную».
_HARNESS = """
import contextlib, io, linecache, re, sys, traceback

# -I игнорирует PYTHONIOENCODING: без этого на Windows вывод уходит в cp1251.
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

def _load(name):
    with open(name, encoding="utf-8") as f:
        text = f.read()
    linecache.cache[name] = (len(text), None, text.splitlines(True), name)
    return text

_code = _load("solution.py")
_blocks = re.split(r"(?m)^#---.*$", _load("checks.py"))
for _i, _block in enumerate(_blocks, 1):
    if not _block.strip() and _i > 1:
        continue
    _lines = re.findall(r"(?m)^# stdin: ?(.*)$", _block)
    sys.stdin = io.StringIO("".join(l + "\\n" for l in _lines))
    _ns = {"__name__": "__main__"}
    _buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(_buf):
            exec(compile(_code, "solution.py", "exec"), _ns)
    except BaseException:
        sys.stdout.write(_buf.getvalue())
        print("--- case %d (stdin: %r) ---" % (_i, _lines), file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
    _ns["output"] = _buf.getvalue()
    try:
        exec(compile(_block, "checks.py", "exec"), _ns)
    except BaseException:
        print("--- case %d (stdin: %r) ---" % (_i, _lines), file=sys.stderr)
        print("output was: %r" % _ns["output"], file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
"""


def _posix_limits(mem_mb: int):
    """Ограничить CPU, память, размер файлов и дескрипторы дочернего процесса на Linux."""

    def _apply():
        limits = [
            (resource.RLIMIT_CPU, (TIMEOUT_SECONDS, TIMEOUT_SECONDS + 1)),
            (resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024)),
            (resource.RLIMIT_NOFILE, (64, 64)),
        ]
        if mem_mb > 0:
            mem_bytes = mem_mb * 1024 * 1024
            limits.append((resource.RLIMIT_AS, (mem_bytes, mem_bytes)))
        for res, pair in limits:
            try:
                resource.setrlimit(res, pair)
            except (ValueError, OSError):
                pass

    return _apply


def run_exercise(code: str, test_code: str, force: bool = False) -> dict:
    """Запустить код ученика, затем проверочные assert-ы, в отдельном процессе.

    В `test_code` доступны переменные из кода ученика и строка `output` (его print).
    На Linux дополнительно выставляются POSIX rlimits, урезанное окружение и убийство
    всей группы процессов по таймауту (в дополнение к лимитам systemd).
    """
    if not force and not getattr(settings, "CODE_EXEC_ENABLED", False):
        return {"ok": False, "disabled": True, "output": ""}
    clean_env = {
        "PYTHONIOENCODING": "utf-8",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": "",
        "TMPDIR": "",
    }
    if os.environ.get("SYSTEMROOT"):
        clean_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "solution.py").write_text(code, encoding="utf-8")
        (root / "checks.py").write_text(test_code, encoding="utf-8")
        (root / "harness.py").write_text(_HARNESS, encoding="utf-8")
        clean_env["HOME"] = tmp
        clean_env["TMPDIR"] = tmp
        mem_mb = getattr(settings, "CODE_EXEC_MEM_MB", 512)
        proc = subprocess.Popen(
            [sys.executable, "-I", "harness.py"],
            cwd=tmp,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=clean_env,
            start_new_session=True,
            preexec_fn=_posix_limits(mem_mb) if os.name == "posix" else None,
        )
        try:
            stdout, stderr = proc.communicate(input="", timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                proc.kill()
            proc.communicate()
            return {"ok": False, "timeout": True, "output": ""}
    output = (stdout + stderr)[-MAX_OUTPUT:]
    return {"ok": proc.returncode == 0, "output": output}
