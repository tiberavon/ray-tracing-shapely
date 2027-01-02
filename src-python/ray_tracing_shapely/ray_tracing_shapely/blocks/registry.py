"""
Python-specific module: block registry
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
Blocks: calls with typed inputs and outputs, declared, kept by name
===============================================================================
A block is one call into the library: its inputs and outputs are `Port`s,
each with a value type (`blocks.types`). Blocks are **declared**, not inferred
from annotations (an annotation says ``float`` where a wire needs a length in
millimetres, ``Point`` where it needs a position or a direction):

    @block(inputs={"slice": RAYFILE_SLICE, "power": Quantity("W")},
           outputs={"source": SCENE_ENTRY})
    def source_from_slice(slice, power): ...

The decorator registers the function and returns it unchanged: it stays an
ordinary function to call from a notebook. `run_block(name, inputs)` runs a
block from the JSON form of its inputs, parsed and checked at the boundary
(`KA9`), and gives the JSON form of its outputs; `call_block` does the same
with live values, for a kernel. `catalogue()` is every block, described as
JSON: what a graph editor's palette and an agent's tool list are made from.

The constructors (every designed element, every primitive) are blocks too,
generated from the recipe registry and the primitives' property schemas
(`blocks.library`) the first time the registry is read, so a satellite's
recipe registered later is a block as well.

A satellite's own blocks come by an **entry point** of the group
``ray_tracing_shapely.blocks``, naming a module that declares them: this
distribution imports it, once, and never names the satellite. One that cannot
be imported is warned of and left out.
===============================================================================
"""

from __future__ import annotations

import inspect
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

from .types import BlockTypeError, ValueType, from_description

_MISSING = object()


@dataclass
class Port:
    """One input or output of a block."""

    name: str
    type: ValueType
    required: bool = True
    default: Any = None                     # the live default, when not required
    doc: str = ""

    def describe(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"name": self.name, "type": self.type.describe(), "required": self.required}
        if not self.required:
            out["default"] = None if self.default is None else self.type.format(self.default)
        if self.doc:
            out["doc"] = self.doc
        return out


