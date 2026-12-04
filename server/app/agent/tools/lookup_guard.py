"""Stops the model from hammering a lookup that already failed in this conversation."""

from google.adk.tools import ToolContext

_STATE_KEY = "failed_lookups"
_DO_NOT_RETRY = (
    "This lookup already failed in this conversation. Do not call it again; report that "
    "the record could not be checked."
)


def previous_failure(tool_context: ToolContext, tool: str, order_id: int) -> dict | None:
    """The earlier failed result for the same lookup, marked "do not retry", if there is one."""
    failed = tool_context.state.get(_STATE_KEY) or {}
    earlier = failed.get(f"{tool}:{order_id}")
    if earlier is None:
        return None
    return {**earlier, "message": f"{earlier.get('message', '')} {_DO_NOT_RETRY}".strip()}


def remember_failure(tool_context: ToolContext, tool: str, order_id: int, result: dict) -> dict:
    """Record a non-success result so a repeat of the same lookup is not run again."""
    if result.get("status") != "success":
        failed = dict(tool_context.state.get(_STATE_KEY) or {})
        failed[f"{tool}:{order_id}"] = result
        tool_context.state[_STATE_KEY] = failed
    return result
