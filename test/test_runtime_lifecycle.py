from __future__ import annotations

import copy
import hashlib
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from unaltraweb_mcp import runtime_lifecycle as lifecycle


class ImageObservationTests(unittest.TestCase):
    """HOST-only contracts: mocked JSON does not evaluate Docker's Go template."""

    def test_image_format_looks_up_optional_labels_as_a_map(self):
        expected = ('{"id":{{json .Id}},"repo_digests":{{json .RepoDigests}},'
                    '"os":{{json .Os}},"architecture":{{json .Architecture}},'
                    '"source_revision":{{with index .Config "Labels"}}'
                    '{{json (index . "org.opencontainers.image.revision")}}{{else}}null{{end}}}')
        self.assertEqual(expected, lifecycle.IMAGE_FORMAT)
        self.assertNotIn(".Config.Labels", lifecycle.IMAGE_FORMAT)

    def test_mocked_revision_values_preserve_exact_identity_and_retention(self):
        image_id = "sha256:" + "a" * 64
        digests = ["registry.example/manual@sha256:" + f"{number:064x}" for number in range(34)]
        for revision in (None, "c" * 40, ""):
            with self.subTest(source_revision=revision):
                observed = {"id": image_id, "repo_digests": digests, "source_revision": revision,
                            "os": "linux", "architecture": "amd64"}
                process = SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="",
                                          timed_out=False, stdout_truncated=False, stderr_truncated=False)
                with patch.object(lifecycle, "run_process", return_value=process) as run:
                    result = lifecycle.inspect_image(image_id, image_id)
                run.assert_called_once_with(
                    ["docker", "image", "inspect", "--format", lifecycle.IMAGE_FORMAT, image_id],
                    timeout_seconds=10)
                self.assertEqual("matched", result["state"])
                self.assertEqual(image_id, result["observed_image_id"])
                self.assertEqual(revision, result["source_revision"])
                self.assertEqual(digests[:32], result["registry_digests"])
                self.assertEqual("linux", result["os"])
                self.assertEqual("amd64", result["architecture"])

    def test_mocked_mismatches_and_digest_membership_are_preserved(self):
        image_id, other_id = "sha256:" + "a" * 64, "sha256:" + "b" * 64
        digest_reference = "registry.example/manual@sha256:" + "d" * 64
        cases = (
            (other_id, "", [], "mismatch"),
            ("unaltraweb-manual-pdf:dev", other_id, [], "mismatch"),
            (digest_reference, image_id, [], "mismatch"),
            (digest_reference, image_id, [digest_reference], "matched"),
        )
        for reference, expected_id, digests, state in cases:
            with self.subTest(reference=reference, expected_id=expected_id, digests=digests):
                observed = {"id": image_id, "repo_digests": digests, "source_revision": None,
                            "os": "linux", "architecture": "amd64"}
                process = SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="",
                                          timed_out=False, stdout_truncated=False, stderr_truncated=False)
                with patch.object(lifecycle, "run_process", return_value=process):
                    result = lifecycle.inspect_image(reference, expected_id)
                self.assertEqual(state, result["state"])
                self.assertEqual(image_id, result["observed_image_id"])

    def test_mocked_observation_errors_remain_unknown(self):
        image_id = "sha256:" + "a" * 64
        base = dict(returncode=0, stdout=json.dumps({"id": image_id}), stderr="",
                    timed_out=False, stdout_truncated=False, stderr_truncated=False)
        failures = (
            {"returncode": 1, "stdout": "\n",
             "stderr": 'template parsing error: <.Config.Labels>: map has no entry for key "Labels"\n'},
            {"returncode": 124, "timed_out": True},
            {"stdout_truncated": True},
            {"stderr_truncated": True},
            {"stdout": "not JSON"},
            {"stdout": "[]"},
            {"stdout": json.dumps({"id": "sha256:" + "A" * 64})},
            {"stdout": json.dumps({"id": None})},
        )
        for failure in failures:
            with self.subTest(failure=failure):
                process = SimpleNamespace(**{**base, **failure})
                with patch.object(lifecycle, "run_process", return_value=process):
                    result = lifecycle.inspect_image(image_id)
                self.assertEqual("unknown", result["state"])
                self.assertIsNone(result["observed_image_id"])
        with patch.object(lifecycle, "run_process", side_effect=OSError("HOST mocked launch failure")):
            result = lifecycle.inspect_image(image_id)
        self.assertEqual("unknown", result["state"])
        self.assertIsNone(result["observed_image_id"])

    def test_mocked_missing_image_is_distinct_from_observation_error(self):
        image_id = "sha256:" + "a" * 64
        for message in ("No such image: " + image_id, "No such object: " + image_id):
            with self.subTest(message=message):
                process = SimpleNamespace(returncode=1, stdout="", stderr=message,
                                          timed_out=False, stdout_truncated=False, stderr_truncated=False)
                with patch.object(lifecycle, "run_process", return_value=process):
                    result = lifecycle.inspect_image(image_id)
                self.assertEqual("missing", result["state"])
                self.assertIsNone(result["observed_image_id"])

    def test_invalid_identity_requests_never_launch_observation(self):
        image_id = "sha256:" + "a" * 64
        for reference, expected_id in (("bad reference", ""),
                                       ("registry.example/manual@not-a-digest", ""),
                                       (image_id, "sha256:" + "A" * 64)):
            with self.subTest(reference=reference, expected_id=expected_id):
                with patch.object(lifecycle, "run_process") as run:
                    with self.assertRaises(ValueError):
                        lifecycle.inspect_image(reference, expected_id)
                run.assert_not_called()


