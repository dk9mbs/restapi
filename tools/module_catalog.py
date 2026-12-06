"""
Catalog of the module store (see docs/module-store.md, 7.1.2):
api_solution_store and the installed state in api_solution.

Data access with FetchXML (FetchXmlParser, DatabaseServices.exec) like
tools/metadata.py, no own SQL. Nothing is deleted.
"""
import datetime
import xml.etree.ElementTree as ET

from core.fetchxmlparser import FetchXmlParser
from services.database import DatabaseServices

STORE_FIELDS=['id', 'name', 'description', 'repo_url', 'ref', 'sub_path', 'latest_commit', 'checked_on',
    'status_id', 'status_info', 'is_enabled', 'solution_id']
SOLUTION_FIELDS=['id', 'name', 'installed_commit', 'installed_on', 'installed_from']

# solution_id of rows added with Catalog.add (customizing)
SOLUTION_CUSTOMIZING=2


class CatalogNotAvailable(Exception):
    pass


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _value(value):
    if value==None:
        return ''
    if isinstance(value, bool):
        return '-1' if value else '0'
    return str(value)


class Catalog:
    def __init__(self, context):
        self._context=context

    def _exec(self, root):
        fetch=ET.tostring(root, encoding='unicode')
        parser=FetchXmlParser(fetch, self._context)
        return DatabaseServices.exec(parser, self._context, run_as_system=True, fetch_mode=0)

    def _select(self, table, fields, conditions=None, order=None):
        root=ET.Element('restapi', {'type': 'select'})
        ET.SubElement(root, 'table', {'name': table})
        select=ET.SubElement(root, 'select')
        for field in fields:
            ET.SubElement(select, 'field', {'name': field})

        if conditions:
            node=ET.SubElement(root, 'filter', {'type': 'AND'})
            for field, value in conditions:
                ET.SubElement(node, 'condition', {'field': field, 'operator': 'eq', 'value': _value(value)})

        if order:
            node=ET.SubElement(root, 'orderby')
            ET.SubElement(node, 'field', {'name': order, 'sort': 'ASC'})

        rs=self._exec(root)
        result=rs.get_result()
        rs.close()
        return result if result!=None else []

    def _write(self, type, table, values, id=None):
        root=ET.Element('restapi', {'type': type})
        ET.SubElement(root, 'table', {'name': table})
        fields=ET.SubElement(root, 'fields')
        for name, value in values.items():
            field=ET.SubElement(fields, 'field', {'name': name})
            ET.SubElement(field, 'value').text=_value(value)

        if id!=None:
            node=ET.SubElement(root, 'filter')
            ET.SubElement(node, 'condition', {'field': 'id', 'operator': 'eq', 'value': _value(id)})

        rs=self._exec(root)
        rs.close()

    """
    True if the tables and columns of the store exist (restapi installed with
    install/db/install.sql and basedata.sql of the module store).
    """
    def available(self):
        try:
            self._select('api_solution_store', ['id'], [('id', 0)])
            self._select('api_solution', ['installed_commit'], [('id', 0)])
        except Exception:
            return False
        return True

    def check(self):
        if not self.available():
            raise CatalogNotAvailable("tables of the module store missing: install install/db/install.sql "
                "and basedata.sql of the restapi again (install.sh) and run tools/metadata.py")

    """
    Row of api_solution_store by name (case insensitive) or id, None if unknown.
    """
    def find(self, module):
        module=str(module).strip()
        for row in self.all():
            if module.isdigit() and int(module)==row['id']:
                return row
            if row['name'].lower()==module.lower():
                return row
        return None

    def get(self, id):
        rows=self._select('api_solution_store', STORE_FIELDS, [('id', id)])
        return rows[0] if rows!=[] else None

    def all(self):
        return self._select('api_solution_store', STORE_FIELDS, order='id')

    """
    Change the given columns of a row in api_solution_store.
    """
    def save(self, id, **columns):
        for name in columns:
            if not name in STORE_FIELDS or name=='id':
                raise ValueError(f"unknown column of api_solution_store: {name}")
        if columns:
            self._write('update', 'api_solution_store', columns, id)

    def add(self, id, name, repo_url, ref, sub_path, status_id='AVAILABLE', solution_id=SOLUTION_CUSTOMIZING,
            description=None):
        values={'id': id, 'name': name, 'repo_url': repo_url, 'ref': ref, 'sub_path': sub_path,
            'status_id': status_id, 'is_enabled': -1, 'solution_id': solution_id}
        if description!=None:
            values['description']=description
        self._write('insert', 'api_solution_store', values)

    """
    Row of api_solution (installed solution), None if not installed.
    """
    def installed(self, id):
        rows=self._select('api_solution', SOLUTION_FIELDS, [('id', id)])
        return rows[0] if rows!=[] else None

    def installed_all(self):
        return self._select('api_solution', SOLUTION_FIELDS, order='id')

    """
    Installed state in api_solution. The row is created by install.sql of the module.
    """
    def set_installed(self, id, commit, source):
        self._write('update', 'api_solution',
            {'installed_commit': commit, 'installed_on': now(), 'installed_from': source}, id)

    def commit(self):
        self._context.commit()
