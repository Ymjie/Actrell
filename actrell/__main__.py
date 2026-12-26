#!/usr/bin/env python3
"""Run Actrell from the Skill directory or with python -m actrell."""

import argparse
import json
import sys
from contextlib import redirect_stdout
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

if not __package__:
    # Bind this exact Skill's package, even through a symlink or a renamed checkout.
    spec = spec_from_file_location("actrell", Path(__file__).resolve().with_name("__init__.py"))
    package = module_from_spec(spec)
    sys.modules["actrell"] = package
    spec.loader.exec_module(package)

from actrell import ExecutionOptions, InvalidRequest, Runtime
from actrell.kernel.values import decode


def parse_args():
    parser = argparse.ArgumentParser(prog="actrell", description="发现架构和操作项目中的 Actrell 实例。")
    parser.add_argument("--project", default=".", help="工作项目根目录，默认使用当前目录")
    parser.add_argument("--register", action="append", default=[], metavar="MODULE",
                        help="临时导入并注册 Python 架构模块，可重复指定")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("config", help="查看项目的生效配置和存储后端")

    architectures = commands.add_parser("architectures", help="列出架构，指定名称时查看启动参数和动作概览")
    architectures.add_argument("name", nargs="?")
    architectures.add_argument("--dev", action="store_true", help="查看原定义的引用、部件和动作参数")
    atoms = commands.add_parser("atoms", help="发现可复用原子，指定名称时查看开发契约")
    atoms.add_argument("name", nargs="?")
    commands.add_parser("instances", help="列出项目实例及修订号")

    activate = commands.add_parser("activate", help="创建实例并返回上下文")
    activate.add_argument("name")
    context = commands.add_parser("context", help="读取实例摘要、使用说明和可用分组")
    context.add_argument("instance_id")
    describe = commands.add_parser("describe", help="查看当前可用动作或指定动作的参数和示例")
    describe.add_argument("instance_id")
    describe.add_argument("action", nargs="?")
    execute = commands.add_parser("execute", help="执行实例动作")
    execute.add_argument("instance_id")
    execute.add_argument("action")
    execute.add_argument("--request-id", help="写入重试时复用的请求 ID")
    execute.add_argument("--expected-revision", type=int, help="预期修订号")
    execute.add_argument("--check", action="store_true", help="预演写动作")
    for command in (activate, execute):
        command.add_argument("params", nargs="?", metavar="JSON", help="参数对象，传 - 从标准输入读取")
    return parser.parse_args()


def parameters(raw):
    if raw is None:
        return {}
    params = decode(sys.stdin.read() if raw == "-" else raw)
    if not isinstance(params, dict):
        raise InvalidRequest("expected a JSON parameter object")
    return params


def run(args):
    if args.command == "atoms":
        from actrell.composition import atoms
        return atoms(args.name)
    runtime = Runtime(args.project)
    if args.command == "config":
        return runtime.config
    if args.register:
        configured = runtime.config["architectures"]["modules"]
        sys.path.insert(0, str(runtime.root))
        for name in dict.fromkeys(args.register):
            if name not in configured:
                runtime.register(import_module(name))

    if args.command == "architectures":
        if args.name is None:
            if args.dev:
                raise InvalidRequest("--dev requires an architecture name")
            return runtime.architectures()
        return runtime.describe(args.name, development=args.dev)
    if args.command == "instances":
        return runtime.instances()
    if args.command == "activate":
        instance = runtime.activate(args.name, parameters(args.params))
        try:
            return instance.context()
        except (ValueError, OSError) as error:
            # Creation has already committed. Keep the ID so callers can resume it.
            return {"instance_id": instance.id, "context_error": str(error)}

    instance = runtime.open(args.instance_id)
    if args.command == "context":
        return instance.context()
    if args.command == "describe":
        return instance.describe(args.action)
    options = ExecutionOptions(request_id=args.request_id, expected_revision=args.expected_revision,
                               check=args.check)
    return instance.execute(args.action, parameters(args.params), options=options)


def main():
    args = parse_args()
    try:
        # Keep prints from project modules out of the JSON response.
        with redirect_stdout(sys.stderr):
            result = run(args)
    except (ValueError, OSError, ImportError) as error:
        failure = {"error": type(error).__name__, "message": str(error)}
        if isinstance(error, InvalidRequest) and error.field:
            failure["field"] = error.field
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
