"""Exact fixed paths backed by reviewed archived Print references."""

POLICY = "reviewed-archive-same-bytes-v1"

PAIRS = {
    "mydocs/pr/assets/issue7445/75544_pii_bunseok.hwpx": (
        "samples/task2097/75544_pii_bunseok.hwpx",
        "f429768ec02e5a849d08c06678cbee029fdc8618ca9e2bdcdbba485087fe71f1",
        "0fef38f44b3825f1c97869c2720112536504eaf30cec2a2d2af6d4399ffe8770",
    ),
    "mydocs/pr/assets/issue7445/rowbreak-problem-pages.hwp": (
        "samples/rowbreak-problem-pages.hwp",
        "10b6ab6548610e18c82ba78a1c844a00107fedbb28c195cb05e6fd20626d33ed",
        "2c49bda9cc21dc8b93b554d2607da241dd7e894657eb308ed823e7d44654e85c",
    ),
    "mydocs/pr/assets/legacy_chart_contracts_20261020/ansi-copy-only.hwpx": (
        "mydocs/pr/assets/legacy_chart_physical_layout_20261020/inputs/pension-title-ansi-only.hwpx",
        "c94a78437329110a9ae07d5f2900775ef2c21da93e4723178ea362f701f60a5e",
        "84a927f68c04910473fa31b91de54af8e501e2908f4f5fb980906ddcb163b012",
    ),
    "samples/issue7344/36312980_broken_cell_ladder_center.hwpx": (
        "samples/issue7344/original/36312980_seoul_approval.hwpx",
        "57e3acec05d3c856e931b5c4146fae6ecd3f96c6356fc7d6d99c501a83a34e21",
        "ef35e530d654dcbfc9c4f008e89b2280d7a297b0e7bbcb2f39efef344ea4532b",
    ),
    "samples/issue7344/36455985_no_lineseg_cell_spacing_before.hwpx": (
        "samples/issue7344/original/36455985_seoul_approval.hwpx",
        "9518b5ee4ca2c625b9b6ac8504def1915472bd7be60023eec9b79a4f38f045a2",
        "6b6dc687b810ab6a1f6def894334fcf9e2bde1084d1a7ad6bf38b1416fc2b8a7",
    ),
    "samples/issue7344/36494836_field_marker_tac_lines.hwpx": (
        "samples/issue7344/original/36494836_seoul_approval.hwpx",
        "4103c9e87b43bd783043c9d757d83179363e9ca5e50cc6c50bcea7220ac86358",
        "485e04ee4d309235cdbb0bcb345432c879391d850e1b4831a3d22136a2dbabde",
    ),
}


def matches(source, donor, source_sha256, pdf_sha256):
    return PAIRS.get(source) == (donor, source_sha256, pdf_sha256)
