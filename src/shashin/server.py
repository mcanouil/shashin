"""Serve a build folder on a free local port."""

import functools
import http.server
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO


class _Server(http.server.ThreadingHTTPServer):
    """Threading server whose backlog holds the burst of requests of a page.

    The default backlog of 5 drops some stylesheet requests, so a page never
    reaches the colour scheme that it was asked for.
    """

    request_queue_size = 128


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Handler that removes the base path from each URL and logs nothing."""

    def __init__(self, *args: object, prefix: str, **kwargs: object) -> None:
        self.prefix = prefix
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    def _inside_prefix(self) -> bool:
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        return (
            not self.prefix or path == self.prefix or path.startswith(self.prefix + "/")
        )

    def send_head(self) -> BinaryIO | None:
        """Answer 404 for a URL outside the prefix, as the deployed site does."""
        if not self._inside_prefix():
            self.send_error(404)
            return None
        return super().send_head()

    def translate_path(self, path: str) -> str:
        if self.prefix and path.startswith(self.prefix):
            path = path[len(self.prefix) :] or "/"
        return super().translate_path(path)

    def log_message(self, format: str, *args: object) -> None:
        """Discard request logs."""


@contextmanager
def serve(directory: Path, base_path: str) -> Iterator[str]:
    """Serve a folder under a URL prefix and yield the origin with the prefix.

    Args:
        directory: The folder to serve.
        base_path: The URL prefix under which the folder is served, for
            example `/quarto-atelier`, or an empty string.

    Yields:
        The origin of the server followed by the prefix, with no trailing slash.
    """
    prefix = base_path.rstrip("/")
    handler = functools.partial(_Handler, directory=str(directory), prefix=prefix)
    server = _Server(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}{prefix}"
    finally:
        server.shutdown()
        server.server_close()
