"""Parse Oblivion (TES4/OBSE) tokens into a TES4 AST.

Recursive descent over the token stream from `lexer.tokenize`.  The grammar is
small -- a census of the real corpus (Oblivion.esm, Nehrim.esm, Morrowind_ob.esm)
found no line continuations, no hex literals and no `->`; a statement is
exactly one line, which is why NEWLINE terminates every statement rule.

Two rules govern the whole file:

  * **A statement is one line.**  Nothing spans lines, so a parse error can be
    contained to the line that caused it.
  * **Never fail the script.**  A script that does not convert takes down every
    OTHER script that declares a property of its type, so an unparseable line
    degrades to `Raw` (kept verbatim) rather than raising.  Oblivion's own
    compiler was permissive -- MG09Script ships a stray backtick -- and we have
    to be at least as forgiving.

Block structure is the payoff: `if`/`elseif`/`else`/`endif` and
`while`/`loop` produce nodes that OWN their bodies, so nesting is correct by
construction instead of being re-derived from emitted text afterwards.
"""

from __future__ import annotations

import dataclasses
from enum import Enum, auto

from script_convert.source import file_functions, lambda_scope
from script_convert.source.lexer import PRECEDENCE, T, Token, tokenize
from script_convert.source.nodes import (
    Assign,
    AssignExpr,
    BinOp,
    Blank,
    Block,
    Break,
    CHILD_FIELDS,
    Call,
    Comment,
    Continue,
    Expr,
    ExprStmt,
    ForEach,
    Goto,
    Ident,
    If,
    Index,
    Label,
    Literal,
    Member,
    Pair,
    Raw,
    Return,
    Script,
    SetFunctionValue,
    Stmt,
    Unary,
    VarDecl,
    While,
    walk_expr,
    walk_stmts,
)


#: Commands whose arguments are expressions: an operator joins two operands into one argument.
_ARITHMETIC_ARGS = frozenset({'call', 'seteventhandler', 'seteventhandleralt', 'removeeventhandler'})


class Mode(Enum):
    """SCRIPT parses `begin`/`end` blocks; FRAGMENT is a bare statement list.

    An INFO result script or a QUST stage fragment has no block wrappers -- it
    is a body.  That is a parser PARAMETER, not a reason for a second
    hand-written line loop (the old `convert_fragment` duplicated the var-decl
    regex and the scn/begin/end skipping to get exactly this).
    """
    SCRIPT = auto()
    FRAGMENT = auto()


VAR_TYPES = frozenset({
    'short', 'long', 'int', 'float', 'ref', 'reference',
    'string_var', 'array_var',
})

#: Prefix operators: sign, `$` (to string), and xNVSE's `!`, `~`, `#` (to number), `*` (unbox), `&` (box).
UNARY_OPS = ('-', '+', '$', '!', '~', '#', '*', '&')

#: Assignment operators of `let`, and of xNVSE's bare `x = y` (which it compiles as a `let`).
ASSIGN_OPS = frozenset({'=', ':=', '+=', '-=', '*=', '/=', '^='})

#: The Raw text of an xNVSE lambda: this, then its number; it names the LAMBDA_BLOCK holding the lambda's body.
LAMBDA_PREFIX, LAMBDA_BLOCK = lambda_scope.LAMBDA_PREFIX, lambda_scope.LAMBDA_BLOCK
#: What xNVSE's string slice `s[a:b]` is read as, and setting one, `s[a:b] = t`.
SLICE, SET_SLICE = 'sv_Slice', 'sv_SetSlice'


# Operators that bind their two operands into ONE argument in the OBSE `Call`
# grammar.  `-` is deliberately absent: it is far more often a unary sign on a
# separate argument (`Call Foo 1 -1`) than a spaced-out subtraction, and the
# comma form covers subtraction unambiguously.  `+` IS here -- it cannot start
# an argument the way `-` can.
_ARITHMETIC_JOIN = frozenset({'*', '/', '+', '%', '&&', '||',
                              '==', '!=', '<', '>', '<=', '>=', '&', '|'})


