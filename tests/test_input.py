"""Compressed import and archive selection without filesystem extraction."""
import bz2
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
import lzma
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

from fixture import fabric
from ibvisualizer.cli import main
from ibvisualizer.input import read_input
from ibvisualizer.parser import parse


class InputTests(unittest.TestCase):
    def test_stream_compression_detected_by_content_and_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scan.data'
            for compress in (gzip.compress, bz2.compress, lzma.compress):
                with self.subTest(compress=compress.__module__):
                    path.write_bytes(compress(('\ufeff' + fabric()).encode()))
                    text, source = read_input(path)
                    self.assertEqual(len(parse(text)['links']), 6)
                    self.assertEqual(source, str(path))

    def test_zip_single_candidate_and_explicit_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scans.zip'
            with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('day1/', '')
                archive.writestr('__MACOSX/._scan.txt', 'metadata')
                archive.writestr('README.md', 'instructions')
                symlink = zipfile.ZipInfo('link.txt')
                symlink.create_system = 3
                symlink.external_attr = 0o120777 << 16
                archive.writestr(symlink, '/etc/passwd')
                archive.writestr('day1/iblinkinfo.txt', fabric())
            text, source = read_input(path)
            self.assertEqual(text, fabric())
            self.assertEqual(source, str(path) + '!day1/iblinkinfo.txt')
            with zipfile.ZipFile(path, 'a') as archive:
                archive.writestr('day2/iblinkinfo.txt', fabric(swapped=True))
            with self.assertRaisesRegex(ValueError, '--input-member'):
                read_input(path)
            self.assertEqual(read_input(path, 'day2/iblinkinfo.txt')[0], fabric(swapped=True))
            with self.assertRaises(ValueError):
                read_input(path, 'missing.txt')
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['scans.zip'])

    def test_tar_variants_skip_links_and_keep_member_origin(self):
        for mode, suffix in [('w', '.tar'), ('w:gz', '.tgz'), ('w:bz2', '.tbz2'), ('w:xz', '.txz')]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / ('scan' + suffix)
                with tarfile.open(path, mode) as archive:
                    entry = tarfile.TarInfo('scan/iblinkinfo.txt')
                    data = fabric().encode(); entry.size = len(data)
                    archive.addfile(entry, io.BytesIO(data))
                    link = tarfile.TarInfo('outside.txt'); link.type = tarfile.SYMTYPE; link.linkname = '/etc/passwd'
                    archive.addfile(link)
                self.assertEqual(read_input(path), (fabric(), str(path) + '!scan/iblinkinfo.txt'))
                self.assertEqual(read_input(path, 'scan/iblinkinfo.txt')[0], fabric())
                self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_cli_selected_archive_text_exports_member_provenance(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder); path = root / 'scans.zip'; out = root / 'out.json'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('first.txt', fabric())
                archive.writestr('second.txt', fabric(swapped=True))
            self.assertEqual(main(['--input', str(path), '--input-member', 'first.txt', '--json', str(out)]), 0)
            snapshot = json.loads(out.read_text())
            self.assertEqual(snapshot['source'], str(path) + '!first.txt')
            self.assertEqual(snapshot['import_source'], snapshot['source'])
            self.assertEqual(snapshot['ports'], parse(fabric())['ports'])

    def test_cli_compressed_snapshot_preserves_capture_source(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder); path = root / 'snapshot.json.gz'; out = root / 'out.json'
            snapshot = parse(fabric(), 'original scan')
            path.write_bytes(gzip.compress(json.dumps(snapshot).encode()))
            self.assertEqual(main(['--input', str(path), '--json', str(out)]), 0)
            result = json.loads(out.read_text())
            self.assertEqual(result['source'], 'original scan')
            self.assertEqual(result['import_source'], str(path))
            self.assertEqual(result['ports'], snapshot['ports'])

    def test_invalid_inputs_exit_cleanly_without_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); out = root / 'out.html'
            (root / 'truncated.gz').write_bytes(gzip.compress(fabric().encode())[:-10])
            (root / 'truncated.xz').write_bytes(lzma.compress(fabric().encode())[:-10])
            with zipfile.ZipFile(root / 'empty.zip', 'w'):
                pass
            (root / 'plain.txt').write_text(fabric())
            cases = [[], ['--input', str(root / 'plain.txt')]]
            for args in cases:
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(main(args + ['--input-member', 'scan.txt', '--html', str(out)]), 2)
            for name in ('truncated.gz', 'truncated.xz', 'empty.zip'):
                with self.subTest(name=name), redirect_stderr(io.StringIO()):
                    self.assertEqual(main(['--input', str(root / name), '--html', str(out)]), 2)
            self.assertFalse(out.exists())

    def test_duplicate_members_are_ambiguous(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scan.tar'
            with tarfile.open(path, 'w') as archive:
                for _ in range(2):
                    entry = tarfile.TarInfo('scan.txt'); data = fabric().encode(); entry.size = len(data)
                    archive.addfile(entry, io.BytesIO(data))
            with self.assertRaises(ValueError):
                read_input(path, 'scan.txt')
