import unittest

from ktr_dashboard.demo import run_demo


class DemoPipelineTests(unittest.TestCase):
    def test_demo_runs_the_first_vertical_slice(self):
        result = run_demo()
        self.assertTrue(result["eligibility"]["eligible"])
        self.assertEqual(result["regime"]["state"], "risk_on")
        self.assertEqual(result["candidate"]["stage"], "triggered")
        self.assertTrue(result["event"]["accepted"])


if __name__ == "__main__":
    unittest.main()