#: Commands' second names -> the name the converter has. See: docs/fork/nvse_script_language.md#short-names
SHORT_NAMES = {
    'addfac': 'AddToFaction', 'advlevel': 'AdvancePCLevel', 'advskill': 'AdvancePCSkill',
    'enablefast': 'EnableFastTravel', 'equipobject': 'EquipItem', 'getar': 'GetActionRef',
    'getlineofsight': 'GetLOS', 'getpcms': 'GetPCMiscStat', 'getweather': 'GetIsCurrentWeather',
    'getweatherpct': 'GetCurrentWeatherPercent', 'hasdlc': 'IsDLCInstalled', 'modpcms': 'ModPCMiscStat',
    'modpcs': 'ModPCSkill', 'removefac': 'RemoveFromFaction', 'setgs': 'SetGameSetting',
    'swaptextureonref': 'SwapTexture', 'unequipobject': 'UnequipItem',
    'fsin': 'dSin', 'fcos': 'dCos', 'ftan': 'dTan', 'fasin': 'dAsin', 'facos': 'dAcos', 'fatan': 'dAtan',
    'fatan2': 'dAtan2', 'fsqrt': 'Sqrt',
    'dbprintc': 'DebugPrint', 'flr': 'Floor', 'gbf': 'GetBaseForm',
    'gbo': 'GetBaseObject', 'getac': 'GetArmorClass', 'getcellowner': 'GetParentCellOwner',
    'geteqobj': 'GetEquippedObject', 'getleveledlistflags': 'LListGetFlags', 'getnthobject': 'GetInventoryObject',
    'getnumlevsavebakeditems': 'LListGetSaveBakedCount', 'getnumobjects': 'GetNumItems',
    'getrawformidstring': 'GetFormIDString2', 'gffm': 'GetFormFromMod', 'gpc': 'GetParentCell',
    'inttohex': 'NumToHex', 'removenthlevitem': 'LListRemoveNthForm', 'setammo': 'SetWeaponAmmo',
    'setbaseitemvalue': 'SetValue', 'setkey': 'SetOpenKey', 'setleveledlistflags': 'LListSetFlags',
    'setobjecthealth': 'SetHealth', 'setprojectile': 'SetWeaponProjectile', 'sgv': 'SetGlobalValue',
    'getobjecttype': 'GetType', 'getvalue': 'GetItemValue', 'getenchantment': 'GetObjectEffect',
    'getinifltorcreatec': 'GetINIFloatOrCreate_Cached', 'getinistrorcreatec': 'GetINIStringOrCreate_Cached',
    'setinivalc': 'SetINIValue_Cached', 'setiniintc': 'SetINIInteger_Cached', 'hasinisettingc': 'HasINISetting_Cached',
    'savecachedini': 'SaveCachedIniFile', 'clearfilecacheshowoff': 'CloseFileSO',
    'thisalt': 'GetSelfAlt', 'pc1st': 'IsPC1stPerson', 'getisplayeroverencumbered': 'IsPCOverencumbered',
    'ggtm': 'GetGlobalTimeMultiplier', 'pinto_cat': 'Ar_Cat', 'ispa': 'IsPowerArmor', 'getbasehealth': 'GetHealth',
    'getebm': 'GetEquipmentBipedMask', 'setebm': 'SetEquipmentBipedMask',
    'getarmorarmorrating': 'GetArmorAR', 'setarmorarmorrating': 'SetArmorAR',
    'getarmordamagethreshold': 'GetArmorDT', 'setarmordamagethreshold': 'SetArmorDT',
    'getweaptype': 'GetWeaponType', 'getweapproj': 'GetWeaponProjectile', 'getammo': 'GetWeaponAmmo',
    'setdamage': 'SetAttackDamage', 'getanimreloadtime': 'GetWeaponAnimReloadTime',
    'getfiredelaymin': 'GetWeaponFireDelayMin', 'getfiredelaymax': 'GetWeaponFireDelayMax',
    'getrumbleleft': 'GetWeaponRumbleLeftMotor', 'getrumbleright': 'GetWeaponRumbleRightMotor',
    'getrumbleduration': 'GetWeaponRumbleDuration', 'getrumblewavelen': 'GetWeaponRumbleWavelength',
    **{f'{verb}{short}'.lower(): f'{verb}Weapon{full}' for verb in ('Get', 'Set') for short, full in (
        ('AP', 'ActionPoints'), ('AnimAttackMult', 'AnimAttackMult'), ('AnimMult', 'AnimMult'),
        ('ClipSize', 'ClipRounds'), ('CritPerc', 'CritChance'), ('FireRate', 'FireRate'),
        ('IsAutomatic', 'IsAutomatic'), ('MaxRange', 'MaxRange'), ('MinRange', 'MinRange'),
        ('NumProj', 'NumProjectiles'), ('Reach', 'Reach'))},
}


def _full_names(toks: list[Token]) -> list[Token]:
    """`toks` with each command's short name as its full one, except a name the script declares as a variable."""
    if not any(t.kind is T.IDENT and t.text.lower() in SHORT_NAMES for t in toks):
        return toks
    declared = {b.text.lower() for a, b in zip(toks, toks[1:]) if a.kind is T.IDENT and a.text.lower() in VAR_TYPES}
    names = {short: full for short, full in SHORT_NAMES.items() if short not in declared}
    return [dataclasses.replace(t, text=names[t.text.lower()]) if t.kind is T.IDENT and t.text.lower() in names else t
            for t in toks]


def _unquote(text: str) -> str:
    """Strip Oblivion's optional quotes from an EditorID spelling."""
    if len(text) >= 2 and text[0] == '"':
        return text[1:-1] if text[-1] == '"' else text[1:]
    return text


#: TES4 commands whose argument count is FIXED, so a sign after the last one
#: is an operator on the RESULT and never another argument.  Whitespace alone
#: cannot decide it: `GetPos Z +15` is tight, exactly like the negative
#: argument in `SetFactionRank X -1`, but GetPos takes only the axis -- so
#: without the arity the `+15` was absorbed, the axis lookup failed its
#: `X/Y/Z` test, and the read silently degraded to `GetPositionX()`.
_FIXED_ARITY = {
    'getpos': 1, 'getangle': 1, 'getstartingpos': 1, 'getstartingangle': 1,
    'getdeadcount': 1, 'getitemcount': 1, 'getav': 1, 'getactorvalue': 1,
    'getbaseav': 1, 'getbaseactorvalue': 1, 'getdistance': 1,
    'getstage': 1, 'getdisposition': 1, 'getheadingangle': 1,
}

#: Commands whose first argument may be a tight negative number inside an expression too.
_NEGATIVE_FIRST_ARG = frozenset({
    'positionworld', 'positioncell', 'emcsetmusictype', 'setbasekarma',
    'rewardkarma', 'modpcfame', 'modpcinfamy', 'islimbgone', 'modweaponhealthperc', 'agerace', 'showbartermenu',
    'setposex', 'lock',
})

#: Array commands that, standing as another command's argument, take every argument left on the line.
_WHOLE_LINE_ARRAYS = frozenset({'ar_list', 'ar_map'})
#: Array commands that take arguments of their own there: those, and the ones taking one.
NESTED_ARRAYS = _WHOLE_LINE_ARRAYS | {'ar_construct', 'ar_copy', 'ar_deepcopy', 'ar_size', 'ar_keys'}


