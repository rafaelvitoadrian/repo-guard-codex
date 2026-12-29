import unittest
from sample import retention_days


class Demo(unittest.TestCase):
    def test_retention(self):
        self.assertEqual(retention_days(), 7)
