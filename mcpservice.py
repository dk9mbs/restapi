"""
MCP-Server für das dk9mbs restapi-Ökosystem.

Core:     generische CRUD-Tools über den FetchXML-Endpunkt /v1.0/data
Plugins:  fachliche Tools kommen aus dem bestehenden restapi-Pluginsystem.
          Jede Zeile in api_mcp_tool wird zu einem MCP-Tool, das die Action
          /v1.0/action/<action> aufruft. Dahinter steckt eine ganz normale Aktion
          (api_event_handler: publisher=<action>, event='execute', erst type='before',
          dann type='after'). Antworten: 200 mit output, 400/403/404 mit dem Text des
          Plugins, 404 auch ohne registriertes Plugin, 500 nur mit allgemeiner Meldung.

Installation:   pip install "mcp>=2" httpx pydantic jsonschema
Start lokal:    python mcpservice.py                                   (stdio)
Start remote:   MCP_TRANSPORT=streamable-http python mcpservice.py     (HTTP, hinter Apache + TLS)
Neu laden:      kill -HUP <pid> bzw. systemctl reload restapi-mcp.<instance>.service
                (liest api_mcp_tool neu, ohne Neustart)

Auth: API-Key eines eigenen MCP-Benutzers (Header 'apikey'). Welche Tabellen
lesbar/schreibbar sind, regelt die restapi selbst über api_group_permission.

Doku:     get_doc und die Resources docs://... liefern die Markdown-Dateien aus
          docs/ (nur index.md und die Dateien, die dort verlinkt sind).
"""
import json
import logging
import os
import re
import stat
import sys
import xml.etree.ElementTree as ET
from typing import Any

import httpx
import jsonschema
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.resources import FunctionResource
from mcp.server.mcpserver.tools import Tool
from mcp.types import CallToolResult
from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- Konfiguration
API_BASE = os.getenv("DK9MBS_API_BASE", "https://dk9mbs.de/api").rstrip("/")
API_KEY = os.getenv("DK9MBS_API_KEY", "")                 # API-Key des MCP-Benutzers
READ_ONLY = os.getenv("DK9MBS_READ_ONLY", "1") == "1"     # Schreib-Tools standardmäßig gesperrt
# Optionale zusätzliche Einschränkung; leer = alles, was der MCP-Benutzer laut api_group_permission darf
ALLOWED_TABLES = {t.strip() for t in os.getenv("DK9MBS_TABLES", "").split(",") if t.strip()}
# Operatoren laut core/fetchxmlparser.py
OPERATORS = {
    "eq", "neq", "geq", "leq", "=", "<>", ">=", "<=",
    "null", "notnull", "like", "startsWith", "endsWith", "contains",
    "lastXminutes", "lastXhours", "lastXdays", "lastXmonth", "lastXyears",
    "olderThenXMinutes", "olderThenXHours",
}
# Entwickler-Doku: Verzeichnis mit index.md und den verlinkten Markdown-Dateien
DOCS_DIR = os.getenv("DK9MBS_DOCS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs"))
DOCS_INDEX = "index.md"
DOCS_MAX_SIZE = 1024 * 1024

log = logging.getLogger("dk9mbs-mcp")   # niemals print(): stdout gehört bei stdio dem MCP-Protokoll
mcp = MCPServer(
    "dk9mbs-restapi",
    instructions=(
        "Zugriff auf die dk9mbs restapi (metadatengetriebene Datenbank, z. B. IoT-Geräte und Sensoren). "
        "Vorgehen: 1) list_tables aufrufen, um die verfügbaren Tabellen mit Klartext-Namen zu sehen. "
        "2) describe_table für die passende Tabelle aufrufen, um Feldnamen, Typen und Verweise zu kennen. "
        "3) Erst dann query_records/get_record mit exakt diesen Feldnamen verwenden. "
        "Felder mit 'references' verweisen auf eine andere Tabelle; deren Klartext steht im Ergebnis als "
        "__<feld>@name. Keine Tabellen- oder Feldnamen raten. "
        "Für Fragen zur Entwicklung mit der restapi (FetchXML, Plugins, eigene Lösungen, Betrieb) zuerst "
        "get_doc ohne Parameter aufrufen und dann das passende Dokument mit get_doc(name) lesen."
    ),
)


