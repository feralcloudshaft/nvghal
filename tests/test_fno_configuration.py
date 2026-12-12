import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ktr_dashboard.fno_runtime import load_config,readiness


class ConfigurationTests(unittest.TestCase):
    def test_readiness_accepts_the_broker_adapters_access_token_name(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ',{'UPSTOX_ACCESS_TOKEN':'test-only'},clear=True):
            status=readiness(Path(directory),load_config())
            self.assertTrue(status['broker_credentials_configured'])
            self.assertNotIn('broker_credentials_missing',status['failures'])
            self.assertFalse(status['live_ready'])

    def test_unknown_provider_cannot_inherit_another_providers_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.json';path.write_text(json.dumps({'provider':'not-a-provider'}))
            with self.assertRaises(ValueError):load_config(path)


if __name__=='__main__':unittest.main()
