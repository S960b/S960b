"""Pinned import of verified Stage 33C actor adapter. No caller-selected role."""
from __future__ import annotations
import hashlib
import importlib.util
from pathlib import Path

ACTOR_FILE = Path('/home/kali/hermes-pg-stage33c-shadow-tunnel/actor_adapter.py')
ACTOR_SHA256 = 'e01e3ee9c00e85e2a24c1b41a14cc0b70668de460e661ca73adc4a282f2855c9'


def actor_classes():
    if (ACTOR_FILE.is_symlink() or not ACTOR_FILE.is_file() or
        hashlib.sha256(ACTOR_FILE.read_bytes()).hexdigest() != ACTOR_SHA256):
        raise RuntimeError('PINNED_STAGE33C_ADAPTER_MISMATCH')
    spec = importlib.util.spec_from_file_location('stage33e_actor_adapter', str(ACTOR_FILE))
    if spec is None or spec.loader is None:
        raise RuntimeError('ADAPTER_IMPORT_UNAVAILABLE')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ChatGPTActorDB, module.AgentActorDB
