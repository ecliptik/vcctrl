"""Run by test_mcp_agent.py under agent/.venv: calls tools of the real server
through the real MCP client and prints what a client gets, as JSON."""
import asyncio
import base64
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, "agent"))
import vcctrl_mcp  # noqa: E402
from mcp.client import Client  # noqa: E402
from PIL import Image  # noqa: E402


async def main():
    got = []
    async with Client(vcctrl_mcp.mcp) as client:
        for name, args in json.loads(sys.argv[1]):
            res = await client.call_tool(name, args)
            assert not res.is_error, res
            one = {"json": json.loads(res.content[0].text), "size": None}
            assert len(res.content) <= 2, res
            for block in res.content[1:]:
                assert block.mime_type == "image/jpeg", block
                im = Image.open(io.BytesIO(base64.b64decode(block.data)))
                one["size"] = im.size
                one["first"] = im.convert("L").getpixel((4, 4))
            got.append(one)
    print(json.dumps(got))


asyncio.run(main())