# --------------------------------------------------------------------------- Modelle
class Condition(BaseModel):
    field: str = Field(description="Spaltenname, z. B. 'last_scan_on'")
    value: str = Field(default="", description="Vergleichswert als Text (bei null/notnull leer)")
    operator: str = Field(default="eq", description=f"Einer von: {', '.join(sorted(OPERATORS))}")


# --------------------------------------------------------------------------- Hilfsfunktionen
def _check_table(table: str) -> None:
    if ALLOWED_TABLES and table not in ALLOWED_TABLES:
        raise ToolError(f"Tabelle '{table}' ist für MCP nicht freigegeben. Erlaubt: {sorted(ALLOWED_TABLES)}")


def _check_write() -> None:
    if READ_ONLY:
        raise ToolError("Server läuft im Read-only-Modus (DK9MBS_READ_ONLY=1).")


def _add_filter(parent: ET.Element, conditions: list[Condition] | None, filter_type: str = "and") -> None:
    if not conditions:
        return
    if filter_type not in ("and", "or"):
        raise ToolError("filter_type muss 'and' oder 'or' sein.")
    flt = ET.SubElement(parent, "filter", type=filter_type)
    for c in conditions:
        if c.operator not in OPERATORS:
            raise ToolError(f"Operator '{c.operator}' nicht erlaubt.")
        ET.SubElement(flt, "condition", field=c.field, value=c.value, operator=c.operator)


def _to_xml(root: ET.Element) -> str:
    # ElementTree escaped alle Attributwerte (&, <, ", ...)
    return ET.tostring(root, encoding="unicode")


def _error_text(resp: httpx.Response) -> str:
    """{"message": "..."} der restapi (flask-restx) als Text, sonst die Antwort selbst."""
    try:
        data = resp.json()
        if isinstance(data, dict) and isinstance(data.get("message"), str):
            return data["message"][:500]
    except ValueError:
        pass
    return resp.text[:500]


async def _request(path: str, *, xml: str | None = None, payload: Any = None) -> Any:
    headers = {"apikey": API_KEY} if API_KEY else {}
    async with httpx.AsyncClient(timeout=30) as client:
        if xml is not None:
            headers["Content-Type"] = "application/xml"
            resp = await client.post(f"{API_BASE}{path}", content=xml.encode("utf-8"), headers=headers)
        else:
            resp = await client.post(f"{API_BASE}{path}", json=payload, headers=headers)
    if resp.status_code >= 400:
        # Fehlertext der restapi an das Modell durchreichen (z. B. fehlende Berechtigung).
        # Bei 500 ist das nur eine allgemeine Meldung, die Details stehen im Log der restapi.
        raise ToolError(f"restapi {resp.status_code}: {_error_text(resp)}")
    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text}


async def _post(xml: str) -> Any:
    return await _request("/v1.0/data", xml=xml)


def _select_xml(table: str, fields: list[str] | None, conditions: list[Condition] | None,
                filter_type: str = "and") -> str:
    root = ET.Element("restapi", type="select")
    ET.SubElement(root, "table", name=table, alias="a")
    if fields:  # ohne <select> liefert die API alle Felder
        sel = ET.SubElement(root, "select")
        for f in fields:
            ET.SubElement(sel, "field", name=f, table_alias="a")
    _add_filter(root, conditions, filter_type)
    return _to_xml(root)


