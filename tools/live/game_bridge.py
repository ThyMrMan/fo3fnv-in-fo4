"""Client for the Fallout 4 test bridge (tes_runtime/fo4_test/bridge): one JSON line each way over a named pipe.

    with Bridge(pipe=inst.pipe) as b:
        b.console('player.placeatme 0x00023ABC 1')
        print(b.status())

By hand, use `python -m tools.live.fo4_test_instance`.
See: docs/fork/fo4_story_tests.md
"""
import ctypes
import json
import msvcrt
import threading
import time


class BridgeError(RuntimeError):
    """A structured error returned by the plugin, or a transport failure."""

    def __init__(self, message: str, code: str = 'E_CLIENT'):
        """`code` is the plugin's error code, or one of this client's."""
        super().__init__(message)
        self.code = code


class MenuNames(list):
    """Open menus' names, matched ignoring case: the engine's strings keep the first spelling it saw of a name.
    See: docs/fork/fo4_story_tests.md#menu-names
    """

    def __contains__(self, name) -> bool:
        """Whether a menu of `name` is open, in any case."""
        return str(name).lower() in (n.lower() for n in self)


class Bridge:
    """Connection to the in-game bridge, one client at a time.

    E_LOADING replies are asked again `loading_retries` times in all: the game's main thread answers nothing while it
    loads, or while Windows throttles it in the background.
    """

    def __init__(self, pipe: str, timeout: float = 10.0, loading_retries: int = 3, loading_retry_delay: float = 1.0):
        """A client for the pipe named `pipe`, not yet connected."""
        self.pipe_name = pipe
        self.timeout = timeout
        self.loading_retries = loading_retries
        self.loading_retry_delay = loading_retry_delay
        self._f = None
        self._next_id = 1

    def connect(self) -> 'Bridge':
        """Open the pipe; E_NO_PIPE when the game or its plugin isn't running."""
        try:
            self._f = open(self.pipe_name, 'r+b', buffering=0)
        except OSError as exc:
            raise BridgeError(f'could not connect to {self.pipe_name}: {exc}. Is the test game running?',
                              'E_NO_PIPE') from exc
        return self

    def close(self) -> None:
        """Close the pipe, if open."""
        if self._f:
            try:
                self._f.close()
            finally:
                self._f = None

    def __enter__(self) -> 'Bridge':
        """Connected, for a `with` block."""
        return self if self._f else self.connect()

    def __exit__(self, *exc) -> None:
        """Closes the pipe."""
        self.close()

    def request(self, cmd: str, **args) -> dict:
        """Send one command and return its `result`; BridgeError on any failure, E_LOADING only after the retries."""
        for left in range(self.loading_retries - 1, -1, -1):
            try:
                return self._request_once(cmd, **args)
            except BridgeError as exc:
                if exc.code != 'E_LOADING' or not left:
                    raise
                time.sleep(self.loading_retry_delay)
        raise BridgeError('request failed', 'E_INTERNAL')

    def _request_once(self, cmd: str, **args) -> dict:
        """One request and its reply, connecting first when needed."""
        if not self._f:
            self.connect()
        req = {'id': self._next_id, 'cmd': cmd}
        self._next_id += 1
        if args:
            req['args'] = args
        try:
            line = self._exchange((json.dumps(req) + '\n').encode('utf-8'))
        except OSError as exc:
            self.close()
            raise BridgeError(f'transport failure: {exc}', 'E_TRANSPORT') from exc
        try:
            resp = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BridgeError(f'malformed response: {line[:200]!r}', 'E_PROTOCOL') from exc
        if not resp.get('ok'):
            raise BridgeError(resp.get('error', 'unknown error'), resp.get('code', 'E_INTERNAL'))
        return resp.get('result', {})

    def _exchange(self, data: bytes) -> str:
        """Writes `data` and reads the reply line; past `timeout` seconds the read is cancelled, the pipe
        closed and E_TIMEOUT raised (a game hung mid-request keeps its pipe open but never answers)."""
        box = {}
        worker = threading.Thread(target=self._talk, args=(data, box), daemon=True)
        worker.start()
        worker.join(self.timeout)
        if worker.is_alive():
            ctypes.windll.kernel32.CancelIoEx(msvcrt.get_osfhandle(self._f.fileno()), None)
            self.close()
            raise BridgeError(f'no reply in {self.timeout:g} s: the game is hung', 'E_TIMEOUT')
        if 'error' in box:
            raise box['error']
        return box['line']

    def _talk(self, data: bytes, box: dict) -> None:
        """One write and reply line into `box` ('line', or 'error' with the OSError)."""
        try:
            self._f.write(data)
            box['line'] = self._readline()
        except OSError as exc:
            box['error'] = exc

    def _readline(self) -> str:
        """The next reply line, without its newline."""
        chunks = []
        while (b := self._f.read(1)) != b'\n':
            if not b:
                raise OSError('pipe closed by the game')
            chunks.append(b)
        return b''.join(chunks).decode('utf-8', 'replace')

    def ping(self) -> dict:
        """Whether the plugin answers at all, without its main thread."""
        return self.request('ping')

    def status(self) -> dict:
        """The game's state; `name in state['menus']` ignores case (MenuNames)."""
        state = self.request('status')
        state['menus'] = MenuNames(state.get('menus', []))
        return state

    def console(self, command: str, ref: 'str | int | None' = None) -> str:
        """Run a console command, with `ref` selected when given; what it printed."""
        args = {'command': command} if ref is None else {'command': command, 'ref': ref}
        return self.request('console', **args).get('output', '')
