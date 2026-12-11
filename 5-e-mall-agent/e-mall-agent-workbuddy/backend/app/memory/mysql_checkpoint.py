
from langgraph.checkpoint.mysql.aio import AIOMySQLSaver

#MYSQL_URI = "mysql://user:password@127.0.0.1:3306/langgraph_checkpoint"
MYSQL_URI = "mysql+pymysql://root:AAAaaa1234@127.0.0.1:3306/langgraph_checkpoint"

# 全局或者通过依赖注入持有
async def get_mysql_checkpointer() -> AIOMySQLSaver:
    saver = await AIOMySQLSaver.from_conn_string(MYSQL_URI)
    await saver.asetup()  # 首次建表，上线可单独跑一次后注释
    return saver
