"""Names for records that repeat an older record's EditorID."""


def parted_names(names: dict) -> dict:
    """{FormID: a name of its own} for each of `names` ({FormID: EditorID}) that repeats an older record's, the
    lowest FormID being the oldest.
    See: docs/commentary/script_convert.md#shared-quest-names
    """
    owners, out = {}, {}
    for fid in sorted(names):
        if owners.setdefault(names[fid].lower(), fid) != fid:
            out[fid] = f'{names[fid]}_{fid[2:]}'
    return out