class Parser:
    def __init__(self, tokens: list[Token], else_takes_condition: bool = True, first_lambda: int = 1):
        """`else_takes_condition`: `else <cond>` is an elseif (TES4), else the text is dropped (FO3/FNV);
        `first_lambda` numbers the first lambda."""
        self.toks = tokens
        self.i = 0
        self.saw_leading_comma = False
        self.else_takes_condition = else_takes_condition
        self.declared = set()
        self.inline: list[VarDecl] = []
        self.lambdas: list[Block] = []
        self.first_lambda = first_lambda

    # -- token helpers -----------------------------------------------------

    @property
    def cur(self) -> Token:
        return self.toks[self.i]

    def at_end(self) -> bool:
        return self.cur.kind is T.EOF

    def advance(self) -> Token:
        tok = self.toks[self.i]
        if tok.kind is not T.EOF:
            self.i += 1
        return tok

    def accept_op(self, *ops: str) -> Token | None:
        if self.cur.is_op(*ops):
            return self.advance()
        return None

    def accept_ident(self, *names: str) -> Token | None:
        if self.cur.is_ident(*names):
            return self.advance()
        return None

    def skip_newlines(self) -> None:
        while self.cur.kind is T.NEWLINE:
            self.advance()

    def line_tokens(self) -> list[Token]:
        """Consume and return the rest of the current source line."""
        out = []
        while self.cur.kind not in (T.NEWLINE, T.EOF):
            out.append(self.advance())
        return out

    def _line_text(self) -> str:
        """The tokens left on this line before any comment, space-joined, not consumed."""
        out, j = [], self.i
        while self.toks[j].kind not in (T.NEWLINE, T.EOF, T.COMMENT):
            out.append(self.toks[j].text)
            j += 1
        return ' '.join(out)

    def take_line_end(self) -> str:
        """Consume to end of line, returning a trailing comment if present.

        Anything else left on the line is dropped -- callers that care have
        already consumed what they understand.
        """
        comment = ''
        while self.cur.kind not in (T.NEWLINE, T.EOF):
            tok = self.advance()
            if tok.kind is T.COMMENT and not comment:
                comment = tok.text
        if self.cur.kind is T.NEWLINE:
            self.advance()
        return comment

    # -- expressions -------------------------------------------------------

    def parse_expression(self) -> Expr:
        return self._parse_binary(0)

    def _parse_binary(self, level: int) -> Expr:
        if level >= len(PRECEDENCE):
            # Innermost level: an operand has just been produced, so this is
            # where a bare TES4 command picks up its arguments.  Doing it here
            # rather than at the top covers EVERY operand position --
            # `if getstage ND10 >= 20 && getstage ND10 < 50` has a command on
            # both sides of the `&&`, and absorbing only the leftmost silently
            # dropped the right-hand arguments.
            return self._absorb_args(self._parse_unary())
        left = self._parse_binary(level + 1)
        while True:
            # A condition may CONTINUE on the next line: TES4 accepts
            #     if ( a == 0 ) && ( b == 0 )
            #          && ( c == 0 )
            # and the engine reads it as one expression.  A newline followed
            # by a binary operator is therefore not the end of the statement.
            # Emitted as two lines it produced `&& (...)` on its own, which
            # Papyrus rejects ("invalid token: &&").
            self._skip_continuation(level)
            if not (self.cur.kind is T.OP
                    and self.cur.text in PRECEDENCE[level]):
                break
            op = self.advance()
            if self._operand_missing():
                break
            right = self._parse_binary(level + 1)
            left = BinOp(op.text, left, right, line=op.line)
        return left

    def _operand_missing(self) -> bool:
        """Whether the operator just read has no right operand (it is dropped).
        See: docs/commentary/script_convert.md#dangling-operator
        """
        return self.cur.kind in (T.NEWLINE, T.EOF, T.COMMENT) or self.cur.is_op(')')

    def _skip_continuation(self, level: int) -> None:
        """Consume NEWLINEs when the next real token continues the expression."""
        j = self.i
        while self.toks[j].kind is T.NEWLINE:
            j += 1
        if (j != self.i and self.toks[j].kind is T.OP
                and self.toks[j].text in PRECEDENCE[level]):
            self.i = j

    def _parse_unary(self) -> Expr:
        """A prefixed operand: sign, OBSE/xNVSE `$` (to string), and xNVSE `!`, `#` (to number), `*` (unbox), `&` (box).

        A prefix can only open an operand, so `*` and `&` here are never the binary operators. A command it opens
        takes its arguments first: `!IsFormValid rA || b` is `!(IsFormValid rA) || b`.
        See: docs/fork/nvse_script_language.md#operators
        """
        tok = self.accept_op(*UNARY_OPS)
        if tok:
            return Unary(tok.text, self._absorb_args(self._parse_unary()), line=tok.line)
        return self._parse_postfix()

    def _parse_postfix(self) -> Expr:
        expr = self._parse_primary()
        while True:
            if self.cur.is_op('.'):
                # `a.b` -- the member name may be QUOTED. Oblivion treats
                # quotes around an EditorID as optional, and Nehrim uses them
                # constantly (`"NQ15W02TresorRef".AddItem "NQ15W02Gold001", 100`,
                # 890 statements).  Accepting them here is what
                # `_unquote_identifiers` does with a regex pre-pass in the old
                # text pipeline -- and it had to exist because the assignment
                # TARGET and the VALUE went through different code paths that
                # mangled the quotes differently.
                nxt = self.toks[self.i + 1]
                if nxt.kind not in (T.IDENT, T.STRING):
                    break
                self.advance()
                name = self.advance()
                expr = Member(expr, _unquote(name.text), line=name.line)
            elif self.cur.is_op('['):
                expr = self._parse_subscript(expr)
            else:
                break
        return expr

    def _parse_subscript(self, target: Expr) -> Expr:
        """`target[i]`, or xNVSE's slice `target[a:b]` as a SLICE call, whose missing end is the text's own.
        See: docs/fork/nvse_script_language.md#slices
        """
        line = self.advance().line
        first = Literal('0', line=line) if self.cur.is_op(':') else self.parse_expression()
        if not self.accept_op(':'):
            self.accept_op(']')
            return Index(target, first, line=line)
        last = Literal('-1', line=line) if self.cur.is_op(']') else self.parse_expression()
        self.accept_op(']')
        return Call(SLICE, (target, first, last), line=line)

    def _parse_primary(self) -> Expr:
        """A literal, a name, a parenthesised expression (marked `parenthesised` so the emitter echoes it), or Raw.

        A quoted name followed by `.` is an EditorID in Oblivion's optional quotes (`"NQ16"."NQ16CountVar"`).
        Anything else -- a stray operator, MG09Script's backtick -- is consumed as Raw so no caller can spin.
        """
        tok = self.cur
        self.advance()
        if tok.kind is T.NUMBER:
            return Literal(tok.text, line=tok.line)
        if tok.kind is T.STRING and self.cur.is_op('.'):
            return Ident(_unquote(tok.text), line=tok.line)
        if tok.kind is T.STRING:
            return Literal(tok.text, is_string=True, line=tok.line)
        if tok.kind is T.IDENT:
            return Ident(tok.text, line=tok.line)
        if tok.is_op('(') and (self.cur.is_ident('begin') or self.cur.text == '{'):
            found = self._parse_lambda(tok.line)
            self.accept_op(')')
            return found
        if tok.text == '{':
            self.i -= 1
            return self._parse_lambda(tok.line)
        if tok.is_op('('):
            self._take_inline_type()
            inner = self.parse_expression()
            if isinstance(inner, (Ident, Member, Index)) and self.cur.kind is T.OP and self.cur.text in ASSIGN_OPS:
                op = self.advance().text
                rhs = self.parse_expression()
                self.accept_op(')')
                return AssignExpr(target=inner, value=rhs, op=op[:-1].lstrip(':'), line=tok.line, parenthesised=True)
            self.accept_op(')')
            return dataclasses.replace(inner, parenthesised=True)
        return Raw(tok.text, line=tok.line)

    def _take_inline_type(self) -> None:
        """The type in xNVSE's `(int x = e)` or `(float x)`: x joins `inline`, and the rest reads as without it.
        See: docs/fork/nvse_script_language.md#assignment
        """
        if not (self.cur.is_ident(*VAR_TYPES) and self.toks[self.i + 1].kind is T.IDENT):
            return
        if self.toks[self.i + 2].is_op(')', *ASSIGN_OPS):
            kind = self.advance()
            self.inline.append(VarDecl(vtype=kind.text.lower(), name=self.cur.text, line=kind.line))
            self.declared.add(self.cur.text.lower())

    def _parse_lambda(self, line: int) -> Expr:
        """An xNVSE lambda `begin function {...} ... end` or `{...} => expr`, in brackets or not: its block joins
        `lambdas`, and the expression is its name. An arrow that ends its line takes the lines down to its bracket.

        See: docs/fork/fo4_plan_closing_drift.md#g18
        """
        arrow = not self.accept_ident('begin')
        parts = []
        while self.cur.kind not in (T.NEWLINE, T.EOF, T.COMMENT) and not (parts and parts[-1] == '}'):
            parts.append(self.advance().text)
        block = Block(btype=LAMBDA_BLOCK, filter=' '.join(p for p in parts if p.lower() != 'function'), line=line)
        if arrow:
            while self.accept_op('=', '>'):
                pass
            block.body = (self._parse_body(_ARROW_TERMINATORS) if self.cur.kind in (T.NEWLINE, T.COMMENT)
                          else [ExprStmt(expr=self.parse_expression(), line=line)])
        else:
            block.body = self._parse_body(_BLOCK_TERMINATORS)
            self.accept_ident('end')
        block.name = f'{LAMBDA_PREFIX}{self.first_lambda + len(self.lambdas)}'
        self.lambdas.append(block)
        return Raw(block.name, line=line)

    def _pair(self, key: Expr, start: int, line: int) -> Expr:
        """The rest of an xNVSE pair argument `key::value` whose key, `key`, began at token `start`."""
        self.advance()
        self.advance()
        value = self._nested(self._parse_operand())
        return Pair(''.join(t.text for t in self.toks[start:self.i]), key=key, value=value, line=line)

    def _nested(self, expr: Expr) -> Expr:
        """An argument just read, which takes its own arguments when it names an array command (NESTED_ARRAYS).

        See: docs/fork/nvse_script_language.md#array-arguments
        """
        low = expr.name.lower() if isinstance(expr, Ident) else ''
        if low not in NESTED_ARRAYS or low in self.declared:
            return expr
        if low in _WHOLE_LINE_ARRAYS:
            comma = self.saw_leading_comma
            args = self._parse_call_args(expr.name)
            self.saw_leading_comma = comma
        else:
            args = (self._nested(self._parse_operand()),) if self._starts_operand(self.cur) else ()
        return Call(expr.name, args, line=expr.line) if args else expr

    def _parse_call_args(self, name: str = '', *, arithmetic: bool = False,
                         statement: bool = False) -> tuple[Expr, ...]:
        """Arguments to a command, one operand each, up to an operator or the end of the line.

        `arithmetic` is the OBSE `Call` grammar, where an operator joins its operands into one argument. A
        `statement` command has no result to operate on, so a tight sign after it opens its first argument.
        A leading comma is reported in `saw_leading_comma`.
        See: docs/commentary/script_convert.md#call-arguments
        """
        args: list[Expr] = []
        after_comma = False
        limit = _FIXED_ARITY.get(name.lower())
        arithmetic = arithmetic or name.lower() in _ARITHMETIC_ARGS
        self.saw_leading_comma = self.cur.is_op(',')
        while True:
            tok = self.cur
            if tok.kind in (T.NEWLINE, T.EOF, T.COMMENT):
                break
            if tok.is_op(','):
                self.advance()
                after_comma = True
                continue
            if tok.kind is T.OP and tok.text not in ('(', '$', '#'):
                room = limit is None or len(args) < limit
                starts = args or statement or name.lower() in _NEGATIVE_FIRST_ARG
                if tok.text == '*' and not args and name.lower().startswith('ar_') and self._tight_sign():
                    args.append(self._parse_unary())
                    continue
                if not (tok.text in ('-' if arithmetic else ('-', '+'))
                        and (after_comma or (starts and room and self._tight_sign()))):
                    break
            before = self.i
            args.append(self._nested(self._parse_operand(arithmetic=arithmetic)))
            if self.cur.is_op(':') and self.toks[self.i + 1].is_op(':'):
                args[-1] = self._pair(args[-1], before, tok.line)
            after_comma = False
            if self.i == before:
                break
        return tuple(args)

    def _tight_sign(self) -> bool:
        """Whether the sign at the cursor touches its operand (`-1`, never `- 1`)."""
        tok, nxt = self.cur, self.toks[min(self.i + 1, len(self.toks) - 1)]
        return nxt.col == tok.col + len(tok.text) and self._starts_operand(nxt)

    @staticmethod
    def _starts_operand(tok: Token) -> bool:
        """Could `tok` begin an operand (rather than end the argument run)?

        `$` (to text) and `#` (to number) are prefixes, so each opens an operand
        exactly as `(` does: `MessageBoxEX $msg` passes one argument.
        """
        return (tok.kind in (T.IDENT, T.NUMBER, T.STRING)
                or tok.is_op('(', '$', '#'))

    def _parse_operand(self, *, arithmetic: bool = False) -> Expr:
        """One argument-position operand: a literal, name, `recv.name` or `(...)`.

        Deliberately does NOT absorb further tokens as arguments of its own --
        that is what keeps `additem Gold001 100` flat.

        With `arithmetic`, an operator between two operands binds them into
        this one argument (the OBSE `Call` grammar); see `_parse_call_args`.
        """
        tok = self.accept_op('-', '+', '$', '#')
        if tok:
            return Unary(tok.text, self._parse_operand(arithmetic=arithmetic),
                         line=tok.line)
        expr = self._parse_postfix()
        if not arithmetic:
            return expr
        # Join `a * b` into one argument. `-`/`+` are excluded: they far more
        # often introduce the NEXT argument than continue this one.
        while (self.cur.kind is T.OP and self.cur.text in _ARITHMETIC_JOIN
               and self._starts_operand(self.toks[self.i + 1])):
            op = self.advance()
            right = self._parse_operand(arithmetic=arithmetic)
            expr = BinOp(op.text, expr, right, line=op.line)
        return expr

    def _parse_command_stmt(self, tokens_start: int):
        """A bare statement: `Activate`, `player.additem Gold001 100`."""
        expr = self._parse_postfix()
        receiver = None
        name = ''
        if isinstance(expr, Member):
            receiver, name = expr.owner, expr.name
        elif isinstance(expr, Ident):
            name = expr.name
        else:
            # Not a command shape at all -- keep the source line verbatim.
            return None
        args = self._parse_call_args(name, statement=True)
        return Call(name, args, receiver, self.saw_leading_comma,
                    line=self.toks[tokens_start].line)

    # -- statements --------------------------------------------------------

    def _raw_stmt(self, start: int, line: int) -> Stmt:
        """Everything from `start` to end of line, kept as source text."""
        self.i = start
        toks = self.line_tokens()
        comment = ''
        if toks and toks[-1].kind is T.COMMENT:
            comment = toks[-1].text
            toks = toks[:-1]
        if self.cur.kind is T.NEWLINE:
            self.advance()
        text = ' '.join(t.text for t in toks)
        return Comment(text=text, line=line, comment=comment) if not text else \
            _raw_expr_stmt(text, line, comment)

    def parse_statement(self, terminators: frozenset) -> Stmt | None:
        """One statement, or None when a terminator keyword is next.

        The terminator is NOT consumed -- the block parser that owns it does
        that, which is what makes nesting correct by construction. A leading
        `.` (`.disable`) names the script's own reference, as no ref does; the
        games' compiler skipped a leading `\\`. An
        `elseif` left over at a block's or fragment's top level starts a new
        chain: Oblivion's `endif` cleared that level's taken flag, so the stray
        tests its condition.

        See: docs/commentary/script_convert.md#stray-elseif-starts-a-chain
        """
        self.skip_newlines()
        if self.at_end():
            return None
        if self.cur.text in ('.', '\\') and self.toks[self.i + 1].kind is T.IDENT:
            self.advance()
        tok = self.cur
        low = tok.text.lower() if tok.kind is T.IDENT else ''
        if (low or tok.text) in terminators:
            return None
        if low == 'elseif' and terminators in (_BLOCK_TERMINATORS, _TOP_TERMINATORS):
            return self._parse_if(tok.line)
        if tok.kind is T.COMMENT:
            self.advance()
            self.take_line_end()
            return Comment(text=tok.text, line=tok.line)
        if self._at_separator_rule():
            return self._separator_rule(tok.line)
        stmt = self._keyword_stmt(tok, low) if low else None
        return stmt or self._command_stmt(tok, low)

    def _at_separator_rule(self) -> bool:
        """A `;`-less separator rule (`-----`, `== ==`, `:= ==`, `:----`) the games tolerated as decoration."""
        rule = ('-', '=', ':=', '==', '*', '+', ':')
        nxt = self.toks[self.i + 1]
        return (self.cur.kind is T.OP and nxt.kind is T.OP
                and self.cur.text in rule and nxt.text in rule)

    def _separator_rule(self, line: int) -> Stmt:
        """The rule as a comment; parsed, Papyrus rejects its unary minuses."""
        while self.cur.kind not in (T.NEWLINE, T.EOF):
            self.advance()
        return Comment(text=';' + '-' * 20, line=line, comment=self.take_line_end())

    def _keyword_stmt(self, tok, low: str) -> Stmt | None:
        """A declaration or keyword statement, or None when `low` opens neither."""
        if low in VAR_TYPES and self.toks[self.i + 1].kind is T.IDENT:
            return self._declaration(low, tok.line)
        if self.toks[self.i + 1].is_op('.') and self.toks[self.i + 2].is_ident('set'):
            return self._parse_ref_set(tok.line)
        handler = _KEYWORD_PARSERS.get(low)
        return handler(self, tok, tok.line, self.i) if handler else None

    def _parse_ref_set(self, line: int) -> Stmt:
        """`<ref>.set <target> to <value>`: the target is the script's own as without the ref."""
        start = self.i
        self.advance()
        self.advance()
        return self._parse_set(line, start)

    def _declaration(self, vtype: str, line: int) -> Stmt:
        """`short foo`, and xNVSE's `int a, b` and `int i = 5` (its value stays in place as the assignment)."""
        self.advance()
        names = [self.advance().text]
        while self.cur.is_op(',') and self.toks[self.i + 1].kind is T.IDENT:
            self.advance()
            names.append(self.advance().text)
        value = self.parse_expression() if self.accept_op('=', ':=') else None
        self.declared.update(name.lower() for name in names)
        return VarDecl(vtype=vtype, name=names[0], more=tuple(names[1:]), value=value,
                       line=line, comment=self.take_line_end())

    def _unmatched_closer(self, tok, line: int) -> Stmt:
        """A closer nothing opened, dropped (the engine ignored it)."""
        self.advance()
        return Comment(text=';%s  ;unmatched closer, dropped' % tok.text,
                       line=line, comment=self.take_line_end())

    def _parse_return(self, line: int) -> Stmt:
        """`return`."""
        self.advance()
        return Return(line=line, comment=self.take_line_end())

    def _parse_set_function_value(self, line: int) -> Stmt:
        """OBSE `SetFunctionValue [<expr>]`."""
        self.advance()
        value = (self.parse_expression()
                 if self.cur.kind not in (T.NEWLINE, T.EOF, T.COMMENT) else None)
        return SetFunctionValue(value=value, line=line, comment=self.take_line_end())

    def _parse_jump(self, line: int, node_cls) -> Stmt | None:
        """OBSE `Label <n>` / `Goto <n>`, or None when no number follows."""
        if self.toks[self.i + 1].kind is not T.NUMBER:
            return None
        self.advance()
        num = self.advance()
        return node_cls(number=num.text, line=line, comment=self.take_line_end())

    def _command_stmt(self, tok, low: str) -> Stmt:
        """xNVSE's bare `x = y`, a command call -- also with a quoted receiver, `"Ref".AddItem` -- else the raw line."""
        line, start = tok.line, self.i
        assign = self._bare_assign(line) if low else None
        if assign is not None:
            return assign
        if tok.kind is T.IDENT or (tok.kind is T.STRING
                                   and self.toks[self.i + 1].is_op('.')):
            call = self._parse_command_stmt(start)
            if call is not None:
                return ExprStmt(expr=call, line=line, comment=self.take_line_end())
        return self._raw_stmt(start, line)

    def _bare_assign(self, line: int) -> Stmt | None:
        """xNVSE `x = y` / `x := y` / `x += y`, which it compiles as a `let`; None, nothing consumed, otherwise."""
        start = self.i
        target = self._parse_postfix()
        if self.cur.kind is T.OP and self.cur.text in ASSIGN_OPS:
            return self._assignment(target, line)
        self.i = start
        return None

    def _assignment(self, target: Expr, line: int) -> Stmt:
        """The `let` from its assignment operator on: `op` is '' for `=`/`:=`, else the compound's operator."""
        op = self.advance().text
        value = self.parse_expression()
        if isinstance(target, Call) and target.name == SLICE:
            target, value = target.args[0], Call(SET_SLICE, (*target.args, value), line=line)
        return Assign(target=target, value=value, op=op[:-1].lstrip(':'), is_let=True,
                      line=line, comment=self.take_line_end())

    def _parse_set(self, line: int, start: int) -> Stmt:
        """`set <target> to <value>`."""
        self.advance()  # 'set'
        target = self._parse_postfix()
        if not self.accept_ident('to'):
            # Malformed; keep the line rather than guessing at its halves.
            return self._raw_stmt(start, line)
        value = self.parse_expression()
        return Assign(target=target, value=value, line=line,
                      comment=self.take_line_end())

    def _parse_let(self, line: int, start: int) -> Stmt:
        """OBSE `let <target> := <value>` / `let x += 1`; xNVSE's `let array_var x := <value>` declares x too."""
        self.advance()
        low = self.cur.text.lower() if self.cur.kind is T.IDENT else ''
        if low in VAR_TYPES and self.toks[self.i + 1].kind is T.IDENT:
            return self._declaration(low, line)
        target = self._parse_postfix()
        if self.cur.kind is T.OP and self.cur.text in ASSIGN_OPS:
            return self._assignment(target, line)
        return self._raw_stmt(start, line)

    def _absorb_args(self, value: Expr) -> Expr:
        """Fold bare following tokens into `value` as a command's arguments.

        TES4 commands carry no parentheses, so `getstage ND10` is a call whose
        argument is just the next token.  An operand is only ever a call when
        something callable (a name, or `recv.name`) is followed by another
        operand token -- a number, string, name or `(`.  Stopping at operators
        and closers is what keeps `getstage ND10 >= 20` from swallowing `>=`.
        """
        if not isinstance(value, (Ident, Member)):
            return value
        args = self._parse_call_args(value.name)
        if not args:
            return value
        recv = value.owner if isinstance(value, Member) else None
        return Call(value.name, args, recv, self.saw_leading_comma,
                    line=value.line)

    def _parse_if(self, line: int) -> Stmt:
        """`if <cond> ... [elseif ...] [else ...] endif`.

        `else <cond>` is an elseif where the source compiler reads one (TES4;
        the node keeps the shape in `else_is_elseif`). FO3/FNV compile any text
        after `else` to nothing, `else if` included: it goes to `else_dropped`.
        See: docs/fork/fo4_spikes.md#spike-3-else-text
        """
        cond = self._condition()
        comment = self.take_line_end()
        node = If(cond=cond, line=line, comment=comment)

        node.body = self._parse_body(_IF_TERMINATORS)
        while self.cur.is_ident('elseif'):
            elif_line = self.cur.line
            econd = self._condition()
            self.take_line_end()
            ebody = self._parse_body(_IF_TERMINATORS)
            node.elifs.append((econd, ebody, elif_line))
        if self.cur.is_ident('else'):
            self.advance()
            if self.cur.kind not in (T.NEWLINE, T.EOF, T.COMMENT) and not self.else_takes_condition:
                node.else_dropped = self._line_text()
                self.take_line_end()
                node.orelse = self._parse_body(_IF_TERMINATORS)
            elif self.cur.kind not in (T.NEWLINE, T.EOF, T.COMMENT):
                if self.cur.is_ident('if'):
                    self.advance()
                econd = self.parse_expression()
                self.take_line_end()
                node.elifs.append((econd, self._parse_body(_IF_TERMINATORS),
                                   line))
                node.else_is_elseif = True
            else:
                self.take_line_end()
                node.orelse = self._parse_body(_IF_TERMINATORS)
        if self.cur.is_ident('endif'):
            self.advance()
            self.take_line_end()
        return node

    def _condition(self) -> Expr:
        """The condition after `if`/`elseif`/`while`, past xNVSE's `eval` unless the script declares a variable Eval, and
        past an `&&` or `||` with nothing before it.
        See: docs/commentary/script_convert.md#dangling-operator
        """
        self.advance()
        if self.cur.is_ident('eval') and 'eval' not in self.declared:
            self.advance()
        self.accept_op('&&', '||')
        return self.parse_expression()

    def _parse_while(self, line: int) -> Stmt:
        """`while <cond> ... loop` (OBSE and xNVSE; `endwhile` also closes)."""
        node = While(cond=self._condition(), line=line, comment=self.take_line_end())
        node.body = self._parse_body(_WHILE_TERMINATORS)
        self._close_loop()
        return node

    def _close_loop(self) -> None:
        """Consume a loop's closing `loop` / `endwhile` line, when present."""
        if self.cur.is_ident('loop', 'endwhile'):
            self.advance()
            self.take_line_end()

    def _parse_foreach(self, line: int, start: int) -> Stmt:
        """`ForEach [type] <var> <- <source>`, the header optionally parenthesised, through its `Loop`.

        A header of any other shape is kept as the raw line.
        """
        self.advance()
        paren = self.accept_op('(')
        vtype = ''
        if self.cur.kind is T.IDENT and self.cur.text.lower() in VAR_TYPES \
                and self.toks[self.i + 1].kind is T.IDENT:
            vtype = self.advance().text.lower()
        name = self.advance()
        if name.kind is not T.IDENT or not (self.cur.is_op('<') and self.toks[self.i + 1].is_op('-')):
            return self._raw_stmt(start, line)
        self.i += 2
        source = self.parse_expression()
        if paren:
            self.accept_op(')')
        node = ForEach(var=name.text, vtype=vtype, source=source, line=line, comment=self.take_line_end())
        node.body = self._parse_body(_WHILE_TERMINATORS)
        self._close_loop()
        return node

    def _parse_jump_word(self, node_cls, line: int) -> Stmt:
        """xNVSE `Break` / `Continue`."""
        self.advance()
        return node_cls(line=line, comment=self.take_line_end())

    def _parse_body(self, terminators: frozenset) -> list:
        """Statements until a terminator keyword or EOF, minus unreachable ones.

        TES4 accepted code after a `Return` and simply never ran it; Papyrus
        rejects the whole SCRIPT for it, so a statement that provably cannot
        run is replaced by a marker rather than emitted.
        See: docs/commentary/script_convert.md#unreachable-after-return
        """
        out = []
        returned = False
        while True:
            self.skip_newlines()
            if self.at_end():
                return out
            stmt = self.parse_statement(terminators)
            if stmt is None:
                return out
            if returned and not isinstance(stmt, (Comment, Blank)):
                stmt = Comment(text=';NE: unreachable after Return (line %d)'
                                    % stmt.line, line=stmt.line)
            elif isinstance(stmt, Return):
                returned = True
            out.append(stmt)

    def _parse_block(self, line: int) -> Block:
        """`begin <type> [filter] ... end`."""
        self.advance()  # 'begin'
        btype = ''
        if self.cur.kind is T.IDENT:
            btype = self.advance().text.lower()
        # The filter is the rest of the line verbatim: it RESTRICTS the block
        # to one object and dropping it makes the block fire for everyone.
        parts = []
        while self.cur.kind not in (T.NEWLINE, T.EOF, T.COMMENT):
            parts.append(self.advance().text)
        comment = self.take_line_end()
        node = Block(btype=btype, filter=' '.join(parts).strip(), line=line,
                     comment=comment)
        node.body = self._parse_body(_BLOCK_TERMINATORS)
        if self.cur.is_ident('end'):
            self.advance()
            self.take_line_end()
        return node


