import xml.etree.ElementTree as ET

from core.plugin import Plugin
from core.appinfo import AppInfo
from core.context import Context

#
# Walks through an XML document and fires a plugin event for every element
# (see docs/xml-import.md):
#   publisher: path of the element, e.g. ".ORDER.ITEM.QTY"
#   event....: event_handler_event (for the generic import the format)
#   type.....: 'before' and 'after' (elements with children: opening and
#              closing tag, elements without children: one after the other)
#
class XmlReader(object):
    """
    fn_callback....:fn(is_item, element, stack, globals), called between before and after, or None
    context........:Context
    event_handler_event:event of the plugins (api_event_handler.event)
    globals........:dict, shared by all events of one read (params['globals'])
    xml............:xml as bytes or string
    """
    def __init__(self,fn_callback, context: Context,event_handler_event: str,globals: dict, xml: object) -> None:
        if type(xml)==bytes:
            self._xml=xml
        elif type(xml)==str:
            self._xml=xml
        else:
            raise Exception('You must give me a String or a bytearry')

        if globals==None:
            globals=dict()

        self._context=context
        self._fn_callback=fn_callback
        self._globals=globals
        self._event_handler_event=event_handler_event
        self._replace_node_name=dict()

    def __del__(self):
        pass

    def add_alias(self, origin_name: str, replaced_name: str) -> None:
        self._replace_node_name[origin_name]= replaced_name

    """
    element.: only in case of recursion
    stack...: only in case of recursion
    globals.: only in case of recursion - variables
    """
    def read(self, element: ET.Element=None, stack: dict=None, globals: dict=None) -> dict:
        if stack==None:
            stack=dict()

        if globals==None:
            globals=self._globals

        if element==None:
            """
            read the root node and start here
            """
            element=ET.fromstring(self._xml)
            globals['path']=self._get_path(stack, element)
            self._read_childs(element, stack, globals)
        else:
            for ele in element:
                globals['path']=self._get_path(stack, ele)
                if len(ele)>0:
                    self._read_childs(ele, stack, globals)
                else:
                    self._read_item(ele, stack, globals)

        self._globals=globals
        return globals

    @property
    def xml(self):
        return self._xml

    @property
    def globals(self):
        return self._globals

    def _read_item(self, element, stack, globals) -> bool:
        plugin=Plugin(self._context, f"{globals['path']}", self._event_handler_event)
        para=self._buld_plugin_para(element, stack, globals, True)

        plugin.execute("before", para)
        self._callback(True, element, stack, globals)
        plugin.execute("after", para)

        return True

    def _read_childs(self, element, stack: dict, globals: dict) -> bool:
        path=globals['path']
        plugin=Plugin(self._context, f"{path}", self._event_handler_event)

        # an ancestor with the same tag is restored afterwards
        parent=stack.get(element.tag)
        stack[element.tag]=element
        para=self._buld_plugin_para(element, stack, globals, False)

        plugin.execute("before", para) # call for open tag
        self._callback(False, element, stack, globals)
        self.read(element, stack, globals)

        # the children changed the path: the closing tag gets its own again
        globals['path']=path
        plugin.execute("after", para) # call fore close tag

        if parent==None:
            stack.pop(element.tag)
        else:
            stack[element.tag]=parent

        return True

    def _callback(self, is_item, element, stack, globals):
        if self._fn_callback!=None:
            self._fn_callback(is_item, element, stack, globals)

    def _buld_plugin_para(self, element: ET.Element, stack: dict, globals: dict, is_item: bool) -> dict:
        stack_tmp=dict()

        for key, value in stack.items():
            stack_tmp[key]=ET.tostring(value, encoding='unicode')

        text=element.text.strip() if element.text!=None else ""

        return {"stack": stack_tmp, "element": ET.tostring(element, encoding='unicode'), "globals": globals, "is_item": is_item,
            "tag": element.tag, "text": text, "attrib": dict(element.attrib)}

    def _name(self, tag: str) -> str:
        return self._replace_node_name.get(tag, tag)

    def _get_path(self, stack: dict, element: ET.Element) -> str:
        tmp=""

        for key in stack:
            tmp=f"{tmp}.{self._name(key)}"

        return f"{tmp}.{self._name(element.tag)}"
