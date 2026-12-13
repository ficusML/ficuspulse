import asyncio
import os

import httpx

from apps.agent.probe import check


async def main():
    url = os.environ["FICUSPULSE_SERVER"].rstrip("/")
    if not url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
        raise ValueError("Use HTTPS")
    headers = {"Authorization": "Bearer " + os.environ["FICUSPULSE_AGENT_KEY"]}
    async with httpx.AsyncClient(base_url=url, headers=headers, timeout=10) as client:

        async def work(task):
            result = await check(task["payload"])
            r = await client.post("/api/v1/agent/results", json=dict(id=task["id"], result=result))
            r.raise_for_status()

        while True:
            try:
                r = await client.post("/api/v1/agent/jobs")
                r.raise_for_status()
                await asyncio.gather(*(work(j) for j in r.json()))
            except httpx.HTTPError as e:
                print("Connection failed:", type(e).__name__, flush=True)
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
