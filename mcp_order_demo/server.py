from __future__ import annotations

import json
import sys
from typing import Any


PROTOCOL_VERSION = "2025-11-25"

ORDERS: dict[str, dict[str, Any]] = {
    "A1001": {
        "order_id": "A1001",
        "customer": "Acme Robotics",
        "customer_tier": "gold",
        "item": "Vision Sensor Kit",
        "quantity": 3,
        "subtotal": 4200.0,
        "status": "packed",
        "next_step": "Ship after payment confirmation",
    },
    "A1002": {
        "order_id": "A1002",
        "customer": "Northwind Labs",
        "customer_tier": "platinum",
        "item": "Edge AI Gateway",
        "quantity": 2,
        "subtotal": 9800.0,
        "status": "waiting_for_inventory",
        "next_step": "Offer partial shipment or 3-day delay credit",
    },
    "A1003": {
        "order_id": "A1003",
        "customer": "Blue Peak Retail",
        "customer_tier": "silver",
        "item": "Barcode Scanner Bundle",
        "quantity": 12,
        "subtotal": 3600.0,
        "status": "delivered",
        "next_step": "Ask for delivery confirmation and feedback",
    },
}

TIER_DISCOUNTS = {
    "bronze": 0.00,
    "silver": 0.05,
    "gold": 0.10,
    "platinum": 0.15,
}

PLAYBOOK = """Sales playbook:
- Platinum customers get proactive delay notices and a concrete recovery option.
- Gold customers get a concise status update plus one next step.
- Silver customers get a polite status update and a feedback request after delivery.
- Never promise a ship date unless inventory status is confirmed."""


TOOLS: list[dict[str, Any]] = [
    {
        "name": "find_order",
        "title": "Find Order",
        "description": "Look up one sales order by order_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "Order id, for example A1002.",
                }
            },
            "required": ["order_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "customer": {"type": "string"},
                "customer_tier": {"type": "string"},
                "item": {"type": "string"},
                "quantity": {"type": "integer"},
                "subtotal": {"type": "number"},
                "status": {"type": "string"},
                "next_step": {"type": "string"},
            },
            "required": [
                "order_id",
                "customer",
                "customer_tier",
                "item",
                "quantity",
                "subtotal",
                "status",
                "next_step",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "calculate_discount",
        "title": "Calculate Discount",
        "description": "Calculate a tier-based discount for an order subtotal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_tier": {
                    "type": "string",
                    "enum": ["bronze", "silver", "gold", "platinum"],
                },
                "subtotal": {"type": "number", "minimum": 0},
            },
            "required": ["customer_tier", "subtotal"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "customer_tier": {"type": "string"},
                "subtotal": {"type": "number"},
                "discount_percent": {"type": "number"},
                "discount_amount": {"type": "number"},
                "final_total": {"type": "number"},
            },
            "required": [
                "customer_tier",
                "subtotal",
                "discount_percent",
                "discount_amount",
                "final_total",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "suggest_followup",
        "title": "Suggest Follow-up",
        "description": "Draft a short customer follow-up note based on order status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "tone": {
                    "type": "string",
                    "enum": ["friendly", "formal"],
                    "default": "friendly",
                },
            },
            "required": ["order_id"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "tone": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["order_id", "tone", "message"],
            "additionalProperties": False,
        },
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "sales://orders",
        "name": "orders",
        "title": "Current Orders",
        "description": "Small demo order dataset.",
        "mimeType": "application/json",
    },
    {
        "uri": "sales://playbook",
        "name": "sales-playbook",
        "title": "Sales Playbook",
        "description": "Guidelines for customer follow-up messages.",
        "mimeType": "text/plain",
    },
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "draft_order_followup",
        "title": "Draft Order Follow-up",
        "description": "Prompt template for writing an order follow-up.",
        "arguments": [
            {
                "name": "order_id",
                "description": "Order id to discuss.",
                "required": True,
            },
            {
                "name": "tone",
                "description": "friendly or formal.",
                "required": False,
            },
        ],
    }
]


def make_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def make_error(
    request_id: Any, code: int, message: str, data: Any | None = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def tool_success(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(data, indent=2, ensure_ascii=False),
            }
        ],
        "structuredContent": data,
        "isError": False,
    }


