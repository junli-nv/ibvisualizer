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

from fixture import fabric, ibdiagnet
from ibvisualizer.cli import main
from ibvisualizer.input import read_input
from ibvisualizer.parser import parse


class InputTests(unittest.TestCase):
    def test_archive_selects_ibdiagnet_iblinkinfo_without_guessing_other_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'ibdiagnet.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('ibdiagnet2/ibdiagnet2.iblinkinfo', ibdiagnet())
                archive.writestr('ibdiagnet2/ibdiagnet2.csv', 'other evidence')
            text, source = read_input(path)
            self.assertEqual(len(parse(text)['ports']), 16)
            self.assertTrue(source.endswith('!ibdiagnet2/ibdiagnet2.iblinkinfo'))
            with zipfile.ZipFile(path, 'a') as archive:
                archive.writestr('other.iblinkinfo', ibdiagnet())
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                read_input(path)

    def test_stream_compression_detected_by_content_and_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scan.data'
            for compress in (gzip.compress, bz2.compress, lzma.compress):
                with self.subTest(compress=compress.__module__):
                    path.write_bytes(compress(('\ufeff' + fabric()).encode()))
                    text, source = read_input(path)
                    self.assertEqual(len(parse(text)['links']), 6)
                    self.assertEqual(source, str(path))

    def test_zip_single_candidate_and_reject_multiple_scans(self):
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
            with self.assertRaisesRegex(ValueError, 'single-scan'):
                read_input(path)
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
                self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_cli_single_scan_archive_exports_member_provenance(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder); path = root / 'scans.zip'; out = root / 'out.html'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('first.txt', fabric())
            self.assertEqual(main(['--input', str(path), '--html', str(out)]), 0)
            snapshot = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
            self.assertEqual(snapshot['source'], str(path) + '!first.txt')
            self.assertEqual(snapshot['ports'], parse(fabric())['ports'])

    def test_json_is_not_a_scan_input(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            root = Path(folder); path = root / 'snapshot.json.gz'; out = root / 'report.html'
            path.write_bytes(gzip.compress(json.dumps(parse(fabric())).encode()))
            self.assertEqual(main(['--input', str(path), '--html', str(out)]), 2)
            self.assertFalse(out.exists())

    def test_invalid_inputs_exit_cleanly_without_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); out = root / 'out.html'
            (root / 'truncated.gz').write_bytes(gzip.compress(fabric().encode())[:-10])
            (root / 'truncated.xz').write_bytes(lzma.compress(fabric().encode())[:-10])
            with zipfile.ZipFile(root / 'empty.zip', 'w'):
                pass
            (root / 'plain.txt').write_text(fabric())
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
                read_input(path)

    def test_cli_multiple_scan_archive_does_not_guess_or_write_a_report(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            root = Path(folder); archive_path = root / 'multiple.zip'; output = root / 'report.html'
            with zipfile.ZipFile(archive_path, 'w') as archive:
                archive.writestr('first.txt', fabric())
                archive.writestr('second.txt', fabric(swapped=True))
            self.assertEqual(main(['--input', str(archive_path), '--html', str(output)]), 2)
            self.assertFalse(output.exists())
            self.assertEqual([p.name for p in root.iterdir()], ['multiple.zip'])
