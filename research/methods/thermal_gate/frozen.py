"""Load the exact feature implementations and signed-off model bytes independently of the active checkout."""

import hashlib
import io
import os
import pickle
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DATA = Path(
    os.environ.get(
        "SFH_THERMAL_DATA",
        Path.home() / ".local/state/sfhackathon/research/thermal-gate",
    )
)
MODELS = Path(os.environ.get("SFH_THERMAL_MODELS", DATA))
PINS = {
    "v3": (
        "f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff",
        "8e92a83680d3bc51cdc4798ba8a8adf5a231ba035423aebe1f6ad734c0a45c99",
    ),
    "v4": (
        "ebce618b5ac127952044df3acb2fe3ba6618a8c2",
        "79991824c1a9c8ec782fc07168477df2e23e0af5f7b16f63bdd82822a0a6ff21",
    ),
}
ARTIFACTS = {
    "model.pkl": "581b7e12730760cb0d5d41410d8ac7ecb5c6f8e02f5e5547428dfc691cee31e0",
    "physical.pkl": "e6d0dbfd89b8279ddfa8b84beba66e6d255a2324183cc90bd40c6d73b4406d1f",
}


def pinned_strategy(name):
    """Load a Git blob in its own module, preserving any production strategy already imported."""
    revision, digest = PINS[name]
    raw = subprocess.check_output(
        ["git", "-C", str(REPO), "show", revision + ":src/strategy.py"]
    )
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected {name} feature implementation")
    alias = "thermal_gate_frozen_" + name
    if alias not in sys.modules:
        module = types.ModuleType(alias)
        sys.modules[alias] = module
        # The CLI-only connection symbol is also pinned inside this paper package.
        executable = raw.replace(
            b"from sfhackathon import connect", b"from connection import connect"
        )
        exec(
            compile(executable, revision + "/src/strategy.py", "exec"), module.__dict__
        )
    return sys.modules[alias]


def load_model(filename):
    """Verify the privately stored fitted bytes and remap their V4 dataclass to the immutable Git source."""
    raw = (MODELS / filename).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ARTIFACTS[filename]:
        raise ValueError("Fitted artifact checksum mismatch: " + filename)

    class ModelReader(pickle.Unpickler):
        def find_class(self, module, name):
            if module == "sfhackathon.strategy" and name == "FairValueModel":
                return pinned_strategy("v4").FairValueModel
            return super().find_class(module, name)

    return ModelReader(io.BytesIO(raw)).load()
