import asyncio
import json
from pathlib import Path

from mcp import Client, StdioServerParameters

PROJECT = Path(__file__).resolve().parents[2]

# The child process does NOT inherit your environment, so pass what it needs.
SERVER = StdioServerParameters(
    command="uv",
    args=["--directory", str(PROJECT), "run", "python", "-m", "autospec.mcp_server"],
    env={"HF_HUB_OFFLINE": "1"},
)


async def main() -> None:
    async with Client(SERVER) as client:
        # 1. Discover the tools
        listed = await client.list_tools()
        for tool in listed.tools:
            print(f"{tool.name}: {(tool.description or '').splitlines()[0]}")
            print(f"   input: {json.dumps(tool.input_schema.get('properties', {}))}")

        # 2. Call one
        result = await client.call_tool("search_specs", {"query": "SWS_NvM_00984", "top_k": 2})
        print("\nsearch_specs is_error:", result.is_error)
        for passage in result.structured_content["result"]:
            print(f"  page {passage['page']}: {passage['text'][:80]}...")

        # 3. Call one with bad input
        bad = await client.call_tool("analyze_test_log", {"file_name": "../../etc/passwd"})
        print("\nanalyze_test_log is_error:", bad.is_error)
        for block in bad.content:
            print("  message:", getattr(block, "text", block))


if __name__ == "__main__":
    asyncio.run(main())
