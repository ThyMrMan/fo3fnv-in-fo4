"""FO3/FNV GetAnimAction on Fallout 4: an actor's attack, block or script-played idle.

Fallout 4 has no anim-action read, so a script that asks for one gets
TES4_AnimAction(<actor>). A script asking about attacks hears the actor's attack
events (registered again whenever its 3D loads): ANIM_ACTION_ATTACK from an
attack's start until its end event, or ATTACK_SECONDS after its last start. One
that ended before any read is still read for one pass (PASS_SECONDS).
Block and the script-played idle need no events: TES4Polyfill.AnimAction reads them.
See: docs/fork/script_markers.md#getanimaction
"""

import functools

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.stand_ins import loops_on, stand_in
from script_convert import anim_store_falloutnv as anim_store
from script_convert.anim_playing_falloutnv import sequence_seconds
from script_convert.blocks import FALLOUT4_BLOCK_MAP
from script_convert.command_rows import ACTOR, COMMAND_ROWS, Cmd
from script_convert.emit.commands import emit_row
from script_convert.lambdas_fallout4 import host_prefix
from script_convert.machine_calls import play_call
from script_convert.source import nodes as N
from script_convert.target import is_fallout4

#: FO4 graph events starting an attack: a gun's shot, a melee hit frame, a melee swing (vanilla's assaultron cloak).
ATTACK_STARTS = ('weaponFire', 'HitFrame', 'weaponSwing')
#: FO4 graph events ending one: melee's attack stop, a gun's return to ready.
ATTACK_ENDS = ('attackStop', 'AttackEnd', 'readyState')
#: Real seconds after its last start an attack ends with no end event (longest seen: 1.8, shot to ready).
ATTACK_SECONDS = '2.0'
#: GetAnimAction's ANIM_ACTION_ATTACK, the attack's other parts up to the throw's release, and its "none" (xNVSE).
ATTACK, LAST_ATTACK, NONE = 2, 6, -1
#: The command, lower case.
COMMAND = 'getanimaction'
#: The read of a block and of an idle a script plays.
STATE_READ = 'TES4Polyfill.AnimAction'
#: The name the shared animation record keeps a script-played idle under (TES4Polyfill.AnimAction reads it).
IDLE_GROUP = 'PlayIdle'
#: The read the call converts to.
READ = 'TES4_AnimAction'
#: PlayIdle of a looping_idles one.
LOOP_IDLE = Cmd('TES4Polyfill.PlayLoopIdle({ref}, {p0})', ACTOR, types={0: 'Idle'})
#: Real seconds an ended attack stays readable after its first read: the rest of that pass, never the next poll.
PASS_SECONDS = '0.1'


def anim_action(ctx, call):
    """`[actor.]GetAnimAction` on Fallout 4: TES4_AnimAction(<actor>), on its host in a user function; declines
    elsewhere (the row's inert 0)."""
    if not is_fallout4():
        return None
    ctx.sc.uses_anim_action = True
    return f'{host_prefix(ctx)}{READ}({ctx._resolve_objref_ref(call.ref, call.extends)})'


@functools.cache
def looping_idles(export_dir: str) -> frozenset:
    """EditorIDs (lower case) of `export_dir`'s idles a stand-in creature loops.
    See: docs/fork/fo4_idles.md#creatures
    """
    return frozenset(rec.get('EditorID', '').lower() for rec in export_records(export_dir, 'IDLE')
                     if (actor := stand_in(rec)) and loops_on(rec, actor.events))


def play_idle(ctx, call):
    """`[actor.]PlayIdle <idle>`: a talking machine's idle on its look; of a looping_idles one, a play its actor's next
    package ends; in a plugin whose scripts ask for ANIM_ACTION_FORCE_SCRIPT_ANIM, the play, and its clip's length on
    the shared record; declines elsewhere (the plain row)."""
    if machine := play_call(ctx, call):
        return machine
    if not is_fallout4() or not ctx.xref:
        return None
    if call.source(0, '').strip().lower() in looping_idles(str(getattr(ctx.xref, 'export_dir', '') or '')):
        return emit_row(ctx, LOOP_IDLE, call.ref, call.raw_name, call.src, call.extends)
    if not anim_store.SHARED.get('idles'):
        return None
    model = ctx.xref.record_model.get(ctx.xref.edid_to_formid.get(call.source(0, '').strip().lower(), ''), '')
    length = max(sequence_seconds(getattr(ctx.xref, "export_dir", ""), model).values(), default=0.0)
    play = emit_row(ctx, COMMAND_ROWS[call.name], call.ref, call.raw_name, call.src, call.extends)
    if not length:
        return play
    actor = ctx._resolve_objref_ref(call.ref, call.extends)
    return f'{play}\n  TES4Polyfill.AnimPlayed({actor}, "{IDLE_GROUP}", {length:.4f})'


