import asyncio
import json
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@asynccontextmanager
async def mcp_session(server_params: StdioServerParameters):
    """Combines stdio transport setup and session initialization into a single context manager."""
    async with stdio_client(server_params) as (read, write):  # noqa: SIM117
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session

async def main():
    server_params = StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "gate_pyq_mcp"],
        env=None
    )

    # Clean combined single-line context manager
    async with mcp_session(server_params) as session:
        tools = await session.list_tools()
        print("Connected! Tools:", [t.name for t in tools.tools])
        
        result = await session.call_tool(
            "get_gate_pyqs",
            # arguments={"topic": "Paging", "subject": "OS", "target_count": 100}
            arguments={
                "topic": "interfaces",
                "subject": "Object-Oriented Programming",
                "target_count": 20,
            }
        )
        # 1. Parse string response into a Python dictionary / JSON object
        raw_text = result.content[0].text
        data = json.loads(raw_text)

        # 2. Save directly to a JSON file
        output_file = "questions.json"
        with open(output_file, "w", encoding="utf-8") as f:  # noqa: ASYNC230
            json.dump(data, f, indent=2, ensure_ascii=False)

        print(f"Successfully received JSON with {data.get('total_returned', 0)} questions!")
        print(f"Saved JSON data to '{output_file}'.")

if __name__ == "__main__":
    asyncio.run(main())