import asyncio
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from unittest import skipUnless

from actrell import ExecutionOptions, Runtime
from actrell.tools import call_tool, list_tools

from . import IsolatedHome, write_method

ENTRY = Path(__file__).resolve().parents[2] / 'actrell/__main__.py'
try:
    MCP_VERSION = version('mcp')
except PackageNotFoundError:
    MCP_VERSION = ''


class StartupTests(IsolatedHome):
    def run_entry(self, *args, project=None):
        env = dict(os.environ, PYTHONPATH=str(self.home))
        return subprocess.run([sys.executable, '-B', '-S', str(ENTRY), '--project', str(project or self.home), *args],
                              env=env, capture_output=True, input='', text=True, timeout=10)

    def test_optional_sdk_and_cli_fallback(self):
        for sdk in ('missing', '1.30.0', '2.0.0'):
            with self.subTest(sdk=sdk):
                if sdk != 'missing':
                    # Either an unsupported version or a broken callback API.
                    metadata = self.home / 'mcp.dist-info'
                    metadata.mkdir(exist_ok=True)
                    (metadata / 'METADATA').write_text(f'Name: mcp\nVersion: {sdk}\n')
                    (self.home / 'mcp.py').write_text('stdio_server = None\n')
                proc = self.run_entry('mcp')
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, '')
                failure = json.loads(proc.stderr)
                self.assertEqual(failure['code'], 'mcp.sdk_unavailable')
                if sdk == '1.30.0':
                    self.assertIn(sdk, failure['message'])
                self.assertFalse(failure['accepted'])
                self.assertTrue(Path(failure['python']).samefile(sys.executable))
                self.assertEqual(failure['requirement'], 'mcp>=2,<3')
                self.assertIn('read', failure['hint'])
                cli = self.run_entry('read', '--json', '{}')
                self.assertEqual(cli.returncode, 0, cli.stderr)
                self.assertEqual(json.loads(cli.stdout)['instances'], [])

    def test_bad_project_is_not_an_sdk_failure(self):
        proc = self.run_entry('mcp', project=ENTRY)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, '')
        error = json.loads(proc.stderr)
        self.assertIn('project', error['message'])
        self.assertNotEqual(error['code'], 'mcp.sdk_unavailable')


@asynccontextmanager
async def connect(server):
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client

    async with stdio_client(server) as streams, ClientSession(*streams) as client:
        await client.initialize()
        yield client


def data(reply):
    payload = reply.model_dump(by_alias=True)["structuredContent"]
    if payload != json.loads(reply.content[0].text):
        raise AssertionError("inconsistent structured and text results")
    return payload


