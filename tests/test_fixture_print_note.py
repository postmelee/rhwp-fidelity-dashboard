import unittest
from preserved_print import verify_fixture_print_note


class FixturePrintNoteTest(unittest.TestCase):
    def test_pins_source_pdf_job_and_original_print_conditions(self):
        job = '00112233-4455-6677-8899-aabbccddeeff'
        doc = dict(input='fixtures/case.hwpx', pdf='pdf/case.pdf', pages=2, hancom='2020', compat='2022',
                   source_sha256='a'*64, pdf_sha256='b'*64, reference_evidence='fixtures/README.md', print_job=job)
        note = (f'# fixture\n\n`case.hwpx`는 기존 입력이다.\n\n- 입력 SHA-256: `{"a"*64}`.\n'
                f'- [독립 Print PDF](../pdf/case.pdf):\n  SHA-256 `{"b"*64}`.\n'
                f'- MCP job: `{job}`.\n- 저장 메타데이터 11.x에 맞는 실제 한컴 2020 `11.0.0.9136`, PrintMethod 0,\n'
                '  `hancom2020_pdf_driver_one_up`, 입력 전처리 없음, 2쪽.\n')
        verify_fixture_print_note(doc, note.encode())
        for change in (dict(pdf='other/case.pdf'), dict(input='other/case.hwpx'), dict(input='fixtures/alias.hwpx'),
                       dict(source_sha256='c'*64), dict(pdf_sha256='c'*64), dict(pages=1), dict(hancom='2024')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_fixture_print_note(doc | change, note.encode())
        for altered in (note.replace('입력 전처리 없음', '입력 전처리'), note + f'- MCP job: `{job}`.\n'):
            with self.assertRaises(ValueError):
                verify_fixture_print_note(doc, altered.encode())
