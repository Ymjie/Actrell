import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.host_metrics import fingerprint, summarize

from . import IsolatedHome, write_method


class HostMetrics(IsolatedHome):
    def test_json_stdin_and_inline_metadata(self):
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / 'calls.jsonl'
            run = Path(__file__).resolve().parents[2] / 'actrell/run'
            prefix = [sys.executable, '-B', '-m', 'tools.host_metrics', 'capture', run, log, '--project', tmp]
            write_method(Path(tmp), 'test', {'goal': 'test'})
            stdin = '{"name":"project/test","inputs":{"task":"private"},"check":true}'
            result = subprocess.check_output([*prefix, 'start', '--json', '-'], input=stdin, text=True)
            self.assertTrue(json.loads(result)['check'])
            subprocess.run([*prefix, 'read', '--json={"instance_id":"bad","ref":"action/test"}'],
                           capture_output=True)
            self.assertNotIn('private', log.read_text())
            stats = summarize(map(json.loads, log.read_text().splitlines()))
            self.assertEqual((stats['preview'], stats['contract']), (1, 1))

    def test_mixed_shell_and_repeated_calls(self):
        event = dict(type='cli', command='read', arguments={'ref': 'R1'}, failed=False,
                     digest=fingerprint('{}'), characters=2, elapsed_ms=3, launcher='run')
        item = dict(type='command_execution', command='cat references/cli.md && run read id && run read id',
                    aggregated_output='## 示例\n{}\n{}\n', exit_code=0)
        stats = summarize([dict(type='item.completed', item=item), event, event])
        self.assertEqual(stats['cli_ms'], 6)
        self.assertEqual(stats['queries'], 2)
        self.assertEqual(stats['characters'], 4)
        self.assertEqual(stats['manual_characters'], len('## 示例\n'))
        self.assertEqual(stats['section:cli.md/示例'], 1)
        self.assertEqual(stats['mixed_shell_calls'], 1)
        self.assertEqual(stats['unmatched_receipts'], 0)
        self.assertEqual(summarize([event])['unmatched_receipts'], 1)

    def test_project_file_io_is_not_manual_reading(self):
        def event(command, output):
            return dict(type='item.completed', item=dict(type='command_execution', command=command,
                                                        aggregated_output=output, exit_code=0))

        stats = summarize([event('touch artifacts/初稿.md', ''), event('head artifacts/初稿.md', '节选'),
                           event('cat references/cli.md artifacts/稿.md', '混合')])
        self.assertEqual(stats['artifact_shell_calls'], 3)
        self.assertEqual(stats['artifact_characters'], 2)
        self.assertEqual(stats['manual_calls'], 0)
        self.assertEqual(stats['unattributed_characters'], 2)
        self.assertEqual(stats['extra_characters'], 4)

    def test_directory_search_attributes_matches_only(self):
        def search(args, output):
            item = dict(type='command_execution', command='rg ' + args + ' references',
                        aggregated_output=output, exit_code=0)
            return dict(type='item.completed', item=item)

        results = 'references/cli.md:8:RUN\n/tmp/references/tools.md:RUN\n'
        stats = summarize([search('--files', 'references/cli.md\n'), search('RUN', results)])
        self.assertEqual(stats['manual_calls'], 1)
        self.assertEqual(stats['reads:cli.md'], 1)
        self.assertEqual(stats['reads:tools.md'], 1)
        self.assertEqual(stats['ambiguous_document_characters'], len(results))

    def test_usage_and_mcp_latency(self):
        calls = [dict(type='item.completed', item=dict(type='collab_tool_call', tool=tool))
                 for tool in ('spawn_agent', 'wait', 'wait')]
        self.assertEqual(summarize(calls)['delegations'], 1)
        failure = {'accepted': False, 'code': 'field.type'}
        result = dict(content=[{'text': json.dumps(failure)}], structured_content=failure)
        item = dict(type='mcp_tool_call', id='a', tool='actrell_act', arguments={}, result=result)
        stats = summarize([dict(type='item.started', item=item, elapsed_ms=4),
                           dict(type='item.completed', item=item, elapsed_ms=14),
                           dict(type='turn.completed', usage=dict(input_tokens=20, cached_input_tokens=15)),
                           dict(type='session', elapsed_ms=120)])
        self.assertEqual(stats['error:field.type'], 1)
        self.assertEqual(stats['mcp_ms'], 10)
        self.assertEqual(stats['task_ms'], 120)
        self.assertEqual(stats['cache_ratio'], 0.75)
        self.assertEqual(stats['uncached_input_tokens'], 5)

    def test_rejections_retries_and_interrupted_turns(self):
        bad = dict(type='cli', command='submit', arguments={}, characters=40, failed=True, code='cli.json')
        ok = dict(bad, failed=False, reused=True)
        item = dict(type='command_execution', id='a', command='ls', exit_code=0)
        stats = summarize([bad, bad, ok, dict(type='item.started', elapsed_ms=10, item=item),
                           dict(type='item.completed', elapsed_ms=17, item=item), dict(type='turn.failed')])
        self.assertEqual(stats['immediate_retries'], 2)
        self.assertEqual(stats['immediate_corrections'], 1)
        self.assertEqual(stats['replays'], 1)
        self.assertEqual(stats['failed_turns'], 1)
        self.assertEqual(stats['shell_ms'], 7)
        self.assertEqual(stats['calls'], 3)

    def test_multiline_help_inside_combined_shell(self):
        body = 'usage: cmd\n\n  option'
        event = dict(type='cli', command='help', arguments={}, failed=False, launcher='run',
                     digest=fingerprint(body), characters=len(body))
        item = dict(type='command_execution', command='ls references/ && run --help',
                    aggregated_output='tools.md\n' + body + '\nmore\n')
        stats = summarize([event, dict(type='item.completed', item=item)])
        self.assertEqual(stats['help'], 1)
        self.assertEqual(stats['extra_characters'], len('tools.md\nmore\n'))
        self.assertEqual(stats['unmatched_receipts'], 0)

    def test_rules_and_absent_cache_telemetry(self):
        event = dict(type='cli', command='act', arguments={}, failed=True, characters=200,
                     code='field.type', owner='architecture', rule_id='bill.amount', expanded=True)
        usage = dict(type='turn.completed', usage={'input_tokens': 100})
        stats = summarize([event, dict(event, failed=False), usage])
        self.assertNotIn('cache_ratio', stats)
        self.assertNotIn('uncached_input_tokens', stats)
        for kind in ('rejected', 'corrected', 'expanded'):
            self.assertEqual(stats[kind + ':architecture/bill.amount'], 1)