@skipUnless(MCP_VERSION and MCP_VERSION.startswith('2.'), 'requires the optional MCP 2.x SDK')
class StdioTests(IsolatedHome):
    def test_project_declaration(self):
        asyncio.run(self.create_project())

    async def create_project(self):
        from mcp import StdioServerParameters

        root = self.home / 'project'
        root.mkdir()
        server = StdioServerParameters(command=sys.executable, args=['-B', str(ENTRY), '--project', str(root), 'mcp'],
                                      env={'ACTRELL_HOME': str(self.home)})
        async with connect(server) as client:
            guide = data(await client.call_tool('actrell_start', {}))
            self.assertEqual(guide['project'], [])
            write_method(root, '协作', {'goal': '交付', 'participation': [
                {'level': 'local', 'actions': ['finish'], 'task': '确认'}]})
            method = data(await client.call_tool('actrell_read', {'name': '协作', 'ref': 'architecture'}))
            self.assertEqual(data(await client.call_tool('actrell_read', {}))['instances'], [])
            shared = data(await client.call_tool('actrell_start', {'name': '协作', 'version': method['version'], 'inputs': {}}))
            params = {'instance_id': shared['instance_id']}
            who = data(await client.call_tool('actrell_act', dict(params, action='@join')))
            anonymous = data(await client.call_tool('actrell_read', params))
            self.assertIsNone(anonymous['actor'])
            self.assertNotIn('@claim', anonymous['actions'])
            params['credential'] = who['credential']
            task = data(await client.call_tool('actrell_act', dict(params, action='@claim', view_id=who['view_id'])))
            done = data(await client.call_tool('actrell_act', dict(params, action='finish', view_id=task['view_id'],
                                                                  values={'result': 17})))
            self.assertEqual(done['delivery']['result'], 17)
            write_method(root, '普通', {'goal': '交付'})
            created = data(await client.call_tool('actrell_start', {'name': '普通', 'inputs': {}}))
            request = {'instance_id': created['instance_id'], 'view_id': created['view_id'],
                       'action': 'finish', 'values': {'result': '已核对'}}
            self.assertTrue(data(await client.call_tool('actrell_act', request))['completed'])
        self.assertEqual(Runtime(root).start(created['name'], {})['version'], created['version'])

    def test_connected_host(self):
        self.install_fixture("research-brief")
        asyncio.run(self.exercise())

    async def exercise(self):
        from mcp import StdioServerParameters

        for backend in ('file', 'sqlite'):
            project = self.home / backend
            folder = project / '.actrell'
            folder.mkdir(parents=True)
            (folder / 'config.json').write_text(json.dumps({'architecture': 'user/research-brief', 'storage': {'backend': backend}}))
            args = [sys.executable, '-B', str(ENTRY), '--project', str(project)]
            server = StdioServerParameters(command=args[0], args=args[1:] + ['mcp'],
                                           env={'ACTRELL_HOME': os.environ['ACTRELL_HOME']})
            async with connect(server) as client:
                discovered = await client.list_tools()
                for tool in discovered.tools:
                    self.assertIn(str(project.resolve()), tool.description)
                self.assertEqual([t.name for t in discovered.tools], [t['name'] for t in list_tools()])
                self.assertEqual([t.model_dump(by_alias=True)["inputSchema"] for t in discovered.tools], [t['inputSchema'] for t in list_tools()])
                guide = data(await client.call_tool('actrell_start', {}))
                self.assertIn('topic', guide['inputs'])
                self.assertNotIn('name', guide)
                created = await client.call_tool('actrell_start', {'inputs': {'topic': '账本'}})
                key = data(created)['instance_id']
                values = {"name": "余额", "value": 7}
                params = {"instance_id": key, "action": "record", "values": values, "request_id": "once"}
                replies = await asyncio.gather(*(client.call_tool('actrell_act', params) for _ in range(4)))
                self.assertEqual(sum(data(reply)['reused'] for reply in replies), 3)
                bad = await client.call_tool('actrell_act', {**params, 'action': 'other'})
                self.assertTrue(bad.model_dump(by_alias=True)["isError"])
                self.assertEqual(data(bad)['code'], 'request.conflict')
            item = Runtime(project).open(key)
            self.assertTrue(item.act('record', values, options=ExecutionOptions(request_id='once'))['reused'])
            cli = subprocess.check_output([*args, 'act', '--json', json.dumps(params)])
            self.assertTrue(json.loads(cli)['reused'])
            async with connect(server) as reopened:
                params = {'instance_id': key}
                view = await reopened.call_tool('actrell_read', params)
                expected = call_tool('actrell_read', params, project=project)
                cli = subprocess.check_output([*args, 'read', '--json', json.dumps(params)])
                self.assertEqual(data(view), expected)
                self.assertEqual(json.loads(cli), expected)
                self.assertEqual(expected['records']['余额']['value'], 7)
                # Two callers share this connection. The second read must not
                # replace the first caller's decision with a newer baseline.
                item.act('record', {'name': '余额', 'version': 1, 'value': 9})
                latest = data(await reopened.call_tool('actrell_read', params))
                finish = dict(params, action='finish', values={'result': '7'})
                for stale in (finish, dict(finish, view_id=expected['view_id'])):
                    denied = data(await reopened.call_tool('actrell_act', stale))
                    self.assertEqual(denied['code'], 'intelligence.stale')
                current = dict(finish, view_id=latest['view_id'], values={'result': '9'}, request_id='seal')
                # Discard the response and recover it via CLI after disconnecting.
                await reopened.call_tool('actrell_act', current)
            done = json.loads(subprocess.check_output([*args, 'act', '--json', json.dumps(current)]))
            self.assertTrue(done['reused'])
            self.assertTrue(done['completed'])
            self.assertEqual(done['delivery'], item.read()['delivery'])
            self.assertEqual(item.read()['revision'], latest['revision'] + 1)

    def test_opt_in_stable_flow_tool(self):
        from . import review_fixture
        from .test_flow import DEFINITION

        folder = self.library / 'flow'
        folder.mkdir(parents=True)
        (folder / 'ARCHITECTURE.md').write_text('审核付款')
        runtime = Runtime(self.home / 'project')
        definition = dict(DEFINITION, intelligence={'approve': {'purpose': '核实金额'}})
        key = review_fixture(runtime, 'flow', definition)
        view = runtime.start('flow', {}, definition_id=key)
        asyncio.run(self.exercise_flow(runtime.root, view['instance_id']))

    async def exercise_flow(self, project, key):
        from mcp import StdioServerParameters

        args = ['-B', str(ENTRY), '--project', str(project), 'mcp', '--instance', key]
        server = StdioServerParameters(command=sys.executable, args=args, env={'ACTRELL_HOME': str(self.home)})
        async with connect(server) as client:
            schemas = {tool.name: tool.model_dump(by_alias=True)['inputSchema']
                       for tool in (await client.list_tools()).tools}
            fields = schemas['actrell_do_pay']['properties']['values']['properties']
            self.assertEqual(fields['amount']['minimum'], 1)
            view = data(await client.call_tool('actrell_read', {'instance_id': key}))
            payment = {'values': {'amount': 1}}
            self.assertFalse(data(await client.call_tool('actrell_do_pay', payment))['accepted'])
            missing = data(await client.call_tool('actrell_do_approve', {'values': {}}))
            self.assertEqual(missing['code'], 'intelligence.stale')
            params = {'values': {}, 'view_id': view['view_id']}
            self.assertTrue(data(await client.call_tool('actrell_do_approve', params))['accepted'])
            self.assertTrue(data(await client.call_tool('actrell_do_pay', payment))['accepted'])
            self.assertEqual(set(schemas), {tool.name for tool in (await client.list_tools()).tools})