@dataclass
class Block:
    """A call with typed inputs and outputs.

    ``call`` takes the live inputs by name and returns the live outputs by name.
    """

    name: str
    kind: str                               # "function", "recipe" or "primitive"
    inputs: List[Port]
    outputs: List[Port]
    call: Callable[[Dict[str, Any]], Dict[str, Any]]
    doc: str = ""
    origin: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)
    #: Ways of giving the same thing, each the inputs it takes: one of them is needed, e.g. [["p1", "p2"], ["axis"]].
    either: List[List[str]] = field(default_factory=list)
    #: Inputs that mean something only when another is given: input -> that one.
    only_with: Dict[str, str] = field(default_factory=dict)
    #: Whether it works what is before it out again (`sweep`): then ``again``, a function of the changed input, is given with
    #: its inputs, and the name of that input is its input ``change``.
    reruns: bool = False
    #: Inputs whose values are offered from the others: input -> a function of the live inputs given (the rest None) that gives
    #: the values a canvas lists, e.g. the surfaces an axis crosses. It may raise BlockTypeError: then there are none yet.
    choices: Dict[str, Callable[[Dict[str, Any]], List[Any]]] = field(default_factory=dict)
    #: Inputs' former names, still read: old -> the name now.
    old_names: Dict[str, str] = field(default_factory=dict)

    def renamed(self, given: Dict[str, Any]) -> Dict[str, Any]:
        """Inputs by the names they have now.

        Raises:
            BlockTypeError: One is given by its old name and its new one.
        """
        both = [f"{new!r} and {old!r}, its old name" for old, new in self.old_names.items() if old in given and new in given]
        if both:
            raise BlockTypeError(f"{self.name}: {', '.join(both)}, are both given")
        return {self.old_names.get(k, k): v for k, v in given.items()}

    def needed(self, given: Dict[str, Any]) -> List[str]:
        """The inputs still to be given before the block can run; for a thing to be given one of two ways, the first's.

        A required input of an optional type given as null is given: null is a value it takes (a flat face's radius),
        as `_inputs` reads it. The editor never stores a null: clearing an input removes it.
        """
        from .types import Optional_  # noqa: PLC0415
        out = [p.name for p in self.inputs if p.required and given.get(p.name) is None
               and not (p.name in given and isinstance(p.type, Optional_))]
        if self.either and not any(all(given.get(k) is not None for k in way) for way in self.either):
            begun = max(self.either, key=lambda way: sum(given.get(k) is not None for k in way))      # the first, if none is
            out += [k for k in begun if given.get(k) is None]
        return out

    def idle(self, given: Dict[str, Any]) -> List[str]:
        """The inputs not given that there is no point in giving: the other way is taken, or what they go with is not there."""
        out = [k for k, other in self.only_with.items() if given.get(other) is None]
        if any(all(given.get(k) is not None for k in way) for way in self.either):
            out += [k for way in self.either for k in way]
        return [k for k in out if given.get(k) is None]

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "kind": self.kind, "doc": self.doc, "origin": self.origin,
                "inputs": [p.describe() for p in self.inputs], "outputs": [p.describe() for p in self.outputs],
                **({"either": self.either} if self.either else {}), **self.extra}

    def _inputs(self, given: Dict[str, Any],
                parse: Optional[Callable[[Port, Any, str], Any]] = None) -> Dict[str, Any]:
        """The live inputs: each given one parsed by its type (or by ``parse``), the rest defaulted."""
        if parse is None:
            def parse(port: Port, value: Any, where: str) -> Any:
                return port.type.parse(value, where)
        known = {p.name for p in self.inputs}
        unknown = sorted(set(given) - known)
        if unknown:
            raise BlockTypeError(f"{self.name}: no input {', '.join(map(repr, unknown))}; "
                                 f"inputs: {', '.join(p.name for p in self.inputs)}")
        live: Dict[str, Any] = {}
        from .types import Optional_  # noqa: PLC0415
        for port in self.inputs:
            if port.name in given and given[port.name] is not None:
                live[port.name] = parse(port, given[port.name], f"{self.name}.{port.name}")
            elif port.name in given and isinstance(port.type, Optional_):
                live[port.name] = None                # given, and null: what an optional allows
            elif port.required:
                raise BlockTypeError(f"{self.name}: input {port.name!r} ({port.type!r}) is required")
            else:
                live[port.name] = port.default
        return live

    def outputs_from(self, live: Dict[str, Any]) -> Dict[str, Any]:
        """The live outputs, from every live input; a quantity knows its unit."""
        out = dict(self.call(live))
        for port in self.outputs:
            if port.name in out:
                out[port.name] = port.type.mark(out[port.name])
        return out

    def call_live(self, inputs: Dict[str, Any], wired: Optional[Dict[str, Any]] = None,
                  again: Optional[Callable[[Any], Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Run with live (or JSON) inputs, each checked by its type; the live outputs.

        ``wired`` holds inputs that are another block's live outputs, taken as
        they are, but a quantity in the input's own unit (`Measure`). A plain
        float is taken to be in it already. A graph checks each wire's type before it compiles
        (C-GRAPH-02); a call by hand is trusted.
        """
        inputs, wired = self.renamed(inputs), self.renamed(wired or {})
        both = sorted(set(inputs) & set(wired))
        if both:
            raise BlockTypeError(f"{self.name}: {', '.join(map(repr, both))} given both as an input and wired")

        def parse(port: Port, value: Any, where: str) -> Any:
            return port.type.receive(value) if port.name in wired else port.type.parse(value, where)
        live = self._inputs({**inputs, **wired}, parse)
        if self.reruns:
            if again is None:
                raise BlockTypeError(f"{self.name}: it works a graph out again, so it runs in one; by hand, give call_block again, "
                                     "a function of the changed value")
            live["again"] = again
        return self.outputs_from(live)

    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """Run from the JSON form of the inputs; the JSON form of the outputs."""
        out = self.call_live(inputs)
        return {p.name: (None if out.get(p.name) is None else p.type.format(out[p.name])) for p in self.outputs}


_REGISTRY: Dict[str, Block] = {}
_GENERATED = False
#: The entry-point group a satellite names its blocks' module under.
ENTRY_POINTS = "ray_tracing_shapely.blocks"
_SATELLITES = False


def _load_satellites() -> None:
    """Import every installed satellite's blocks, once."""
    global _SATELLITES
    if _SATELLITES:
        return
    _SATELLITES = True                                # first: a satellite's module may read the registry itself
    from importlib.metadata import entry_points  # noqa: PLC0415
    for point in sorted(entry_points(group=ENTRY_POINTS), key=lambda p: p.value):
        try:
            point.load()
        except Exception as exc:  # noqa: BLE001 -- a satellite that is broken must not take the core's blocks with it
            warnings.warn(f"the blocks of {point.value} are left out: {type(exc).__name__}: {exc}", stacklevel=2)


def _ports(spec: Dict[str, Union[ValueType, Port, tuple]], signature: Optional[inspect.Signature] = None) -> List[Port]:
    ports = []
    for name, t in spec.items():
        if isinstance(t, Port):
            ports.append(t)
            continue
        doc = ""
        if isinstance(t, tuple):                      # (type, doc)
            t, doc = t
        param = signature.parameters.get(name) if signature else None
        has_default = param is not None and param.default is not inspect.Parameter.empty
        ports.append(Port(name, t, required=not has_default, default=param.default if has_default else None,
                          doc=doc))
    return ports


def block(name: Optional[str] = None, *, inputs: Dict[str, Union[ValueType, Port]],
          outputs: Dict[str, Union[ValueType, Port]], doc: Optional[str] = None,
          either: Optional[List[List[str]]] = None, reruns: bool = False) -> Callable:
    """Declare a function a block; it is returned unchanged.

    Args:
        name: The block's name (default: the function's).
        inputs: Its parameters' types, by name: every parameter a block passes,
            each a type, a ``(type, doc)`` pair, or a `Port`. A parameter with a
            default in the signature is optional.
        outputs: Its outputs' types. With one output the function returns the
            value; with several, a dict of them by name.
        doc: A one-line description (default: the docstring's first line).
        either, reruns: As `Block`'s.
    """
    def register(func: Callable) -> Callable:
        sig = inspect.signature(func)
        missing = [n for n in inputs if n not in sig.parameters]
        if missing:
            raise ValueError(f"{func.__name__}: no parameter {', '.join(missing)}")
        out_ports = _ports(outputs)
        single = out_ports[0].name if len(out_ports) == 1 else None

        def call(live: Dict[str, Any]) -> Dict[str, Any]:
            result = func(**live)
            return {single: result} if single else dict(result)

        add_block(Block(name or func.__name__, "function", _ports(inputs, sig), out_ports, call,
                        doc=doc or (inspect.getdoc(func) or "").split("\n")[0],
                        origin=f"{func.__module__}:{func.__qualname__}", either=either or [], reruns=reruns))
        return func
    return register


def add_block(b: Block) -> Block:
    """Register a block (its name must be new)."""
    if b.name in _REGISTRY and _REGISTRY[b.name].origin != b.origin:
        raise ValueError(f"a block named {b.name!r} exists ({_REGISTRY[b.name].origin})")
    _REGISTRY[b.name] = b
    return b


def _ensure() -> None:
    global _GENERATED
    from . import cardinal_points, chain, claims, crossing, curve_points, economics, evenness, eye_safety, flow_lines, glass_working, led_library, lens_bricks, library, nonimaging_bricks, matrix_sheets, moulding_cost, pairs, placing, probes, seems_from, sweep, view, which_way, worked_out  # noqa: F401, PLC0415 -- the declarations, and the constructors generated
    library.constructor_blocks(refresh=not _GENERATED)
    pairs.pair_blocks()
    _GENERATED = True
    _load_satellites()


def get_block(name: str) -> Block:
    """The block named `name`; an element's old name finds it too."""
    from ..analysis.scene_file import _RECIPE_ALIASES  # noqa: PLC0415
    _ensure()
    name = _RECIPE_ALIASES.get(name, name) if isinstance(name, str) else name
    if name not in _REGISTRY:
        raise BlockTypeError(f"no block {name!r}; blocks: {', '.join(sorted(_REGISTRY))}")
    return _REGISTRY[name]


def list_blocks(kind: Optional[str] = None) -> List[str]:
    """The blocks' names, sorted; of one kind (function, recipe, primitive) if given."""
    _ensure()
    return sorted(n for n, b in _REGISTRY.items() if kind is None or b.kind == kind)


_CATALOGUE: Optional[tuple] = None


def catalogue() -> List[Dict[str, Any]]:
    """Every block, described as JSON.

    Kept for as long as the registry holds the same blocks (the graph editor asks for it on every
    action, and describing every block's types costs about 0.15 s); each caller gets its own list, whose
    entries are shared: read them, do not change them.
    """
    global _CATALOGUE
    _ensure()
    key = tuple((n, id(b)) for n, b in sorted(_REGISTRY.items()))
    if _CATALOGUE is None or _CATALOGUE[0] != key:
        _CATALOGUE = (key, [_REGISTRY[n].describe() for n, _ in key])
    return list(_CATALOGUE[1])


def run_block(name: str, inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Run a block from its inputs' JSON form; its outputs' JSON form."""
    return get_block(name).run(inputs)


def call_block(name: str, inputs: Dict[str, Any], wired: Optional[Dict[str, Any]] = None,
               again: Optional[Callable[[Any], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Run a block with live (or JSON) inputs, and ``wired`` live outputs of other blocks; its live outputs. One that works
    things out again (`sweep`) is given the function that does, ``again``."""
    return get_block(name).call_live(inputs, wired, again)


def wire_accepts(source: Dict[str, Any], target: Dict[str, Any]) -> bool:
    """Whether an output described as `source` may feed an input described as `target`."""
    return from_description(target).accepts(from_description(source))


__all__ = ["Block", "Port", "add_block", "block", "call_block", "catalogue", "get_block", "list_blocks",
           "run_block", "wire_accepts"]
