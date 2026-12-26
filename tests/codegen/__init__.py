"""Codegen tests (DESIGN.md section 9.4) and the helpers they share.

``pipeline()`` runs steps 1-4 of the generator (load, IR, shapes, naming) once per session;
``generated()`` adds steps 5-6 (params, models). Neither writes anything: the generator only
writes in ``codegen.__main__.main``.
"""

from __future__ import annotations

import functools
from typing import Any, Dict, List, Optional, Tuple

from codegen.ir import NO_EXAMPLE, OpIR


@functools.cache
def pipeline() -> Tuple[Any, List[OpIR]]:
    """``(inputs, ops)`` after load, IR, shapes and naming on the vendored spec."""
    from codegen.ir import build_ir
    from codegen.load import load_inputs
    from codegen.naming import name_operations
    from codegen.shapes import apply_shapes

    inputs = load_inputs()
    ops = build_ir(inputs)
    apply_shapes(ops, inputs.overrides)
    name_operations(ops, inputs.naming)
    return inputs, ops


@functools.cache
def generated() -> Any:
    """The ``codegen.emit.Generated`` model (params and response models) of the vendored spec."""
    from codegen.emit import Generated

    inputs, ops = pipeline()
    return Generated(ops, inputs.naming, inputs.overrides)


def ops_by_id() -> Dict[str, OpIR]:
    return {o.id: o for o in pipeline()[1]}


def make_op(
    op_id: str,
    method: str,
    path: str,
    *,
    product: str = "server",
    tag: str = "Widgets",
    kind: str = "object",
    shape_path: Tuple[str, ...] = (),
    read_only: Optional[bool] = None,
    params: Optional[List[Dict[str, Any]]] = None,
    input_schema: Optional[Dict[str, Any]] = None,
    returns: Optional[str] = None,
    schema: Optional[Dict[str, Any]] = None,
    example: Any = NO_EXAMPLE,
    namespace: str = "",
    method_name: str = "",
) -> OpIR:
    """A synthetic operation, shaped like the catalog entries the generator reads."""
    cat: Dict[str, Any] = {
        "name": op_id,
        "product": product,
        "tag": tag,
        "method": method,
        "path": path,
        "readOnly": method == "GET" if read_only is None else read_only,
        "destructive": False,
        "billable": False,
        "params": params or [],
        "inputSchema": input_schema or {"type": "object", "properties": {}},
        "mirrors": [],
    }
    if returns is not None:
        cat["returns"] = returns
    op = OpIR(
        cat=cat,
        spec_op={},
        success_status="200",
        success_media="application/json",
        success_schema=schema,
        success_example=example,
    )
    op.shape_kind = kind
    op.shape_path = shape_path
    op.namespace = namespace
    op.method_name = method_name
    return op
