import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gateway import dispatch, validate_request


class GatewayContractTests(unittest.TestCase):
    def base(self, **extra):
        value = {
            'REQUEST_ID': 'test-1', 'AGENT_ID': 'HERMES_014', 'MISSION_ID': 'mission-1',
            'QUERY': 'test', 'MEMORY_TYPE': 'semantic', 'SCOPE': 'private',
            'TIME_RANGE': None, 'MAX_RESULTS': 5, 'TOKEN_BUDGET': 1000,
            'REASON': 'unit-test', 'MEMORY_OPERATION': 'RECALL',
        }
        value.update(extra)
        return value

    def test_required_fields_fail_closed(self):
        errors = validate_request({'MEMORY_OPERATION': 'RECALL'})
        self.assertTrue(any('missing required fields' in e for e in errors))

    def test_remember_requires_provenance(self):
        errors = validate_request(self.base(MEMORY_OPERATION='REMEMBER', REASON='', PROVENANCE=''))
        self.assertTrue(any('requires non-empty' in e for e in errors))

    def test_unknown_operation_rejected(self):
        errors = validate_request(self.base(MEMORY_OPERATION='MUTATE_CORE'))
        self.assertTrue(any('unsupported' in e for e in errors))

    def test_dry_run_is_structured_and_side_effect_free(self):
        result = dispatch(self.base(MEMORY_OPERATION='RECALL'), dry_run=True)
        self.assertEqual(result['STATUS'], 'DRY_RUN_VALID')
        self.assertEqual(result['RESULTS'][0]['verb'], 'recall')

    def test_invalid_request_response_is_blocked(self):
        result = dispatch({'REQUEST_ID': 'bad'}, dry_run=True)
        self.assertEqual(result['STATUS'], 'BLOCKED')
        self.assertEqual(result['ERROR']['code'], 'INVALID_REQUEST')


if __name__ == '__main__':
    unittest.main()