class SessionLifecycleTests(unittest.TestCase):
    def test_unlabelled_local_image_retains_exact_identity_without_claiming_provenance(self):
        image_id = "sha256:" + "a" * 64
        observed = {"id": image_id, "repo_digests": [], "source_revision": None,
                    "os": "linux", "architecture": "amd64"}
        with patch.object(lifecycle, "_inspect", return_value=observed):
            result = lifecycle.inspect_image("unaltraweb-manual-pdf:dev", image_id)
            self.assertEqual("matched", result["state"])
            self.assertEqual(image_id, result["observed_image_id"])
            self.assertIsNone(result["source_revision"])
            self.assertEqual("mismatch", lifecycle.inspect_image("unaltraweb-manual-pdf:dev", "sha256:" + "b" * 64)["state"])

    def test_missing_daemon_socket_is_not_container_absence(self):
        result = SimpleNamespace(returncode=1, stdout="", stderr="dial unix /missing/docker.sock: no such file or directory",
                                 timed_out=False, stdout_truncated=False, stderr_truncated=False)
        with patch.object(lifecycle, "docker", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                lifecycle.inspect_container("a" * 64)

    def setUp(self):
        self.project = "/tmp/d0-consumer"
        self.project_id = hashlib.sha256(self.project.encode()).hexdigest()[:16]
        self.session = "a" * 32
        self.parent = "b" * 64

    def resource(self, role, *, running=True, cid=None):
        return {"id": cid or "c" * 64, "factory": "unaltraweb", "role": role, "project_id": self.project_id,
                "session_id": self.session, "running": running}

    def status(self, **kwargs):
        return lifecycle.session_status(self.project, self.session, self.parent, **kwargs)

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers")
    @patch.object(lifecycle, "inspect_container")
    def test_live_backend_is_not_removed_by_reap(self, inspect, resources, networks):
        parent = self.resource("stdio", cid=self.parent)
        inspect.return_value = parent
        resources.return_value = [parent, self.resource("preview")]
        with patch.object(lifecycle, "docker", side_effect=AssertionError("must not stop a live backend")):
            value = self.status(reap=True)
        self.assertEqual(value["state"], "connected")
        self.assertFalse(value["resources_released"])

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers")
    @patch.object(lifecycle, "inspect_container", return_value=None)
    def test_orphan_running_job_is_preserved(self, inspect, resources, networks):
        resources.return_value = [self.resource("manual-pdf")]
        with patch.object(lifecycle, "docker", side_effect=AssertionError("must preserve a busy job")):
            value = self.status(reap=True)
        self.assertEqual(value["state"], "busy")
        self.assertFalse(value["resources_released"])

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers")
    @patch.object(lifecycle, "inspect_container", return_value=None)
    def test_orphan_running_private_verifier_is_preserved(self, inspect, resources, networks):
        resources.return_value = [self.resource("practice-verifier")]
        with patch.object(lifecycle, "docker", side_effect=AssertionError("must preserve a busy verifier")):
            value = self.status(reap=True)
        self.assertEqual(value["state"], "busy")
        self.assertFalse(value["resources_released"])

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers", return_value=[])
    @patch.object(lifecycle, "inspect_container", return_value=None)
    def test_absence_is_required_for_release(self, inspect, resources, networks):
        self.assertTrue(self.status()["resources_released"])
        inspect.side_effect = RuntimeError("daemon unavailable")
        self.assertEqual(self.status()["state"], "unknown")
        self.assertFalse(self.status()["resources_released"])

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers")
    @patch.object(lifecycle, "inspect_container", return_value=None)
    def test_foreign_identity_is_not_cleanup_authority(self, inspect, resources, networks):
        foreign = self.resource("preview")
        foreign["session_id"] = "d" * 32
        resources.return_value = [foreign]
        with patch.object(lifecycle, "docker", side_effect=AssertionError("foreign removal")):
            self.assertFalse(self.status(reap=True)["ok"])

    @patch.object(lifecycle, "session_networks", return_value=[])
    @patch.object(lifecycle, "session_containers")
    @patch.object(lifecycle, "inspect_container", return_value=None)
    def test_only_exact_orphan_idle_resources_are_recovered(self, inspect, resources, networks):
        preview = self.resource("preview")
        resources.side_effect = [[preview], []]
        with patch.object(lifecycle, "remove_idle_container") as remove:
            value = self.status(reap=True)
        remove.assert_called_once_with(preview["id"], self.project_id, self.session)
        self.assertTrue(value["resources_released"])

    def exited_resource(self):
        return {**self.resource("stdio", running=False, cid=self.parent),
                "status": "exited", "daemon_init_pid": 0, "image_id": "sha256:" + "e" * 64,
                "mounts": [
                    {"Type": "bind", "Source": self.project, "Destination": self.project,
                     "RW": True, "Mode": "", "Propagation": "rprivate",
                     "Extra": {"flags": ["first", "second"]}},
                    {"Type": "bind", "Source": "/run/docker.sock", "Destination": "/var/run/docker.sock",
                     "RW": True, "Mode": "", "Propagation": "rprivate"},
                ]}

    def reap_exited(self, before, current, *, removal=None, remains=False):
        removal = removal or SimpleNamespace(returncode=0, timed_out=False, stdout_truncated=False,
                                             stderr_truncated=False)
        with patch.object(lifecycle, "session_networks", return_value=[]), \
                patch.object(lifecycle, "session_containers", side_effect=[[before], []]), \
                patch.object(lifecycle, "inspect_container", side_effect=[before, current, current if remains else None]) as inspect, \
                patch.object(lifecycle, "docker", return_value=removal) as docker:
            value = self.status(reap=True)
        return value, docker, inspect

    def test_exited_mount_order_is_irrelevant_without_losing_duplicate_records(self):
        before = self.exited_resource()
        before["mounts"].append(copy.deepcopy(before["mounts"][0]))
        current = copy.deepcopy(before)
        current["mounts"] = [current["mounts"][1], current["mounts"][2], current["mounts"][0]]
        originals = copy.deepcopy((before, current))
        value, docker, inspect = self.reap_exited(before, current)
        self.assertTrue(value["ok"], value)
        self.assertEqual(value["state"], "stopped")
        self.assertTrue(value["resources_released"])
        docker.assert_called_once_with(["rm", self.parent])
        self.assertEqual(inspect.call_count, 3, "Exact CID absence must be checked after removal")
        self.assertEqual((before, current), originals, "Comparison must not rewrite observations")

    def test_exited_mount_record_changes_are_refused(self):
        changes = {
            "Source": "/tmp/other-consumer", "Destination": "/different-target", "Type": "volume",
            "RW": False, "Mode": "ro", "Propagation": "shared", "Name": "new-field",
            "Extra": {"flags": ["second", "first"]},
        }
        for key, changed in changes.items():
            with self.subTest(field=key):
                before = self.exited_resource()
                current = copy.deepcopy(before)
                current["mounts"][0][key] = changed
                value, docker, _ = self.reap_exited(before, current)
                self.assertFalse(value["resources_released"])
                self.assertIn("changed during recovery", value["error"])
                docker.assert_not_called()
        for change in ("field-removed", "boolean-type", "duplicate-added", "record-removed", "multiplicity-changed"):
            with self.subTest(change=change):
                before = self.exited_resource()
                before["mounts"].append(copy.deepcopy(before["mounts"][0]))
                current = copy.deepcopy(before)
                if change == "field-removed":
                    del current["mounts"][0]["Propagation"]
                elif change == "boolean-type":
                    current["mounts"][0]["RW"] = 1
                elif change == "duplicate-added":
                    current["mounts"].append(copy.deepcopy(current["mounts"][0]))
                elif change == "record-removed":
                    current["mounts"].pop()
                else:
                    current["mounts"][2] = copy.deepcopy(current["mounts"][1])
                value, docker, _ = self.reap_exited(before, current)
                self.assertIn("changed during recovery", value["error"])
                docker.assert_not_called()

    def test_exited_identity_and_state_changes_are_refused(self):
        changes = {"id": "f" * 64, "factory": "other", "role": "manual-pdf", "project_id": "0" * 16,
                   "session_id": "0" * 32, "running": True, "status": "running", "daemon_init_pid": 123,
                   "image_id": "sha256:" + "f" * 64, "additional_observation": "changed"}
        for key, changed in changes.items():
            with self.subTest(field=key):
                before = self.exited_resource()
                current = copy.deepcopy(before)
                current[key] = changed
                value, docker, _ = self.reap_exited(before, current)
                self.assertIn("changed during recovery", value["error"])
                docker.assert_not_called()

    def test_exited_malformed_mount_observation_is_refused(self):
        for mounts in (None, {}, ["not-a-record"]):
            with self.subTest(mounts=mounts):
                before = self.exited_resource()
                current = copy.deepcopy(before)
                before["mounts"] = current["mounts"] = mounts
                value, docker, _ = self.reap_exited(before, current)
                self.assertFalse(value["ok"])
                self.assertFalse(value["resources_released"])
                docker.assert_not_called()

    def test_exited_removal_failure_is_distinct_from_changed_identity(self):
        for failure in ({"returncode": 1}, {"returncode": 124, "timed_out": True},
                        {"stdout_truncated": True}, {"stderr_truncated": True}):
            with self.subTest(failure=failure):
                observation = self.exited_resource()
                result = SimpleNamespace(**{**dict(returncode=0, timed_out=False, stdout_truncated=False,
                                                   stderr_truncated=False), **failure})
                value, docker, _ = self.reap_exited(observation, copy.deepcopy(observation), removal=result)
                self.assertFalse(value["resources_released"])
                self.assertIn("removal failed", value["error"])
                self.assertNotIn("changed", value["error"])
                docker.assert_called_once_with(["rm", self.parent])

    def test_exited_removal_success_requires_exact_cid_absence(self):
        observation = self.exited_resource()
        value, docker, _ = self.reap_exited(observation, copy.deepcopy(observation), remains=True)
        self.assertFalse(value["resources_released"])
        self.assertIn("removal is not confirmed", value["error"])
        docker.assert_called_once_with(["rm", self.parent])

    def test_exited_disappearance_before_removal_needs_no_rm(self):
        value, docker, _ = self.reap_exited(self.exited_resource(), None)
        self.assertTrue(value["resources_released"])
        docker.assert_not_called()
