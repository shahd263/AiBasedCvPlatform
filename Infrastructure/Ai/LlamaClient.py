"""HTTP client for the CV analysis model server.

Supports two deployment modes:
  - Local:    MODEL_SERVER_URL points to local docker (port 8000)
  - ECS:      MODEL_SERVER_URL points to the AWS ALB.
              If MODEL_WAKEUP_LAMBDA is set, invokes it via boto3 (IAM auth)
              on cold-start (502/503/504) and polls /health until ready.
              Alternatively MODEL_WAKEUP_URL can be used for HTTP-based wake-up.
"""

import asyncio
import json
import logging
import os

import httpx

logger = logging.getLogger(__name__)

LLAMA_SERVER_URL   = os.getenv("MODEL_SERVER_URL", "http://localhost:8000")
WAKEUP_LAMBDA_NAME = os.getenv("MODEL_WAKEUP_LAMBDA", "")   # preferred: boto3
WAKEUP_URL         = os.getenv("MODEL_WAKEUP_URL", "")       # fallback: HTTP
API_KEY            = os.getenv("MODEL_API_KEY", "")
AWS_REGION         = os.getenv("AWS_REGION", "us-east-1")

REQUEST_TIMEOUT    = float(os.getenv("MODEL_REQUEST_TIMEOUT", "180"))
COLD_START_TIMEOUT = float(os.getenv("MODEL_COLD_START_TIMEOUT", "300"))
HEALTH_POLL_INTERVAL = 10.0


class LlamaClient:
    """Async client that handles both warm and cold (scale-from-zero) requests."""

    def _headers(self) -> dict:
        return {"X-API-Key": API_KEY} if API_KEY else {}

    async def analyze(self, cv_data: dict) -> dict:
        try:
            return await self._post_analyze(cv_data, timeout=REQUEST_TIMEOUT)
        except (httpx.HTTPStatusError, httpx.ConnectError, httpx.ReadTimeout) as e:
            if not WAKEUP_LAMBDA_NAME and not WAKEUP_URL:
                raise
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code not in (502, 503, 504):
                raise
            logger.info("Model server cold — triggering wake-up: %s", e)

        await self._wake_up()
        await self._wait_until_healthy()
        return await self._post_analyze(cv_data, timeout=REQUEST_TIMEOUT)

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{LLAMA_SERVER_URL}/health", headers=self._headers())
                return r.status_code == 200
        except Exception:
            return False

    async def _post_analyze(self, cv_data: dict, timeout: float) -> dict:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{LLAMA_SERVER_URL}/analyze",
                json={"cv_data": cv_data},
                headers=self._headers(),
            )
            r.raise_for_status()
            return r.json()

    async def _wake_up(self) -> None:
        if WAKEUP_LAMBDA_NAME:
            # Preferred: invoke Lambda directly via boto3 (no public URL needed)
            import boto3
            lambda_client = boto3.client("lambda", region_name=AWS_REGION)
            await asyncio.to_thread(
                lambda_client.invoke,
                FunctionName=WAKEUP_LAMBDA_NAME,
                InvocationType="RequestResponse",
                Payload=json.dumps({}),
            )
            logger.info("Wake-up Lambda invoked: %s", WAKEUP_LAMBDA_NAME)
        elif WAKEUP_URL:
            # Fallback: HTTP function URL
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(WAKEUP_URL)
                logger.info("Wake-up URL response: %s %s", r.status_code, r.text[:200])

    async def _wait_until_healthy(self) -> None:
        deadline = asyncio.get_event_loop().time() + COLD_START_TIMEOUT
        async with httpx.AsyncClient(timeout=10.0) as client:
            while asyncio.get_event_loop().time() < deadline:
                try:
                    r = await client.get(
                        f"{LLAMA_SERVER_URL}/health",
                        headers=self._headers(),
                    )
                    if r.status_code == 200 and r.json().get("status") == "ok":
                        logger.info("Model server is ready")
                        return
                except (httpx.ConnectError, httpx.ReadTimeout, httpx.HTTPStatusError):
                    pass
                await asyncio.sleep(HEALTH_POLL_INTERVAL)

        raise TimeoutError(
            f"Model server did not become healthy within {COLD_START_TIMEOUT}s"
        )
