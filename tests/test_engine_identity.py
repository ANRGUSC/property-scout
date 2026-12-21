import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scout import campaign


class Identity(unittest.TestCase):
    def test_same_metadata_different_content_and_streaming(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(campaign._IMAGES, clear=True):
            path = Path(tmp) / "checker"
            with patch("scout.campaign.shutil.which", return_value=str(path)), \
                    patch.object(campaign, "_IMAGE_LIMIT", 6):
                for body in (b"abcdef", b"abcdef", b"abcdex", b"abcdexx", b"abcdefgh" * 40000):
                    path.write_bytes(body)
                    os.utime(path, (1000000000, 1000000000))
                    expected = hashlib.sha256(body).hexdigest()
                    for kind in ("ltl", "recover"):
                        self.assertEqual(campaign.engine_identity(kind), expected)
                self.assertEqual(len(campaign._IMAGES), 2)
                self.assertTrue(all(data == b"abcdex" for data, _ in campaign._IMAGES.values()))
