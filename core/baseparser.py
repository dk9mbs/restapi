from core.exceptions import TypeNotAllowedInFieldList
from core.meta import read_table_field_meta
import re
from pymysql.converters import escape_string
#from services.orm.condition import Condition
#from services.orm.field import Field

_IDENTIFIER=re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$', re.ASCII)

class BaseParser:
    def __init__(self, sql, context, page=0, page_size=0):
        self._context=context

        self._sql=sql
        self._sql_type='SELECT'
        self._main_table=''
        self._main_table_alias=''
        self._tables=[]
        self._where=''
        self._query_vars=[]
        self._orderby=''
        self._fields=''
        self._main_table_join=''
        self._auto_commit=False
        self._table_aliases={}

    """
    Alias of the table the record permission is checked for (the main table)
    """
    def _get_record_permission_alias(self):
        return self._main_table_alias

    """
    Append the record permission of the main table to the where clause.
    Only once per parser, get_sql() is called more than once (count and select).
    """
    def _get_record_permission_clause(self, where_clause: str):
        if getattr(self, '_record_permission_applied', False):
            return where_clause

        self._record_permission_applied=True

        alias=self._get_record_permission_alias()
        if not alias in self._table_aliases:
            return where_clause

        value=self._table_aliases[alias]
        if value['meta']['enable_record_permission']==0:
            return where_clause

        # primary key column from api_table.id_field_name, not always 'id'
        id_field_name=value['meta'].get('id_field_name', None) or 'id'
        for identifier in (value['alias'], id_field_name):
            if not _IDENTIFIER.match(identifier):
                raise NameError(f"identifier not allowed in record permission: {identifier}")

        username=escape_string(self._context.get_username())
        result=f" api_fn_rec_permission('{username}','{value['name']}',{value['alias']}.{id_field_name}, 'READ') "

        if where_clause!="" and where_clause!=None:
            return f"({where_clause}) AND ({result})"

        return result


    def get_select(self):
        return ("", [])

    """
    Source of the statement for get_select_ids: (table, alias, where, params).
    where and params must be the same as in the UPDATE/DELETE statement.
    Default: the attributes the ORM parser uses. Return None if not supported.
    """
    def _get_select_ids_source(self):
        return (self._main_table, self._main_table_alias, self._where, self._query_vars)

    """
    Returns (sql, params) to read the primary keys of the records the WHERE clause
    of the statement matches, or (None, []) if the parser does not support it.
    id_field_name......: primary key column of the main table (api_table.id_field_name)
    limit..............: max. number of rows, 0 = no limit
    """
    def get_select_ids(self, id_field_name: str, limit: int=0):
        source=self._get_select_ids_source()
        if source==None:
            return (None, [])

        table, alias, where, params=source

        if alias==None or alias=="":
            alias=table

        for value in (table, alias, id_field_name):
            if value==None or not _IDENTIFIER.match(value):
                raise NameError(f"identifier not allowed in get_select_ids: {value}")

        sql=f"SELECT {alias}.{id_field_name} AS {id_field_name} FROM {table} AS {alias}"

        if where!=None and where!="":
            sql=f"{sql} WHERE {where}"

        if int(limit)>0:
            sql=f"{sql} LIMIT {int(limit)}"

        return (sql, list(params))

    #
    # SELECT of one whole record of the main table by its primary key, for the old
    # values of an update plugin (services/database.py). The key value is the only
    # parameter (%s).
    #
    def get_select_record(self, id_field_name: str):
        table=self.get_main_table()
        for value in (table, id_field_name):
            if value==None or not _IDENTIFIER.match(value):
                raise NameError(f"identifier not allowed in get_select_record: {value}")

        return f"SELECT * FROM {table} WHERE {id_field_name}=%s LIMIT 1"

    def get_tables(self):
        if not self._main_table in self._tables:
            self._tables.append(self._main_table)

        return self._tables

    def set_tables(self, value: list):
        self._tables=value

    def get_main_table(self):
        return self._main_table

    def set_main_table(self, value: str):
        self._main_table=value

    def get_main_alias(self):
        return self._main_table_alias

    def set_main_alias(self, value: str):
        self._main_table_alias=value

    def get_sql_type(self):
        return self._sql_type

    def set_sql_type(self, value: str):
        self._sql_type=value

    def get_sql(self, ignore_paging=True):
        return (self._sql, self._query_vars)

    def set_sql(self, value):
        self._sql=value

    def set_paras(self, value: list):
        self._query_vars=value

    def get_sql_fields(self):
        return {'id': {'value':'2', 'old_value':None}}

    def set_sql_fields(self, value):
        pass

    def get_columns(self):
        return []

    def set_columns(self, value):
        pass

    def get_auto_commit(self):
        return self._auto_commit

    def set_auto_commit(self, value: bool):
        self._auto_commit=value

    def get_page_size(self):
        pass

    def set_page_size(self, value: int):
        pass

    def _nz(self, value, default_value: any = None):
        if value == "None" or value == "null" or value=="":
            return default_value

        return value

