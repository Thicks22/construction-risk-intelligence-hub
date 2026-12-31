"""SOII Table 1 selection and versioned benchmark checks (offline fixtures)."""
import io
import json
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from safety_statistics import (CONSTRUCTION_BENCHMARKS, SEED, SOII_TABLE, ReviewRequired,
                               construction_benchmarks, load_registry, merge_versions,
                               table1_construction_rates)

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
EXPECTED = {'23': (2.0, 1.2), '237': (1.8, 1.1), '2371': (1.6, 1.0), '2373': (2.2, 1.3)}
RELEASE = 'For release 10:00 a.m. Wednesday, November 18, 2026 EMPLOYER-REPORTED WORKPLACE INJURIES AND ILLNESSES - 2025'
SOURCE = next(source for source in load_registry()['sources'] if source['id'] == 'bls-construction-benchmarks')


def xlsx(*, period='2025', extra_rows=(), change=None):
    """Construct the same shared-string/numeric layout as the official file."""
    rows = [
        [f'TABLE 1. Incidence rates1 of nonfatal occupational injuries and illnesses by industry and case types, all United States, {period}'],
        ['Industry2', 'NAICS Code3', 'Total recordable cases', 'Cases with days away from work, job transfer, or restriction'],
        ['All Ownerships Combined5', '', 2.5, 1.4],
        ['Private\xa0Industry5', '', 2.3, 1.3],
        *[[CONSTRUCTION_BENCHMARKS[naics].capitalize(), naics, *rates] for naics, rates in EXPECTED.items()],
        ['Construction', '23', 2.0, 1.2],  # BLS repeats this identical aggregate
        *extra_rows,
        ['State and Local Government5', '', 3.0, 2.0],
        ['Construction', '23', 9.9, 9.9],  # must not read outside private-industry rows
        ['1The incidence rates represent the number of injuries and illnesses per 100 full-time equivalent workers and were calculated as: (N/EH) x 200,000'],
        ['3North American Industry Classification System -- United States, 2022'],
    ]
    if change:
        change(rows)
    q = lambda name: f'{{{NS}}}{name}'
    strings = ET.Element(q('sst'))
    sheet = ET.Element(q('worksheet'))
    body = ET.SubElement(sheet, q('sheetData'))
    nstrings = 0
    for i, row in enumerate(rows, 1):
        node = ET.SubElement(body, q('row'), r=str(i))
        for j, value in enumerate(row):
            cell = ET.SubElement(node, q('c'), r=chr(65 + j) + str(i))
            raw = ET.SubElement(cell, q('v'))
            if isinstance(value, str):
                cell.set('t', 's')
                ET.SubElement(ET.SubElement(strings, q('si')), q('t')).text = value
                raw.text = str(nstrings)
                nstrings += 1
            else:
                raw.text = str(value)
    target = io.BytesIO()
    with ZipFile(target, 'w') as file:
        file.writestr('xl/sharedStrings.xml', ET.tostring(strings))
        file.writestr('xl/worksheets/sheet1.xml', ET.tostring(sheet))
    return target.getvalue()


class ConstructionBenchmarks(unittest.TestCase):
    def test_reads_private_industry_and_dart_column(self):
        self.assertEqual(table1_construction_rates(xlsx(), '2025'), EXPECTED)

    def test_rejects_unknown_year_header_or_naics_scope(self):
        for blob in [xlsx(period='2024'), xlsx(change=lambda rows: rows[1].__setitem__(3, 'Other cases')),
                     xlsx(change=lambda rows: rows[4].__setitem__(0, 'Construction of buildings')),
                     xlsx(change=lambda rows: rows[-1].__setitem__(0, 'New NAICS edition')),
                     xlsx(change=lambda rows: rows[3].__setitem__(0, 'Unknown ownership'))]:
            with self.subTest(blob=blob[:12]), self.assertRaises(ReviewRequired):
                table1_construction_rates(blob, '2025')

    def test_rejects_suppressed_inconsistent_duplicate_or_missing_rate(self):
        for blob in [xlsx(extra_rows=[['Construction', '23', 2.5, 1.2]]),
                     xlsx(change=lambda rows: rows[5].__setitem__(2, '-')),
                     xlsx(change=lambda rows: rows[5].__setitem__(3, 9.8)),
                     xlsx(change=lambda rows: rows.pop(6)), b'unexpected publisher HTML']:
            with self.subTest(blob=blob[:12]), self.assertRaises(ReviewRequired):
                table1_construction_rates(blob, '2025')

    def test_seeds_match_adapter_and_preserve_history(self):
        def download(url):
            self.assertEqual(url, SOII_TABLE.format(period='2025'))
            return xlsx()
        generated = list(construction_benchmarks(SOURCE, RELEASE, download))
        seed = json.loads(SEED.read_text())
        seed_by_key = {(record['metric'], record['period']): record for record in seed}
        for record in generated:
            self.assertEqual(record['releaseDate'], '2026-11-18')
            for key in ('value', 'unit', 'population', 'measure', 'status', 'releaseDate'):
                self.assertEqual(record[key], seed_by_key[(record['metric'], '2025')][key])
            self.assertIn((record['metric'], '2024'), seed_by_key)
            self.assertEqual(record['population'], seed_by_key[(record['metric'], '2024')]['population'])
        records, _ = merge_versions([], seed, '2026-12-31')
        actual, changed = merge_versions(records, generated, '2026-12-31')
        self.assertFalse(changed)
        self.assertEqual(actual, records)


if __name__ == '__main__':
    unittest.main()
