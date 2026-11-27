"""The typed command line's behaviour (spec section 4, "Command line"):
typing a command name starts it; each missing argument gets a prompt, answered by typing or by
picking in the viewer; Enter accepts an optional argument's default; Escape cancels; Enter on
an empty line repeats the last command. The service keeps one CommandLine for each editor
session, and the browser sends it each line the researcher enters (api/editor.py). History
browsing with the arrow keys stays in the browser, which keeps the lines typed in it."""

from dataclasses import dataclass, field

from ..core.elements import ELEMENTS
from . import geometry
from .commands import Action, ArgSpec, CommandSpec
from .errors import EditorError
from .parsing import check_text, format_line, resolve_argument, split_arguments, strip_comment
from .selection import SELECTION_KEYWORDS
from .session import Outcome, Route, Session, Source
from .state import active_structure

COMMAND_PROMPT = "Command"
_MEASURED = {"distance": geometry.distance_motion, "angle": geometry.angle_motion,
             "dihedral": geometry.dihedral_motion}


@dataclass(frozen=True)
class Feedback:
    kind: str  # "prompt", "message", "error" or "echo"
    text: str


@dataclass(frozen=True)
class Reply:
    feedback: tuple[Feedback, ...]
    prompt: str
    expects: ArgSpec | None  # the argument the prompt asks for; the browser picks atoms for it
    command: str | None  # the command being collected
    collected: tuple[str, ...]
    # How a drag would move atoms while the prompt asks for a distance, angle or dihedral value.
    preview: geometry.Motion | None = None
    action: Action | None = None


@dataclass
class _Pending:
    spec: CommandSpec
    texts: list[str] = field(default_factory=list)


class CommandLine:
    def __init__(self, session: Session):
        self.session = session
        self._pending: _Pending | None = None
        self._last: str | None = None
        self._source: Source = "typed"
        self._route: Route | None = None
        self._actor: str | None = None

    @property
    def expects(self) -> ArgSpec | None:
        p = self._pending
        return p.spec.args[len(p.texts)] if p and len(p.texts) < len(p.spec.args) else None

    @property
    def prompt(self) -> str:
        arg = self.expects
        return f"{self._pending.spec.name}: {arg.prompt}" if arg else COMMAND_PROMPT

    def _reply(self, *feedback: Feedback, action: Action | None = None) -> Reply:
        p = self._pending
        return Reply(tuple(feedback), self.prompt, self.expects, p.spec.name if p else None,
                     tuple(p.texts) if p else (), self._preview(), action)

    def _preview(self) -> geometry.Motion | None:
        p = self._pending
        motion = _MEASURED.get(p.spec.name) if p else None
        if motion is None or self.expects is None or self.expects.kind != "number":
            return None
        try:
            atoms = [resolve_argument(p.spec.args[0], t, self.session.state) for t in p.texts]
            return motion(active_structure(self.session.state), *atoms)
        except EditorError:
            return None  # a ring bond, for example: no drag preview, and the edit is refused

    def cancel(self) -> Reply:
        """Escape: cancels the command being collected. With none, it does nothing and says
        nothing, as Escape does in a text field."""
        if self._pending is None:
            return self._reply()
        name = self._pending.spec.name
        self._pending = None
        return self._reply(Feedback("message", f"{name} cancelled"))

    def submit(self, text: str, source: Source = "typed", *, route: Route | None = None,
               actor: str | None = None) -> Reply:
        """Enter: answers the current prompt, or starts a command."""
        self._route, self._actor, self._source = route, actor, source
        try:
            check_text(text)
        except EditorError as exc:
            return self._reply(Feedback("error", str(exc)))
        text = strip_comment(text)
        if self._pending:
            return self._answer(text)
        if not text:
            if self._last is None:
                return self._reply(Feedback("prompt", COMMAND_PROMPT))
            return self._start(self.session.registry.get(self._last), [])
        word, rest = (text.split(None, 1) + [""])[:2]
        spec = self.session.registry.get(word)
        if spec is None:
            return self._reply(Feedback("error", f'unknown command "{word}"; type help for the '
                                                 "list"))
        try:
            texts = split_arguments(spec, rest)
        except EditorError as exc:
            return self._reply(Feedback("error", str(exc)))
        return self._start(spec, texts)

    def _needs_prompt(self, spec: CommandSpec, texts) -> bool:
        selection = bool(self.session.state.selection)
        return any(not a.optional and not (a.selection_default and selection)
                   for a in spec.args[len(texts):])

    def _start(self, spec: CommandSpec, texts: list[str]) -> Reply:
        self._last = spec.name
        if spec.kind == "history" or not self._needs_prompt(spec, texts):
            return self._finish(self._run(format_line(spec, texts)))
        self._pending = _Pending(spec, list(texts))
        return self._reply(Feedback("prompt", self.prompt))

    def _answer(self, text: str) -> Reply:
        p = self._pending
        arg = p.spec.args[len(p.texts)]
        if not text:
            if arg.selection_default and self.session.state.selection:
                p.texts.append("sele")
            elif arg.optional:
                return self._complete()
            else:
                return self._reply(Feedback("error", f"{arg.name} is needed; {arg.prompt}, or "
                                                     "press Escape to cancel"))
        else:
            try:
                resolve_argument(arg, text, self.session.state, self.session.registry)
            except EditorError as exc:
                return self._reply(Feedback("error", str(exc)), Feedback("prompt", self.prompt))
            p.texts.append(text)
        if len(p.texts) == len(p.spec.args):
            return self._complete()
        return self._reply(Feedback("echo", text), Feedback("prompt", self.prompt))

    def _complete(self) -> Reply:
        p, self._pending = self._pending, None
        return self._finish(self._run(format_line(p.spec, p.texts)))

    def _run(self, line: str) -> Outcome:
        return self.session.run(line, self._source, route=self._route, actor=self._actor)

    def _finish(self, outcome: Outcome) -> Reply:
        feedback = [Feedback("echo", outcome.line)]
        if not outcome.ok:
            feedback.append(Feedback("error", outcome.error))
        elif outcome.message:
            feedback.append(Feedback("message", outcome.message))
        return self._reply(*feedback, action=outcome.action)

    def completions(self, text: str) -> list[str]:
        """Completions for the word being typed, as whole replacement lines."""
        head = text[:len(text) - len(text.split(" ")[-1])] if text else ""
        word = text[len(head):].lower()
        arg = self.expects
        registry = self.session.registry
        if self._pending is None and not head.strip():
            candidates = registry.words()
        elif self._pending is None:
            # Arguments are separated by commas, so the commas typed so far tell which one this
            # word belongs to.
            command, _, rest = head.strip().partition(" ")
            spec = registry.get(command)
            index = min(rest.count(","), len(spec.args) - 1) if spec and spec.args else -1
            candidates = self._candidates(spec.args[index] if index >= 0 else None, registry)
        else:
            candidates = self._candidates(arg, registry)
        return [head + c for c in candidates if c.lower().startswith(word) and c.lower() != word]

    @staticmethod
    def _candidates(arg: ArgSpec | None, registry) -> list[str]:
        if arg is None:
            return []
        if arg.kind == "element":
            return list(ELEMENTS)
        if arg.kind == "choice":
            return list(arg.choices)
        if arg.kind == "command":
            return registry.words()
        if arg.kind in ("atom", "atoms", "anchor"):
            return list(SELECTION_KEYWORDS)
        return []
