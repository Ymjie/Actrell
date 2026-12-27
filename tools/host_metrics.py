"""Count CLI boundary events and Codex MCP calls, including rejections."""

import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path


def fingerprint(value):
    return hashlib.sha256(value.strip().encode()).hexdigest()


def capture(entry, log, argv):
    """Forward one call verbatim. Measure without logging payloads."""
    payload = None
    for index, arg in enumerate(argv):
        if arg == '--json' and index + 1 < len(argv):
            payload = argv[index + 1]
        elif arg.startswith('--json='):
            payload = arg.partition('=')[2]
    streams = ('--json', '--definition', '--report', '--values', '--checklist')
    uses_stdin = any((arg in streams and argv[i + 1:i + 2] == ['-']) or
                     (arg.partition('=')[0] in streams and arg.endswith('=-')) for i, arg in enumerate(argv))
    stdin = sys.stdin.buffer.read() if uses_stdin else None
    start = time.monotonic()
    proc = subprocess.run([entry, *argv], capture_output=True, input=stdin)
    elapsed = round(1000 * (time.monotonic() - start))
    command = next((arg for arg in argv if not arg.startswith('-')), 'help')
    if argv[:1] == ['--project'] and len(argv) > 2:
        command = argv[2]
    if '--help' in argv or '-h' in argv:
        command = 'help'
    args = {}
    if payload is not None:
        try:
            params = json.loads(stdin if stdin is not None else payload)
        except ValueError:
            params = None
        if isinstance(params, dict):
            for key in ('inputs', 'check'):
                if key in params:
                    args[key] = key != 'check' or params[key] is True
            if isinstance(params.get('ref'), str):
                args['ref'] = params['ref']
    for index, arg in enumerate(argv):
        flag, inline, value = arg.partition('=')
        if flag in ('--definition', '--check'):
            args[flag[2:]] = True
        if flag == '--ref' and (inline or index + 1 < len(argv)):
            args['ref'] = value if inline else argv[index + 1]
    output = proc.stderr if proc.returncode else proc.stdout
    body = output.decode().strip()
    event = dict(type='cli', command=command, arguments=args, failed=bool(proc.returncode),
                 characters=len(body), digest=fingerprint(body), elapsed_ms=elapsed,
                 launcher=Path(entry).name, exit_code=proc.returncode)
    if not proc.returncode and command != 'help':
        try:
            value = json.loads(body)
            if command == 'start' and isinstance(value, dict) and 'instance_id' in value:
                args['inputs'] = True
            if isinstance(value, dict) and value.get('reused'):
                event['reused'] = True
        except ValueError:
            pass
    if proc.returncode:
        try:
            error = json.loads(body.splitlines()[-1])
            event['code'] = error['code']
            event['owner'] = error.get('owner')
            event['rule_id'] = error.get('rule_id')
            event['expanded'] = 'example' in error or 'detail' in error
        except (ValueError, IndexError, KeyError, TypeError):
            event['code'] = 'unknown'
    with Path(log).open('a', encoding='utf-8') as stream:
        print(json.dumps(event), file=stream)
    sys.stdout.buffer.write(proc.stdout)
    sys.stderr.buffer.write(proc.stderr)
    return proc.returncode


def category(command, args):
    if args.get('check'):
        return 'preview'
    if command == 'compile' and 'definition' not in args:
        return 'contract'
    if command == 'architectures' and args.get('ref') == 'extraction':
        return 'contract'
    if command == 'start' and 'inputs' not in args:
        return 'reference'
    if command == 'read':
        if args.get('ref') in ('original', 'definition'):
            return 'reference'
        return 'contract' if args.get('ref', '').startswith('action/') else 'state'
    if command in ('instances', 'trials', 'config'):
        return 'state'
    if command in ('architectures', 'definitions', 'help'):
        return 'reference'
    return 'write'


def observe(source, target):
    """Timestamp streamed Codex events so that tool latency excludes model generation."""
    start = time.monotonic()
    for line in source:
        event = json.loads(line)
        event['elapsed_ms'] = round(1000 * (time.monotonic() - start))
        print(json.dumps(event, ensure_ascii=False), file=target, flush=True)
    print(json.dumps(dict(type='session', elapsed_ms=round(1000 * (time.monotonic() - start)))), file=target)


