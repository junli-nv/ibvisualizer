"""Read saved scans and archive members without extracting files."""
import bz2
import gzip
import lzma
from pathlib import PurePosixPath
import tarfile
import zipfile
import zlib


def select_member(names, requested):
    if requested is not None:
        matches = [name for name in names if name == requested]
    else:
        names = [name for name in names
                 if not any(part.startswith('.') or part == '__MACOSX'
                            for part in PurePosixPath(name).parts)]
        candidates = [name for name in names
                      if PurePosixPath(name).suffix.lower() in ('.txt', '.json', '.log')
                      or PurePosixPath(name).name.lower() == 'iblinkinfo']
        matches = candidates or names
    if len(matches) != 1:
        listing = ', '.join(repr(name) for name in names[:20]) or '(none)'
        raise ValueError('Archive input must identify exactly one regular file; '
                         'use --input-member with its exact name. Members: ' + listing)
    return matches[0]


def read_input(path, member=None):
    """Return decoded text and its container/member provenance."""
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                entries = [entry for entry in archive.infolist()
                           if not entry.is_dir()
                           and (entry.external_attr >> 16) & 0o170000 != 0o120000]
                name = select_member([entry.filename for entry in entries], member)
                data = archive.read(next(entry for entry in entries if entry.filename == name))
                source = str(path) + '!' + name
        elif tarfile.is_tarfile(path):
            with tarfile.open(path, 'r:*') as archive:
                entries = [entry for entry in archive.getmembers() if entry.isfile()]
                name = select_member([entry.name for entry in entries], member)
                with archive.extractfile(next(entry for entry in entries if entry.name == name)) as stream:
                    data = stream.read()
                source = str(path) + '!' + name
        else:
            if member is not None:
                raise ValueError('--input-member requires a ZIP or tar archive')
            with path.open('rb') as stream:
                magic = stream.read(6)
            opener = (gzip.open if magic.startswith(b'\x1f\x8b') else
                      bz2.open if magic.startswith(b'BZh') else
                      lzma.open if magic.startswith(b'\xfd7zXZ\x00') else open)
            with opener(path, 'rb') as stream:
                data = stream.read()
            source = str(path)
        return data.decode('utf-8-sig'), source
    except (EOFError, lzma.LZMAError, tarfile.TarError, zipfile.BadZipFile, zlib.error,
            RuntimeError, NotImplementedError) as exc:
        raise ValueError('Cannot read compressed input: ' + str(exc)) from exc
