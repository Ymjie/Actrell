"""Count CLI boundary events and Codex MCP calls, including rejections."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path


def capture(entry, log, argv):
    """Forward one call verbatim. Log only routing fields and receipt size."""
    proc = subprocess.run([entry, *argv], capture_output=True)
    sys.stdout.buffer.write(proc.stdout)
    sys.stderr.buffer.write(proc.stderr)
    command = next((arg for arg in argv if not arg.startswith('-')), 'help')
    if argv[:1] == ['--project'] and len(argv) > 2:
        command = argv[2]
    if '--help' in argv or '-h' in argv:
        command = 'help'
    args = {}
    for index, arg in enumerate(argv):
        flag, inline, value = arg.partition('=')
        if flag in ('--definition', '--content', '--check'):
            args[flag[2:]] = True
        if flag == '--ref' and (inline or index + 1 < len(argv)):
            args['ref'] = value if inline else argv[index + 1]
    output = proc.stderr if proc.returncode else proc.stdout
    event = dict(type='cli', command=command, arguments=args, failed=bool(proc.returncode),
                 characters=len(output.decode().strip()))
    with Path(log).open('a', encoding='utf-8') as stream:
        print(json.dumps(event), file=stream)
    return proc.returncode


def category(command, args):
    if args.get('check'):
        return 'preview'
    if command == 'compile' and 'definition' not in args:
        return 'contract'
    if command == 'architectures' and args.get('ref') == 'extraction':
        return 'contract'
    if command == 'context':
        if args.get('ref') in ('original', 'definition'):
            return 'reference'
        return 'contract' if args.get('ref', '').startswith('contracts/') else 'state'
    if command == 'memory' and 'content' not in args:
        return 'memory'
    if command in ('instances', 'trials', 'config'):
        return 'state'
    if command in ('architectures', 'definitions', 'help'):
        return 'reference'
    return 'write'


def summarize(events):
    """Combine Codex JSONL and CLI records. Count the MCP payload once."""
    counts = Counter()
    for row in events:
        if row['type'] == 'turn.completed':
            counts.update(row['usage'])
            counts['turns'] += 1
            continue
        if row['type'] == 'cli':
            command, args = row['command'], row['arguments']
            counts['characters'] += row['characters']
            counts['errors'] += int(row['failed'])
        elif row['type'] == 'item.completed':
            item = row['item']
            if item['type'] == 'collab_tool_call':
                counts['delegations'] += 1
            if item['type'] != 'mcp_tool_call' or not item['tool'].startswith('actrell_'):
                continue
            command = item['tool'].removeprefix('actrell_')
            args = item['arguments'] or {}
            result = item.get('result')
            if result:
                text = result['content'][0]['text']
                if json.loads(text) != result['structured_content']:
                    raise ValueError('inconsistent MCP response')
                counts['characters'] += len(text)
            else:
                counts['transport_errors'] += 1
            counts['errors'] += int(not result or result['structured_content'].get('accepted') is False)
        else:
            continue
        counts['calls'] += 1
        counts[category(command, args)] += 1
    counts['queries'] = counts['calls'] - counts['write'] - counts['preview']
    counts['uncached_input_tokens'] = counts['input_tokens'] - counts['cached_input_tokens']
    return counts


if __name__ == '__main__':
    if sys.argv[1:2] == ['capture']:
        sys.exit(capture(sys.argv[2], sys.argv[3], sys.argv[4:]))
    events = (json.loads(line) for path in sys.argv[1:] for line in Path(path).read_text().splitlines())
    print(json.dumps(summarize(events), indent=2))