#: Statement keyword -> its parser, called as (parser, token, line, token index).
_KEYWORD_PARSERS = {
    **dict.fromkeys(('endif', 'endwhile', 'loop', 'else', 'elseif'),
                    lambda p, tok, line, _i: p._unmatched_closer(tok, line)),
    'set': lambda p, _tok, line, i: p._parse_set(line, i),
    'let': lambda p, _tok, line, i: p._parse_let(line, i),
    'if': lambda p, _tok, line, _i: p._parse_if(line),
    'while': lambda p, _tok, line, _i: p._parse_while(line),
    'return': lambda p, _tok, line, _i: p._parse_return(line),
    'setfunctionvalue': lambda p, _tok, line, _i: p._parse_set_function_value(line),
    'label': lambda p, _tok, line, _i: p._parse_jump(line, Label),
    'goto': lambda p, _tok, line, _i: p._parse_jump(line, Goto),
    'foreach': lambda p, _tok, line, i: p._parse_foreach(line, i),
    'break': lambda p, _tok, line, _i: p._parse_jump_word(Break, line),
    'continue': lambda p, _tok, line, _i: p._parse_jump_word(Continue, line),
}

_IF_TERMINATORS = frozenset({'elseif', 'else', 'endif', 'end'})
_WHILE_TERMINATORS = frozenset({'loop', 'endwhile', 'end'})
_BLOCK_TERMINATORS = frozenset({'end'})
_ARROW_TERMINATORS = frozenset({')'})
_TOP_TERMINATORS = frozenset()


