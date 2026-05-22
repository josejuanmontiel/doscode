"""MCP tools for DOSCODE proxy."""

import json

MCP_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_dos_document",
            "description": "Reads the content of a document from the DOS filesystem.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "The absolute or relative path to the document to read, e.g., C:\\AUTOEXEC.BAT",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_dos_document",
            "description": "Writes content to a document in the DOS filesystem.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "The path to the document to save, e.g., C:\\CONFIG.SYS",
                    },
                    "content": {
                        "type": "string",
                        "description": "The full text content to write. MUST use DOS CRLF line endings (\\r\\n).",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Executes an MS-DOS command or executable. Output is not automatically captured unless redirected (e.g., DIR > C:\\OUT.TXT).",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The DOS command to run, e.g., DIR C:\\ /W",
                    }
                },
                "required": ["command"],
            },
        },
    },
]

def format_tool_call(name: str, arguments: dict | str) -> list[str]:
    """Translates a modern tool call into the legacy DOS serial tags."""
    if isinstance(arguments, str):
        try:
            args = json.loads(arguments)
        except json.JSONDecodeError:
            args = {}
    else:
        args = arguments

    if name == "read_dos_document":
        path = args.get("path", "")
        return [f'<READ path="{path}">']
    
    elif name == "write_dos_document":
        path = args.get("path", "")
        content = args.get("content", "")
        lines = [f'<WRITE path="{path}">']
        # The content might already have CRLF or just LF, splitlines handles it safely
        for line in content.splitlines():
            lines.append(line)
        lines.append("</WRITE>")
        return lines
        
    elif name == "run_command":
        cmd = args.get("command", "")
        return ["<RUN>", cmd, "</RUN>"]

    return []
