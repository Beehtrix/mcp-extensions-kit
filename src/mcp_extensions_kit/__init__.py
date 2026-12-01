"""Build one MCP server with Skills, Tasks, Elicitation and File Uploads."""

from .contracts import FILES, SKILLS, TASKS
from .elicitation import FormRequest, UrlRequest
from .files import FileInputError, FileSpec, OutputFile, ReceivedFile
from .graph import ask_user
from .server import ExtensionServer, ToolCall, ToolOutput

__all__ = [
    "FILES",
    "SKILLS",
    "TASKS",
    "ExtensionServer",
    "FileInputError",
    "FileSpec",
    "FormRequest",
    "OutputFile",
    "ReceivedFile",
    "ToolCall",
    "ToolOutput",
    "UrlRequest",
    "ask_user",
]
