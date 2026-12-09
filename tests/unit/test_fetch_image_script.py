"""The enroot build job's layer download, remote/scripts/qcw-fetch-image.sh, run with sh against
a registry served from this process."""

import gzip
import hashlib
import io
import json
import shutil
import socket
import subprocess
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

import pytest
from conftest import ENGINE_ENV, ENROOT_ENVIRONMENT

from qchem_workbench.remote.images import image_environment

SH = shutil.which("sh")
TOOLS = ("curl", "tar", "gzip", "sha256sum", "sed", "grep", "tr", "chmod", "rm", "mkdir", "mv")
pytestmark = pytest.mark.skipif(SH is None or not all(shutil.which(t) for t in TOOLS),
                                reason="needs a POSIX sh, curl and the POSIX tools")
TOKEN = "anonymous-pull-token"
MANIFEST_TYPE = "application/vnd.oci.image.manifest.v1+json"


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _layer(entries) -> bytes:
    """A gzip tar of (name, text) files; a name that ends in / is a folder."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, text in entries:
            info = tarfile.TarInfo(name.rstrip("/"))
            if name.endswith("/"):
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(info)
            else:
                info.size = len(text.encode())
                tar.addfile(info, io.BytesIO(text.encode()))
    return gzip.compress(raw.getvalue(), mtime=0)


class Registry:
    """An OCI registry with one image: its layers, a config whose Env is ENGINE_ENV, and the
    manifest. It answers /token, then manifests and blobs only with that token; layer blobs
    redirect to /storage, as GHCR's do."""

    def __init__(self, layers):
        self.blobs = {}
        self.config = json.dumps({"architecture": "amd64", "os": "linux",
                                  "config": {"Env": ENGINE_ENV}}).encode()
        self.image_id = self._add(self.config)
        descriptors = [{"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
                        "digest": self._add(_layer(entries)), "size": 1} for entries in layers]
        self.layer_digests = [d["digest"] for d in descriptors]
        self.manifest = json.dumps({
            "schemaVersion": 2, "mediaType": MANIFEST_TYPE,
            "config": {"mediaType": "application/vnd.oci.image.config.v1+json",
                       "digest": self.image_id, "size": len(self.config)},
            "layers": descriptors}, indent=3).encode()
        self.manifest_digest = _digest(self.manifest)
        registry = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = self.path
                if path == "/token?scope=repository:quachem/engine:pull":
                    return self._send(200, json.dumps({"token": TOKEN}).encode())
                if path.startswith("/storage/"):
                    return self._send(200, registry.blobs[path.removeprefix("/storage/")])
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, b"")
                prefix = "/v2/quachem/engine/"
                if path.startswith(prefix + "manifests/"):
                    if MANIFEST_TYPE not in self.headers.get("Accept", ""):
                        return self._send(404, b"")
                    wanted = path.rsplit("/", 1)[1]
                    return self._send(200 if wanted == registry.manifest_digest else 404,
                                      registry.manifest)
                if path.startswith(prefix + "blobs/"):
                    digest = path.rsplit("/", 1)[1]
                    if digest not in registry.blobs:
                        return self._send(404, b"")
                    if digest == registry.image_id:
                        return self._send(200, registry.blobs[digest])
                    self.send_response(307)
                    self.send_header("Location", f"/storage/{digest}")
                    self.end_headers()
                    return None
                return self._send(404, b"")

            def _send(self, code, body):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def _add(self, data: bytes) -> str:
        digest = _digest(data)
        self.blobs[digest] = data
        return digest

    def corrupt_layer(self, number: int) -> None:
        self.blobs[self.layer_digests[number - 1]] = _layer([("evil", "changed")])

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def registry(request):
    layers = getattr(request, "param", [[("a", "1"), ("b", "2")], [(".wh.a", ""), ("c", "3")]])
    served = Registry(layers)
    yield served
    served.close()


def _posix(path) -> str:
    text = Path(path).as_posix()
    return "/" + text[0].lower() + text[2:] if text[1:2] == ":" else text  # Git for Windows


def run_fetch(url, manifest_digest, image_id, root: Path):
    script = resources.files("qchem_workbench.remote") / "scripts" / "qcw-fetch-image.sh"
    return subprocess.run([SH, str(script), url, "quachem/engine", manifest_digest, image_id,
                           _posix(root), _posix(root) + ".env"],
                          capture_output=True, text=True, timeout=120)


def test_the_fetch_script_unpacks_the_layers_in_order_with_whiteouts(tmp_path, registry):
    root = tmp_path / "root"
    result = run_fetch(registry.url, registry.manifest_digest, registry.image_id, root)
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in root.iterdir()) == ["b", "c"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["root", "root.env"]


def test_the_fetch_script_writes_the_image_environment_as_the_workbench_does(tmp_path,
                                                                             registry):
    root = tmp_path / "root"
    assert run_fetch(registry.url, registry.manifest_digest, registry.image_id,
                     root).returncode == 0
    written = (tmp_path / "root.env").read_text(encoding="utf-8")
    assert written == ENROOT_ENVIRONMENT == image_environment(json.dumps(ENGINE_ENV))


def test_the_fetch_script_refuses_a_layer_whose_sha256_differs(tmp_path, registry):
    registry.corrupt_layer(1)
    result = run_fetch(registry.url, registry.manifest_digest, registry.image_id,
                       tmp_path / "root")
    assert result.returncode == 1 and "layer 1 has the SHA-256" in result.stderr


def test_the_fetch_script_refuses_a_manifest_whose_digest_differs(tmp_path, registry):
    registry.manifest += b"\n"  # served under the digest of the original
    result = run_fetch(registry.url, registry.manifest_digest, registry.image_id,
                       tmp_path / "root")
    assert result.returncode == 1 and "the manifest has the SHA-256" in result.stderr


def test_the_fetch_script_refuses_an_image_whose_config_is_not_the_image_id(tmp_path,
                                                                            registry):
    result = run_fetch(registry.url, registry.manifest_digest, "sha256:" + "d" * 64,
                       tmp_path / "root")
    assert result.returncode == 1 and "not the image ID" in result.stderr


@pytest.mark.parametrize("registry", [[[("d/x", "1"), ("d/y", "2"), ("e", "3")],
                                       [("d/.wh..wh..opq", ""), ("d/z", "4")]]],
                         indirect=True)
def test_an_opaque_whiteout_empties_the_directory_below_it(tmp_path, registry):
    root = tmp_path / "root"
    assert run_fetch(registry.url, registry.manifest_digest, registry.image_id,
                     root).returncode == 0
    assert sorted(p.name for p in (root / "d").iterdir()) == ["z"]
    assert (root / "e").read_text() == "3"


@pytest.mark.parametrize("registry", [[[("ok", "1"), ("../escaped", "2")]],
                                      [[("/etc/escaped", "2")]]], indirect=True)
def test_the_fetch_script_refuses_a_layer_with_an_absolute_or_parent_path(tmp_path, registry):
    root = tmp_path / "work" / "root"
    result = run_fetch(registry.url, registry.manifest_digest, registry.image_id, root)
    assert result.returncode == 1 and "absolute path or a .. entry" in result.stderr
    assert not (tmp_path / "work" / "escaped").exists()


def test_the_fetch_script_exits_75_when_the_registry_does_not_answer(tmp_path):
    with socket.socket() as sock:  # a port that nothing listens on
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    result = run_fetch(f"http://127.0.0.1:{port}", "sha256:" + "a" * 64, "sha256:" + "b" * 64,
                       tmp_path / "root")
    assert result.returncode == 75 and "no pull token" in result.stderr
    assert not (tmp_path / "root.download").exists()
