import os
from typing import Any, Dict, Optional, Tuple

import aiohttp


class SunatClient:
    def __init__(self, base_url: str, api_key: str, api_secret: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.api_secret = api_secret

    @classmethod
    def from_env(cls) -> Optional["SunatClient"]:
        base_url = (os.getenv("SUNAT_API_BASE_URL") or "").strip()
        api_key = (os.getenv("SUNAT_API_KEY") or "").strip()
        api_secret = (os.getenv("SUNAT_API_SECRET") or "").strip()
        if not base_url or not api_key or not api_secret:
            return None
        return cls(base_url=base_url, api_key=api_key, api_secret=api_secret)

    def _headers(self) -> Dict[str, str]:
        return {
            "X-Api-Key": self.api_key,
            "X-Api-Secret": self.api_secret,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def _json(self, method: str, path: str, *, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        async with aiohttp.ClientSession() as session:
            async with session.request(method, url, headers=self._headers(), json=body) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    raise RuntimeError(f"HTTP {resp.status}: {data}")
                if not isinstance(data, dict) or data.get("estado") != "exito":
                    raise RuntimeError(f"Respuesta inválida: {data}")
                return data

    async def create_factura(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = await self._json("POST", "/facturas", body=payload)
        return data.get("datos") or {}

    async def get_factura(self, factura_id: int) -> Dict[str, Any]:
        data = await self._json("GET", f"/facturas/{factura_id}")
        return data.get("datos") or {}

    async def download_pdf(self, factura_id: int, *, fmt: str = "a4") -> Tuple[bytes, str]:
        url = f"{self.base_url}/facturas/{factura_id}/pdf"
        if fmt:
            url = f"{url}?format={fmt}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers={k: v for k, v in self._headers().items() if k != "Content-Type"}) as resp:
                if resp.status >= 400:
                    try:
                        data = await resp.json(content_type=None)
                    except Exception:
                        data = await resp.text()
                    raise RuntimeError(f"HTTP {resp.status}: {data}")
                content = await resp.read()
                filename = "factura.pdf"
                cd = resp.headers.get("Content-Disposition") or ""
                if "filename=" in cd:
                    filename = cd.split("filename=", 1)[1].strip().strip("\"'")
                return content, filename

