"""
简道云 API HTTP 客户端
统一封装 9 个接口，Bearer Token 鉴权，统一错误处理
"""

import httpx
from typing import Any, Optional

BASE_URL = "https://www.jiandaoyun.com/api"

# 简道云错误码映射
ERROR_CODES = {
    1_000_000: "系统错误",
    1_000_001: "请求参数错误",
    1_000_002: "API Key 无效或未授权",
    1_000_003: "请求频率超限",
    1_000_004: "数据不存在",
    1_000_005: "权限不足",
    1_000_006: "数据条数超出限制",
    1_020_006: "应用不存在",
    1_040_010: "表单不存在",
}


class JiandaoyunError(Exception):
    """简道云 API 错误"""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


def _make_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _raise_for_error(data: dict) -> None:
    """解析简道云返回的错误结构，抛出可读异常"""
    code = data.get("code", 0)
    if code != 0:
        msg = ERROR_CODES.get(code, data.get("msg", "未知错误"))
        raise JiandaoyunError(code, msg)


# ─────────────────────────────────────────────
# 应用/表单发现类
# ─────────────────────────────────────────────

async def list_apps(
    api_key: str,
    limit: int = 100,
    skip: int = 0,
) -> dict:
    """列出所有可访问的应用"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/list",
            headers=_make_headers(api_key),
            json={"limit": limit, "skip": skip},
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


async def list_forms(
    api_key: str,
    app_id: str,
) -> dict:
    """列出应用下所有表单"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/list",
            headers=_make_headers(api_key),
            json={"app_id": app_id},
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


async def get_form_fields(
    api_key: str,
    app_id: str,
    entry_id: str,
) -> dict:
    """获取表单字段结构（字段名、类型等）"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/widget/list",
            headers=_make_headers(api_key),
            json={"app_id": app_id, "entry_id": entry_id},
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


# ─────────────────────────────────────────────
# 数据读取类
# ─────────────────────────────────────────────

async def get_record(
    api_key: str,
    app_id: str,
    entry_id: str,
    data_id: str,
) -> dict:
    """按 data_id 查询单条记录"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/get",
            headers=_make_headers(api_key),
            json={"app_id": app_id, "entry_id": entry_id, "data_id": data_id},
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


async def query_records(
    api_key: str,
    app_id: str,
    entry_id: str,
    fields: Optional[list[str]] = None,
    limit: int = 100,
    data_id: Optional[str] = None,
    filters: Optional[dict[str, Any]] = None,
    filter: Optional[dict] = None,
) -> dict:
    """查询多条记录，支持筛选和分页。

    Args:
        filters: 简单 key-value 筛选，自动转为 eq 条件，例如 {"姓名": "张三"}
        filter:  原生 filter 结构，支持 lt/gt/like/range 等复杂条件
                 优先级高于 filters
    """
    payload: dict[str, Any] = {
        "app_id": app_id,
        "entry_id": entry_id,
        "limit": limit,
    }
    if fields:
        payload["fields"] = fields
    if data_id:
        payload["data_id"] = data_id

    # 构建 filter 结构
    if filter:
        # 直接使用原生结构
        payload["filter"] = filter
    elif filters:
        # 将简单 key-value 转为 eq 条件
        conditions = [
            {"field": k, "method": "eq", "value": [str(v)]}
            for k, v in filters.items()
        ]
        payload["filter"] = {
            "rel": "and",
            "cond": conditions,
        }

    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/list",
            headers=_make_headers(api_key),
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


# ─────────────────────────────────────────────
# 数据写入类
# ─────────────────────────────────────────────

async def create_record(
    api_key: str,
    app_id: str,
    entry_id: str,
    data: dict[str, Any],
    data_creator: Optional[str] = None,
) -> dict:
    """新建单条记录"""
    payload: dict[str, Any] = {
        "app_id": app_id,
        "entry_id": entry_id,
        "data": data,
    }
    if data_creator:
        payload["data_creator"] = data_creator

    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/create",
            headers=_make_headers(api_key),
            json=payload,
        )
        resp.raise_for_status()
        data_resp = resp.json()
        _raise_for_error(data_resp)
        return data_resp


async def create_records_batch(
    api_key: str,
    app_id: str,
    entry_id: str,
    data_list: list[dict[str, Any]],
) -> dict:
    """批量新建记录（≤100 条）"""
    if len(data_list) > 100:
        raise ValueError("批量创建最多 100 条，请分批提交")

    async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/batch_create",
            headers=_make_headers(api_key),
            json={
                "app_id": app_id,
                "entry_id": entry_id,
                "data_list": data_list,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data


async def update_record(
    api_key: str,
    app_id: str,
    entry_id: str,
    data_id: str,
    data: dict[str, Any],
) -> dict:
    """修改单条记录"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/update",
            headers=_make_headers(api_key),
            json={
                "app_id": app_id,
                "entry_id": entry_id,
                "data_id": data_id,
                "data": data,
            },
        )
        resp.raise_for_status()
        data_resp = resp.json()
        _raise_for_error(data_resp)
        return data_resp


async def delete_record(
    api_key: str,
    app_id: str,
    entry_id: str,
    data_id: str,
) -> dict:
    """删除单条记录"""
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        resp = await client.post(
            f"{BASE_URL}/v5/app/entry/data/delete",
            headers=_make_headers(api_key),
            json={
                "app_id": app_id,
                "entry_id": entry_id,
                "data_id": data_id,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        _raise_for_error(data)
        return data
