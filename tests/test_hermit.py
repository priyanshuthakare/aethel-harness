from pathlib import Path
import unittest

from src.aethel.hermit_backend import container_args, pins


class HermitContainerTests(unittest.TestCase):
    def test_offline_container_only_mounts_new_output(self):
        output = Path.cwd() / "demo output"
        args = container_args("docker", "sha256:fixture", output, "aethel-test", "hermit")
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertIn("--read-only", args)
        self.assertEqual(args[args.index("--security-opt") + 1], "no-new-privileges")
        self.assertEqual(args[args.index("--user") + 1], "65534:65534")
        self.assertEqual(args[args.index("--pull") + 1], "never")
        self.assertEqual(args.count("--mount"), 1)
        self.assertEqual(args[args.index("--mount") + 1], f"type=bind,source={output},target=/out")
        self.assertEqual(args[-2:], ["sha256:fixture", "hermit"])

    def test_disallow_arbitrary_demo_and_mount_options(self):
        with self.assertRaises(ValueError):
            container_args("docker", "image", Path("output"), "run", "shell")
        with self.assertRaises(ValueError):
            container_args("docker", "image", Path("output,target=/opt"), "run", "harness2")

    def test_pins_are_full_commit_hashes(self):
        for name in ("hermit", "harness2", "codex"):
            self.assertRegex(pins()[name]["commit"], r"^[a-f0-9]{40}$")

