import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'segments_to_srt.py'

class ConverterTests(unittest.TestCase):
    def run_converter(self, name, data):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / name
            dst = Path(tmp) / 'result.srt'
            src.write_text(data, encoding='utf-8')
            subprocess.run([sys.executable, str(SCRIPT), str(src), '-o', str(dst)], check=True, capture_output=True)
            return dst.read_text(encoding='utf-8')

    def test_json_thai(self):
        out = self.run_converter('input.json', json.dumps({'segments': [{'start': 0, 'end': 2, 'text': 'สวัสดีครับ'}]}, ensure_ascii=False))
        self.assertEqual(out, '1\n00:00:00,000 --> 00:00:02,000\nสวัสดีครับ\n')

    def test_csv(self):
        out = self.run_converter('input.csv', 'start,end,text\n1.25,3,ทดสอบ\n')
        self.assertIn('00:00:01,250 --> 00:00:03,000\nทดสอบ', out)

    def test_tsv(self):
        out = self.run_converter('input.tsv', 'start\tend\ttext\n0\t2\tภาษาไทย\n')
        self.assertIn('ภาษาไทย', out)

    def test_sorted_cues(self):
        out = self.run_converter('input.json', json.dumps([{'start': 3, 'end': 4, 'text': 'สอง'}, {'start': 0, 'end': 1, 'text': 'หนึ่ง'}], ensure_ascii=False))
        self.assertLess(out.index('หนึ่ง'), out.index('สอง'))

if __name__ == '__main__':
    unittest.main()
