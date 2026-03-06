"""
简道云 MCP 服务
基于 FastMCP 3.x，SSE 传输，注册 9 个 Tools

API Key 传递方式（客户端配置一次，无需每次传参）：
  MCP 配置中添加 header：Authorization: Bearer <api_key>
  或 query param：?api_key=<api_key>（仅 SSE 握手请求有效，建议用 header）
"""

import contextvars
from typing import Any, Optional

from fastmcp import FastMCP
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

import client as jdy

# ─────────────────────────────────────────────
# 每个请求的 api_key 上下文变量
# ─────────────────────────────────────────────

_api_key: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jiandaoyun_api_key", default=""
)


def _get_api_key() -> str:
    return _api_key.get()


def _missing_key_error() -> dict:
    return {
        "error": (
            "未配置 API Key。请在 MCP 客户端配置中添加：\n"
            '  headers: {"Authorization": "Bearer <your_api_key>"}\n'
            "Claude Code 示例：\n"
            '  claude mcp add --transport sse jiandaoyun '
            "http://localhost:8765/sse "
            '--header "Authorization: Bearer <your_api_key>"'
        )
    }


# ─────────────────────────────────────────────
# Starlette 中间件：从请求头提取 API Key
# ─────────────────────────────────────────────

class ApiKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
        else:
            key = (
                request.headers.get("x-api-key", "")
                or request.query_params.get("api_key", "")
            )
        token = _api_key.set(key)
        try:
            return await call_next(request)
        finally:
            _api_key.reset(token)


# ─────────────────────────────────────────────
# FastMCP 实例
# ─────────────────────────────────────────────

mcp = FastMCP(
    "jiandaoyun",
    instructions=(
        "你是简道云数据助手。通过这些 Tools 可以读取、写入、查询简道云表单数据。\n"
        "API Key 已在连接时配置，无需在每次调用时传入。\n"
        "使用前建议先调用 list_apps → list_forms → get_form_fields 了解数据结构，"
        "再进行读写操作。"
    ),
)


# ─────────────────────────────────────────────
# 应用/表单发现类 Tools
# ─────────────────────────────────────────────

@mcp.tool()
async def list_apps(limit: int = 100, skip: int = 0) -> dict:
    """列出当前 API Key 可访问的所有简道云应用。

    Args:
        limit: 每页返回数量，默认 100
        skip:  跳过条数，用于分页，默认 0
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.list_apps(api_key=api_key, limit=limit, skip=skip)
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def list_forms(app_id: str) -> dict:
    """列出指定应用下的所有表单（entry）。

    Args:
        app_id: 应用 ID（从 list_apps 获取）
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.list_forms(api_key=api_key, app_id=app_id)
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def get_form_fields(app_id: str, entry_id: str) -> dict:
    """获取表单的字段结构，包括字段名称、类型、label 等信息。
    在读写数据之前，建议先调用此接口了解字段结构。

    Args:
        app_id:   应用 ID
        entry_id: 表单 ID（从 list_forms 获取）
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.get_form_fields(
            api_key=api_key, app_id=app_id, entry_id=entry_id
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


# ─────────────────────────────────────────────
# 数据读取类 Tools
# ─────────────────────────────────────────────

@mcp.tool()
async def get_record(app_id: str, entry_id: str, data_id: str) -> dict:
    """按 data_id 查询表单中的单条记录。

    Args:
        app_id:   应用 ID
        entry_id: 表单 ID
        data_id:  记录 ID（_id 字段）
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.get_record(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            data_id=data_id,
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def query_records(
    app_id: str,
    entry_id: str,
    fields: Optional[list[str]] = None,
    limit: int = 100,
    data_id: Optional[str] = None,
    filters: Optional[dict[str, Any]] = None,
    filter: Optional[dict] = None,
) -> dict:
    """查询表单中的多条记录，支持字段筛选和分页。

    筛选方式（二选一）：
    - filters: 简单 key-value 字典，自动转为"等于"条件
    - filter:  原生 filter 结构，支持复杂条件（lt/gt/like/range 等）
      当 filter 和 filters 同时传入时，filter 优先。

    Args:
        app_id:   应用 ID
        entry_id: 表单 ID
        fields:   需要返回的字段名列表，不传则返回所有字段
        limit:    最多返回条数，默认 100，最大 100
        data_id:  从指定 data_id 之后开始返回（用于翻页）
        filters:  简单筛选条件，key 为字段名，value 为精确匹配值
        filter:   原生筛选结构，支持复杂条件
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.query_records(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            fields=fields,
            limit=limit,
            data_id=data_id,
            filters=filters,
            filter=filter,
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


# ─────────────────────────────────────────────
# 数据写入类 Tools
# ─────────────────────────────────────────────

@mcp.tool()
async def create_record(
    app_id: str,
    entry_id: str,
    data: dict[str, Any],
    data_creator: Optional[str] = None,
) -> dict:
    """在表单中新建一条记录。

    data 字段格式示例：
    - 文本字段: {"_widget_1234": {"value": "文本内容"}}
    - 数字字段: {"_widget_1234": {"value": 123}}
    - 日期字段: {"_widget_1234": {"value": "2024-01-01"}}

    Args:
        app_id:       应用 ID
        entry_id:     表单 ID
        data:         记录数据，key 为字段 name，value 为 {"value": ...} 结构
        data_creator: 数据创建者用户名（可选）
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.create_record(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            data=data,
            data_creator=data_creator,
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def create_records_batch(
    app_id: str,
    entry_id: str,
    data_list: list[dict[str, Any]],
) -> dict:
    """批量新建多条记录（最多 100 条）。

    Args:
        app_id:    应用 ID
        entry_id:  表单 ID
        data_list: 记录数据列表，每项格式同 create_record 的 data 参数

    Returns:
        {"status": "success", "success_count": N, "success_ids": ["id1", "id2", ...]}
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.create_records_batch(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            data_list=data_list,
        )
    except ValueError as e:
        return {"error": str(e)}
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def update_record(
    app_id: str,
    entry_id: str,
    data_id: str,
    data: dict[str, Any],
) -> dict:
    """修改表单中的单条记录。只需传入需要修改的字段，不传的字段保持不变。

    Args:
        app_id:   应用 ID
        entry_id: 表单 ID
        data_id:  记录 ID（_id 字段）
        data:     需要修改的字段数据，格式同 create_record 的 data 参数
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.update_record(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            data_id=data_id,
            data=data,
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


@mcp.tool()
async def delete_record(app_id: str, entry_id: str, data_id: str) -> dict:
    """删除表单中的单条记录（不可恢复，请谨慎操作）。

    Args:
        app_id:   应用 ID
        entry_id: 表单 ID
        data_id:  记录 ID（_id 字段）
    """
    api_key = _get_api_key()
    if not api_key:
        return _missing_key_error()
    try:
        return await jdy.delete_record(
            api_key=api_key,
            app_id=app_id,
            entry_id=entry_id,
            data_id=data_id,
        )
    except jdy.JiandaoyunError as e:
        return {"error": str(e), "code": e.code}
    except Exception as e:
        return {"error": f"请求失败: {e}"}


# ─────────────────────────────────────────────
# 启动（附加 ApiKeyMiddleware）
# ─────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(
        transport="sse",
        host="0.0.0.0",
        port=8765,
        middleware=[Middleware(ApiKeyMiddleware)],
    )