def tool_failure(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def require_args(
    request_id: Any, args: dict[str, Any], required: list[str]
) -> dict[str, Any] | None:
    missing = [name for name in required if name not in args]
    if missing:
        return make_error(
            request_id,
            -32602,
            "Missing required tool arguments",
            {"missing": missing},
        )
    return None


def call_tool(request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    args = params.get("arguments") or {}
    if not isinstance(args, dict):
        return make_error(request_id, -32602, "Tool arguments must be an object")

    if name == "find_order":
        if error := require_args(request_id, args, ["order_id"]):
            return error
        order = ORDERS.get(str(args["order_id"]))
        if order is None:
            return make_result(
                request_id, tool_failure(f"Order not found: {args['order_id']}")
            )
        return make_result(request_id, tool_success(order))

    if name == "calculate_discount":
        if error := require_args(request_id, args, ["customer_tier", "subtotal"]):
            return error
        tier = str(args["customer_tier"]).lower()
        try:
            subtotal = float(args["subtotal"])
        except (TypeError, ValueError):
            return make_error(request_id, -32602, "subtotal must be a number")
        if tier not in TIER_DISCOUNTS:
            return make_error(
                request_id,
                -32602,
                "Unknown customer_tier",
                {"allowed": sorted(TIER_DISCOUNTS)},
            )
        if subtotal < 0:
            return make_error(request_id, -32602, "subtotal must be non-negative")
        discount_percent = TIER_DISCOUNTS[tier]
        discount_amount = round(subtotal * discount_percent, 2)
        data = {
            "customer_tier": tier,
            "subtotal": subtotal,
            "discount_percent": discount_percent,
            "discount_amount": discount_amount,
            "final_total": round(subtotal - discount_amount, 2),
        }
        return make_result(request_id, tool_success(data))

    if name == "suggest_followup":
        if error := require_args(request_id, args, ["order_id"]):
            return error
        order = ORDERS.get(str(args["order_id"]))
        if order is None:
            return make_result(
                request_id, tool_failure(f"Order not found: {args['order_id']}")
            )
        tone = str(args.get("tone", "friendly")).lower()
        if tone not in {"friendly", "formal"}:
            return make_error(request_id, -32602, "tone must be friendly or formal")
        greeting = "Hi" if tone == "friendly" else "Dear"
        message = (
            f"{greeting} {order['customer']}, your order {order['order_id']} for "
            f"{order['quantity']} x {order['item']} is currently "
            f"{order['status']}. Next step: {order['next_step']}."
        )
        data = {"order_id": order["order_id"], "tone": tone, "message": message}
        return make_result(request_id, tool_success(data))

    return make_error(request_id, -32602, f"Unknown tool: {name}")


def read_resource(request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
    uri = params.get("uri")
    if uri == "sales://orders":
        return make_result(
            request_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(
                            list(ORDERS.values()), indent=2, ensure_ascii=False
                        ),
                    }
                ]
            },
        )
    if uri == "sales://playbook":
        return make_result(
            request_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "text/plain",
                        "text": PLAYBOOK,
                    }
                ]
            },
        )
    return make_error(request_id, -32002, "Resource not found", {"uri": uri})


def get_prompt(request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    args = params.get("arguments") or {}
    if name != "draft_order_followup":
        return make_error(request_id, -32602, f"Unknown prompt: {name}")
    order_id = args.get("order_id", "<order_id>")
    tone = args.get("tone", "friendly")
    return make_result(
        request_id,
        {
            "description": "Use this prompt after reading the playbook resource.",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            "Draft a concise "
                            f"{tone} follow-up for order {order_id}. "
                            "Use the sales playbook and call find_order first."
                        ),
                    },
                }
            ],
        },
    )


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    request_id = message.get("id")
    method = message.get("method")

    if request_id is None:
        return None

    params = message.get("params") or {}
    if not isinstance(params, dict):
        return make_error(request_id, -32602, "params must be an object")

    if method == "initialize":
        requested_version = params.get("protocolVersion")
        protocol_version = (
            requested_version
            if requested_version == PROTOCOL_VERSION
            else PROTOCOL_VERSION
        )
        return make_result(
            request_id,
            {
                "protocolVersion": protocol_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "order-demo-mcp-server",
                    "title": "Order Demo MCP Server",
                    "version": "0.1.0",
                },
            },
        )

    if method == "tools/list":
        return make_result(request_id, {"tools": TOOLS})

    if method == "tools/call":
        return call_tool(request_id, params)

    if method == "resources/list":
        return make_result(request_id, {"resources": RESOURCES})

    if method == "resources/read":
        return read_resource(request_id, params)

    if method == "prompts/list":
        return make_result(request_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        return get_prompt(request_id, params)

    return make_error(request_id, -32601, f"Method not found: {method}")


def write_message(message: dict[str, Any] | list[dict[str, Any]]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")))
    sys.stdout.write("\n")
    sys.stdout.flush()


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            write_message(make_error(None, -32700, "Parse error", str(exc)))
            continue

        if isinstance(message, list):
            responses = [
                response
                for item in message
                if isinstance(item, dict)
                for response in [handle_request(item)]
                if response is not None
            ]
            if responses:
                write_message(responses)
            continue

        if not isinstance(message, dict):
            write_message(make_error(None, -32600, "Invalid Request"))
            continue

        response = handle_request(message)
        if response is not None:
            write_message(response)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
