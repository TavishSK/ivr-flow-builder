from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.schemas.flow import (
    AIIntentNode,
    BranchNode,
    CollectNode,
    EndNode,
    FlowDefinition,
    FlowNode,
    PromptNode,
    TransferNode,
)


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    node_id: str | None = None


def _schema_issues(error: ValidationError) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    for item in error.errors():
        location = item.get("loc", ())
        node_id = None

        if len(location) >= 2 and location[0] == "nodes":
            node_id = str(location[1])

        field_path = ".".join(str(part) for part in location)
        detail = item.get("msg", "Invalid value.")

        if node_id is not None:
            message = (
                f"Node '{node_id}' has an invalid value: {detail} "
                f"(field: {field_path})"
            )
        else:
            message = f"Invalid flow definition: {detail} (field: {field_path})"

        issues.append(
            ValidationIssue(
                code="invalid_schema",
                message=message,
                node_id=node_id,
            )
        )

    return issues


def _outgoing_targets(node: FlowNode) -> list[str]:
    if isinstance(node, PromptNode):
        return [node.next]

    if isinstance(node, CollectNode):
        return [node.next, node.no_input]

    if isinstance(node, AIIntentNode):
        return list(node.edges.values())

    if isinstance(node, BranchNode):
        return [
            condition.target for condition in node.conditions
        ] + [node.default]

    return []


def _is_terminal(node: FlowNode) -> bool:
    return isinstance(node, (EndNode, TransferNode))


def _strongly_connected_components(
    graph: dict[str, list[str]],
) -> list[set[str]]:
    """Find strongly connected components using Tarjan's algorithm."""

    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    low_links: dict[str, int] = {}
    components: list[set[str]] = []

    def visit(node_id: str) -> None:
        nonlocal index

        indices[node_id] = index
        low_links[node_id] = index
        index += 1

        stack.append(node_id)
        on_stack.add(node_id)

        for target in graph[node_id]:
            if target not in indices:
                visit(target)
                low_links[node_id] = min(
                    low_links[node_id],
                    low_links[target],
                )
            elif target in on_stack:
                low_links[node_id] = min(
                    low_links[node_id],
                    indices[target],
                )

        if low_links[node_id] == indices[node_id]:
            component: set[str] = set()

            while True:
                current = stack.pop()
                on_stack.remove(current)
                component.add(current)

                if current == node_id:
                    break

            components.append(component)

    for node_id in graph:
        if node_id not in indices:
            visit(node_id)

    return components


