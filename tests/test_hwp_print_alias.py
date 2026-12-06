"""Keep the known rhwp origin stream separate from arbitrary OLE streams."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from hwp_print_alias import HWPX_ORIGIN_STREAM, verify_self_contained_hwp


class HwpPrintAlias(unittest.TestCase):
    def check(self, marker, stream_name=HWPX_ORIGIN_STREAM):
        header = bytearray(40)
        header[:len(b"HWP Document File")] = b"HWP Document File"
        header[35] = 5
        streams = {"FileHeader": bytes(header), "DocInfo": b"", "BodyText/Section0": b""}
        if marker is not None:
            streams[stream_name] = marker
        package = SimpleNamespace(openstream=lambda name: BytesIO(streams[name]),
                                  listdir=lambda: [path.split("/") for path in streams])
        module = SimpleNamespace(DEFECT_INCORRECT=1, OleFileIO=lambda *_args, **_kwargs: nullcontext(package))
        with patch.dict(sys.modules, {"olefile": module}):
            verify_self_contained_hwp(b"", {})

    def test_only_an_exact_known_marker_is_admitted(self):
        for marker in (None, b"1", b"2"):
            with self.subTest(marker=marker):
                self.check(marker)
        for marker in (b"", b"\x01", b"3", b"21"):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "Unsupported rhwp HWPX-origin marker"):
                self.check(marker)

    def test_previously_registered_alias_stream_is_still_accepted(self):
        self.check(b"1", "XhwpHwpxOrigin")
