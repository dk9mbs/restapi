import json
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from core import log
from core.exceptions import TableAliasNotFoundInFetchXml, FieldNotFoundInMetaData, MissingFieldPermisson, TableMetaDataNotFound, FetchXmlFormat
from core.exceptions import SpecialCharsInFetchXml, MissingArgumentInFetchXml, OperatorNotAllowedInFetchXml
from core.exceptions import IdentifierNotAllowedInFetchXml
from core.setting import Setting
from core.meta import read_table_meta
from core.baseparser import BaseParser

logger=log.create_logger(__name__)

# names of tables, aliases and fields
_IDENTIFIER=re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$', re.ASCII)
# join condition: a.x=b.y [AND c.x=d.y ...]
# table part of alias.field in a join condition
_JOIN_ALIAS=re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*)\.(?=[A-Za-z_])')
_JOIN_CONDITION=re.compile(r'^\s*[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\s*=\s*[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*'
    r'(\s+AND\s+[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\s*=\s*[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)*\s*$', re.ASCII|re.IGNORECASE)
_JOIN_TYPES={"INNER", "LEFT", "RIGHT", "LEFT OUTER", "RIGHT OUTER"}
_FILTER_TYPES={"AND", "OR"}
_SORT_ORDERS={"ASC", "DESC"}
_SELECT_FUNCTIONS={"COUNT", "SUM", "MIN", "MAX", "AVG", "CONCAT", "DATE_FORMAT", "UPPER", "LOWER",
    "DATE", "YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "ROUND"}

"""
Escape a value for an attribute or the text of an element in a fetchxml string.
Use it for every value that is not a constant, e.g.:
f'<condition field="name" value="{escape_xml_value(name)}"/>'
"""
def escape_xml_value(value):
    return escape(str(value), {'"': '&quot;', "'": '&apos;'})

"""

"""
class FetchXmlParser(BaseParser):

    def __init__(self, fetch_xml, context, page=0, page_size=0):
        self._logger=log.create_logger(__name__)
        self._fetch_xml=fetch_xml
        self._context=context

        self._sql_type=""
        self._sql_where=""
        self._sql_table=""
        self._sql_table_id=0
        self._main_alias=""
        self._sql_table_alias=""
        self._sql_table_join=""
        self._sql_select="*" # field list
        self._sql_comment="" # sql comments
        self._sql_order="" # sql order by
        self._sql_group_by=""
        self._json_fields={} # for insert and update
        self._tables=[]
        self._sql_paramaters_order=[]
        self._sql_parameters_where=[]
        self._sql_parameters_select=[]
        self._sql_parameters_groupby=[]
        self._table_aliases={}
        self._api_alias_map={}
        self._columns_desc=[]
        self._limit=page_size
        self._limit_offset=page*page_size
        self._reference_record_filter_mode=0 #1=to, 2=by
        self._reference_record_filter_table_id=0
        self._only_unreaded=False
        self.parse()

    def _init_properties(self):
        self._sql_type=""
        self._sql_where=""
        self._sql_table=""
        self._sql_table_id=0
        self._main_alias=""
        self._sql_table_alias=""
        self._sql_table_join=""
        self._sql_select="*"
        self._sql_comment=""
        self._sql_order=""
        self._sql_group_by=""
        self._json_fields={}
        self._tables=[]
        self._sql_paramaters_order=[]
        self._sql_parameters_where=[]
        self._sql_parameters_select=[]
        self._sql_parameters_groupby=[]
        self._table_aliases={}
        self._api_alias_map={}
        self._columns_desc=[]
        self._only_unreaded=True
        self._record_permission_applied=False

    def get_page_size(self):
        return self._limit

    def get_columns(self):
        return self._columns_desc

    def debug(self):
        if int(Setting.get_value(self._context, "core.debug.level", 0))==0:
            print("######################################################")
            print(f"Aliases..............:{self._table_aliases}")
            print(f"FetchXML.............:{self._fetch_xml}")
            print("######################################################")

    def get_table_by_alias(self, alias):
        alias=self._sql_alias(alias)
        if alias in self._table_aliases:
            return self._table_aliases[alias]
        else:
            raise TableAliasNotFoundInFetchXml(f"Alias {alias} not found in fetchxml: {self._fetch_xml}")

    def get_alias_by_table(self, table_alias):
        for key, value in self._table_aliases.items():
            if value['name']==table_alias:
                return key

        raise TableAliasNotFoundInFetchXml(f"Alias {table_alias} not found in fetchxml: {self._fetch_xml} (get_alias_by_table())")


    def get_sql_fields(self):
        return self._json_fields

    def get_sql_type(self): return self._sql_type

    def get_auto_commit(self): return False

    """
    Returns all joined tables
    """
    def get_tables(self):
        return self._tables

    """
    returns the tablename from the table node
    """
    def get_main_table(self):
        return self._sql_table

    def get_main_alias(self):
        return self._main_alias

    def _get_record_permission_alias(self):
        return self._sql_table_alias

    def get_sql(self, ignore_limit: bool=False):
        self._sql_where=self._get_record_permission_clause(self._sql_where)

        if self._sql_type=="insert":
            return self.get_insert()
        elif self._sql_type=="create":
            return self.get_insert()
        elif self._sql_type=="update":
            return self.get_update()
        elif self._sql_type=="select":
            return self.get_select(ignore_limit)
        elif self._sql_type=="read":
            return self.get_select()
        elif self._sql_type=="delete":
            return self.get_delete()
        else:
            logger.warning(self.get_select())
            raise NameError(f"unknown type in fetchxml: {self._sql_type} {self._fetch_xml}")

    def get_select(self, ignore_limit: bool=False):
        params=[]
        sql=[]
        row_count_option=""

        # Disable the folling lines. Because it is very very slow!
        #if self._limit>0:
        #    row_count_option=" SQL_CALC_FOUND_ROWS"
        from core.meta import read_table_field_meta

        #use ignore_limit only for count all records
        if ignore_limit==True:
            self._sql_select="COUNT(*) as cnt"

        if self._sql_select=="*":
            tmp=[]
            sql_join=[]
            meta_fields= read_table_field_meta(self._context, table_id=self._sql_table_id)
            self._columns_desc=[]

            for field in meta_fields:
                if field['is_virtual']==0:
                    column_desc={"table": self._sql_table, "database_field": field['field_name'], "label": field['label'], "alias": field['name'], "formatter": field['formatter']}
                    self._columns_desc.append(column_desc)

                    if tmp != []:
                        tmp.append(",")

                    #tmp.append(f"{ self.get_alias_by_table(self._main_alias) }.{ field['name'] } AS { field['name'] }, { self.get_alias_by_table(self._main_alias) }.{ field['name'] } AS \"__{field['name']}@formatted_value\" ")
                    tmp.append(f"{ self.get_alias_by_table(self._main_alias) }.{ field['field_name'] } AS { field['name'] }, { self.get_alias_by_table(self._main_alias) }.{ field['field_name'] } AS \"__{field['name']}@formatted_value\" ")

                if field['is_lookup']==-1 and field['referenced_table_desc_field_name']!=None and field['lookup_function_id']==None:
                    if tmp != []:
                        tmp.append(",")

                    #tmp.append(f"(SELECT { field['referenced_table_desc_field_name'] } ")
                    #tmp.append(f"FROM { field['referenced_table_name'] } ")
                    #tmp.append(f"WHERE { field['referenced_field_name'] }={ field['name'] } LIMIT 1) AS \"__{ field['name'] }@name\", ")
                    ref_alias=f"{ field['name'] }_{ field['referenced_table_name'] }_{ field['referenced_field_name'] }"
                    sql_join.append(f"""LEFT JOIN { field['referenced_table_name'] } AS { ref_alias } """)
                    sql_join.append(f"ON { self.get_alias_by_table(self._main_alias) }.{ field['name'] }={ ref_alias }.{ field['referenced_field_name'] } ")

                    tmp.append(f"{ref_alias}.{ field['referenced_table_desc_field_name'] } AS \"__{ field['name'] }@name\", ")
                    tmp.append(f"CONCAT('/api/v1.0/data/{ field['referenced_table_name'] }/', { self.get_alias_by_table(self._main_alias) }.{ field['name'] })  AS \"__{ field['name'] }@url\" ")

                    column_desc={"table": self._sql_table, "database_field": field['field_name'], "label": field['label'], "alias": f"__{field['name']}@name", "formatter": None}
                    self._columns_desc.append(column_desc)
                    column_desc={"table": self._sql_table, "database_field": field['field_name'], "label": field['label'], "alias": f"__{field['name']}@url", "formatter": None}
                    self._columns_desc.append(column_desc)
                elif field['is_lookup']==-1 and field['referenced_value_field_name']!=None and field['lookup_function_id']!=None:
                    # use the lookup function id
                    if tmp != []:
                        tmp.append(",")

                    ref_alias=f"{ field['name'] }_{ field['referenced_table_name'] }_{ field['referenced_field_name'] }"

                    tmp.append(f"(SELECT { field['database_function'] }({ field['referenced_value_field_name'] }) FROM { field['referenced_table_name']} { ref_alias } WHERE { ref_alias }.{field['referenced_field_name']}={ self.get_alias_by_table(self._main_alias) }.{ field['field_name']} ) AS {field['name']}")
                    column_desc={"table": self._sql_table, "database_field": field['field_name'], "label": field['label'], "alias": f"__{field['name']}", "formatter": None}
                    self._columns_desc.append(column_desc)

            self._sql_select=''.join(tmp)
            self._sql_table_join=f"{''.join(sql_join)} {self._sql_table_join}"

        sql.append(f"SELECT{row_count_option} {self._sql_select} FROM {self._sql_table} {self._sql_table_alias} {self._sql_table_join} ")

        # in case of ignore_limit do not use the select parameters.
        # ignore_limits has only one field: count(*) as cnt!
        if ignore_limit:
            params=[]
        else:
            params=self._sql_parameters_select

        if self._sql_where != "":
            sql.append(f" WHERE {self._sql_where}")
            params=params+self._sql_parameters_where


        # Nur Datensätze, die noch nicht gelesen wurden
        #19.08.2026
        if self._only_unreaded:
            if self._sql_where=="":
                sql.append(" WHERE ")
            else:
                sql.append(" AND ")

            #sql.append(f" (NOT IN (SELECT id FROM api_record_meta _xapi WHERE _xapi.foreign_sys_row_id={self._sql_table_alias}.sys_row_id AND _xapi.type_id=1) )")
            sql.append(f" {self._sql_table_alias}.sys_row_id NOT IN (SELECT foreign_sys_row_id FROM api_record_meta _xapi WHERE ")
            sql.append(f" _xapi.foreign_sys_row_id={self._sql_table_alias}.sys_row_id ")
            sql.append(f" AND _xapi.meta_type_id=1001) ")

        if self._sql_group_by != "":
            sql.append(f" GROUP BY {self._sql_group_by}")
            params=params+self._sql_parameters_groupby

        if self._sql_order != "":
            sql.append(f" ORDER BY {self._sql_order}")
            params=params+self._sql_paramaters_order

        if self._limit > 0 and ignore_limit==False:
            sql.append(f" LIMIT {self._limit_offset}, {self._limit} ")

        sql.append(f"{self._sql_comment}")
        return (''.join(sql),params)

    """
    Same WHERE clause as get_update/get_delete, incl. the record permission.
    Not get_select(): it adds the only_unreaded filter, paging and lookup joins.
    """
    def _get_select_ids_source(self):
        self._sql_where=self._get_record_permission_clause(self._sql_where)
        return (self._sql_table, self._sql_table_alias, self._sql_where, self._sql_parameters_where)

    def get_insert(self):
        fields,values, params=self._build_insert_fields()
        sql=f"INSERT INTO {self._sql_table} ({fields}) VALUES ({values}{self._sql_comment})"
        return (sql,params)

    def get_update(self):
        fields, params=self._build_update_fields()
        sql=f"UPDATE {self._sql_table} {self._sql_table_alias} SET {fields} WHERE {self._sql_where}{self._sql_comment}"
        return (sql,params+self._sql_parameters_where)

    def get_delete(self):
        sql=f"DELETE {self._sql_table_alias} FROM {self._sql_table} AS {self._sql_table_alias} WHERE {self._sql_where}{self._sql_comment}"
        return (sql, self._sql_parameters_where)

    def parse(self):
        self._init_properties()

        tree=ET.fromstring(self._fetch_xml)
        if 'type' in tree.attrib:
            self._sql_type=tree.attrib['type']
        else:
            raise FetchXmlFormat(f"No Type in xml {self._fetch_xml}")

        if 'limit' in tree.attrib:
            self._limit=int(tree.attrib['limit'])

        if 'offset' in tree.attrib:
            self._limit_offset=int(tree.attrib['offset'])

        # create the table alias mapping
        for node in tree:
            if node.tag == "table":
                self._build_table(node)

            elif node.tag == "joins":
                for join in node:
                    #table=join.attrib['table']
                    table,table_id=self._validate_table_alias(self._context,join.attrib['table'])
                    alias=table
                    if "alias" in join.attrib:
                        alias=join.attrib['alias']

                    self._append_alias(table, alias, table_id, api_alias=join.attrib['table'])

        # read all nodes and create the sql statement
        for node in tree:
            if node.tag == "filter":
                self._sql_where=self._build_where(node)
            elif node.tag == "table":
                self._build_table(node)
            elif node.tag == "fields":
                self._build_fields(node)
            elif node.tag == "select":
                self._build_select(node)
            elif node.tag == "joins":
                self._build_join(node)
            elif node.tag == "comment":
                self._build_comment(node)
            elif node.tag == "orderby":
                self._build_order(node)

        #Todo: create own function!
        #self._get_record_permission_clause("")

    def _escape_string(self, input, scope="somewhere"):
        not_allowed=[";","--","\0","\b","\n","\t","\r"]

        for x in not_allowed:
            if input.find(x)>-1:
                raise SpecialCharsInFetchXml(f"Special Chars in String: {x}")
            input=input.replace(x, "")


        return input

    """
    Raise an error if value is not a plain name (table, alias or field)
    """
    def _validate_identifier(self, value, scope="identifier"):
        if value==None or not _IDENTIFIER.match(value):
            raise IdentifierNotAllowedInFetchXml(f"{scope} not allowed: {value}")

        return value

    """
    Raise an error if value (case insensitive) is not in allowed
    """
    def _validate_keyword(self, value, allowed, scope="keyword"):
        if value==None or not value.strip().upper() in allowed:
            raise IdentifierNotAllowedInFetchXml(f"{scope} not allowed: {value}")

        return value.strip().upper()

    def _build_update_fields(self):
        sql=[]
        parameters=[]

        for k,v in self._json_fields.items():
            if not sql==[]:
                sql.append(",")

            sql.append(f"{k}=%s")
            parameters.append(v['value'])

        return (''.join(sql), parameters)

    def _build_insert_fields(self):
        fields=[]
        values=[]
        parameters=[]

        for k,v in self._json_fields.items():
            if not fields==[]:
                fields.append(",")
                values.append(",")

            fields.append(f"{k}")
            values.append("%s")
            parameters.append(v['value'])

        return (''.join(fields),''.join(values), parameters)


    """
    <orderby>
        <field name="fieldname" alias="t" sort="ASC"/>
    </orderby>
    """
    def _build_order(self, node):
        sql=[]
        for item in node:
            name=self._validate_identifier(item.attrib['name'], "orderby field")
            alias=""
            sort="ASC"
            if 'alias' in item.attrib:
                alias = self._sql_alias(self._validate_identifier(item.attrib['alias'], "orderby alias"))+"."
            else:
                alias =  f"{ self.get_alias_by_table(self._main_alias) }."

            if 'sort' in item.attrib:
                sort=self._validate_keyword(item.attrib['sort'], _SORT_ORDERS, "sort")

            if sql!=[]:
                sql.append(",")

            sql.append(f"{alias}{name} {sort}")
        self._sql_order=''.join(sql)

    def _build_comment(self, node):
        if 'text' in node.attrib:
            text=self._escape_string(node.attrib['text'])
            if text.find("/*")>-1 or text.find("*/")>-1:
                raise SpecialCharsInFetchXml("Comment markers in comment text")
            self._sql_comment= f" /* {text} */"

    """
    <joins>
        <join table="api_user_group" alias="ug" type="inner" condition="a.id=b.id"/>
    </joins>

    table=mandatory
    condition=mandatory
    """
    def _build_join(self,node):
        sql=[]
        for join in node:
            join_type="inner"
            alias=""

            table=self._escape_string(join.attrib['table'])
            table,_=self._validate_table_alias(self._context,table)

            if 'type' in join.attrib:
                join_type=self._validate_keyword(join.attrib['type'], _JOIN_TYPES, "join type").lower()
            if 'alias' in join.attrib:
                alias=self._validate_identifier(join.attrib['alias'], "join alias")

            condition=join.attrib['condition']
            if not _JOIN_CONDITION.match(condition):
                raise IdentifierNotAllowedInFetchXml(f"join condition not allowed: {condition}")
            condition=_JOIN_ALIAS.sub(lambda m: self._sql_alias(m.group(1))+".", condition)
            sql.append(f"{join_type} join {table} {alias} ON ({condition}) ")
            self._tables.append(table)

        self._sql_table_join=''.join(sql)

    def _build_table(self,node):
        #table=node.attrib['name']
        #self._main_alias=node.attrib['name'] # do not use the tablename from the xml node...
        table, table_id=self._validate_table_alias(self._context,node.attrib['name'])
        alias=table
        self._main_alias=alias # ... use the sql table name

        if 'alias' in node.attrib:
            alias=self._validate_identifier(node.attrib['alias'], "table alias")

        self._sql_table=table
        self._sql_table_alias=alias
        self._sql_table_id=table_id

        self._tables.append(table)
        self._append_alias(table, alias, table_id, api_alias=node.attrib['name'])

    """
    <select>
        <field if_condition_table_alias="" if_condition_field_field="" if_condition_value="" if_condition_func=""
        name="username" table_alias="u" alias="name" func="count" grouping="y"/>
    </select>
    """
    def _build_select(self, node):
        sql=[]
        group=[]

        for field in node:
            if not sql==[]:
                sql.append(",")
            table_alias=self._sql_table_alias #wird in parse gesetzt
            alias=""
            func=""
            locale_parameters=[]

            name=self._validate_identifier(field.attrib['name'], "select field")

            if 'func' in field.attrib:
                func=self._validate_keyword(field.attrib['func'], _SELECT_FUNCTIONS, "function")

            if 'alias' in field.attrib:
                alias=self._validate_identifier(field.attrib['alias'], "select alias")

            if 'table_alias' in field.attrib:
                table_alias=self._sql_alias(self._validate_identifier(field.attrib['table_alias'], "select table_alias"))

            name_complete=f"{table_alias}.{name}"

            if 'grouping' in field.attrib:
                if not group==[]:
                    group.append(",")

                group.append(self.__build_select_field_name(func, f"{table_alias}.{name}", field.attrib,locale_parameters, self._sql_parameters_groupby))


            if 'if_condition_field' in field.attrib and 'if_condition_value' in field.attrib:
                if_condition_table_alias=self._sql_table_alias
                if_condition_func=""
                if_condition_field=self._validate_identifier(field.attrib['if_condition_field'], "if_condition_field")
                if_condition_value=field.attrib['if_condition_value']

                if 'if_condition_func' in field.attrib:
                    if_condition_func=self._validate_keyword(field.attrib['if_condition_func'], _SELECT_FUNCTIONS, "if_condition_func")

                if 'if_condition_table_alias' in field.attrib:
                    if_condition_table_alias=self._sql_alias(self._validate_identifier(field.attrib['if_condition_table_alias'], "if_condition_table_alias"))

                # check if access allow or denied
                if not self._validate_field_permission(self._context, self._sql_type, if_condition_table_alias, if_condition_field):
                    raise MissingFieldPermisson(f"Table:{table_alias} Field:{name}")

                name_complete=f"case when {if_condition_table_alias}.{if_condition_field} = %s then {name_complete} else NULL end"
                #self._sql_parameters_select.append(if_condition_value)
                locale_parameters.append(if_condition_value)


            # check if access allow or denied
            if not self._validate_field_permission(self._context, self._sql_type, table_alias, name):
                raise MissingFieldPermisson(f"Table:{table_alias} Field:{name}")

            name_complete=self.__build_select_field_name(func, name_complete, field.attrib,locale_parameters, self._sql_parameters_select)

            sql.append(f"{name_complete} {alias}")
            self._build_column_header(field)

        self._sql_select=''.join(sql)

        if not group == []:
            self._sql_group_by=''.join(group)

    """
    Build an sql field with function
    used in select and grouping section
    """
    def __build_select_field_name(self,func, name_complete, attribute,locale_params, sql_params):
        result=""

        if func=="" or func==None:
            result=f"{name_complete}"
        else:
            if func=="DATE_FORMAT":
                if not 'format' in attribute:
                    raise MissingArgumentInFetchXml(f"Missing format string: {name_complete} {func}")

                result=f"{func}({name_complete}, %s)"
                locale_params.append(attribute['format'])
            elif func=="CONCAT":
                before=""
                after=""
                if 'string_before' in attribute:
                    before=attribute['string_before']
                if 'string_after' in attribute:
                    after=attribute['string_after']

                result=f"{func}(%s, {name_complete}, %s)"
                locale_params.insert(0,f"{before}")
                locale_params.append(f"{after}")

            else:
                result=f"{func}({name_complete})"

        for item in locale_params:
            sql_params.append(item)

        for i in range(len(locale_params) - 1, -1, -1):
            del locale_params[i]

        return result


    def _build_column_header(self, field):
        name=self._escape_string(field.attrib['name'])
        column_header=name
        alias=name
        table=self._sql_table
        table_alias=""
        formatter=None

        if 'table_alias' in field.attrib:
            table_alias=self._escape_string(field.attrib['table_alias'])
            table=self.get_table_by_alias(table_alias)['name']

        if 'alias' in field.attrib:
            alias=field.attrib['alias']
            column_header=alias

        if 'header' in field.attrib:
            column_header=field.attrib['header']

        if 'formatter' in field.attrib:
            formatter=field.attrib['formatter']

        column_desc={"table": table, "database_field": name, "label": column_header, "alias": alias, "formatter": formatter}
        self._columns_desc.append(column_desc)


    """
    Convert the xml to a json object
    """
    def _build_fields(self,node):
        fields={}
        for field in node:
            # values are replaced by execute
            # in case of no value attrib in node use None/null per default
            value=None

            if 'value' in field.attrib:
                value=field.attrib['value']
            else:
                for val in field:
                    if val.tag=="value":
                        value=val.text

            #if value == "None" or value == "null" or value=="":
            #    value=None
            value=self._nz(value)

            name=self._validate_identifier(field.attrib['name'], "field")

            fields[name]={"value": value, "old_value":None}

        self._json_fields=fields

    def _build_where(self, node, parent_op=None):
        # node ist ein Filter Element
        sql=""

        op="AND"
        if 'type' in node.attrib:
            op=self._validate_keyword(node.attrib['type'], _FILTER_TYPES, "filter type")

        if parent_op==None:
            parent_op=op

        for item in node:
            if item.tag=="condition":
                #op=" AND "
                operator="="
                self.debug()
                field=""
                #field=self._escape_string(item.attrib['field'],"fieldname")
                # do niot escape values here. This will be done by execute
                value=""
                if 'value' in item.attrib:
                    value=item.attrib['value']

                #if 'type' in item.attrib:
                #    op=self._escape_string(item.attrib['type'],"operator")

                field=self._validate_identifier(item.attrib['field'], "condition field")
                if 'alias' in item.attrib:
                    field="%s.%s" % ( self._sql_alias(self._validate_identifier(item.attrib['alias'], "condition alias")), field)
                else:
                    field=f"{ self.get_alias_by_table(self._main_alias) }.{ field }"

                if 'operator' in item.attrib:
                    operator=item.attrib['operator'].strip()

                if not sql=="":
                    sql=sql+(" %s " % op)

                if operator=="eq":
                    operator="="
                elif operator=="neq":
                    operator="<>"
                elif operator=="geq":
                    operator=">="
                elif operator=="leq":
                    operator="<="

                if operator == "null":
                    sql=sql+field+" IS NULL"
                elif operator == "notnull":
                    sql=sql+field+" IS NOT NULL"
                elif operator == "lastXhours":
                    sql=f"{sql}{field}>=DATE_SUB(NOW(), INTERVAL %s hour)"
                    self._sql_parameters_where.append(value)
                elif operator == "lastXminutes":
                    sql=f"{sql}{field}>=DATE_SUB(NOW(), INTERVAL %s minute)"
                    self._sql_parameters_where.append(value)
                elif operator == "lastXdays":
                    sql=f"{sql}{field}>=DATE_SUB(NOW(), INTERVAL %s day)"
                    self._sql_parameters_where.append(value)
                elif operator == "lastXmonth":
                    sql=f"{sql}{field}>=DATE_SUB(NOW(), INTERVAL %s month)"
                    self._sql_parameters_where.append(value)
                elif operator == "lastXyears":
                    sql=f"{sql}{field}>=DATE_SUB(NOW(), INTERVAL %s year)"
                    self._sql_parameters_where.append(value)
                elif operator == "olderThenXMinutes":
                    sql=f"{sql}DATE_ADD({field}, INTERVAL %s minute)<NOW()"
                    self._sql_parameters_where.append(value)
                elif operator == "olderThenXHours":
                    sql=f"{sql}DATE_ADD({field}, INTERVAL %s hour)<NOW()"
                    self._sql_parameters_where.append(value)
                elif operator == "=":
                    sql=f"{sql}{field}=%s"
                    self._sql_parameters_where.append(value)
                elif operator == ">=":
                    sql=f"{sql}{field}>=%s"
                    self._sql_parameters_where.append(value)
                elif operator == "<=":
                    sql=f"{sql}{field}<=%s"
                    self._sql_parameters_where.append(value)
                elif operator == "<>":
                    sql=f"{sql}{field}<>%s"
                    self._sql_parameters_where.append(value)
                elif operator == "like":
                    sql=f"{sql}{field} like %s"
                    self._sql_parameters_where.append(value)
                elif operator == "startsWith":
                    sql=f"{sql}{field} like %s"
                    self._sql_parameters_where.append(f"{value}%")
                elif operator == "endsWith":
                    sql=f"{sql}{field} like %s"
                    self._sql_parameters_where.append(f"%{value}")
                elif operator == "contains":
                    sql=f"{sql}{field} like %s"
                    self._sql_parameters_where.append(f"%{value}%")
                else:
                    raise OperatorNotAllowedInFetchXml(operator)
                    #sql=sql+field+" "+operator+" %s"
                    #self._sql_parameters_where.append(value)

        for item in node:
            if item.tag=="filter":
                # in case of sub filter condition
                if 'type' in item.attrib:
                    op=self._validate_keyword(item.attrib['type'], _FILTER_TYPES, "filter type")
                else:
                    op="AND"

                if not sql=="":
                    sql=sql+(" %s " % parent_op)

                sql=sql+self._build_where(item, op)

        #ToDo: test this call:
        # moved to get_sql
        #sql=self._get_record_permission_clause(sql)
        return "("+sql+")"

    #
    # table is the sql table name, its api_table alias can differ (e.g. alias
    # log_data_exchange_fields for table meta_data_exchange_fields): read the
    # metadata by the id of the api_table row.
    #
    def _append_alias(self, table, alias, table_id, api_alias=None):
        if alias==None or alias=="":
            alias=table

        meta=read_table_meta(self._context, table_id=table_id)
        self._table_aliases[alias]={"name": table, "alias": alias, "meta": meta}

        # without an own sql alias the table may also be referenced by its api alias
        if alias==table and api_alias not in (None, table):
            self._api_alias_map[api_alias]=table

    #
    # The sql alias for a table reference in the query: the api alias
    # (api_table.alias) of a table without an own sql alias becomes the table name.
    #
    def _sql_alias(self, alias):
        if alias in self._table_aliases:
            return alias
        return self._api_alias_map.get(alias, alias)

    def _validate_table_alias(self, context, table_alias):
        connection=context.get_connection()
        table_name=""
        table_id=0

        sql=f"""
        SELECT id, table_name FROM api_table
        WHERE alias=%s;
        """
        params=(table_alias)
        cur=connection.cursor()
        cur.execute(sql,params)

        row=cur.fetchone()
        cur.fetchall()
        if row==None:
            cur.close()
            raise TableMetaDataNotFound(f"Table not found for alias: {table_alias}")

        table_name=row['table_name']
        table_id=row['id']

        cur.close()

        return (table_name, table_id)

    def _validate_field_permission(self, context, mode, table_alias, field_name):
        connection=context.get_connection()

        if not table_alias in self._table_aliases:
            raise TableAliasNotFoundInFetchXml(f"{table_alias}")

        table_name=self._table_aliases[table_alias]['name']

        sql=f"""
        SELECT t.table_name, f.type_id,f.name
        FROM api_table_field f
        INNER JOIN api_table t ON f.table_id=t.id
        WHERE t.table_name=%s AND f.name=%s;
        """

        params=(table_name , field_name)
        cur=connection.cursor()
        cur.execute(sql, params)

        row=cur.fetchone()
        cur.fetchall()

        if row==None:
            cur.close()
            raise FieldNotFoundInMetaData(f"Table: {table_name} on field: {field_name}")

        cur.close()

        return True
