from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.mysql.aio import AIOMySQLSaver

MYSQL_URI = "mysql://root:AAAaaa1234@127.0.0.1:3306/ecom_agent"


@asynccontextmanager
async def get_mysql_checkpointer() -> AsyncIterator[AIOMySQLSaver]:
    async with AIOMySQLSaver.from_conn_string(MYSQL_URI) as saver:
        await saver.setup()          # 异步版只有 setup，没有 asetup；幂等
        yield saver                  # ← 交出实例，但「租约」不结束
    # 只有调用方的 async with 退出，才走到这里 → 连接才关