def validate_flow(
    flow_data: dict[str, Any] | FlowDefinition,
) -> list[ValidationIssue]:
    """
    Validate the flow structure and graph.

    Returns an empty list when the flow is valid.
    Otherwise, returns node-specific validation issues.
    """

    try:
        flow = (
            flow_data
            if isinstance(flow_data, FlowDefinition)
            else FlowDefinition.model_validate(flow_data)
        )
    except ValidationError as error:
        return _schema_issues(error)

    issues: list[ValidationIssue] = []
    nodes = flow.nodes

    if flow.start not in nodes:
        issues.append(
            ValidationIssue(
                code="missing_start",
                message=f"Start node '{flow.start}' does not exist.",
            )
        )

    # Build the graph and check AI intent edge declarations.
    graph: dict[str, list[str]] = {}

    for node_id, node in nodes.items():
        targets = _outgoing_targets(node)
        graph[node_id] = [
            target for target in targets if target in nodes
        ]

        for target in targets:
            if target not in nodes:
                issues.append(
                    ValidationIssue(
                        code="missing_edge_target",
                        message=(
                            f"Node '{node_id}' points to missing "
                            f"node '{target}'."
                        ),
                        node_id=node_id,
                    )
                )

        if isinstance(node, AIIntentNode):
            expected_edges = set(node.intents) | {"fallback"}

            for intent in node.intents:
                if intent not in node.edges:
                    issues.append(
                        ValidationIssue(
                            code="missing_intent_edge",
                            message=(
                                f"AI intent '{intent}' has no edge "
                                f"in node '{node_id}'."
                            ),
                            node_id=node_id,
                        )
                    )

            if "fallback" not in node.edges:
                issues.append(
                    ValidationIssue(
                        code="missing_fallback_edge",
                        message=(
                            f"AI intent node '{node_id}' "
                            "must define a fallback edge."
                        ),
                        node_id=node_id,
                    )
                )

            for edge_name in sorted(set(node.edges) - expected_edges):
                issues.append(
                    ValidationIssue(
                        code="unexpected_intent_edge",
                        message=(
                            f"AI intent node '{node_id}' has an "
                            f"undefined edge '{edge_name}'."
                        ),
                        node_id=node_id,
                    )
                )

    # Stop graph-level checks if the start node does not exist.
    if flow.start not in nodes:
        return issues

    # Find every node reachable from the start node.
    reachable: set[str] = set()
    pending = deque([flow.start])

    while pending:
        current = pending.popleft()

        if current in reachable:
            continue

        reachable.add(current)

        for target in graph[current]:
            if target not in reachable:
                pending.append(target)

    # Every declared node must be reachable.
    for node_id in sorted(set(nodes) - reachable):
        issues.append(
            ValidationIssue(
                code="unreachable_node",
                message=(
                    f"Node '{node_id}' cannot be reached "
                    "from the start node."
                ),
                node_id=node_id,
            )
        )

    # Every non-terminal node must have at least one valid outgoing edge.
    for node_id, node in nodes.items():
        if _is_terminal(node):
            continue

        if not graph[node_id]:
            issues.append(
                ValidationIssue(
                    code="dead_end",
                    message=(
                        f"Node '{node_id}' has no valid outgoing edge."
                    ),
                    node_id=node_id,
                )
            )

    # Check whether reachable nodes can eventually reach a terminal.
    reverse_graph: dict[str, list[str]] = {
        node_id: [] for node_id in nodes
    }

    for source, targets in graph.items():
        for target in targets:
            reverse_graph[target].append(source)

    can_finish: set[str] = {
        node_id
        for node_id, node in nodes.items()
        if _is_terminal(node)
    }

    pending = deque(can_finish)

    while pending:
        current = pending.popleft()

        for predecessor in reverse_graph[current]:
            if predecessor not in can_finish:
                can_finish.add(predecessor)
                pending.append(predecessor)

    for node_id in sorted(reachable - can_finish):
        issues.append(
            ValidationIssue(
                code="no_terminal_path",
                message=(
                    f"Node '{node_id}' has no path to an "
                    "end or transfer node."
                ),
                node_id=node_id,
            )
        )

    # Detect cycles and require a bounded collect-node escape.
    components = _strongly_connected_components(graph)

    for component in components:
        is_cycle = (
            len(component) > 1
            or any(
                node_id in graph[node_id]
                for node_id in component
            )
        )

        if not is_cycle:
            continue

        has_external_exit = any(
            target not in component
            for node_id in component
            for target in graph[node_id]
        )

        if not has_external_exit:
            issues.append(
                ValidationIssue(
                    code="loop_no_exit",
                    message=(
                        "A cycle has no outgoing edge. "
                        "Add a path out of the loop."
                    ),
                    node_id=min(component),
                )
            )
            continue

        has_bounded_collect = any(
            isinstance(nodes[node_id], CollectNode)
            and nodes[node_id].max_retries > 0
            and nodes[node_id].no_input in nodes
            and nodes[node_id].no_input not in component
            for node_id in component
        )

        if not has_bounded_collect:
            issues.append(
                ValidationIssue(
                    code="unbounded_loop",
                    message=(
                        "A cycle has no bounded collect-node retry "
                        "path. Add a collect node with max_retries "
                        "greater than zero and a no_input edge "
                        "outside the cycle."
                    ),
                    node_id=min(component),
                )
            )

    return issues
