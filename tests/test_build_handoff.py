import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import adapter
from build_handoff_canary import PRODUCTS, identity, install
from core import canonical, digest, safe_file, write_json


class HandoffTests(unittest.TestCase):
    def test_pinned_worker_build_and_mismatched_inputs(self):
        config = {"engine_sha": "a" * 40}
        docs = [{"id": "test"}]
        env = {"GITHUB_SHA": "b" * 40, "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"}
        with TemporaryDirectory() as folder, patch.dict(os.environ, env):
            root = Path(folder)
            repo, bundle = root / "repo", root / "bundle"
            bundle.mkdir()
            for name, relative in dict(PRODUCTS, cargo="Cargo.lock", npm="rhwp-studio/package-lock.json").items():
                dest = repo / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(name.encode())
                if name in PRODUCTS:
                    (bundle / name).write_bytes(dest.read_bytes())
            original = adapter.build_identity(repo)
            record = {"schema_version": 1, "source": identity(config, 1), "manifest_sha256": digest(canonical(docs)),
                      "build_sha256": original, "products": {k: digest(k.encode()) for k in PRODUCTS}}
            write_json(bundle / "receipt.json", record)
            trusted = digest(canonical(record))
            for relative in PRODUCTS.values():
                (repo / relative).unlink()
            self.assertEqual(install(repo, bundle, docs, config, trusted, 1), record)
            self.assertEqual(adapter.build_identity(repo), original)
            self.assertTrue(os.access(safe_file(repo, PRODUCTS["native"]), os.X_OK))
            for wrong, attempt, group in (("0" * 64, 1, docs), (trusted, 2, docs), (trusted, 1, [])):
                with self.assertRaisesRegex(ValueError, "receipt"):
                    install(repo, bundle, group, config, wrong, attempt)
            (bundle / "wasm").write_bytes(b"changed wasm")
            with self.assertRaisesRegex(ValueError, "engine files"):
                install(repo, bundle, docs, config, trusted, 1)
            (bundle / "wasm").write_bytes(b"wasm")
            (repo / "Cargo.lock").write_bytes(b"changed lock")
            with self.assertRaisesRegex(ValueError, "checkout"):
                install(repo, bundle, docs, config, trusted, 1)
