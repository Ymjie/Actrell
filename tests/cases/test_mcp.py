import asyncio
import json
import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest import skipUnless

from actrell import ExecutionOptions, Runtime
from actrell.tools import call_tool, list_tools
from . import IsolatedHome

try:
    SDK = version('mcp') == '2.4.1'
except PackageNotFoundError:
    SDK = False


@skipUnless(SDK, 'requires the optional mcp==2.4.1 environment')
class StdioTests(IsolatedHome):
    def test_connected_host(self):
        asyncio.run(self.exercise())

    async def exercise(self):
        from mcp import Client, StdioServerParameters

        entry = Path(__file__).resolve().parents[2] / 'actrell/__main__.py'
        for backend in ('file', 'sqlite'):
            project = self.home / backend
            folder = project / '.actrell'
            folder.mkdir(parents=True)
            (folder / 'config.json').write_text(json.dumps({'storage': {'backend': backend}}))
            args = [sys.executable, '-B', str(entry), '--project', str(project)]
            server = StdioServerParameters(command=args[0], args=args[1:] + ['mcp'],
                                           env={'ACTRELL_HOME': os.environ['ACTRELL_HOME']})
            async with Client(server) as client:
                discovered = await client.list_tools()
                self.assertEqual([t.name for t in discovered.tools], [t['name'] for t in list_tools()])
                self.assertEqual([t.input_schema for t in discovered.tools], [t['inputSchema'] for t in list_tools()])
                created = await client.call_tool('actrell_activate', {'name': 'research-brief',
                                                                     'inputs': {'topic': '账本'}})
                key = created.structured_content['instance_id']
                proposal = {'kind': 'research', 'objective': '核对'}
                params = {'instance_id': key, 'proposal': proposal, 'request_id': 'once'}
                replies = await asyncio.gather(*(client.call_tool('actrell_propose', params) for _ in range(4)))
                self.assertEqual(sum(reply.structured_content['reused'] for reply in replies), 3)
                for reply in replies:
                    self.assertEqual(reply.structured_content, json.loads(reply.content[0].text))
                bad = await client.call_tool('actrell_claim', {'instance_id': key, 'work_id': 'W1'})
                self.assertTrue(bad.is_error)
                self.assertEqual(bad.structured_content['code'], 'claim.unavailable')
                denied = await client.call_tool('actrell_trials', {'remove': 'bad'})
                self.assertTrue(denied.is_error)
            item = Runtime(project).open(key)
            self.assertTrue(item.propose(proposal, options=ExecutionOptions(request_id='once'))['reused'])
            cli = subprocess.check_output([*args, 'propose', key, json.dumps(proposal), '--request-id', 'once'])
            self.assertTrue(json.loads(cli)['reused'])
            async with Client(server) as reopened:
                result = await reopened.call_tool('actrell_advance', {'instance_id': key})
                self.assertEqual(result.structured_content['ready'], ['W1'])
                claim = result.structured_content['claimable'][0]['template']
                job = item.claim(by='执行者', work_id=claim['work_id'])['works'][0]
                note = item.memory(content='交接')['memory_id']
                params = {'instance_id': key, 'memory_id': note}
                view = await reopened.call_tool('actrell_context', params)
                expected = call_tool('actrell_context', params, project=project)
                cli = subprocess.check_output([*args, 'context', key, '--memory', note])
                self.assertEqual(view.structured_content, expected)
                self.assertEqual(json.loads(cli), expected)
                self.assertEqual(expected['resume']['claim'], job['claim'])
                values = {'question': '余量', 'answer': '3', 'evidence': [{'source': '账本', 'content': '长' * 3000}]}
                params = {'instance_id': key, 'claim': job['claim'], 'values': values, 'request_id': 'send'}
                refused = await reopened.call_tool('actrell_submit', params)
                self.assertTrue(refused.is_error)
                self.assertEqual(refused.structured_content['code'], 'payload.too_large')
                self.assertEqual(refused.structured_content, call_tool('actrell_submit', params, project=project))
                self.assertNotIn('长' * 10, refused.content[0].text)
                values['evidence'] = [{'source': str(i), 'content': '长' * 870} for i in range(3)]
                sent = await reopened.call_tool('actrell_submit', params)
                self.assertEqual(json.loads(sent.content[0].text), sent.structured_content)
                refs = sent.structured_content['result_refs']
                self.assertEqual(call_tool('actrell_submit', params, project=project)['result_refs'], refs)
                cli = subprocess.check_output([*args, 'submit', key, job['claim'], json.dumps(values),
                                               '--request-id', 'send'])
                self.assertEqual(json.loads(cli)['result_refs'], refs)
                self.assertEqual(item.context(refs['R1']['ref'])['detail']['values'], values)