# --------------------------------------------------------------------------- Generische Tools
@mcp.tool()
async def list_tables() -> Any:
    """Listet alle Tabellen, die gelesen werden dürfen: technischer Name ('table'), Klartext ('label'),
    ID- und Beschreibungsfeld sowie ob Anlegen/Ändern/Löschen erlaubt ist.
    Immer zuerst aufrufen, um die passende Tabelle zu finden."""
    result = await _request("/v1.0/action/api_mcp_schema", payload={})
    tables = result.get("tables", []) if isinstance(result, dict) else []
    if ALLOWED_TABLES:
        tables = [t for t in tables if t.get("table") in ALLOWED_TABLES]
    return {"tables": tables}


@mcp.tool()
async def describe_table(table: str) -> Any:
    """Beschreibt die Felder einer Tabelle: name, label, type, is_primary_key, allow_null, is_read_only
    und 'references' (Tabelle, auf die ein *_id-Feld verweist).
    Vor query_records aufrufen, damit die Feldnamen stimmen."""
    _check_table(table)
    return await _request("/v1.0/action/api_mcp_schema", payload={"table": table})


@mcp.tool()
async def query_records(table: str, fields: list[str] | None = None,
                        conditions: list[Condition] | None = None, filter_type: str = "and") -> Any:
    """Liest Datensätze per FetchXML-Select.
    fields leer = alle Felder. Zu jedem Feld liefert die API zusätzlich __<feld>@formatted_value,
    bei *_id-Feldern außerdem __<feld>@name (Name des referenzierten Datensatzes, spart einen Join)."""
    _check_table(table)
    return await _post(_select_xml(table, fields, conditions, filter_type))


@mcp.tool()
async def get_record(table: str, record_id: str) -> Any:
    """Liest genau einen Datensatz anhand seiner id."""
    _check_table(table)
    return await _post(_select_xml(table, None, [Condition(field="id", value=record_id)]))


@mcp.tool()
async def insert_record(table: str, values: dict[str, str]) -> Any:
    """Legt einen Datensatz an. sys_row_id wird automatisch vergeben und darf nicht gesetzt werden.
    Der Platzhalter '{now}' als Wert setzt den aktuellen Zeitstempel."""
    _check_write()
    _check_table(table)
    root = ET.Element("restapi", type="insert")
    ET.SubElement(root, "table", name=table)
    flds = ET.SubElement(root, "fields")
    for k, v in values.items():
        if k != "sys_row_id":
            ET.SubElement(flds, "field", name=k, value=str(v))
    return await _post(_to_xml(root))


@mcp.tool()
async def update_record(table: str, record_id: str, values: dict[str, str]) -> Any:
    """Ändert Felder eines Datensatzes anhand seiner id."""
    _check_write()
    _check_table(table)
    root = ET.Element("restapi", type="update")
    ET.SubElement(root, "table", name=table)
    _add_filter(root, [Condition(field="id", value=record_id)])
    flds = ET.SubElement(root, "fields")
    for k, v in values.items():
        if k not in ("id", "sys_row_id"):
            ET.SubElement(flds, "field", name=k, value=str(v))
    return await _post(_to_xml(root))


# --------------------------------------------------------------------------- Entwickler-Doku
# Harte Grenzen beim Lesen:
#  1. Name: nur ein einfacher Dateiname "<a-z0-9_->.md" (kein /, \, .., NUL)
#  2. Whitelist: nur index.md und die Dateien, die index.md verlinkt
#  3. Öffnen relativ zum geöffneten docs-Verzeichnis (dir_fd) ohne Symlinks (O_NOFOLLOW)
#  4. Nur normale Dateien, höchstens DOCS_MAX_SIZE Bytes
# Zusätzlich sieht der Dienst unter systemd nur docs/, mcpservice.py und venv/mcp (siehe install.sh).
_DOC_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*\.md")


