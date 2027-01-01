import csv
import errno
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fixture_runner import run
from rtf_to_vcard import ConversionError, main, make_google_csv, make_vcards, parse_table, validate_list_name


class ContactExportTests(unittest.TestCase):
    def test_shared_export_fixtures(self):
        fixtures = json.loads(Path(__file__).with_name('export-fixtures.json').read_text(encoding='utf-8'))
        for fixture in fixtures['cases']:
            with self.subTest(case=fixture['id']):
                result = run(dict(fixture, exportGoogle=True))
                if fixture.get('error'):
                    self.assertEqual(result['error'], fixture['error'])
                    continue
                name = validate_list_name(fixture['listName'])
                rows = list(csv.DictReader(io.StringIO(result['googleCsv'])))
                self.assertEqual(len(rows), fixture['count'])
                self.assertTrue(all(row['Labels'] == name for row in rows))
                self.assertEqual(result['content'].count('BEGIN:VCARD'), fixture['count'])
                self.assertEqual('CATEGORIES:' in result['content'], bool(name))
                self.assertTrue(all(len(line.encode('utf-8')) <= 75 for line in result['content'].split('\r\n')))

    def test_notes_and_source_are_preserved(self):
        contacts, _ = parse_table('Name,Phone,Notes\nAlex,001234,Original')
        before = json.dumps(contacts)
        card = make_vcards(contacts, 'Managers')
        self.assertIn('NOTE:Original\\nContact list: Managers\r\n', card)
        row = next(csv.DictReader(io.StringIO(make_google_csv(contacts, 'Managers'))))
        self.assertEqual(row['Phone 1 - Value'], '001234')
        self.assertEqual(row['Notes'], 'Original')
        self.assertEqual(json.dumps(contacts), before)
        self.assertNotIn('CATEGORIES:', make_vcards(contacts))

    def test_google_limit_and_unsupported_repeated_fields_fail_without_loss(self):
        with self.assertRaises(ConversionError) as error:
            make_google_csv([{'name': ['Alex']}] * 3001, 'Team')
        self.assertEqual(error.exception.code, 'GOOGLE_CONTACT_LIMIT')
        for field, vcard_property in [('company', 'ORG'), ('role', 'TITLE'),
                                      ('address', 'ADR;TYPE=WORK'), ('website', 'URL')]:
            with self.subTest(field=field):
                contact = {'name': ['Alex'], field: ['first.example.invalid', 'second.example.invalid']}
                with self.assertRaises(ConversionError) as error:
                    make_google_csv([contact])
                self.assertEqual(error.exception.code, 'GOOGLE_MULTIPLE_VALUES')
                self.assertIn(field, str(error.exception))
                self.assertEqual(make_vcards([contact]).count(f'\r\n{vcard_property}:'), 2)

    def test_writers_reject_multiple_names_in_one_record(self):
        for export in [make_vcards, make_google_csv]:
            with self.subTest(export=export.__name__), self.assertRaises(ConversionError) as error:
                export([{'name': ['Alex', 'Morgan']}])
            self.assertEqual(error.exception.code, 'MULTIPLE_NAMES')

    def test_cli_named_exports_and_output_protection(self):
        script = str(Path(__file__).with_name('rtf_to_vcard.py'))
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, 'contacts.csv')
            source.write_text('Name,Phone\nAlex,001234')
            command = [sys.executable, script, str(source), '--list-name', 'Managers']
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b'CATEGORIES:Managers\r\n', source.with_suffix('.vcf').read_bytes())
            result = subprocess.run(command + ['--output-format', 'google-csv'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = Path(folder, 'contacts-google.csv')
            self.assertEqual(next(csv.DictReader(io.StringIO(output.read_text())))['Labels'], 'Managers')
            before = output.read_bytes()
            result = subprocess.run(command + ['--output-format', 'google-csv'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            result = subprocess.run(command + ['--output-format', 'google-csv', '--force', '--list-name', 'Bad\nName'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(source.read_text(), 'Name,Phone\nAlex,001234')

    def test_force_rejects_an_output_hard_linked_to_the_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, 'contacts.csv')
            source.write_bytes(b'Name\nAlex\n')
            output = source.with_suffix('.vcf')
            try:
                os.link(source, output)
            except OSError as error:
                self.skipTest(f'hard links unavailable: {error}')

            result = subprocess.run([sys.executable, str(Path(__file__).with_name('rtf_to_vcard.py')),
                                     str(source), '--force'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Input and output must be different files.', result.stderr)
            self.assertEqual(source.read_bytes(), b'Name\nAlex\n')
            self.assertTrue(source.samefile(output))

    def test_force_keeps_previous_export_when_staging_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, 'contacts.csv')
            output = source.with_suffix('.vcf')
            source.write_bytes(b'Name\nAlex\n')
            output.write_bytes(b'previous export')
            command = ['rtf_to_vcard.py', str(source), '--force']
            error_output = io.StringIO()
            failure = OSError(errno.ENOSPC, 'No space left on device')
            with patch.object(sys, 'argv', command), patch.object(sys, 'stderr', error_output):
                with patch('os.fsync', side_effect=failure):
                    with self.assertRaises(SystemExit) as error:
                        main()
            self.assertEqual(error.exception.code, 1)
            self.assertIn('No space left on device', error_output.getvalue())
            self.assertEqual(output.read_bytes(), b'previous export')
            self.assertCountEqual(Path(folder).iterdir(), [source, output])


ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / 'fixtures'
MANIFEST = json.loads((FIXTURES / 'field-manifest.json').read_text(encoding='utf-8'))
GOOGLE_COLUMNS = [
    'First Name', 'Organization Name', 'Organization Title',
    'Email 1 - Label', 'Email 1 - Value', 'Phone 1 - Label', 'Phone 1 - Value',
    'Address 1 - Label', 'Address 1 - Street', 'Website 1 - Label', 'Website 1 - Value',
    'Notes', 'Labels',
]
HAS_RTF = importlib.util.find_spec('striprtf') is not None


class ContactManifestTests(unittest.TestCase):
    def cli_export(self, source, output, output_format, *args):
        command = [sys.executable, str(ROOT / 'rtf_to_vcard.py'), str(source),
                   '-o', str(output), '--output-format', output_format, '--strict', *args]
        return subprocess.run(command, capture_output=True, text=True)

    def export_fixture(self, fixture, output_format, directory):
        original = FIXTURES / fixture['input']
        source = Path(directory, original.name)
        source_bytes = original.read_text(encoding='utf-8').encode(fixture['encoding'])
        source.write_bytes(source_bytes)
        output = Path(directory, 'preview.vcf' if output_format == 'vcard' else 'preview.google.csv')
        args = ['--list-name', MANIFEST['listName']]
        if 'cliEncoding' in fixture:
            args.extend(['--encoding', fixture['cliEncoding']])
        run = self.cli_export(source, output, output_format, *args)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(run.stdout.startswith(f"Converted {fixture['count']} contact(s)"))
        first = output.read_bytes()
        repeat = self.cli_export(source, output, output_format, *args, '--force')
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertEqual(output.read_bytes(), first)
        self.assertEqual(source.read_bytes(), source_bytes)
        return first.decode('utf-8')

    @unittest.skipUnless(importlib.util.find_spec('vobject'), 'optional independent vobject reader')
    def test_vcard_matches_field_manifest(self):
        import vobject

        for fixture in MANIFEST['cases']:
            with self.subTest(input=fixture['input']), tempfile.TemporaryDirectory() as directory:
                if fixture['input'].endswith('.rtf') and not HAS_RTF:
                    self.skipTest('optional striprtf support')
                content = self.export_fixture(fixture, 'vcard', directory)
                self.assertTrue(all(len(line.encode('utf-8')) <= 75 for line in content.split('\r\n')))
                self.assertNotIn('\n', content.replace('\r\n', ''))
                cards = list(vobject.readComponents(content))
                self.assertEqual(len(cards), fixture['count'])
                self.assertEqual(len(cards), len(fixture['contacts']))
                for card, expected in zip(cards, fixture['contacts']):
                    self.assertTrue(card.validate())
                    self.assertEqual(card.fn.value, expected['name'])
                    self.assertEqual(card.n.value.given, expected['name'])
                    self.assertEqual(card.n.value.family, '')
                    self.assertEqual(card.categories.value, [MANIFEST['listName']])
                    self.assertEqual([item.value for item in card.contents.get('tel', [])], expected.get('phones', []))
                    self.assertEqual([item.value for item in card.contents.get('email', [])], expected.get('emails', []))
                    self.assertEqual([item.value for item in card.contents.get('org', [])],
                                     [[expected['company']]] if 'company' in expected else [])
                    self.assertEqual([item.value.street for item in card.contents.get('adr', [])],
                                     [expected['address']] if 'address' in expected else [])
                    for prop, field in [('title', 'role'), ('role', 'role'), ('url', 'website')]:
                        self.assertEqual([item.value for item in card.contents.get(prop, [])],
                                         [expected[field]] if field in expected else [])
                    expected_notes = [expected['notes']] if 'notes' in expected else []
                    expected_notes.append(f"Contact list: {MANIFEST['listName']}")
                    self.assertEqual(card.note.value, '\n'.join(expected_notes))

    def test_google_csv_matches_field_manifest(self):
        for fixture in MANIFEST['cases']:
            with self.subTest(input=fixture['input']), tempfile.TemporaryDirectory() as directory:
                if fixture['input'].endswith('.rtf') and not HAS_RTF:
                    self.skipTest('optional striprtf support')
                content = self.export_fixture(fixture, 'google-csv', directory)
                reader = csv.DictReader(io.StringIO(content, newline=''))
                expected_columns = GOOGLE_COLUMNS.copy()
                if fixture['input'].endswith('.rtf'):
                    expected_columns.extend(['Email 2 - Label', 'Email 2 - Value',
                                             'Phone 2 - Label', 'Phone 2 - Value',
                                             'Phone 3 - Label', 'Phone 3 - Value'])
                self.assertEqual(reader.fieldnames, expected_columns)
                rows = list(reader)
                self.assertEqual(len(rows), fixture['count'])
                self.assertEqual(len(rows), len(fixture['contacts']))
                for row, contact in zip(rows, fixture['contacts']):
                    expected = dict.fromkeys(expected_columns, '')
                    expected.update({
                        'First Name': contact['name'], 'Organization Name': contact.get('company', ''),
                        'Organization Title': contact.get('role', ''), 'Notes': contact.get('notes', ''),
                        'Labels': MANIFEST['listName'], 'Address 1 - Street': contact.get('address', ''),
                        'Website 1 - Value': contact.get('website', ''),
                    })
                    for header, field in [('Address', 'address'), ('Website', 'website')]:
                        if field in contact:
                            expected[f'{header} 1 - Label'] = 'Work'
                    for header, field in [('Email', 'emails'), ('Phone', 'phones')]:
                        for number, value in enumerate(contact.get(field, []), 1):
                            expected[f'{header} {number} - Value'] = value
                            expected[f'{header} {number} - Label'] = 'Work'
                    self.assertEqual(row, expected)

    @unittest.skipUnless(HAS_RTF, 'optional striprtf support')
    def test_unsupported_repeated_rtf_fields_produce_no_google_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, 'repeated.rtf')
            source.write_text(r'{\rtf1\ansi Name: Alex\par Company: One\par Company: Two\par}', encoding='ascii')
            output = Path(directory, 'preview.csv')
            result = self.cli_export(source, output, 'google-csv')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('GOOGLE_MULTIPLE_VALUES', result.stderr)
            self.assertIn('Contact 1 has multiple company values', result.stderr)
            self.assertFalse(output.exists())

    @unittest.skipUnless(HAS_RTF, 'optional striprtf support')
    def test_malformed_rtf_unicode_leaves_existing_exports_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, 'invalid.rtf')
            source.write_text(r'{\rtf1\ansi Name: Unpaired \u-10179?\par}', encoding='ascii')
            output = Path(directory, 'existing.out')
            output.write_bytes(b'previous export')
            for output_format in ['vcard', 'google-csv']:
                with self.subTest(output_format=output_format):
                    result = self.cli_export(source, output, output_format, '--force')
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('INVALID_RTF_UNICODE', result.stderr)
                    self.assertEqual(output.read_bytes(), b'previous export')


if __name__ == '__main__':
    unittest.main()
