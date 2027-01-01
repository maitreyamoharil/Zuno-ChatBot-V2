"""Small helpers shared by the LangGraph nodes."""


def start_node(state: dict, node_name: str) -> dict:
    """Print and record the node as soon as it starts executing."""
    status = f"[NODE] {node_name} is executing"
    print(status, flush=True)

    executed_nodes = list(state.get("executed_nodes", []))
    executed_nodes.append(node_name)

    return {
        **state,
        "current_node": node_name,
        "node_status": status,
        "executed_nodes": executed_nodes,
    }


def node_result(state: dict, node_name: str, response: str, **updates) -> dict:
    """Return updated state while retaining node execution details."""
    result = {
        "current_node": state.get("current_node", node_name),
        "node_status": state.get(
            "node_status", f"[NODE] {node_name} is executing"
        ),
        "executed_nodes": state.get("executed_nodes", []),
        "response": response,
        "response_language": state.get("response_language", "english"),
    }
    result.update(updates)
    return result
