"""What an export was made from, kept in its folder: the plugin and masters read and the exporter's code. The build plan
and the app then name an export that would come out otherwise now.

See: docs/reference/pipeline.md#export-record
"""

import json
from pathlib import Path

from fo4_import.pipeline import code_identity
from fo4_import.pipeline.build_inputs import EXPORT_RECORD, stamp
from fo4_import.pipeline.code_tag import ROOT, tagged_files

#: The module an export runs; its repo imports are the exporter's code.
EXPORTER = 'fo3fnv_export.export'
#: The repo folder whose modules decide how many processes an export uses, never what it writes.
UNDECIDING = 'core/'


def exporter_code() -> dict:
    """{key: identity} of every function and class of the exporter (code_identity)."""
    files = [path.relative_to(ROOT).as_posix() for path in tagged_files(EXPORTER).values() if path.suffix == '.py']
    return code_identity.hashes(key for rel in files if not rel.startswith(UNDECIDING)
                                for key in code_identity.module_keys(rel))


def forget(folder: Path) -> None:
    """Drop the record of export `folder`, about to be written again."""
    (Path(folder) / EXPORT_RECORD).unlink(missing_ok=True)


def write(folder: Path, read: list) -> None:
    """Record that export `folder` was made now, from plugin files `read`."""
    body = {'files': {str(path): stamp(Path(path)) for path in read}, 'code': exporter_code()}
    (Path(folder) / EXPORT_RECORD).write_text(json.dumps(body, indent=1), encoding='utf-8')


def outdated(folder: Path) -> str:
    """What export `folder` was made from that has changed since: a plugin's file name or an exporter function; '' when
    nothing has, or when nothing tells (no record, or a plugin gone).
    See: docs/reference/pipeline.md#export-record
    """
    try:
        kept = json.loads((Path(folder) / EXPORT_RECORD).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    moved = next((Path(path).name for path, was in kept['files'].items() if _changed(Path(path), was)), '')
    return moved or code_identity.changed(kept['code']) or ''


def _changed(path: Path, was: list) -> bool:
    """Whether file `path` is there with other bytes than its stamp `was`."""
    now = stamp(path, was)
    return now is not None and now != was and (now[2] is None or now[2] != was[2])
