"""Identify reference bytes recovered from PDF Save As exports."""


def pdf_export_origin(path_sha256, source_sha256, pdf_sha256):
    return _ORIGINS.get((path_sha256, source_sha256, pdf_sha256))


_ORIGINS = {
    # samples/hwpctl_ParameterSetID_Item_v1.2.hwp, archived beside its converter.
    ("44b04f8c4d4faf0bbd8e49af88df15de03d6c0fec073ee5ce7c6a3ca8b39f9ec",
     "76645c03f0372529bad746e9287cb04efc86c6b1aa57963caae4a1c3c004c39e",
     "b23d4836b9d1eb8dd9582e5541aeca34dfb54718d5829b21af4f7969085dd746"):
        "https://github.com/edwardkim/rhwp/blob/69a7078c3324105c21ac9340bc71900a41fda5c3/pdf/_convert.ps1",
}
