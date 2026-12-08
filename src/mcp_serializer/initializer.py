from copy import deepcopy


class MCPInitializer:
    class ServerInfoNotSet(Exception):
        def __init__(self):
            super().__init__(
                "MCP requires serverInfo; call add_server_info(name, version)."
            )

    # MCP protocol versions this library can speak, newest first.
    supported_protocol_versions = ("2025-06-18", "2025-03-26", "2024-11-05")
    protocol_default_version = supported_protocol_versions[0]

    def __init__(self, protocol_version=None, instructions=None):
        # The newest version this server offers. Clients asking for this
        # version or an older supported one get the version they asked for.
        self.protocol_version = protocol_version or self.protocol_default_version
        self.instructions = instructions or ""
        self.server_info = {}
        self.capabilities = {}
        self.result = {}

    def add_server_info(self, name, version, title=None):
        self.server_info = {"name": name, "version": version}
        if title:
            self.server_info["title"] = title
        return self

    def add_prompt(self, list_changed=False):
        self.capabilities["prompts"] = {"listChanged": list_changed}
        return self

    def add_resources(self, subscribe=False, list_changed=False):
        self.capabilities["resources"] = {
            "subscribe": subscribe,
            "listChanged": list_changed,
        }
        return self

    def add_tools(self, list_changed=False):
        self.capabilities["tools"] = {"listChanged": list_changed}
        return self

    def negotiate_protocol_version(self, requested_version) -> str:
        """Pick the protocol version for the initialize result.

        MCP: if the server supports the version the client requested, it
        responds with that version; otherwise it responds with the latest
        version it supports.
        """
        supported = {
            version
            for version in self.supported_protocol_versions
            if version <= self.protocol_version
        }
        supported.add(self.protocol_version)
        if isinstance(requested_version, str) and requested_version in supported:
            return requested_version
        return self.protocol_version

    def build_result(self, client_params: dict):
        if not self.server_info:
            raise self.ServerInfoNotSet()
        # Copies, so changes to the result never reach the initializer's own settings
        self.result = {
            "protocolVersion": self.negotiate_protocol_version(
                (client_params or {}).get("protocolVersion")
            ),
            "capabilities": deepcopy(self.capabilities),
            "serverInfo": deepcopy(self.server_info),
        }
        if self.instructions:
            self.result["instructions"] = self.instructions
        return self.result