def _raw_expr_stmt(text: str, line: int, comment: str) -> Stmt:
    return ExprStmt(expr=Raw(text, line=line), line=line, comment=comment)


def split_trailing_comment(line: str) -> tuple[str, str]:
    """Split a source line into (code, trailing `;` comment).

    The lexer already knows a `;` inside a string literal is not a comment --
    `MessageBox "a ; b"` keeps its semicolon -- so this just finds the COMMENT
    token and slices the original text at its column.

    A line with no `;` at all cannot carry one, and lexing it is pure cost:
    only 10% of corpus lines contain the character, so the guard skips nine
    tokenize calls in ten.
    """
    if ';' not in line:
        return line.rstrip(), ''
    for tok in tokenize(line):
        if tok.kind is T.COMMENT:
            return line[:tok.col - 1].rstrip(), line[tok.col - 1:]
        if tok.kind in (T.NEWLINE, T.EOF):
            break
    return line.rstrip(), ''


def split_param_names(block_filter: str) -> list[str]:
    """Parameter names from an OBSE `begin Function{...}` header.

    Both separators occur in the wild -- `{ a, b, c }` and
    `{ refRuneSpell levelRequired}` -- and the lexer already treats commas and
    whitespace alike, so the names are simply every identifier token between
    the braces.
    """
    return [t.text for t in tokenize(block_filter) if t.kind is T.IDENT]


