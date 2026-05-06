from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROTOCOL_VERSION = "2025-11-25"
SERVER_PATH = Path(__file__).with_name("server.py")


class MCPStdioClient:
    def __init__(self) -> None:
        self.next_id = 1
        self.process = subprocess.Popen(
            [sys.executable, str(SERVER_PATH)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self.next_id
        self.next_id += 1
        message: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
        }
        if params is not None:
            message["params"] = params

        self._send(message)
        response = self._read()
        if response.get("id") != request_id:
            raise RuntimeError(f"Unexpected response id: {response}")
        return response

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)

    def _send(self, message: dict[str, Any]) -> None:
        if self.process.stdin is None:
            raise RuntimeError("Server stdin is closed")
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        print("C -> S", line)
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()

    def _read(self) -> dict[str, Any]:
        if self.process.stdout is None:
            raise RuntimeError("Server stdout is closed")
        line = self.process.stdout.readline()
        if not line:
            stderr = ""
            if self.process.stderr is not None:
                stderr = self.process.stderr.read()
            raise RuntimeError(f"Server exited without a response. stderr={stderr!r}")
        print("S -> C", line.rstrip())
        return json.loads(line)

    def close(self) -> None:
        if self.process.stdin is not None:
            self.process.stdin.close()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=2)


def require_result(response: dict[str, Any]) -> dict[str, Any]:
    if "error" in response:
        raise RuntimeError(json.dumps(response["error"], indent=2))
    return response["result"]


def section(title: str) -> None:
    print()
    print(f"=== {title} ===")


def content_text(result: dict[str, Any]) -> str:
    return result["content"][0]["text"]


def main() -> int:
    client = MCPStdioClient()
    try:
        section("1. initialize: negotiate protocol and capabilities")
        init_result = require_result(
            client.request(
                "initialize",
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "order-demo-mcp-client",
                        "title": "Order Demo MCP Client",
                        "version": "0.1.0",
                    },
                },
            )
        )
        print("Negotiated protocol:", init_result["protocolVersion"])
        client.notify("notifications/initialized")

        section("2. tools/list: discover callable tools")
        tools = require_result(client.request("tools/list"))["tools"]
        print("Tools:", ", ".join(tool["name"] for tool in tools))

        section("3. resources/read: add application context")
        playbook = require_result(
            client.request("resources/read", {"uri": "sales://playbook"})
        )
        print(playbook["contents"][0]["text"])

        section("4. prompts/get: fetch a reusable prompt template")
        prompt = require_result(
            client.request(
                "prompts/get",
                {
                    "name": "draft_order_followup",
                    "arguments": {"order_id": "A1002", "tone": "friendly"},
                },
            )
        )
        print(prompt["messages"][0]["content"]["text"])

        section("5. tools/call: look up order A1002")
        order_result = require_result(
            client.request(
                "tools/call",
                {"name": "find_order", "arguments": {"order_id": "A1002"}},
            )
        )
        order = order_result["structuredContent"]
        print(content_text(order_result))

        section("6. tools/call: calculate discount from order data")
        discount_result = require_result(
            client.request(
                "tools/call",
                {
                    "name": "calculate_discount",
                    "arguments": {
                        "customer_tier": order["customer_tier"],
                        "subtotal": order["subtotal"],
                    },
                },
            )
        )
        print(content_text(discount_result))

        section("7. tools/call: draft follow-up message")
        followup_result = require_result(
            client.request(
                "tools/call",
                {
                    "name": "suggest_followup",
                    "arguments": {"order_id": "A1002", "tone": "friendly"},
                },
            )
        )
        print(followup_result["structuredContent"]["message"])

    finally:
        client.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