def _asks(node) -> 'int | None':
    """The action comparison `node` tests the command for by == or !=, else None."""
    if node.op in ('==', '!=') and node.left.called == COMMAND and isinstance(node.right, N.Literal):
        return int(float(node.right.text)) if node.right.text.replace('.', '').isdigit() else None
    return None


def reads(tree) -> tuple:
    """(whether script `tree` asks about attacks, whether it asks about another action); a range or a stored read
    asks about both."""
    bodies = [tree.preamble, tree.body, *(block.body for block in tree.blocks)] if tree else []
    exprs = [e for body in bodies for e in N.walk_exprs_in(body)]
    asked = [a for a in (_asks(e) for e in exprs if isinstance(e, N.BinOp)) if a is not None]
    other = sum(e.called == COMMAND for e in exprs) > len(asked)
    return (other or any(ATTACK <= a <= LAST_ATTACK for a in asked),
            other or any(not ATTACK <= a <= LAST_ATTACK for a in asked))


def _any_of(names: tuple) -> str:
    """A test that the event is one of `names`."""
    return ' || '.join(f'asEventName == "{name}"' for name in names)


def listen(conv, tree, merged: dict, order: list) -> list:
    """TES4_AnimAction for a script `tree` that reads GetAnimAction, [] for any other; one asking about attacks also
    gets its declarations here and its OnAnimationEvent lines in `merged` (beside an OnFire body's)."""
    if not conv.sc.uses_anim_action:
        return []
    attacks, others = reads(tree)
    if not attacks:
        return [f'Int Function {READ}(ObjectReference akRef)', f'  Return {STATE_READ}(akRef)', 'EndFunction', '']
    header = FALLOUT4_BLOCK_MAP['onfire']
    if header not in merged:
        merged[header] = []
        order.append(header)
    merged[header] += ['  If akSource == TES4_AnimSource',
                       f'    If {_any_of(ATTACK_ENDS)}',
                       '      TES4_AnimEnded = True',
                       f'    ElseIf {_any_of(ATTACK_STARTS)}',
                       f'      TES4_AnimAct = {ATTACK}',
                       '      TES4_AnimStartedAt = Utility.GetCurrentRealTime()',
                       '      TES4_AnimEnded = False',
                       '      TES4_AnimSeenAt = 0.0',
                       '    EndIf',
                       '  EndIf']
    registers = [f'      RegisterForAnimationEvent(akRef, "{name}")' for name in ATTACK_STARTS + ATTACK_ENDS]
    return ['ObjectReference TES4_AnimSource', 'Bool TES4_AnimLoaded', f'Int TES4_AnimAct = {NONE}',
            'Bool TES4_AnimEnded', 'Float TES4_AnimSeenAt', 'Float TES4_AnimStartedAt', '',
            f'Int Function {READ}(ObjectReference akRef)',
            '  {FNV GetAnimAction on akRef: 2 (attack) from its attack events, held until read; else what it does besides.}',
            '  Bool loaded = akRef && akRef.Is3DLoaded()',
            '  If akRef != TES4_AnimSource || loaded != TES4_AnimLoaded',
            '    TES4_AnimSource = akRef',
            '    TES4_AnimLoaded = loaded',
            f'    TES4_AnimAct = {NONE}',
            '    If loaded',
            *registers,
            '    EndIf',
            '  EndIf',
            '  Float now = Utility.GetCurrentRealTime()',
            f'  If TES4_AnimAct == {ATTACK} && !TES4_AnimEnded && (now - TES4_AnimStartedAt >= {ATTACK_SECONDS} '
            '|| now < TES4_AnimStartedAt)',
            '    TES4_AnimEnded = True',
            '  EndIf',
            f'  If TES4_AnimEnded && TES4_AnimSeenAt > 0.0 && (now - TES4_AnimSeenAt >= {PASS_SECONDS} || now < TES4_AnimSeenAt)',
            f'    TES4_AnimAct = {NONE}',
            '    TES4_AnimEnded = False',
            '    TES4_AnimSeenAt = 0.0',
            '  ElseIf TES4_AnimEnded && TES4_AnimSeenAt == 0.0',
            '    TES4_AnimSeenAt = now',
            '  EndIf',
            *([f'  If TES4_AnimAct == {NONE}', f'    Return {STATE_READ}(akRef)', '  EndIf'] if others else []),
            '  Return TES4_AnimAct',
            'EndFunction', '']