def remove_help(lines, help_sizes, receipts):
    """Identify multi-line help interleaved with other output by size and digest."""
    remaining = []
    maximum = max(help_sizes)
    index = 0
    while index < len(lines):
        block = ''
        next_line = index + 1
        for end in range(index, len(lines)):
            block += lines[end]
            size = len(block.strip())
            if size > maximum:
                break
            if size in help_sizes and receipts[fingerprint(block)]:
                receipts[fingerprint(block)] -= 1
                next_line = end + 1
                break
        if next_line == index + 1:
            remaining.append(lines[index])
        index = next_line
    return remaining


def record_shell(counts, item, receipts, launchers, help_sizes):
    command = item['command']
    output = item.get('aggregated_output') or ''
    counts['shell_calls'] += 1
    counts['shell_characters'] += len(output)
    counts['shell_command_characters'] += len(command)
    counts['shell_failures'] += int(bool(item.get('exit_code')))
    matched = False
    remaining = []
    # One shell call can interleave multiple CLI commands with manual reads.
    for line in output.splitlines(keepends=True):
        digest = fingerprint(line)
        if receipts[digest]:
            receipts[digest] -= 1
            matched = True
        else:
            remaining.append(line)
    if help_sizes and remaining:
        rest = remove_help(remaining, help_sizes, receipts)
        matched = matched or len(rest) < len(remaining)
        remaining = rest
    cli = matched or any(re.search(r'(?:^|[\s/])' + re.escape(name) + r'''["'\s]''', command)
                         for name in launchers)
    if cli and not matched:
        counts['unmatched_launcher_mentions'] += 1
    if cli:
        counts['cli_shell_calls'] += 1
        counts['cli_command_characters'] += len(command)
    artifact = 'artifacts/' in command
    if artifact:
        counts['artifact_shell_calls'] += 1
        counts['artifact_command_characters'] += len(command)
    if not remaining:
        return
    text = ''.join(remaining)
    names = set(re.findall(r'(?:^|[\s/])([\w-]+\.md)\b', command))
    # Directory searches often name the matching manuals only in rg/grep output.
    if 'references' in command:
        names.update(re.findall(r'(?:^|/)references/([\w-]+\.md)[:-]', text, re.M))
    if artifact:
        group = 'unattributed' if 'references/' in command or 'SKILL.md' in names else 'artifact'
    elif names == {'SKILL.md'}:
        group = 'skill'
    elif 'references/' in command or names:
        group = 'manual'
    else:
        group = 'unattributed' if cli else 'other'
    counts[group + '_calls'] += 1
    counts[group + '_characters'] += len(text)
    counts['extra_characters'] += len(text)
    if cli:
        counts['mixed_shell_calls'] += 1
    if group in ('manual', 'skill'):
        for name in names:
            counts['reads:' + name] += 1
        if len(names) == 1:
            name = next(iter(names))
            counts['characters:' + name] += len(text)
            for heading in re.findall(r'^#{1,4} (.{1,100})$', text, re.M):
                counts['section:' + name + '/' + heading] += 1
        else:
            counts['ambiguous_document_characters'] += len(text)


