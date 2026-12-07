"""Audit the annotation controls and matching PDF links in the two #9074 originals."""

from collections import Counter
import ctypes
from hashlib import sha256
from urllib.parse import urlsplit

from archived_hwpx_controls import EXTERNAL_TEXT, FIELD_ATTRIBUTES, HWPX_PARAGRAPH, XML_SPACE


ARCHIVED_ANNOTATION_TYPES = {
    "samples/issue9026/press_release_repeated_hidden_end.hwpx": Counter({"CLICK_HERE": 1, "HYPERLINK": 1}),
    "samples/issue9026/press_release_orphan_hidden_end.hwpx": Counter({
        "CLICK_HERE": 1, "PROOFREADING_MARKS_ATTACH": 1, "PROOFREADING_MARKS_SIGN": 4}),
}
PROOFREADING = {
    "PROOFREADING_MARKS_ATTACH": ("$RevisionAttach;", "1", "1"),
    "PROOFREADING_MARKS_SIGN": ("$RevisionSign;1;", "0", "-1"),
}


class ArchivedAnnotations:
    def __init__(self, path):
        self.expected = ARCHIVED_ANNOTATION_TYPES[path]
        self.seen = Counter()
        self.links = set()

    def check_field_start(self, node):
        control_type = node.get("type")
        if (control_type not in self.expected or node.attrib.keys() - {"metaTag"} != FIELD_ATTRIBUTES
                or node.get("metaTag", "") or node.get("editable") not in {"0", "1"}
                or EXTERNAL_TEXT.search(node.get("name", ""))):
            raise ValueError("The original contains an unreviewed contextual edit control")
        if not len(node) or node[0].tag != HWPX_PARAGRAPH + "parameters":
            raise ValueError("The archived control has no embedded parameters")
        params = node[0]
        if (params.attrib != {"cnt": str(len(params)), "name": ""}
                or any(len(e) or e.attrib.keys() - {"name", XML_SPACE} or e.tag != HWPX_PARAGRAPH + (
                    "integerParam" if e.get("name") == "Prop" else "stringParam") for e in params)):
            raise ValueError("The archived control has non-scalar parameters")
        values = {e.get("name"): (e.text or "").strip() for e in params}
        if len(values) != len(params) or any(EXTERNAL_TEXT.search(value) for key, value in values.items() if key != "Path"):
            raise ValueError("The archived control repeats a parameter or refers to another external resource")
        flags = node.get("dirty"), node.get("zorder")
        self.seen[control_type] += 1
        if control_type == "CLICK_HERE":
            if (values.keys() != {"Prop", "Command", "Direction", "HelpState"} or values["Prop"] != "9"
                    or not values["Command"].startswith("Clickhere:set:") or flags != ("1", "-1") or len(node) not in {1, 2}):
                raise ValueError("The filled edit field has unreviewed context")
            if len(node) == 2:
                label = node[1]
                if label.tag != HWPX_PARAGRAPH + "metaTag" or label.attrib or len(label) or EXTERNAL_TEXT.search(label.text or ""):
                    raise ValueError("The filled edit field references a nonlocal metadata tag")
            return
        if len(node) != 1:
            raise ValueError("An annotation field has unexpected embedded markup")
        if control_type in PROOFREADING:
            command, dirty, zorder = PROOFREADING[control_type]
            if values != {"Prop": "0", "Command": command} or flags != (dirty, zorder):
                raise ValueError("The edit mark differs from the archived local proofreading command")
            return
        if values.keys() != {"Prop", "Command", "Path", "Category", "TargetType", "DocOpenType"} or (
                values["Prop"], flags) != ("0", ("1", "-1")):
            raise ValueError("The archived hyperlink uses unexpected controls")
        target = urlsplit(values["Path"])
        if target.scheme not in {"http", "https"} or not target.netloc or target.username or target.password:
            raise ValueError("The archived hyperlink is outside the reviewed PDF annotation format")
        self.links.add(sha256(values["Path"].encode()).hexdigest())

    def verify_pdf_annotations(self, document):
        if self.seen != self.expected or len(self.links) != self.expected["HYPERLINK"]:
            raise ValueError("The source contains a different set of reviewed annotation controls")
        if set(pdf_uri_digests(document)) != self.links:
            raise ValueError("The source and PDF do not carry the same hyperlink annotations")


def pdf_uri_digests(document):
    from pypdfium2 import raw

    found = []
    for index in range(len(document)):
        page = document[index]
        try:
            position, link = ctypes.c_int(), raw.FPDF_LINK()
            while raw.FPDFLink_Enumerate(page.raw, ctypes.byref(position), ctypes.byref(link)):
                action = raw.FPDFLink_GetAction(link)
                if not action:
                    continue
                kind = raw.FPDFAction_GetType(action)
                if kind == raw.PDFACTION_GOTO:
                    continue
                if kind != raw.PDFACTION_URI:
                    raise ValueError("The Print has an unexpected link action")
                size = raw.FPDFAction_GetURIPath(document.raw, action, None, 0)
                if size == 0 or size > 4096:
                    raise ValueError("An archived PDF link has an unexpected encoding length")
                buffer = ctypes.create_string_buffer(size)
                if raw.FPDFAction_GetURIPath(document.raw, action, buffer, size) != size:
                    raise ValueError("An archived PDF link could not be read")
                found.append(sha256(buffer.value).hexdigest())
        finally:
            page.close()
    return found
