import os
from typing import Any, Dict, Optional

import aiohttp


class RucLookupClient:
    def __init__(self, base_url: str, token: str = "", header_name: str = "Authorization"):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.header_name = header_name or "Authorization"

    @classmethod
    def from_env(cls) -> Optional["RucLookupClient"]:
        base_url = (os.getenv("RUC_LOOKUP_BASE_URL") or "").strip()
        if not base_url:
            return None
        token = (os.getenv("RUC_LOOKUP_TOKEN") or "").strip()
        header_name = (os.getenv("RUC_LOOKUP_HEADER") or "Authorization").strip()
        return cls(base_url=base_url, token=token, header_name=header_name)

    async def lookup(self, ruc: str) -> Optional[Dict[str, Any]]:
        url = f"{self.base_url.rstrip('/')}/{ruc}"
        headers: Dict[str, str] = {"Accept": "application/json"}
        if self.token:
            headers[self.header_name] = self.token
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status >= 400:
                    return None
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    return None
                if not isinstance(data, dict):
                    return None
                return data

    @staticmethod
    def extract_name(data: Dict[str, Any]) -> Optional[str]:
        for key in ("razon_social", "razonSocial", "nombre", "name", "nombre_o_razon_social", "denominacion"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        d = data.get("data")
        if isinstance(d, dict):
            for key in ("razon_social", "razonSocial", "nombre", "name", "nombre_o_razon_social", "denominacion"):
                val = d.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        return None

