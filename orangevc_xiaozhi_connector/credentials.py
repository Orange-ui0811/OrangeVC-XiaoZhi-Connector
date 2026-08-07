from __future__ import annotations

from urllib.parse import parse_qs, urlparse


SERVICE_NAME = "OrangeVC.XiaoZhiConnector"
XIAOZHI_ENDPOINT_KEY = "xiaozhi-mcp-endpoint"
ORANGEVC_BASE_URL_KEY = "orangevc-base-url"
ORANGEVC_DEVICE_TOKEN_KEY = "orangevc-device-token"
LOCAL_MODEL_API_KEY = "local-model-api-key"


def validate_xiaozhi_endpoint(endpoint: str, allow_custom: bool = False) -> str:
    value = endpoint.strip()
    parsed = urlparse(value)
    if parsed.scheme.lower() != "wss":
        raise ValueError("小智 MCP 地址必须使用 wss://")
    if not parsed.hostname:
        raise ValueError("小智 MCP 地址格式不正确")
    if not allow_custom and parsed.hostname != "api.xiaozhi.me":
        raise ValueError("官方模式只允许 api.xiaozhi.me；其他服务请主动开启自定义兼容模式")
    token = parse_qs(parsed.query).get("token", [])
    if not token or not token[0].strip():
        raise ValueError("小智 MCP 地址缺少 token")
    return value


def save_xiaozhi_endpoint(endpoint: str, allow_custom: bool = False) -> None:
    import keyring

    keyring.set_password(
        SERVICE_NAME,
        XIAOZHI_ENDPOINT_KEY,
        validate_xiaozhi_endpoint(endpoint, allow_custom=allow_custom),
    )


def load_xiaozhi_endpoint(allow_custom: bool | None = None) -> str:
    import keyring

    value = _get_with_legacy(keyring, XIAOZHI_ENDPOINT_KEY)
    if not value:
        raise RuntimeError("尚未配置小智 MCP 接入点，请先运行 configure-xiaozhi")
    if allow_custom is None:
        from .config import Settings

        allow_custom = Settings.load().custom_xiaozhi_service
    return validate_xiaozhi_endpoint(value, allow_custom=allow_custom)


def clear_xiaozhi_endpoint() -> None:
    import keyring

    _delete_all(keyring, (XIAOZHI_ENDPOINT_KEY,))


def validate_orangevc_base_url(base_url: str) -> str:
    value = base_url.strip().rstrip("/")
    parsed = urlparse(value)
    local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise ValueError("OrangeVC 正式地址必须使用 HTTPS；仅本机测试允许 HTTP")
    if not parsed.hostname or parsed.query or parsed.fragment:
        raise ValueError("OrangeVC 地址格式不正确")
    return value


def save_orangevc_credentials(base_url: str, token: str) -> None:
    import keyring

    normalized = validate_orangevc_base_url(base_url)
    if not token.startswith("ojd_") or len(token) < 30:
        raise ValueError("OrangeVC 设备令牌格式不正确")
    keyring.set_password(SERVICE_NAME, ORANGEVC_BASE_URL_KEY, normalized)
    keyring.set_password(SERVICE_NAME, ORANGEVC_DEVICE_TOKEN_KEY, token)


def load_orangevc_credentials() -> tuple[str, str]:
    import keyring

    base_url = keyring.get_password(SERVICE_NAME, ORANGEVC_BASE_URL_KEY)
    token = keyring.get_password(SERVICE_NAME, ORANGEVC_DEVICE_TOKEN_KEY)
    if not base_url or not token:
        raise RuntimeError("尚未绑定 OrangeVC 账号，请先运行 configure-orangevc")
    return validate_orangevc_base_url(base_url), token


def clear_orangevc_credentials() -> None:
    import keyring

    _delete_all(
        keyring,
        (
            ORANGEVC_BASE_URL_KEY,
            ORANGEVC_DEVICE_TOKEN_KEY,
        ),
    )


def save_local_model_api_key(api_key: str) -> None:
    import keyring

    value = api_key.strip()
    if len(value) < 8:
        raise ValueError("模型 API Key 格式不正确")
    keyring.set_password(SERVICE_NAME, LOCAL_MODEL_API_KEY, value)


def load_local_model_api_key() -> str:
    import keyring

    value = _get_with_legacy(keyring, LOCAL_MODEL_API_KEY)
    if not value:
        raise RuntimeError("尚未保存本地模型辅助识别所需的 API Key")
    return value


def clear_local_model_api_key() -> None:
    import keyring

    _delete_all(keyring, (LOCAL_MODEL_API_KEY,))


def clear_all_credentials() -> None:
    clear_xiaozhi_endpoint()
    clear_orangevc_credentials()
    clear_local_model_api_key()


def credential_status() -> dict[str, bool]:
    import keyring

    return {
        "xiaozhi": bool(_get_with_legacy(keyring, XIAOZHI_ENDPOINT_KEY)),
        "orangevc": bool(keyring.get_password(SERVICE_NAME, ORANGEVC_DEVICE_TOKEN_KEY)),
        "model": bool(_get_with_legacy(keyring, LOCAL_MODEL_API_KEY)),
    }


def _get_with_legacy(keyring, key: str) -> str | None:
    return keyring.get_password(SERVICE_NAME, key)


def _delete_all(keyring, keys: tuple[str, ...]) -> None:
    for key in keys:
        try:
            keyring.delete_password(SERVICE_NAME, key)
        except keyring.errors.PasswordDeleteError:
            pass