def summarize(events):
    """Combine Codex JSONL and CLI records. Count the MCP payload once."""
    counts = Counter()
    receipts = Counter()
    launchers = set()
    help_sizes = set()
    shells = []
    started = {}
    last_failure = {}
    cache_reported = True
    for row in events:
        if row['type'] == 'session':
            counts['task_ms'] += row['elapsed_ms']
            counts['sessions'] += 1
            continue
        if row['type'] == 'catalog':
            counts['catalog_characters'] = row['characters']
            continue
        if row['type'] == 'item.started' and 'elapsed_ms' in row:
            started[row['item']['id']] = row['elapsed_ms']
            continue
        if row['type'] == 'turn.failed':
            counts['failed_turns'] += 1
            continue
        if row['type'] == 'turn.completed':
            cache_reported &= 'cached_input_tokens' in row['usage']
            counts.update(row['usage'])
            counts['turns'] += 1
            continue
        code = None
        issue = {}
        if row['type'] == 'cli':
            route = 'cli'
            counts['replays'] += int(bool(row.get('reused')))
            command, args = row['command'], row['arguments']
            counts['characters'] += row['characters']
            counts['cli_ms'] += row.get('elapsed_ms', 0)
            counts['cli_calls'] += 1
            if 'digest' in row:
                receipts[row['digest']] += 1
                launchers.add(row['launcher'])
                if command == 'help':
                    help_sizes.add(row['characters'])
            if row['failed']:
                code = row.get('code', 'unknown')
                issue = row
        elif row['type'] == 'item.completed':
            item = row['item']
            if item['type'] == 'command_execution':
                if item.get('id') in started and 'elapsed_ms' in row:
                    counts['shell_ms'] += row['elapsed_ms'] - started.pop(item['id'])
                shells.append(item)
                continue
            if item['type'] == 'collab_tool_call' and item.get('tool') in ('spawn_agent', 'spawnAgent'):
                counts['delegations'] += 1
            if item['type'] != 'mcp_tool_call' or not item['tool'].startswith('actrell_'):
                continue
            route = 'mcp'
            command = item['tool'].removeprefix('actrell_')
            args = item['arguments'] or {}
            counts['mcp_calls'] += 1
            if item.get('id') in started and 'elapsed_ms' in row:
                counts['mcp_ms'] += row['elapsed_ms'] - started.pop(item['id'])
                counts['timed_mcp_calls'] += 1
            counts['mcp_argument_characters'] += len(json.dumps(args, ensure_ascii=False, separators=(',', ':')))
            result = item.get('result')
            if result:
                text = result['content'][0]['text']
                if json.loads(text) != result['structured_content']:
                    raise ValueError('inconsistent MCP response')
                counts['characters'] += len(text)
                counts['replays'] += int(bool(result['structured_content'].get('reused')))
                if result['structured_content'].get('accepted') is False:
                    issue = result['structured_content']
                    code = issue.get('code', 'unknown')
            else:
                counts['transport_errors'] += 1
                code = 'transport'
        else:
            continue
        counts['calls'] += 1
        # Observable retries only: the same operation immediately follows a rejection.
        last, rule = last_failure.pop(route, (None, None))
        if last == command:
            counts['immediate_retries'] += 1
            counts['immediate_corrections'] += int(not code)
            if not code and rule:
                counts['corrected:' + rule] += 1
        if code:
            rule = None
            if issue.get('owner') and issue.get('rule_id'):
                rule = issue['owner'] + '/' + issue['rule_id']
                counts['rejected:' + rule] += 1
                if issue.get('expanded') or 'example' in issue or 'detail' in issue:
                    counts['expanded:' + rule] += 1
            last_failure[route] = command, rule
            counts['errors'] += 1
            counts['error:' + code] += 1
        counts['help'] += int(command == 'help')
        counts['help_reads'] += int(command == 'read' and str(args.get('ref', '')).startswith('help/'))
        counts['expansions'] += int(bool(args.get('ref')))
        counts[category(command, args)] += 1
    for item in shells:
        record_shell(counts, item, receipts, launchers, help_sizes)
    counts['unmatched_receipts'] = sum(receipts.values())
    counts['queries'] = counts['calls'] - counts['write'] - counts['preview']
    if cache_reported and counts['input_tokens']:
        counts['uncached_input_tokens'] = counts['input_tokens'] - counts['cached_input_tokens']
        counts['cache_ratio'] = counts['cached_input_tokens'] / counts['input_tokens']
    return counts


if __name__ == '__main__':
    if sys.argv[1:2] == ['capture']:
        sys.exit(capture(sys.argv[2], sys.argv[3], sys.argv[4:]))
    if sys.argv[1:2] == ['observe']:
        observe(sys.stdin, sys.stdout)
        sys.exit(0)
    events = (json.loads(line) for path in sys.argv[1:] for line in Path(path).read_text().splitlines())
    print(json.dumps(summarize(events), indent=2))
