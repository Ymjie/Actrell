import json
import subprocess
from pathlib import Path

from actrell import ExecutionOptions, Runtime
from actrell.interaction.schema import object_schema
from actrell.kernel.contracts import contract
from actrell.tools import call_tool, list_tools
from . import IsolatedHome


class ToolTests(IsolatedHome):
    def call(self, command, **arguments):
        return call_tool('actrell_' + command, arguments, project=self.home)

    def test_allowlist_and_schema(self):
        tools = list_tools()
        self.assertEqual(len({tool['name'] for tool in tools}), 12)
        for tool in tools:
            self.assertFalse(tool['inputSchema']['additionalProperties'])
            self.assertTrue(tool['description'])
        for command, params in [('trust', {}), ('trials', {'remove': 'x'}),
                                ('definitions', {'name': 'research-brief', 'select': 'x'}),
                                ('instances', {'project': '/'}), ('activate', {'name': 'ledger', 'check': 1})]:
            self.assertFalse(self.call(command, **params)['accepted'])
        spec = contract({'authors': {'type': 'array', 'items': {'type': 'object', 'fields': {
            'name': {'type': 'string'}, 'refs': {'type': 'object', 'required': False,
                                                'additionalProperties': {'type': 'reference'}}}}},
                         'count': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}})
        schema = object_schema(spec)
        self.assertEqual(schema['required'], ['authors'])
        author = schema['properties']['authors']['items']
        self.assertEqual(author['required'], ['name'])
        self.assertEqual(author['properties']['refs']['additionalProperties']['type'], 'string')
        self.assertIsNone(schema['properties']['count']['default'])

    def test_trial_and_compile(self):
        folder = self.library / 'team'
        folder.mkdir(parents=True)
        (folder / 'ARCHITECTURE.md').write_text('核对')
        version = self.call('compile', name='team')['version']
        saved = self.call('compile', name='team', version=version,
                          definition={'goal': '核对', 'rules': ['核对'], 'basis': ['核对']})
        candidate = self.call('definitions', name='team', ref=saved['definition_id'])
        self.assertEqual(candidate['definition']['goal'], '核对')
        trial = self.call('activate', name='team', trial=True, definition_id=saved['definition_id'])
        self.assertEqual(self.call('trials')['trials'][0]['trial_id'], trial['instance_id'])
        self.assertEqual(self.call('instances')['instances'], [])

    def test_cli_and_native_replay(self):
        name = 'research-brief'
        info = self.call('architectures', name=name)
        self.assertEqual(info['input_schema']['required'], ['topic'])
        active = self.call('activate', name=name, inputs={'topic': '库存'})
        key = active['instance_id']
        form = self.call('context', instance_id=key, ref='contracts/propose/work')['detail']
        self.assertIn('kind', form['proposal_schema']['required'])
        proposal = {'kind': 'research', 'objective': '库存'}
        entry = Path(__file__).resolve().parents[2] / 'actrell/run'
        first = json.loads(subprocess.check_output([entry, 'propose', key, json.dumps(proposal),
                                                   '--request-id', 'one'], cwd=self.home))
        replay = self.call('propose', instance_id=key, proposal=proposal, request_id='one')
        self.assertEqual(first['work_id'], replay['work_id'])
        self.assertTrue(replay['reused'])
        self.call('advance', instance_id=key)
        work = self.call('claim', instance_id=key, request_id='two')['works'][0]
        self.assertIn('evidence', work['submission_schema']['required'])
        item = Runtime(self.home).open(key)
        self.assertEqual(item.claim(options=ExecutionOptions(request_id='two'))['works'], [work])
        bad = self.call('submit', instance_id=key, claim=work['claim'], values={'question': '库存'})
        self.assertEqual(bad['template']['question'], '库存')
        self.assertFalse(bad['accepted'])
        note = self.call('memory', instance_id=key, content='交接')
        self.assertEqual(self.call('context', instance_id=key, memory_id=note['memory_id'])['memory']['content'], '交接')