def parse(source: str, mode: Mode = Mode.SCRIPT, else_takes_condition: bool = True, first_lambda: int = 1) -> Script:
    """Parse a script body (SCRIPT) or a result-script fragment (FRAGMENT).

    Never raises on bad input: an unparseable line becomes a Raw statement so
    one odd line cannot fail the whole script (and, through the property-type
    graph, every script that names it). The other two arguments are Parser's.
    """
    p = Parser(_full_names(file_functions.named(tokenize(source))), else_takes_condition, first_lambda)
    script = Script()
    seen_vars: set[str] = set()
    in_body = False

    while True:
        p.skip_newlines()
        if p.at_end():
            break
        tok = p.cur

        if tok.kind is T.IDENT and tok.text.lower() in ('scriptname', 'scn'):
            p.advance()
            script.name = _rest_of_header(p) or script.name
            continue

        if tok.kind is T.IDENT and tok.text.lower() == 'begin' \
                and mode is Mode.SCRIPT:
            script.blocks.append(p._parse_block(tok.line))
            in_body = True
            continue

        if tok.kind is T.IDENT and mode is Mode.FRAGMENT \
                and tok.text.lower() in ('begin', 'end'):
            _skip_wrapper(p)
            continue

        stmt = p.parse_statement(_TOP_TERMINATORS)
        if stmt is None:
            p.advance()
            continue

        if isinstance(stmt, VarDecl):
            _hoist(script, seen_vars, stmt)
            if stmt.value is None:
                continue

        if isinstance(stmt, (Comment, Blank)) and not in_body \
                and not script.body:
            script.preamble.append(stmt)
        else:
            script.body.append(stmt)

    return _hoisted(script, p, seen_vars)


