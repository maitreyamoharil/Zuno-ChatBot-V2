"""Separate LangGraph workflows for chat turns and final summarization."""

from langgraph.graph import END, START, StateGraph

from Nodes.InitialQueryIdentification import initial_query_identification_node
from Nodes.CareerConversation import career_conversation_node
from Nodes.MoreInsights import more_insights_node
from Nodes.SummarizeConversation import summarize_conversation_node
from state import ConversationState


def route_from_start(state: ConversationState) -> str:
    """Select the correct node for the next user message."""
    stage = state.get("workflow_stage")
    if stage in {"identify", "confirm_category"}:
        return "InitialQueryIdentification"
    if stage == "insights":
        return "MoreInsights"
    if stage == "career_discovery":
        return "CareerConversation"
    return END


def route_after_identification(state: ConversationState) -> str:
    """Enter MoreInsights only after explicit category confirmation."""
    if state.get("workflow_stage") == "insights" and state.get("category_locked"):
        return "MoreInsights"
    # The confirmation turn locks Career; only then ask the first question.
    if state.get("workflow_stage") == "career_discovery" and not state.get("response"):
        return "CareerConversation"
    return END


def build_chat_graph():
    """Build the chat graph. It never runs the summary node."""
    builder = StateGraph(ConversationState)
    builder.add_node("InitialQueryIdentification", initial_query_identification_node)
    builder.add_node("MoreInsights", more_insights_node)
    builder.add_node("CareerConversation", career_conversation_node)
    builder.add_conditional_edges(START, route_from_start)
    builder.add_conditional_edges(
        "InitialQueryIdentification", route_after_identification
    )
    builder.add_edge("MoreInsights", END)
    builder.add_edge("CareerConversation", END)
    return builder.compile()


def build_summary_graph():
    """Build a one-node graph, invoked only by POST /api/summarize."""
    builder = StateGraph(ConversationState)
    builder.add_node("SummarizeConversation", summarize_conversation_node)
    builder.add_edge(START, "SummarizeConversation")
    builder.add_edge("SummarizeConversation", END)
    return builder.compile()


chat_graph = build_chat_graph()
summary_graph = build_summary_graph()
