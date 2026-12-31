"""FNV idles a script or a package gives a talking machine, as the call that plays them on its look.

A talking machine (Mr. House, Yes Man, Festus, a brain tank) is an unseen
speaker on Fallout 4 with its look beside it, and the look holds the machine's
clips: PlayIdle on the speaker would show nothing.

machine_idles is imported in the functions: it reaches script_convert again
through say_topics (a cycle).

See: docs/fork/fo4_creature_audit.md#talking-machine-idles
"""

from fo4_import.spike.idle_markers import listed_idles
from script_convert.target import is_fallout4

#: The key with_machine_idle adds to a package's record: the call its OnBegin makes.
MACHINE_IDLE = 'MachineIdle'


def _call(actor: str, play) -> str:
    """The Papyrus playing machine_idles.Play `play` on `actor`'s look."""
    return f'TES4Polyfill.MachineIdle({actor}, "{play.clip}", {play.seconds:.4f})'


def play_call(ctx, call) -> 'str | None':
    """`[actor.]PlayIdle <idle>` of a talking machine's idle; None for another idle (imports: see above)."""
    from fo4_import.spike.machine_idles import idle_named
    export_dir = getattr(ctx.xref, 'export_dir', '') if is_fallout4() and ctx.xref else ''
    play = idle_named(export_dir, call.source(0, '').strip()) if export_dir else None
    return _call(ctx._resolve_objref_ref(call.ref, call.extends), play) if play else None


def with_machine_idle(packages, export_dir) -> list:
    """`packages` (PACK records), each whose idle list opens with a talking machine's idle with its MACHINE_IDLE
    call, as FNV plays a package's idles on whoever runs it (imports: see above)."""
    from fo4_import.spike.machine_idles import machine_idles, machine_play
    idles = machine_idles(export_dir)

    def marked(rec: dict) -> dict:
        """`rec`, with its call when it has one."""
        first = next((idles[fnv] for fnv in listed_idles(rec)[:1] if fnv in idles), None)
        play = machine_play(export_dir, first) if first else None
        return {**rec, MACHINE_IDLE: _call('akActor', play)} if play else rec

    return [marked(rec) for rec in packages]


def begin_idle(rec: dict, section: str) -> list:
    """The OnBegin line playing package `rec`'s talking machine idle; [] for none."""
    return [f'  {rec[MACHINE_IDLE]}'] if section == 'OnBegin' and rec.get(MACHINE_IDLE) else []
