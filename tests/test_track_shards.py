import copy
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from core import canonical, digest, manifest, read_json, write_json
from indexed_print import snapshot, snapshot_sha
from track_cohort import tracked_config
from track_shards import prepare, verify


class TrackShardTests(unittest.TestCase):
    def setUp(self):
        self.config = tracked_config()
        self.intake = snapshot(self.config["corpus_sha"], [])
        self.intake_hash = snapshot_sha(self.intake)
        env = patch.dict(os.environ, GITHUB_SHA="b" * 40, GITHUB_RUN_ID="1234", GITHUB_RUN_ATTEMPT="2")
        env.start()
        self.addCleanup(env.stop)

    def test_document_and_page_coverage_by_stage(self):
        config = copy.deepcopy(self.config)
        config["documents"] = config["documents"][:5]
        config["documents"][-1]["pages"] = 27
        pilot, *remaining = config["documents"]
        for stages in ([], ["pilot"], ["expanded"], ["pilot", "expanded"]):
            with self.subTest(stages=stages):
                plan, manifests = prepare(config, self.intake_hash, stages, 2, budget=3)
                expected = ([pilot] if "pilot" in stages else []) + (remaining if "expanded" in stages else [])
                observed = []
                for shard in plan["shards"]:
                    value = manifests[shard["stage"], shard["index"]]
                    docs = value["documents"]
                    self.assertEqual(shard["manifest_sha256"], digest(canonical(value)))
                    self.assertEqual(shard["documents"], [d["id"] for d in docs])
                    self.assertEqual(shard["reference_pages"], sum(d["pages"] for d in docs))
                    self.assertTrue(len(docs) == 1 or shard["reference_pages"] <= 3)
                    observed.extend(shard["documents"])
                self.assertCountEqual(observed, [d["id"] for d in expected])
        config["documents"][-1]["id"] = pilot["id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            prepare(config, self.intake_hash, ["pilot", "expanded"], 2)

    def test_omitted_duplicate_or_different_inputs_cannot_be_reused(self):
        expected, _ = prepare(self.config, self.intake_hash, ["pilot", "expanded"], 2)
        trusted = digest(canonical(expected))
        for groups in (expected["shards"][:-1], expected["shards"] * 2):
            changed = dict(expected, shards=groups)
            for value in (trusted, digest(canonical(changed))):
                with self.assertRaisesRegex(ValueError, "scope"):
                    verify(changed, value, expected)
        for config in (dict(self.config, engine_sha="a" * 40), dict(self.config, tag="devel")):
            changed, _ = prepare(config, self.intake_hash, ["pilot", "expanded"], 2)
            with self.assertRaisesRegex(ValueError, "scope"):
                verify(expected, trusted, changed)
        self.config["documents"][0]["pdf_sha256"] = "3" * 64
        changed, _ = prepare(self.config, self.intake_hash, ["pilot", "expanded"], 2)
        self.assertNotEqual(changed["shards"][0]["manifest_sha256"], expected["shards"][0]["manifest_sha256"])

    def test_plan_job_and_rerun_worker_use_pinned_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intake, plan, output = (root / name for name in ("intake.json", "plan.json", "corpus/manifest.json"))
            write_json(intake, self.intake)
            env = dict(os.environ, ENGINE_SHA=self.config["engine_sha"], TRACK_TAG=self.config["tag"],
                       INTAKE_SHA256=self.intake_hash, MEASURE_PILOT="true", MEASURE_EXPANDED="true",
                       PLAN_ATTEMPT="2", GITHUB_OUTPUT=str(root / "outputs"))

            def run(action, *args, success=True):
                result = subprocess.run([sys.executable, str(SCRIPTS / "track_shards.py"), action,
                                         str(intake), str(plan), *args], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, success, result.stderr)

            run("plan")
            env["SHARD_PLAN_SHA256"] = (root / "outputs").read_text().strip().removeprefix("sha256=")
            env["GITHUB_RUN_ATTEMPT"] = "3"
            run("verify", "--stage", "expanded", "--shard", "0", "--output", str(output))
            docs = manifest(output.parent, verify=False)["documents"]
            row = next(s for s in read_json(plan)["shards"] if s["stage"] == "expanded")
            self.assertEqual([d["id"] for d in docs], row["documents"])
            self.assertEqual(digest(canonical(read_json(output))), row["manifest_sha256"])
            for key, val in (("PLAN_ATTEMPT", "3"), ("INTAKE_SHA256", "0" * 64),
                             ("GITHUB_SHA", "c" * 40), ("MEASURE_EXPANDED", "false")):
                with self.subTest(key=key), patch.dict(env, {key: val}):
                    run("verify", success=False)
            run("verify", "--stage", "pilot", "--shard", "4", "--output", str(root / "missing"), success=False)
            self.assertFalse((root / "missing").exists())
