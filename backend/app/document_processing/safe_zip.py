"""Defensive ZIP / XML handling for Office Open XML packages."""
import io
import zipfile

from lxml import etree

from app.core.config import settings


class UnsafeDocumentError(ValueError):
    pass


def open_safe_zip(data: bytes) -> zipfile.ZipFile:
    """Open a ZIP after checking entry count, total size, compression ratio and path traversal."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise UnsafeDocumentError("File is not a valid Office Open XML (ZIP) package") from exc
    infos = zf.infolist()
    if len(infos) > settings.MAX_ZIP_ENTRIES:
        raise UnsafeDocumentError("Package contains too many entries")
    total = 0
    for info in infos:
        name = info.filename
        if name.startswith("/") or ".." in name.split("/") or "\\" in name:
            raise UnsafeDocumentError("Package contains an unsafe entry path")
        total += info.file_size
        if info.compress_size and info.file_size / max(info.compress_size, 1) > settings.MAX_ZIP_RATIO and info.file_size > 1_000_000:
            raise UnsafeDocumentError("Package entry compression ratio is suspicious (possible ZIP bomb)")
    if total > settings.MAX_ZIP_UNCOMPRESSED_MB * 1024 * 1024:
        raise UnsafeDocumentError("Package uncompressed size exceeds the configured limit")
    return zf


def read_part(zf: zipfile.ZipFile, name: str, limit: int | None = None) -> bytes | None:
    try:
        info = zf.getinfo(name)
    except KeyError:
        return None
    limit = limit or settings.MAX_ZIP_UNCOMPRESSED_MB * 1024 * 1024
    with zf.open(info) as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise UnsafeDocumentError(f"Part {name} exceeds size limit")
    return data


_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False,
                          remove_blank_text=False, dtd_validation=False)


def parse_xml(data: bytes) -> etree._Element:
    """Parse XML with entity expansion, DTDs and network access disabled. DOCTYPE declarations are rejected."""
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise UnsafeDocumentError("XML part contains a DOCTYPE/ENTITY declaration, which is not allowed")
    try:
        return etree.fromstring(data, parser=_PARSER)
    except etree.XMLSyntaxError as exc:
        raise UnsafeDocumentError(f"Malformed XML part: {exc}") from exc
