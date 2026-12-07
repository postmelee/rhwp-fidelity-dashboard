"""Match the archived Next10 formula fields to the separately printed HWPX twin."""

from io import BytesIO
import re
from struct import unpack_from

from hwp_print_alias import BLANK_STREAMS, verify_self_contained_hwp
from recovered_print_tables import HWPX_PARAGRAPH


FIELD_COUNT = 33
FORMULA_TOKEN = re.compile(r"(?:SUM|AVG|PRODUCT|SQRT|LN|MOD|ASIN|ROUND|ABS)(?=\()|"
                           r"(?:LEFT|ABOVE)(?=[),])|[A-F][1-9][0-9]*|[0-9]+(?:\.[0-9]+)?|[+*/,:()-]")
RESULT = re.compile(r"[0-9][0-9,]*(?:\.[0-9]+)?|잘못된 계산식")
PARAMETERS = (("integerParam", "Prop"), ("stringParam", "Command"), ("stringParam", "Formula"),
              ("stringParam", "ResultFormat"), ("stringParam", "LastResult"))


def split_command(command):
    formula, separator, other = command.partition("??")
    result_format, last_separator, last_result = other.partition(";;")
    expr = formula[1:]
    if (not separator or not last_separator or not formula.startswith("=") or not expr
            or "".join(FORMULA_TOKEN.findall(expr)) != expr
            or result_format not in {"%g,", "%.2f,"} or not RESULT.fullmatch(last_result)):
        raise ValueError("The Next10 calculation is outside the reviewed internal table formula format")
    return formula, result_format, last_result


def binary_field(data):
    if len(data) < 19:
        raise ValueError("Truncated Next10 HWP formula field")
    flags, extra, units = unpack_from("<IBH", data, 4)
    end = 11 + 2 * units
    if flags or extra or len(data) != end + 8 or bytes(data[end + 4:]) != bytes(4):
        raise ValueError("Unexpected Next10 HWP formula field flags or tail")
    command = bytes(data[11:end]).decode("utf-16-le")
    split_command(command)
    return unpack_from("<I", data, end)[0], command


def xml_field(node):
    if (node.attrib.keys() != {"id", "fieldid", "type", "name", "editable", "dirty"}
            or tuple(node.get(key) for key in ("type", "name", "editable", "dirty")) != ("FORMULA", "", "0", "0")
            or len(node) != 1 or node[0].tag != HWPX_PARAGRAPH + "parameters"
            or node[0].attrib != {"cnt": "5", "name": ""}):
        raise ValueError("The Next10 HWPX formula metadata differs")
    params = node[0]
    if (tuple((child.tag, child.get("name")) for child in params)
            != tuple((HWPX_PARAGRAPH + tag, name) for tag, name in PARAMETERS)
            or any(len(child) or child.attrib.keys() != {"name"} for child in params)):
        raise ValueError("The Next10 HWPX formula parameters differ")
    prop, command, *expanded = [child.text or "" for child in params]
    if prop != "8" or tuple(expanded) != split_command(command):
        raise ValueError("The Next10 HWPX formula command does not match its parameters")
    return int(node.get("id")), command


def verify_sources(hwp, hwpx, revision, read, verify_hwpx):
    import olefile

    blank = {stream: read(revision, "src/parser/hwpx/blank2010_assets/" + filename)
             for stream, filename in BLANK_STREAMS.items()}
    with olefile.OleFileIO(BytesIO(hwp), raise_defects=olefile.DEFECT_INCORRECT) as source:
        script = source.openstream("Scripts/DefaultJScript").read(21)
    if script != bytes(16) + bytes([255]) * 4:
        raise ValueError("The Next10 HWP carries more than the empty script record")
    blank["Scripts/DefaultJScript"] = script
    binary, xml = [], []
    verify_self_contained_hwp(hwp, blank, validate_formula=lambda data: binary.append(binary_field(data)))
    verify_hwpx(hwpx, local_field_count=FIELD_COUNT, validate_contextual_start=lambda node: xml.append(xml_field(node)),
                accept_empty_layout_field=True)
    if len(binary) != FIELD_COUNT or len({identifier for identifier, _ in binary}) != FIELD_COUNT or binary != xml:
        raise ValueError("The 33 local formulas must have the same IDs, commands and order in both originals")
