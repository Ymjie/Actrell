"""Load an architecture and its local helpers in a catalog-specific namespace."""

import ast
import sys
from importlib.machinery import ModuleSpec, PathFinder, SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import RLock

from ..capabilities import structured_output
from ..capabilities.architectures import Driver
from ..kernel import DeclarationError

PREFIX = "_trellis_arch_"
_load_lock = RLock()


class ArchitectureSource(SourceFileLoader):
    """Enforce the public import boundary on ordinary Python imports, including helpers."""

    def get_code(self, fullname):
        tree = ast.parse(self.get_data(self.path), filename=self.path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                modules = [node.module]
            else:
                continue
            for name in modules:
                if name.partition(".")[0] == "trellis" and name != Driver.__module__:
                    raise DeclarationError(
                        f"{self.path}:{node.lineno}: architectures may import only {Driver.__module__} from Trellis"
                    )
        return compile(tree, self.path, "exec", dont_inherit=True)


class ArchitectureModules:
    @staticmethod
    def find_spec(fullname, path, target=None):
        if not fullname.startswith(PREFIX) or path is None:
            return None
        spec = PathFinder.find_spec(fullname, path, target)
        if spec and isinstance(spec.loader, SourceFileLoader):
            spec.loader = ArchitectureSource(fullname, spec.origin)
        return spec


def load_driver(path: Path, catalog: Path) -> type[Driver]:
    # Manual imports share sys.modules. Only publish one initializing module per name.
    with _load_lock:
        return _load_driver(path, catalog)


def _load_driver(path: Path, catalog: Path) -> type[Driver]:
    # Relative imports can occur in command handlers after the driver has loaded.
    if ArchitectureModules not in sys.meta_path:
        sys.meta_path.insert(0, ArchitectureModules)
    package = f"{PREFIX}{abs(hash(catalog))}"
    if package not in sys.modules:
        root = ModuleSpec(package, loader=None, is_package=True)
        root.submodule_search_locations = [str(catalog)]
        sys.modules[package] = module_from_spec(root)

    name = f"{package}.driver_{abs(hash(path))}"
    spec = spec_from_file_location(
        name, path, loader=ArchitectureSource(name, str(path)), submodule_search_locations=[str(path.parent)],
    )
    module = module_from_spec(spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        with structured_output():
            spec.loader.exec_module(module)
        implementation = getattr(module, "Implementation", None)
        if not isinstance(implementation, type) or not issubclass(implementation, Driver):
            raise DeclarationError(f"{path}: expected Implementation(Driver)")
        return implementation
    except BaseException as exc:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        if isinstance(exc, (ImportError, SyntaxError, AttributeError)):
            raise DeclarationError(f"invalid architecture driver {path}: {exc}") from exc
        raise
