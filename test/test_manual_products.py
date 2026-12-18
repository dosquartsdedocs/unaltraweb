import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from unaltraweb_mcp import manual_products, site_tools


class ManualProductPathsTest(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.git("init", "--quiet")
        self.git("remote", "add", "origin", "git@github.com:example/course.git")
        (self.root / ".gitignore").write_text("dist/\nsandbox/\n")
        (self.root / "_config.yml").write_text("unaltraweb:\n  site_profile: unaltremanual\n")
        self.config = self.root / manual_products.CONFIG
        self.config.parent.mkdir()
        seed = Path(manual_products.__file__).parent / "scaffolds/profiles/unaltremanual" / manual_products.CONFIG
        self.data = json.loads(seed.read_bytes())
        self.save()
        self.git("add", manual_products.CONFIG)
        self.stage = self.root / "sandbox/edition"
        self.stage.mkdir(parents=True)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def save(self):
        self.config.write_text(json.dumps(self.data))
        return hashlib.sha256(self.config.read_bytes()).hexdigest()

    def remote(self):
        self.data["consumer_repository"] = {"remote": "origin", "repository": "example/course", "host": "github.com"}
        self.s3 = {"driver": "s3", "bucket": "course", "endpoint": "https://s3.example.org",
                   "region": "eu", "auth_ref": "course-host", "audiences": ["private"], "visibility": "private"}
        self.data["targets"]["s3"] = self.s3
        self.data["routes"]["itemarium"] = {"target": "s3", "folder": "itemarium"}
        self.data["routes"]["data_teams"] = {"target": "s3", "folder": "data_teams"}
        return self.save()

    def product(self, name="bank.zip", audience="private", project_id="course"):
        output = self.stage / name
        output.parent.mkdir(exist_ok=True, parents=True)
        output.write_bytes(b"selected native export")
        evidence = self.stage / "proof.txt"
        evidence.write_bytes(b"producer proof")
        rows = [{"path": p.relative_to(self.stage).as_posix(), "role": role, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                 "bytes": p.stat().st_size, "media_type": mime}
                for p, role, mime in ((output, "output", "application/zip"), (evidence, "evidence", "text/plain"))]
        manifest = self.stage / "product.json"
        manifest.write_text(json.dumps({"kind": "gacontext.product-manifest", "schema_version": 1,
                            "project_id": project_id, "product_id": "selected", "audience": audience,
                            "producer": {"name": "course", "version": "1", "revision": "git:" + "0" * 40}, "files": rows}))
        return {"expected_sha256": self.save(), "manifest": manifest.relative_to(self.root).as_posix(),
                "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}

    def plan(self, function="", **kwargs):
        return site_tools.manual_product_plan(self.root, function, **kwargs)

    def test_scaffold_defaults_to_local_destinations_and_needs_no_remote(self):
        self.git("remote", "remove", "origin")
        result = self.plan()
        self.assertTrue(result["ok"], result)
        self.assertEqual(set(result["routes"]), {"manual", "practices", "assignments", "data_teams", "exams", "itemarium", "sources"})
        self.assertEqual(result["routes"]["exams"]["assessment_layout"], "practical-exams")
        self.assertEqual(result["routes"]["itemarium"]["assessment_layout"], "itemarium-exports")
        self.assertEqual(result["routes"]["itemarium"]["folder"], "sandbox/itemarium")
        self.assertIsNone(result["routes"]["manual"]["publication_policy"])
        self.assertFalse((self.root / "dist").exists())

    def test_private_export_plans_only_selected_bytes(self):
        self.remote()
        plan = self.plan("itemarium", **self.product())
        self.assertTrue(plan["ok"], plan)
        self.assertFalse(plan["publication_performed"])
        self.assertFalse(plan["credentials_resolved"])
        self.assertEqual([row["destination"] for row in plan["files"]], ["itemarium/bank.zip"])
        route = plan["routes"]["itemarium"]
        self.assertEqual(route["publication_policy"]["targets"]["s3"], {**self.s3, "prefix": "itemarium"})
        (self.stage / "bank.zip").write_bytes(b"changed")
        self.assertFalse(self.plan("itemarium", expected_sha256=plan["config_sha256"],
                                   manifest="sandbox/edition/product.json", manifest_sha256=plan["manifest_sha256"])["ok"])

    def test_github_release_and_audience(self):
        self.remote()
        self.data["targets"]["release"] = {"driver": "github-release", "repository": "example/editions", "release": "v1",
                                          "auth_ref": "public-release", "visibility": "public", "audiences": ["public"]}
        self.data["routes"]["manual"] = {"target": "release"}
        self.assertFalse(self.plan("manual", **self.product())["ok"])
        result = self.plan("manual", **self.product("course.pdf", audience="public"))
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result["files"]), 2)
        self.assertEqual(result["release_manifest_asset"], "product-" + result["manifest_sha256"] + ".json")
        self.data["routes"]["itemarium"] = {"target": "release"}
        self.save()
        self.assertFalse(self.plan()["ok"])

    def test_collisions_binding_scope_and_policy_pins(self):
        self.remote()
        args = self.product("zone/team.zip")
        self.assertFalse(self.plan("data_teams", **args)["ok"])
        self.assertFalse(self.plan("missing", **args)["ok"])
        self.assertFalse(self.plan("manual", **{**args, "expected_sha256": "0"*64})["ok"])
        self.assertFalse(self.plan("itemarium", **{**args, "manifest": "../product.json"})["ok"])
        self.assertFalse(self.plan("itemarium", **self.product(project_id="other"))["ok"])
        self.data["routes"]["data_teams"]["folder"] = "itemarium/nested"
        self.save()
        self.assertFalse(self.plan()["ok"])
        self.data["routes"]["data_teams"]["folder"] = "data_teams"
        self.s3["bucket"] = "another-course"
        self.save()
        self.assertFalse(self.plan()["ok"])

    def annual(self):
        self.remote()
        for function, layout in (("exams", "practical-exams"), ("itemarium", "itemarium-exports")):
            self.data["routes"][function] = {"target": "s3", "folder": function, "assessment_layout": layout}
        (self.root / "_config.yml").write_text("exclude: [practiques/, sandbox/, dist/]\nunaltraweb:\n  site_profile: unaltremanual\n")
        return self.save()

    def selection(self, path, content):
        output = self.root / path
        output.parent.mkdir(exist_ok=True, parents=True)
        output.write_bytes(content)
        return {"expected_sha256": self.save(), "assessment": path, "assessment_sha256": hashlib.sha256(content).hexdigest()}

    def test_explicit_moodle_and_pdf_selections_keep_native_names_and_annualities(self):
        self.annual()
        keys = set()
        for year in ("2025-2026", "2026-2027"):
            for kind, name in (("moodle", "Banc original.xml"), ("tests", "Test final.pdf")):
                edition = f"{year}/ordinaria/mapa/r2/ca"
                args = self.selection(f"sandbox/assessments/exports/{edition}/{kind}/{name}", b"selected bytes")
                result = self.plan("itemarium", **args)
                self.assertTrue(result["ok"], result)
                key = f"itemarium/{kind}/{edition}/{name}"
                self.assertEqual([row["destination"] for row in result["files"]], [key])
                self.assertEqual(result["product_manifest"]["audience"], "private")
                self.assertEqual(result["product_manifest"]["files"][0]["sha256"], args["assessment_sha256"])
                self.assertFalse(result["publication_performed"])
                keys.add(key)
                self.assertFalse(self.plan("itemarium", **{**args, "assessment_sha256": "0"*64})["ok"])
        self.assertEqual(len(keys), 4)
        for suffix in ("moodle/test.pdf", "tests/bank.xml", "moodle/sub/bank.xml"):
            args = self.selection("sandbox/assessments/exports/2026-2027/ordinaria/mapa/r2/ca/" + suffix, b"wrong")
            self.assertFalse(self.plan("itemarium", **args)["ok"])
        self.assertFalse(self.plan("itemarium", **self.product("moodle/reserved.xml"))["ok"])
        self.assertTrue(self.plan("itemarium", **self.product())["ok"])

    def test_sealed_solution_cannot_be_substituted_or_planned_for_public_release(self):
        self.annual()
        edition = "2026-2027/extra/mapa/r1/ca"
        job = f"sandbox/assessments/renders/{edition}/solution/review"
        pdf = self.selection(f"{job}/outputs/RESOLUCIO.pdf", b"private solution")
        receipt = {"schema_version": 1, "kind": "private-exam-pdf", "version": "r1", "exam_repository": "github.com/example/course",
                   "source": f"sandbox/assessments/sources/{edition}/solution.md",
                   "artifacts": {"outputs/RESOLUCIO.pdf": pdf["assessment_sha256"]}}
        args = self.selection(f"{job}/receipt.json", json.dumps(receipt).encode())
        result = self.plan("exams", **args)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["files"][0]["destination"], "exams/" + edition + "/RESOLUCIO.pdf")
        self.assertEqual(result["product_manifest"]["native"]["manifest_sha256"], args["assessment_sha256"])
        self.assertFalse(self.plan("itemarium", **args)["ok"])
        other = self.selection(args["assessment"], json.dumps({**receipt, "exam_repository": "github.com/other/course"}).encode())
        self.assertFalse(self.plan("exams", **other)["ok"])
        args = self.selection(args["assessment"], json.dumps(receipt).encode())
        self.assertFalse(self.plan("exams", **self.product("receipt.pdf"))["ok"])
        moved = self.selection(args["assessment"].replace("/solution/", "/statement/"), json.dumps(receipt).encode())
        self.assertFalse(self.plan("exams", **moved)["ok"])
        (self.root / pdf["assessment"]).write_bytes(b"edited")
        self.assertFalse(self.plan("exams", **args)["ok"])
        self.data["targets"]["public"] = {"driver": "github-release", "repository": "example/course",
                                          "release": "v1", "auth_ref": "ci", "visibility": "public", "audiences": ["public"]}
        self.data["routes"]["exams"] = {"assessment_layout": "practical-exams", "target": "public"}
        self.save()
        self.assertFalse(self.plan()["ok"])