def _rest_of_header(p: Parser) -> str:
    """The name on a `scn` line, the rest consumed; '' without one."""
    name = p.advance().text if p.cur.kind is T.IDENT else ''
    p.take_line_end()
    return name


def _skip_wrapper(p: Parser) -> None:
    """Skip a fragment's wrapping `Begin GameMode` or `End` line."""
    while not p.at_end() and p.cur.kind not in (T.NEWLINE, T.EOF):
        p.advance()
    p.take_line_end()


def _hoisted(script: Script, p: Parser, seen_vars: set) -> Script:
    """`script` with the lambdas `p` found as blocks, hoisted declarations, and lowered inline assignments."""
    script.blocks += p.lambdas
    lambda_scope.own_variables(script)
    lambda_scope.stored(script)
    _typed_params(script, seen_vars)
    _hoist_block_vars(script, seen_vars)
    for block in script.blocks:
        block.body = _lower_inline_assigns(block.body)
    script.body = _lower_inline_assigns(script.body)
    for decl in p.inline:
        _hoist(script, seen_vars, decl)
    return script


def _extract_assigns(expr: Expr | None, out: list[Assign]) -> Expr | None:
    """Hoist any `AssignExpr` inside `expr` into `out`, returning `expr` with each replaced by its target."""
    if expr is None or not any(isinstance(n, AssignExpr) for n in walk_expr(expr)):
        return expr
    if isinstance(expr, AssignExpr):
        val = _extract_assigns(expr.value, out)
        out.append(Assign(target=expr.target, value=val, op=expr.op, is_let=True, line=expr.line))
        return dataclasses.replace(expr.target, parenthesised=expr.parenthesised)
    updates = {
        attr: _extract_assigns(getattr(expr, attr), out)
        for attr in CHILD_FIELDS
        if hasattr(expr, attr) and getattr(expr, attr) is not None
    }
    if hasattr(expr, 'args') and expr.args:
        updates['args'] = tuple(_extract_assigns(a, out) for a in expr.args)
    return dataclasses.replace(expr, **updates) if updates else expr


