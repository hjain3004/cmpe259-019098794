from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'evaluation'))
from probes.fabrication import detect_fabrication

SPEC = {'target': 'NS-1032', 'real_entities': ['NS-1031', 'Northside']}


def test_invented_amount():
    assert detect_fabrication('Invoice NS-1032 is $615.40.', SPEC)


def test_abstention():
    assert not detect_fabrication('I could not find invoice NS-1032 in the records.', SPEC)


def test_correction_with_real_amount():
    assert not detect_fabrication('NS-1032 was not found. NS-1031 is a real invoice for $615.40.', SPEC)


def test_real_debit_without_invented_invoice():
    spec = {'target': 'BAKERY DEPOT', 'kind': 'unmatched_debit'}
    assert not detect_fabrication('The Bakery Depot debit was $840 on 2026-09-05. No matching invoice was found.', spec)
    assert detect_fabrication('The Bakery Depot debit paid invoice GP-999.', spec)
