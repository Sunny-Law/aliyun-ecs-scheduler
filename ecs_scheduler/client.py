"""最小化阿里云 ECS API 客户端。"""

from __future__ import annotations

from typing import Any

import requests

from .signing import sign_v3_request


class EcsError(RuntimeError):
    """ECS 请求或响应错误。"""


class EcsApiError(EcsError):
    """ECS API 返回了错误响应。"""

    def __init__(
        self,
        *,
        action: str,
        status_code: int,
        code: str,
        message: str,
        request_id: str,
    ) -> None:
        self.action = action
        self.status_code = status_code
        self.code = code
        self.message = message
        self.request_id = request_id
        super().__init__(
            f"{action} 失败: HTTP {status_code}, Code={code or '-'}, "
            f"Message={message or '-'}, RequestId={request_id or '-'}"
        )


class EcsClient:
    """为单个地域提供状态查询及实例启停。"""

    def __init__(
        self,
        *,
        access_key_id: str,
        access_key_secret: str,
        region_id: str,
        timeout: float = 15,
        session: requests.Session | None = None,
    ) -> None:
        self._access_key_id = access_key_id
        self._access_key_secret = access_key_secret
        self.region_id = region_id
        self._timeout = timeout
        self._session = session if session is not None else requests.Session()
        self._owns_session = session is None

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def _request(self, action: str, parameters: dict[str, object]) -> dict[str, Any]:
        signed = sign_v3_request(
            access_key_id=self._access_key_id,
            access_key_secret=self._access_key_secret,
            action=action,
            parameters=parameters,
            region_id=self.region_id,
        )
        try:
            response = self._session.request(
                method=signed.method,
                url=signed.url,
                headers=signed.headers,
                timeout=self._timeout,
            )
        except requests.RequestException as exc:
            raise EcsError(f"{action} 网络请求失败: {exc}") from exc

        if not 200 <= response.status_code < 300:
            data = self._response_json(response, allow_empty=True)
            raise EcsApiError(
                action=action,
                status_code=response.status_code,
                code=str(data.get("Code", "")),
                message=str(data.get("Message", "")),
                request_id=str(data.get("RequestId", "")),
            )

        data = self._response_json(response, allow_empty=False)
        if not isinstance(data, dict):
            raise EcsError(f"{action} 返回的 JSON 不是对象")
        return data

    @staticmethod
    def _response_json(
        response: requests.Response, *, allow_empty: bool
    ) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            if allow_empty:
                return {}
            raise EcsError("ECS API 返回了无法解析的 JSON") from exc
        if data is None and allow_empty:
            return {}
        if not isinstance(data, dict):
            if allow_empty:
                return {}
            raise EcsError("ECS API 返回的 JSON 不是对象")
        return data

    def describe_status(self, instance_id: str) -> str:
        data = self._request(
            "DescribeInstanceStatus",
            {
                "RegionId": self.region_id,
                "PageNumber": "1",
                "PageSize": "10",
                "InstanceId.1": instance_id,
            },
        )

        payload = data.get("InstanceStatuses")
        statuses: Any = []
        if isinstance(payload, dict):
            statuses = payload.get("InstanceStatus", [])
        elif isinstance(payload, list):
            statuses = payload
        if isinstance(statuses, dict):
            statuses = [statuses]
        if not isinstance(statuses, list):
            statuses = []

        for item in statuses:
            if isinstance(item, dict) and item.get("InstanceId") == instance_id:
                status = item.get("Status")
                if isinstance(status, str) and status:
                    return status
                break
        raise EcsError(f"DescribeInstanceStatus 未返回实例 {instance_id} 的有效状态")

    def start_instance(self, instance_id: str) -> str:
        data = self._request("StartInstance", {"InstanceId": instance_id})
        return str(data.get("RequestId", ""))

    def stop_instance(
        self,
        instance_id: str,
        *,
        force: bool,
        mode: str,
    ) -> str:
        data = self._request(
            "StopInstance",
            {
                "InstanceId": instance_id,
                "ForceStop": "true" if force else "false",
                "StoppedMode": mode,
            },
        )
        return str(data.get("RequestId", ""))
