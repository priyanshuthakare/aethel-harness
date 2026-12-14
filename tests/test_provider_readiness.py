"""Cached readiness never performs discovery or republishes invalidated inventory."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel import provider_cache
from src.aethel.backends import NativeCLI


class ReadinessTests(unittest.TestCase):
    def test_cached_only_cold_warm_expired_and_discovery_generation(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(provider_cache, "model_cache_path", return_value=Path(tmp) / "models.json"), \
             patch.object(provider_cache, "status_cache_path", return_value=Path(tmp) / "status.json"), \
             patch.object(NativeCLI, "invoke", side_effect=AssertionError("Readiness started native discovery")):
            cache = provider_cache
            cache.invalidate("opencode")
            self.addCleanup(cache._MEMORY_MODELS.pop, ("opencode", ("opencode",)), None)
            cli = NativeCLI("opencode", executable="fixture")
            def lookup():
                return cli.models(detailed=True, cached_only=True, allowed_opencode_providers=("opencode",))
            self.assertEqual(lookup()["source"], "missing_fresh_catalog")
            generation = cache.model_generation("opencode")
            inventory = {"source": "fixture", "models": [{"id": "opencode/fixture", "executable": True}]}
            cache.put_cached_models("opencode", inventory, ("opencode",), generation=generation)
            self.assertTrue(lookup()["cached"])
            self.assertFalse(lookup()["models"][0]["executable"])
            with patch.object(cache.time, "time", return_value=time.time() + cache.MODEL_CACHE_TTL_SECONDS + 5):
                self.assertEqual(lookup()["source"], "missing_fresh_catalog")
            cache.invalidate("opencode")
            cache.put_cached_models("opencode", inventory, ("opencode",), generation=generation)
            self.assertEqual(lookup()["source"], "missing_fresh_catalog")

