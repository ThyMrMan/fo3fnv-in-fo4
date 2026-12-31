"""Per-script conversion state.

`ScriptConverter` carried ~34 mutable fields re-initialised by a `_reset()`
method the constructor also called.  That is a per-script object written as
mutable attributes on a long-lived one: nothing said which fields belonged to
the script and which to the run, and a field that failed to reset leaked into
the next script (a `True` left in `_suppressed_fall_damage` appended a
RestoreFallDamage to an unrelated script's teardown).

`ScriptContext` is that state, declared once.  A new script gets a NEW
instance, so there is no reset to forget.
"""

from dataclasses import dataclass, field


@dataclass
class ScriptContext:
    """Everything the converter knows about the ONE script it is converting."""

    #: EditorID of the script being converted.
    edid: str = ''

    # --- Symbols -----------------------------------------------------------
    #: Papyrus property name -> Papyrus type, the script's property table.
    property_refs: dict = field(default_factory=dict)
    #: Properties a GetIsID names: they stay typed as the base record, never as its script.
    base_operands: set = field(default_factory=set)
    #: Lowercased local variable names, for expression disambiguation.
    local_vars: set = field(default_factory=set)
    #: Lowercased variable name -> Papyrus type.
    var_types: dict = field(default_factory=dict)
    #: Original lowercased name -> Papyrus-safe name, where they differ.
    var_renames: dict = field(default_factory=dict)
    #: OBSE `array_var` declarations; a read of one is inert.
    obse_arrays: set = field(default_factory=set)
    #: Lowercased OBSE user-function parameter names.
    udf_params: set = field(default_factory=set)

    # --- Block structure ---------------------------------------------------
    has_gamemode: bool = False
    has_menumode: bool = False
    has_scripteffectupdate: bool = False

    # --- Feature flags, derived from the PARSE TREE ------------------------
    uses_getsecondspassed: bool = False
    gsp_realtime: bool = False
    #: A poll block counts frames, so a pass may ask for the next one at once (frame_counters).
    counts_frames: bool = False
    uses_hour_window: bool = False
    uses_timer: bool = False
    uses_say: bool = False
    uses_say_timer: bool = False
    #: An event without an action ref read the last activator; OnActivate records it.
    uses_last_activator: bool = False
    #: events() declared and recorded the last activator (assemble._record_last_activator).
    records_last_activator: bool = False
    #: A poll block calls SetPos/SetAngle: TES4 per-frame motion.
    moves_in_poll: bool = False
    #: A poll block calls JIP SetPosEx/SetAngleEx: held or moved every frame, by snaps.
    snaps_in_poll: bool = False
    #: Poll SetPos/SetAngle calls stepping from their own axis read -> (axis, step, sign) (poll_motion.relative_sets).
    relative_sets: dict = field(default_factory=dict)
    #: Authored quest-script delay in seconds (FO3/FNV DATA.Delay); 0 = none.
    quest_delay: float = 0.0
    #: Every record the script is attached to is a BOOK, so its OnActivate means "read".
    on_book: bool = False

    # --- Emission bookkeeping ----------------------------------------------
    #: Quest -> latch variable, for stage timers.  Per-script: a latch
    #: registered while converting one script must not declare into the next.
    stage_latches: dict = field(default_factory=dict)
    #: The arm a TES4 `return` must emit before `Return` inside a poll body.
    poll_return_prefix: str = ''
    #: Glide duration expression while a moving poll body is emitted; SetPos/SetAngle there glide over it.
    glide_secs: str = ''
    #: GetInCell family helpers this script needs.
    cell_families: dict = field(default_factory=dict)
    #: SCRO alias map, scoped to ONE fragment.
    scro_aliases: dict = field(default_factory=dict)

    #: Set while a sleep-idiom MenuMode body is being converted: a
    #: `isPCSleeping` read there means "is this a sleep frame", which is the
    #: script-managed flag rather than the engine's sleep state.
    in_sleep_menumode: bool = False

    refwalk_var: str = ''
    refwalk_labels: set = field(default_factory=set)
    block_depth: int = 0
    #: Loops given generated locals (a ForEach's array and index, Break/Continue flags), numbering their names.
    loop_locals: int = 0

    udf_returns: bool = False
    #: Set while a user function's body converts: its `Self` is the calling reference.
    in_udf: bool = False
    #: Papyrus type of the first `SetFunctionValue` other than a bare 0, the UDF's return type ('' none yet: Int).
    udf_return_type: str = ''
    #: Parameter types of this script's OBSE user function, in order; None
    #: when it declares no TES4Call at all.
    udf_signature: list = None
    #: Every `<prop>.TES4Call(...)` emitted, as (property, args).  The callee's
    #: signature is unknown until every script has converted, so the casts are
    #: applied afterwards from this list rather than by re-reading the file.
    udf_calls: list = field(default_factory=list)
    #: Fallout 4: [(form, type)] a Global TES4Call takes after its parameters (udf_fallout4); None otherwise.
    udf_forms: list = None
    #: Lowercased variables whose kind the script asks for (KIND_TESTS): never retyped Actor.
    open_kinds: set = field(default_factory=set)
    #: Set while a hoisted lambda's body converts (lambdas_fallout4).
    in_hoisted: bool = False
    #: Set while that body is of an event's handler that names the reference it runs on.
    hoisted_caller: bool = False
    #: The type that lambda returns to a `Call` of it, '' for none, and that of each such lambda by name.
    hoisted_result: str = ''
    lambda_results: dict = field(default_factory=dict)
    #: Whether lambda functions and remote events can be added to this script (lambdas_fallout4).
    hoists: bool = False
    #: A Fallout 4 result script or fragment: it can start delayed functions, but registers for no events.
    fragment: bool = False
    #: {lambda: [(type, name)] its function takes after its parameters} (lambdas_fallout4).
    captures: dict = field(default_factory=dict)
    #: The xNVSE lambdas to hoist: {name: its function's first lines}.
    lambdas: dict = field(default_factory=dict)
    #: The remote events the script handles: {opener: [(test, call)]}.
    remote_events: dict = field(default_factory=dict)
    #: Generated instance functions (event wrappers, delayed UDFs, a fragment's lambdas): {name: (params, body)}.
    hoisted_funcs: dict = field(default_factory=dict)

    #: Cleared per script: a leaked True would append a RestoreFallDamage to
    #: an unrelated script's teardown event.
    suppressed_fall_damage: bool = False

    #: Button-MessageBox state: MESG names already matched to a call site in
    #: this script, and whether the helpers are due.
    msgbox_used: set = field(default_factory=set)
    uses_msg_buttons: bool = False
    #: (male, female) buttons of this script's box picking the player's sex (message_menus.sex_buttons), else ().
    sex_buttons: tuple = ()
    #: A `begin MenuMode 1001` body became TES4_MessageBoxClosed, which TES4_ShowMsg calls.
    msgbox_hook: bool = False
    #: A `Message` converted to TES4_Notify, so the helper is due.
    uses_notify: bool = False
    #: A GetAnimAction converted to TES4_AnimAction (Fallout 4), so its listener is due.
    uses_anim_action: bool = False
    #: A sequence played or IsAnimPlaying read (Fallout 4), so the play record and TES4_AnimPlaying are due.
    uses_anim_playing: bool = False
    #: Variables (lower case) set from the script's own GetLinkedRef: PlayGroup and IsAnimPlaying see their linked refs.
    linked_vars: frozenset = frozenset()
    #: {id(statement): (statement, ref names)}: statements emitted inside `If <ref>` (load_set_refs.none_guards).
    none_guards: dict = field(default_factory=dict)

    #: Chargen-menu call sites converted here, and whether the re-entrancy
    #: latch declaration is due.
    chargen_menu_seq: int = 0
    uses_chargen_menus: bool = False