def _open_doc(name: str) -> str:
    """Liest eine Datei direkt aus DOCS_DIR, ohne die Whitelist zu prüfen (nur für index.md und _read_doc)."""
    if not isinstance(name, str) or not _DOC_NAME.fullmatch(name):
        raise ToolError(f"unknown document: {name!r}")
    try:
        dir_fd = os.open(DOCS_DIR, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        finally:
            os.close(dir_fd)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise OSError("not a regular file")
            data = f.read(DOCS_MAX_SIZE + 1)
    except OSError:
        raise ToolError(f"unknown document: {name!r}") from None
    if len(data) > DOCS_MAX_SIZE:
        raise ToolError(f"document too large: {name!r}")
    return data.decode("utf-8", errors="replace")


def _indexed_docs() -> dict[str, str]:
    """Dateiname -> Linktext aller Dokumente, die index.md verlinkt (in der Reihenfolge des Index)."""
    index = _open_doc(DOCS_INDEX)
    docs: dict[str, str] = {}
    for m in re.finditer(r"\[([^\]]*)\]\(([a-z0-9][a-z0-9_-]*\.md)\)", index):
        if m.group(2) != DOCS_INDEX:
            docs.setdefault(m.group(2), m.group(1))
    return docs


def _read_doc(name: str | None = None) -> str:
    """index.md (ohne name) oder ein im Index verlinktes Dokument."""
    if name is None or name == "" or name == DOCS_INDEX:
        return _open_doc(DOCS_INDEX)
    if not isinstance(name, str) or not _DOC_NAME.fullmatch(name) or name not in _indexed_docs():
        raise ToolError(f"unknown document: {name!r}")
    return _open_doc(name)


@mcp.tool()
async def get_doc(name: str | None = None) -> str:
    """Entwickler-Dokumentation der restapi als Markdown (FetchXML, Plugins, eigene Lösungen, Betrieb).
    Ohne name: liefert den Index (index.md) mit allen Dokumenten und einer kurzen Beschreibung.
    Mit name (Dateiname aus dem Index, z. B. 'fetchxml.md'): liefert dieses Dokument."""
    return _read_doc(name)


@mcp.resource("docs://{name}", name="restapi-doc", description="Ein Dokument aus docs/index.md, z. B. docs://fetchxml.md",
              mime_type="text/markdown")
def doc_resource(name: str) -> str:
    return _read_doc(name)


_doc_resource_uris: set[str] = set()   # aktuell registrierte Doku-Resources (für das Neuladen)


def load_doc_resources() -> None:
    """Registriert index.md und jedes verlinkte Dokument als eigene Resource (docs://<name>),
    damit Clients sie auflisten können. Beim erneuten Aufruf (SIGHUP) werden entfernte Dokumente
    abgemeldet. Gelesen wird bei jedem Zugriff frisch über _read_doc()."""
    try:
        docs = {DOCS_INDEX: "Index der Entwickler-Dokumentation", **_indexed_docs()}
    except ToolError:
        log.warning("Doku nicht verfügbar (%s) – keine Doku-Resources registriert", DOCS_DIR)
        docs = {}

    registry = mcp._resource_manager._resources
    uris = {f"docs://{name}": (name, title) for name, title in docs.items()}
    for uri in _doc_resource_uris - uris.keys():
        registry.pop(uri, None)
    for uri, (name, title) in uris.items():
        registry[uri] = FunctionResource.from_function(lambda n=name: _read_doc(n), uri=uri, name=name,
                                                       title=title, mime_type="text/markdown")
    _doc_resource_uris.clear()
    _doc_resource_uris.update(uris.keys())
    log.info("Doku-Resources registriert: %s", ", ".join(sorted(docs)) or "-")


# --------------------------------------------------------------------------- Plugin-Tools (Actions)
class ActionTool(Tool):
    """MCP-Tool mit frei definiertem JSON-Schema aus api_mcp_tool.input_schema.
    Validiert die Argumente selbst und reicht sie 1:1 an die Action weiter.
    Mit api_mcp_tool.output_schema meldet es ein outputSchema und liefert das output
    der Action zusätzlich als structuredContent (docs/mcp-output-schema.md)."""

    action_output_schema: dict[str, Any] | None = None

    @property
    def output_schema(self) -> dict[str, Any] | None:
        # Das MCP-SDK prüft ein von Hand gesetztes outputSchema nicht, das macht run().
        return self.action_output_schema

    async def run(self, arguments: dict[str, Any], context: Any, convert_result: bool = False) -> Any:
        try:
            jsonschema.validate(arguments, self.parameters)
        except jsonschema.ValidationError as err:
            raise ToolError(f"Ungültige Argumente für {self.name}: {err.message}") from err
        result = await self.fn(arguments)
        if not convert_result:
            return result

        converted = self.fn_metadata.convert_result(result)
        if self.action_output_schema is None or not isinstance(converted, CallToolResult):
            return converted

        # Das output kommt als JSON von der restapi (json_serial): Datum und Decimal sind schon Text.
        try:
            jsonschema.validate(result, self.action_output_schema)
        except jsonschema.ValidationError as err:
            path = "/".join(str(p) for p in err.absolute_path) or "(Wurzel)"
            log.error("Tool '%s': Ergebnis passt nicht zum output_schema bei %s: %s", self.name, path, err.message)
            raise ToolError(f"Ergebnis von {self.name} passt nicht zum gemeldeten Schema.") from None
        return converted.model_copy(update={"structured_content": result})


def _load_output_schema(name: str, text: Any) -> dict[str, Any] | None:
    """api_mcp_tool.output_schema als JSON Schema, None ohne Schema. Ein ungültiges Schema ist
    ein Konfigurationsfehler: Warnung im Log, das Tool bleibt ohne outputSchema nutzbar."""
    if text is None or str(text).strip() == "":
        return None
    try:
        schema = json.loads(text)
    except ValueError:
        log.warning("Tool '%s': output_schema ist kein gültiges JSON – Tool ohne outputSchema", name)
        return None
    if not isinstance(schema, dict) or schema.get("type") != "object":
        log.warning("Tool '%s': output_schema muss ein Objekt beschreiben (\"type\": \"object\") – "
                    "Tool ohne outputSchema", name)
        return None
    try:
        jsonschema.validators.validator_for(schema, default=jsonschema.Draft202012Validator).check_schema(schema)
    except jsonschema.SchemaError as err:
        log.warning("Tool '%s': output_schema ist kein gültiges JSON Schema (%s) – Tool ohne outputSchema",
                    name, err.message)
        return None
    return schema


_action_tool_names: set[str] = set()   # aktuell registrierte Plugin-Tools (für das Neuladen)

# Hinweis an der Beschreibung von Tools, deren Aktion asynchron läuft (docs/process-result.md, 6.1)
ASYNC_HINT = ("Hinweis: Dieses Tool läuft asynchron. Es liefert sofort eine process_id in $async, "
              "nicht das Ergebnis. Das Ergebnis mit api_process_get_result und dieser process_id abholen.")


def _describe(description: str, is_async: bool) -> str:
    """Beschreibung des Tools, bei asynchronen Aktionen mit ASYNC_HINT (nicht doppelt)."""
    if not is_async or ASYNC_HINT in description:
        return description
    return f"{description}\n\n{ASYNC_HINT}"


async def _load_async_actions() -> set[str]:
    """Aktionen der MCP-Tools mit asynchronem Handler (Aktion api_mcp_async_actions).
    Fehlt die Aktion (ältere restapi) oder schlägt der Aufruf fehl: keine Hinweise."""
    try:
        result = await _request("/v1.0/action/api_mcp_async_actions", payload={})
    except Exception as err:
        log.warning("Asynchrone Aktionen nicht lesbar (%s) – Tools ohne Hinweis zu $async", err)
        return set()
    actions = result.get("actions", []) if isinstance(result, dict) else []
    return {a for a in actions if isinstance(a, str)}


def _build_action_tool(row: dict[str, Any], async_actions: set[str] | None = None) -> Tool | None:
    name = row["name"]
    action = row["action"]
    is_read_only = str(row.get("is_read_only", "0")) == "-1"
    if READ_ONLY and not is_read_only:
        log.info("Tool '%s' übersprungen (schreibend, Server ist read-only)", name)
        return None
    try:
        schema = json.loads(row.get("input_schema") or "{}") or {"type": "object", "properties": {}}
    except ValueError:
        log.error("Tool '%s': input_schema ist kein gültiges JSON", name)
        return None

    async def call_action(arguments: dict[str, Any]) -> Any:
        return await _request(f"/v1.0/action/{action}", payload=arguments)

    description = _describe(row.get("description") or name, action in (async_actions or set()))
    base = Tool.from_function(call_action, name=name, description=description)
    tool = ActionTool(**{k: getattr(base, k) for k in Tool.model_fields})
    tool.parameters = schema
    tool.action_output_schema = _load_output_schema(name, row.get("output_schema"))
    return tool


async def load_action_tools() -> None:
    """Liest alle aktiven Einträge aus api_mcp_tool und registriert sie als MCP-Tools.
    Beim erneuten Aufruf (SIGHUP) werden neue Tools ergänzt, geänderte ersetzt und
    gelöschte bzw. deaktivierte entfernt. Generische Tools bleiben unberührt."""
    xml = _select_xml("api_mcp_tool", ["name", "description", "action", "input_schema", "output_schema",
                                      "is_read_only"],
                      [Condition(field="is_enabled", value="-1")])
    try:
        rows = await _post(xml)
    except Exception:
        log.exception("api_mcp_tool konnte nicht gelesen werden – Plugin-Tools bleiben unverändert")
        return
    async_actions = await _load_async_actions()

    tools: dict[str, Tool] = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            tool = _build_action_tool(row, async_actions)
        except Exception:
            log.exception("Tool '%s' konnte nicht registriert werden", row.get("name"))
            continue
        if tool is not None:
            tools[tool.name] = tool

    # MCPServer.add_tool() baut das Schema aus der Funktionssignatur; für ein freies Schema
    # werden die fertigen Tools direkt eingetragen.
    registry = mcp._tool_manager._tools
    for name in _action_tool_names - tools.keys():
        registry.pop(name, None)
        log.info("Tool entfernt: %s", name)
    for name, tool in tools.items():
        registry[name] = tool
        log.info("Tool registriert: %s", name)
    _action_tool_names.clear()
    _action_tool_names.update(tools.keys())


def _reload_on_sighup(signum: int, frame: Any) -> None:
    """SIGHUP (systemctl reload): api_mcp_tool neu laden, ohne den Server neu zu starten.
    Läuft in einem eigenen Thread, weil der Signal-Handler nicht auf die Event-Loop warten darf."""
    import threading
    import anyio

    log.info("SIGHUP empfangen – lade api_mcp_tool und die Doku-Resources neu")
    load_doc_resources()
    threading.Thread(target=anyio.run, args=(load_action_tools,), daemon=True).start()


# --------------------------------------------------------------------------- Start
if __name__ == "__main__":
    import anyio
    import signal

    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    anyio.run(load_action_tools)
    load_doc_resources()
    signal.signal(signal.SIGHUP, _reload_on_sighup)
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()
    else:
        from mcp.server.transport_security import TransportSecuritySettings

        # Hinter einem Reverse Proxy (Apache) den öffentlichen Hostnamen erlauben,
        # z. B. MCP_PUBLIC_HOST=dk9mbs.de. Schutz gegen DNS-Rebinding bleibt aktiv.
        public_hosts = [h.strip() for h in os.getenv("MCP_PUBLIC_HOST", "").split(",") if h.strip()]
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"] + public_hosts,
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"] + [f"https://{h}" for h in public_hosts],
        )
        mcp.run(transport, host=os.getenv("MCP_HOST", "127.0.0.1"), port=int(os.getenv("MCP_PORT", "8765")),
                streamable_http_path=os.getenv("MCP_PATH", "/mcp"), transport_security=security)
