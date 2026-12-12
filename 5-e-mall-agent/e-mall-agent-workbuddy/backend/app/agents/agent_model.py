import operator
from typing import TypedDict, Annotated, Any

from langchain_core.messages import BaseMessage

PERSONA = (
    "你是电商平台的智能客服编排器。必须只依据工具返回与知识库事实回答，不得虚构订单或商品。"
    "遇到权限不足时明确告知用户。回答使用简洁中文。"
)


class SupervisorState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], operator.add]
    history: list[BaseMessage]
    user_input: str
    user_id: str
    role: str
    route: str
    trace_id: str
    final_answer: str
    context_snapshot: dict[str, Any]
