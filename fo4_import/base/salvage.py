"""Scripts that fail to compile over single statements, compiled without those statements.

A mod's script can name a record the mod lost, or call a command on something
that has no such command. Its game skips that line; Papyrus refuses the whole
file. Here each statement FO4's compiler reports becomes a comment, a branch's
test becomes False, and the script compiles again. A fault in anything else
(a declaration, a Return, an assignment inside a loop) leaves the script failed.

See: docs/fork/fo4_script_compile.md#dropped-statements
"""

import re
from pathlib import Path

#: Compiles of one script at most: an error can hide others.
ROUNDS = 6
#: How a dropped line's comment starts.
MARK = ';DROPPED: '
#: One FO4 compiler error: the script, its line, the message.
ERROR = re.compile(r'[\\/](\w+)\.psc\((\d+),\d+\): (.+)')
#: A line opening and closing a function or event, and a loop.
OPENS = re.compile(r'^\s*(?:[\w\[\]]+\s+)?(?:Function|Event)\s+\w', re.I)
CLOSES = re.compile(r'^\s*End(?:Function|Event)\b', re.I)
LOOP, LOOP_END = re.compile(r'^\s*While\b', re.I), re.compile(r'^\s*EndWhile\b', re.I)
#: A branch or loop, whose test goes; a local declaration, whose value goes; an assignment; a line that must stay.
BRANCH = re.compile(r'^(\s*(?:If|ElseIf|While)\b)', re.I)
LOCAL = re.compile(r'^(\s*[\w\[\]:]+\s+\w+)\s*=(?!=)')
ASSIGNS = re.compile(r'^\s*[\w.\[\]]+\s*[-+*/%]?=(?!=)')
STAYS = re.compile(r'^\s*(?:Return|Else|EndIf|EndWhile)\b|^\s*(?:;|$)|\\\s*$', re.I)


def places(lines: list) -> list:
    """Per source line: None outside a function or event, else how many loops it is in."""
    out, depth = [], None
    for line in lines:
        if CLOSES.match(line):
            depth = None
        elif depth is not None and LOOP_END.match(line):
            depth -= 1
        out.append(depth)
        if OPENS.match(line) and depth is None:
            depth = 0
        elif depth is not None and LOOP.match(line):
            depth += 1
    return out


def _dropped(line: str, loops: 'int | None') -> 'str | None':
    """`line` with its statement gone, None when it cannot go."""
    if loops is None or STAYS.search(line):
        return None
    branch, local = BRANCH.match(line), LOCAL.match(line)
    if branch:
        return f'{branch[1]} False  {MARK}{line.strip()}'
    if loops and ASSIGNS.match(line) or loops and local:
        return None
    return f'{local[1]}  {MARK}{line.strip()}' if local else f'{MARK}{line.strip()}'


def without(text: str, numbers: set) -> 'tuple | None':
    """(`text` without the statements on lines `numbers` (from 1), those statements); None when one cannot go."""
    lines, gone = text.splitlines(), []
    where = places(lines)
    for n in sorted(numbers):
        new = _dropped(lines[n - 1], where[n - 1]) if 0 < n <= len(lines) else None
        if new is None:
            return None
        gone.append(lines[n - 1].strip())
        lines[n - 1] = new
    return '\n'.join(lines) + '\n', gone


def compile_without(files: list, folder: Path, out_dir: Path, imports: str, compile_folder) -> dict:
    """{lower-case name: [its dropped statements]} of those of `files` (.psc paths) that compile into `out_dir`
    without the statements their errors name; `folder` then holds those scripts' changed copies. `compile_folder`
    is papyrus.compile_folder."""
    folder.mkdir(parents=True, exist_ok=True)
    work = {p.stem.lower(): [folder / p.name, p.read_text(encoding='utf-8', errors='replace'), []] for p in files}
    done = {}
    for _ in range(ROUNDS if work else 0):
        for path, text, _gone in work.values():
            path.write_text(text, encoding='utf-8')
        faults = {}
        for name, line, _message in ERROR.findall(_compile([w[0] for w in work.values()], out_dir, imports, compile_folder)):
            faults.setdefault(name.lower(), set()).add(int(line))
        for name, row in list(work.items()):
            if (out_dir / f'{row[0].stem}.pex').is_file():
                done[name] = row[2]
                if not row[2]:
                    row[0].unlink()
                del work[name]
                continue
            cut = without(row[1], faults[name]) if name in faults else None
            if cut is None:
                row[0].unlink()
                del work[name]
            else:
                row[1], row[2] = cut[0], row[2] + cut[1]
    for row in work.values():
        row[0].unlink()
    return {name: gone for name, gone in done.items() if gone}


def _compile(paths: list, out_dir: Path, imports: str, compile_folder) -> str:
    """`compile_folder`'s output for `paths` (of one folder) alone, their folder imported first."""
    if not paths:
        return ''
    folder = paths[0].parent
    batch = folder / '_batch'
    batch.mkdir(exist_ok=True)
    for path in paths:
        (batch / path.name).write_bytes(path.read_bytes())
    try:
        return compile_folder(batch, out_dir, f'{batch};{folder};{imports}')
    finally:
        for path in batch.iterdir():
            path.unlink()
        batch.rmdir()
