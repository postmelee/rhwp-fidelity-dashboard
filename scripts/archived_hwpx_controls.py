"""Validate the filled local edit controls present in reviewed desktop Print originals."""

import re

from recovered_print_tables import HWPX_PARAGRAPH


XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
EXTERNAL_TEXT = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://|(?:^|\s)[A-Za-z]:[\\/]|\\\\[\w.-]+\\", re.MULTILINE)
FIELD_ATTRIBUTES = {"id", "fieldid", "editable", "dirty", "name", "type", "zorder"}


def field_identifier(node, start_attribute):
    ids = node.get(start_attribute, ""), node.get("fieldid", "")
    if not all(re.fullmatch(r"[0-9]+", value) for value in ids):
        raise ValueError("A local field does not have numeric start and end identifiers")
    return ids


def verify_field_start(node):
    if (set(node.attrib) - {"metaTag"} != FIELD_ATTRIBUTES or node.get("metaTag", "")
            or node.get("editable") not in {"0", "1"} or node.get("type") != "CLICK_HERE"
            or node.get("dirty") != "1" or node.get("zorder") != "-1"
            or EXTERNAL_TEXT.search(node.get("name", ""))):
        raise ValueError("The field differs from the reviewed filled local CLICK_HERE format")
    if len(node) != 1 or node[0].tag != HWPX_PARAGRAPH + "parameters":
        raise ValueError("The filled edit field contains unexpected data")
    params = node[0]
    if params.attrib != {"cnt": str(len(params)), "name": ""}:
        raise ValueError("The local edit field has unfamiliar parameter metadata")
    kinds = tuple((child.tag, child.get("name")) for child in params)
    required = ((HWPX_PARAGRAPH + "integerParam", "Prop"), (HWPX_PARAGRAPH + "stringParam", "Command"))
    if kinds not in (required, (*required, (HWPX_PARAGRAPH + "stringParam", "Direction"))):
        raise ValueError("The local edit field has unreviewed parameters")
    if (params[0].text != "9" or params[0].attrib != {"name": "Prop"}
            or any(len(child) or child.attrib.keys() - {"name", XML_SPACE}
                   or EXTERNAL_TEXT.search(child.text or "") for child in params[1:])):
        raise ValueError("A local edit field parameter is not an embedded scalar")
    command = params[1].text or ""
    if not command.startswith("Clickhere:set:") and ";" not in command:
        raise ValueError("The embedded local edit command has an unfamiliar format")


def verified_filled_field_nodes(root, validate_start=verify_field_start):
    """Return exactly the paired start and end elements for the reviewed local controls."""
    starts, verified = {}, set()
    for node in root.iter():
        if node.tag == HWPX_PARAGRAPH + "fieldBegin":
            validate_start(node)
            item = field_identifier(node, "id")
            if item in starts:
                raise ValueError("A local field start identifier is in use")
            starts[item] = node
        elif node.tag == HWPX_PARAGRAPH + "fieldEnd":
            item = field_identifier(node, "beginIDRef")
            if item not in starts or node.attrib.keys() != {"beginIDRef", "fieldid"} or len(node):
                raise ValueError("The local edit field end is not paired")
            verified.update((starts.pop(item), node))
    if starts:
        raise ValueError("The HWPX has unclosed local edit fields")
    return verified
