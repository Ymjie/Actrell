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
        self.install_fixture("research-brief")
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
                created = await client.call_tool('actrell_start', {'name': 'research-brief',
                                                                     'inputs': {'topic': '账本'}})
                key = created.structured_content['instance_id']
                values = {"name": "余额", "value": 7}
                params = {"instance_id": key, "action": "record", "values": values, "request_id": "once"}
                replies = await asyncio.gather(*(client.call_tool('actrell_act', params) for _ in range(4)))
                self.assertEqual(sum(reply.structured_content['reused'] for reply in replies), 3)
                for reply in replies:
                    self.assertEqual(reply.structured_content, json.loads(reply.content[0].text))
                bad = await client.call_tool('actrell_act', {**params, 'action': 'other'})
                self.assertTrue(bad.is_error)
                self.assertEqual(bad.structured_content['code'], 'request.conflict')
            item = Runtime(project).open(key)
            self.assertTrue(item.act('record', values, options=ExecutionOptions(request_id='once'))['reused'])
            cli = subprocess.check_output([*args, 'act', key, 'record', json.dumps(values), '--request-id', 'once'])
            self.assertTrue(json.loads(cli)['reused'])
            async with Client(server) as reopened:
                params = {'instance_id': key}
                view = await reopened.call_tool('actrell_read', params)
                expected = call_tool('actrell_read', params, project=project)
                cli = subprocess.check_output([*args, 'read', key])
                self.assertEqual(view.structured_content, expected)
                self.assertEqual(json.loads(cli), expected)
                self.assertEqual(expected['records']['余额']['value'], 7)