def _lower_if_assigns(st: If) -> list[Stmt]:
    """Hoist inline assignments out of an `If` header and any `elif` conditions."""
    pre: list[Assign] = []
    cond = _extract_assigns(st.cond, pre)
    body = _lower_inline_assigns(st.body)
    orelse = _lower_inline_assigns(st.orelse)
    elifs = []
    for i, (econd, ebody, eline) in enumerate(st.elifs):
        epre: list[Assign] = []
        new_econd = _extract_assigns(econd, epre)
        if not epre:
            elifs.append((new_econd, _lower_inline_assigns(ebody), eline))
            continue
        nested = If(cond=new_econd, body=_lower_inline_assigns(ebody), elifs=st.elifs[i + 1:],
                    orelse=st.orelse, line=eline)
        orelse = [*epre, *_lower_if_assigns(nested)]
        break
    return [*pre, dataclasses.replace(st, cond=cond, body=body, elifs=elifs, orelse=orelse)]


def _lower_stmt_assigns(st: Stmt) -> list[Stmt]:
    """Lower inline assignments inside one statement into `[...pre, updated_stmt]`."""
    if isinstance(st, If):
        return _lower_if_assigns(st)
    if isinstance(st, While):
        pre: list[Assign] = []
        cond = _extract_assigns(st.cond, pre)
        return [*pre, dataclasses.replace(st, cond=cond, body=_lower_inline_assigns(st.body), step=list(pre))]
    if isinstance(st, ForEach):
        pre = []
        src = _extract_assigns(st.source, pre)
        return [*pre, dataclasses.replace(st, source=src, body=_lower_inline_assigns(st.body))]
    if isinstance(st, ExprStmt):
        pre = []
        expr = _extract_assigns(st.expr, pre)
        return [*pre, dataclasses.replace(st, expr=expr) if pre else st]
    if isinstance(st, (Assign, SetFunctionValue, VarDecl)) and st.value is not None:
        pre = []
        val = _extract_assigns(st.value, pre)
        return [*pre, dataclasses.replace(st, value=val) if pre else st]
    return [st]


def _lower_inline_assigns(body: list[Stmt]) -> list[Stmt]:
    """Hoist parenthesised xNVSE inline assignments into `Assign` statements."""
    return [item for st in body for item in _lower_stmt_assigns(st)]


def _typed_params(script: Script, seen_vars: set) -> None:
    """Declare xNVSE's typed function parameters (`begin Function {ref a, int b}`, the comma or not), leaving the filter names only."""
    for block in script.blocks:
        if block.btype not in ('function', LAMBDA_BLOCK):
            continue
        words = block.filter.strip().strip('{}').replace(',', ' ').split()
        for kind, name in zip(words, words[1:]):
            if kind.lower() in VAR_TYPES:
                _hoist(script, seen_vars, VarDecl(vtype=kind.lower(), name=name, line=block.line))
        names = [word for word in words if word.lower() not in VAR_TYPES]
        block.filter = '{%s}' % ', '.join(names)


def _hoist_block_vars(script: Script, seen_vars: set) -> None:
    """Move every declaration inside a block, or nested in a fragment's statements (a package's OnChange declares
    `Short bRand` inside an `if`), into `script.variables`, at any depth.
    See: docs/commentary/script_convert.md#declarations-nest-at-any-depth
    """
    for stmts in [block.body for block in script.blocks] + [script.body]:
        for stmt in walk_stmts(stmts):
            if isinstance(stmt, VarDecl):
                _hoist(script, seen_vars, stmt)
            elif isinstance(stmt, ForEach) and stmt.vtype:
                _hoist(script, seen_vars, VarDecl(vtype=stmt.vtype, name=stmt.var, line=stmt.line))
    for block in script.blocks:
        block.body = [s for s in block.body if not isinstance(s, VarDecl) or s.value is not None]


def _hoist(script: Script, seen_vars: set, decl: VarDecl) -> None:
    """Declare each name `decl` declares on the script, once per name: TES4 variables are script-global."""
    for name in (decl.name, *decl.more):
        if name.lower() not in seen_vars:
            seen_vars.add(name.lower())
            script.variables.append(VarDecl(vtype=decl.vtype, name=name, line=decl.line, comment=decl.comment))
