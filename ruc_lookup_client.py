import os
from typing import Any, Dict, Optional

import aiohttp


def _unquote_env(s: str) -> str:
    s = (s or "").strip()
    if len(s) >= 2 and ((s[0] == s[-1] == '"') or (s[0] == s[-1] == "'")):
        return s[1:-1].strip()
    return s


class RucLookupClient:
    def __init__(self, base_url: str, token: str = "", header_name: str = "Authorization"):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.header_name = header_name or "Authorization"

    @classmethod
    def from_env(cls) -> Optional["RucLookupClient"]:
        base_url = _unquote_env(os.getenv("RUC_LOOKUP_BASE_URL") or "")
        if not base_url:
            base_url = _unquote_env(os.getenv("RUC_LOOKUP_BASE_URL_FALLBACK") or "") or "https://oficina.stevedavila.com"
        token = _unquote_env(os.getenv("RUC_LOOKUP_TOKEN") or "")
        header_name = _unquote_env(os.getenv("RUC_LOOKUP_HEADER") or "x-api-key")
        return cls(base_url=base_url, token=token, header_name=header_name)

    async def lookup(self, ruc: str) -> Optional[Dict[str, Any]]:
        base = self.base_url.rstrip("/")
        if "/api/ruc" in base:
            url = f"{base}/{ruc}"
        else:
            url = f"{base}/api/ruc/{ruc}"
        headers: Dict[str, str] = {"Accept": "application/json"}
        if self.token:
            headers[self.header_name] = self.token
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status >= 400:
                    return {"_http_status": int(resp.status)}
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    return {"_http_status": int(resp.status), "_invalid_json": True}
                if not isinstance(data, dict):
                    return {"_http_status": int(resp.status), "_invalid_payload": True}
                return data

    @staticmethod
    def extract_name(data: Dict[str, Any]) -> Optional[str]:
        if data.get("encontrado") is False:
            return None

        c = data.get("contribuyente")
        if isinstance(c, dict):
            val = c.get("razon_social")
            if isinstance(val, str) and val.strip():
                return val.strip()

        d = data.get("data")
        if isinstance(d, dict):
            c2 = d.get("contribuyente")
            if isinstance(c2, dict):
                val = c2.get("razon_social")
                if isinstance(val, str) and val.strip():
                    return val.strip()

        for key in ("razon_social", "razonSocial", "nombre", "name", "nombre_o_razon_social", "denominacion"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()

        if isinstance(d, dict):
            for key in ("razon_social", "razonSocial", "nombre", "name", "nombre_o_razon_social", "denominacion"):
                val = d.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()

        resultados = data.get("resultados")
        if isinstance(resultados, list) and resultados:
            first = resultados[0]
            if isinstance(first, dict):
                val = first.get("razon_social")
                if isinstance(val, str) and val.strip():
                    return val.strip()

        if isinstance(d, dict):
            resultados2 = d.get("resultados")
            if isinstance(resultados2, list) and resultados2:
                first = resultados2[0]
                if isinstance(first, dict):
                    val = first.get("razon_social")
                    if isinstance(val, str) and val.strip():
                        return val.strip()

        return None
