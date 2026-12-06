"""Keep the known rhwp origin stream separate from arbitrary OLE streams."""
from contextlib import nullcontext
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from hwp_print_alias import HWPX_ORIGIN_STREAM, verify_embedded_image_references, verify_self_contained_hwp


class HwpPrintAlias(unittest.TestCase):
    def check(self, marker, stream_name=HWPX_ORIGIN_STREAM, *, body=b"", local_field_sha256=None):
        header = bytearray(40)
        header[:len(b"HWP Document File")] = b"HWP Document File"
        header[35] = 5
        streams = {"FileHeader": bytes(header), "DocInfo": b"", "BodyText/Section0": body}
        if marker is not None:
            streams[stream_name] = marker
        package = SimpleNamespace(openstream=lambda name: BytesIO(streams[name]),
                                  listdir=lambda: [path.split("/") for path in streams])
        module = SimpleNamespace(DEFECT_INCORRECT=1, OleFileIO=lambda *_args, **_kwargs: nullcontext(package))
        with patch.dict(sys.modules, {"olefile": module}):
            verify_self_contained_hwp(b"", {}, local_field_sha256=local_field_sha256)

    def test_only_an_exact_known_marker_is_admitted(self):
        for marker in (None, b"1", b"2"):
            with self.subTest(marker=marker):
                self.check(marker)
        for marker in (b"", b"\x01", b"3", b"21"):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "Unsupported rhwp HWPX-origin marker"):
                self.check(marker)

    def test_previously_registered_alias_stream_is_still_accepted(self):
        self.check(b"1", "XhwpHwpxOrigin")

    def test_unused_images_must_be_separate_from_all_embedded_references(self):
        embedded_image = pack("<HHH", 1, 4, 3) + "png".encode("utf-16le")
        images = {"BinData/BIN0004.png", "BinData/BIN0001.JPG"}
        verify_embedded_image_references([embedded_image], images, {"BinData/BIN0001.JPG"})
        for unused in (set(), {"BinData/BIN0004.png"}, {"BinData/BIN0002.JPG"}):
            with self.subTest(unused=unused), self.assertRaisesRegex(ValueError, "references or expected unused"):
                verify_embedded_image_references([embedded_image], images, unused)
        with self.assertRaisesRegex(ValueError, "not embedded"):
            verify_embedded_image_references([bytes(2)], images, {"BinData/BIN0001.JPG"})

    def test_only_one_exact_local_click_here_field_is_admitted(self):
        click_here = b"klc%stored title field"
        click_record = pack("<I", 71 | len(click_here) << 20) + click_here
        digest = sha256(click_here).hexdigest()
        self.check(None, body=click_record, local_field_sha256=digest)
        with self.assertRaisesRegex(ValueError, "dynamic field"):
            self.check(None, body=click_record)
        with self.assertRaisesRegex(ValueError, "field differs"):
            self.check(None, body=click_record, local_field_sha256="a" * 64)
        for body in (b"", click_record * 2):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "Expected one"):
                self.check(None, body=body, local_field_sha256=digest)

        different_type = b"klh%other field type"
        different_record = pack("<I", 71 | len(different_type) << 20) + different_type
        with self.assertRaisesRegex(ValueError, "dynamic field"):
            self.check(None, body=different_record, local_field_sha256=sha256(different_type).hexdigest())
