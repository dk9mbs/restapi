from flaskext.mysql import MySQL
import pymysql.cursors

from config import CONFIG
from core.database import Recordset, CancelledRecordset
from core import log
from core.plugin import Plugin
from core.permission import Permission
from core import log
from core.fetchxmlparser import FetchXmlParser
from core.meta import read_table_meta
from core.audit import AuditLog
from core.exceptions import RestApiNotAllowed
from core.setting import Setting
from core.sql import exec_raw_sql
from core.user_group_tools import UserGroupTools

logger=log.create_logger(__name__)

class DatabaseServices:
    @staticmethod
    def exec(command_builder, context, run_as_system=False, fetch_mode=-1):
        #
        # Validate the permission
        # in case of no permission the check_permission function triggers an errror
        #

        if not run_as_system:
            for table in command_builder.get_tables():
                if not Permission().validate(context, command_builder.get_sql_type(), context.get_username(), table):
                    raise RestApiNotAllowed (f"no permission ({command_builder.get_sql_type()}) for {context.get_username()} on {table}")

        #logger.info(f"Try to read table metadata: {command_builder.get_main_table()}")
        meta=read_table_meta(context, table_name=command_builder.get_main_table())
        id_field_name=meta['id_field_name']
        id_field_type=meta['id_field_type']

        if command_builder.get_sql_type().upper()=='UPDATE':
            if meta['enable_audit_log']!=0:
                sql, paras=command_builder.get_select()
                cursor=context.get_connection().cursor()
                cursor.execute(sql, paras)
                rsold=Recordset(cursor)
                rsold.read(0)

                if rsold.get_result()!=None:
                    for rec in rsold.get_result():
                        id=rec[id_field_name]
                        for k,v in rec.items():
                            if k in command_builder.get_sql_fields():
                                value=command_builder.get_sql_fields()[k]['value']
                                old_value=v
                                command_builder.get_sql_fields()[k]['old_value']=old_value
                                AuditLog.log(context,command_builder.get_sql_type(),id,command_builder.get_main_table(),k,old_value,value)

        params={"data": command_builder.get_sql_fields()}
        handler=Plugin(context, command_builder.get_main_alias(),command_builder.get_sql_type())

        # primary keys of the records the update or delete matches, only if plugins are registered
        if command_builder.get_sql_type().upper() in ('UPDATE','DELETE') and handler.has_plugins():
            DatabaseServices._set_affected_record_ids(command_builder, context, id_field_name, params)

            # old values without audit log: only if the update changes exactly one record
            if command_builder.get_sql_type().upper()=='UPDATE' and meta['enable_audit_log']==0:
                DatabaseServices._set_old_values(command_builder, context, id_field_name, params)

        cancelled=handler.execute('before', params)

        # a sync before plugin can drop insert, update and delete silently
        if cancelled and command_builder.get_sql_type().upper() in ('INSERT','UPDATE','DELETE'):
            logger.debug(f"{command_builder.get_sql_type()} on {command_builder.get_main_table()} cancelled by plugin")

            if command_builder.get_auto_commit()==1 or command_builder.get_auto_commit()==True:
                context.commit()
            elif  context.get_auto_commit()==1 or context.get_auto_commit()==True:
                context.commit()

            rs=CancelledRecordset()
            if fetch_mode != -1:
                rs.read(fetch_mode)

            return rs

        sql, paras =command_builder.get_sql()

        if int(Setting.get_value(context, "core.debug.level", 0))==0:
            tmp=sql
            for item in paras:
                tmp=tmp.replace("%s", f"'{item}'", 1)
            logger.info(tmp)

        # start
        row_count=0
        if command_builder.get_sql_type().upper()== "SELECT":
            sql_count, paras_count =command_builder.get_sql(True)
            #12.03.2026 in core Function ausgelagert
            #cursor=context.get_connection().cursor()
            #cursor.execute(sql_count, paras_count)
            #rows=cursor.fetchall()
            rows=exec_raw_sql(context, sql_count, paras_count, 0, False)
            #End 12.03.2026
            row_count=0
            # exec_raw_sql returns None without rows (e.g. grouping without matches)
            if rows!=None and len(rows)==1:
                row_count=rows[0]['cnt']

        # end

        #12.03.2026 in core Funktion ausgelagert
        cursor=context.get_connection().cursor()
        cursor.execute(sql, paras)
        #rs=exec_raw_sql(context, sql, paras, 0, False, True, command_builder.get_page_size(), row_count)
        #End 12.03.2026

        inserted_id=context.get_last_inserted_id()

        if not id_field_name in params['data']:
            params["data"][id_field_name]={}
            params["data"][id_field_name]['value']=inserted_id
            params["data"][id_field_name]['value_old']=None

        if command_builder.get_sql_type().upper()!= "SELECT":
            handler.execute('after', params)

        if command_builder.get_auto_commit()==1 or command_builder.get_auto_commit()==True:
            context.commit()
        elif  context.get_auto_commit()==1 or context.get_auto_commit()==True:
            context.commit()

        #12.03.2026 entfernt
        rs=Recordset(cursor, command_builder.get_page_size(), row_count)
        #12.03.2026 entfernt

        if fetch_mode != -1:
            rs.read(fetch_mode)

        if command_builder.get_sql_type().upper()== "SELECT":
            rs.execute_formatter(context, command_builder.get_columns())
            # execute plugin logic
            params['data']=rs.get_result()
            handler.execute('after', params)
            rs.set_result(params['data'])

        rs.get_columns()
        if command_builder.get_sql_type().upper() == "INSERT":
            if inserted_id==0 or inserted_id==None:
                rs.set_inserted_id(command_builder.get_sql_fields()[id_field_name]['value'])
            else:
                rs.set_inserted_id(inserted_id)
                
            # only in case of activate record permission add anew one
            if meta['enable_record_permission']!=0:
                UserGroupTools.add_record_permission(context, meta['id'], context.get_userinfo()['user_id'] , 
                    rs.get_inserted_id())


        return rs

    #
    # Set params['affected_record_ids'] and params['id_field_name'] for update/delete plugins.
    # More matches than core.plugin.max_affected_record_ids: affected_record_ids=None
    # and affected_record_ids_truncated=True.
    #
    @staticmethod
    def _set_affected_record_ids(command_builder, context, id_field_name, params):
        max_ids=int(Setting.get_value(context, "core.plugin.max_affected_record_ids", 1000))

        sql, paras=command_builder.get_select_ids(id_field_name, max_ids+1)
        if sql==None:
            return

        # exec_raw_sql returns None for no rows
        rows=exec_raw_sql(context, sql, paras, 0, False) or []

        params['id_field_name']=id_field_name
        if len(rows)>max_ids:
            params['affected_record_ids']=None
            params['affected_record_ids_truncated']=True
        else:
            params['affected_record_ids']=[row[id_field_name] for row in rows]

    #
    # Set params['data'][<field>]['old_value'] for update plugins when the update
    # changes exactly one record (params['affected_record_ids'] with one id). With
    # several records there is no old_value: one value per field would be ambiguous.
    # With audit log the old values come from the audit log as before.
    #
    @staticmethod
    def _set_old_values(command_builder, context, id_field_name, params):
        ids=params.get('affected_record_ids')
        if not isinstance(ids, list) or len(ids)!=1:
            return

        sql=command_builder.get_select_record(id_field_name)
        row=exec_raw_sql(context, sql, [ids[0]], 1, False)
        if row==None:
            return

        for name, field in params['data'].items():
            if name in row and isinstance(field, dict):
                field['old_value']=row[name]

    @staticmethod
    def recordset_to_list(context, rs, fields, reverse=False, default_value=0):
        result=dict()

        for field in fields:
            result[field]=[]

        for item in rs.get_result():
            for field in fields:
                result[field].append(item[field])

        for field in fields:
            if DatabaseServices._is_numeric_list(result[field]):
                DatabaseServices._fill_empty_list_items(result[field])


        if reverse==True:
            for field in fields:
                result[field].reverse()

        return result

    @staticmethod
    def _is_numeric_list(list):
        for item in list:
            if not str(item).isnumeric():
                return False

        return True

    @staticmethod
    def _fill_empty_list_items(list, default=0):
        min=None;
        max=None;
        avg=0;

        for item in list:
            if min==None and not item==None:
                min=float(item)
            if max==None and not item==None:
                max=float(item)

            if not item==None and not min==None:
                if float(item)<float(min):
                    min=item

            if not item==None and not max==None:
                if float(item)>float(max):
                    max=item

        if min==None and max==None:
            avg=0
        else:
            avg=float((float(min)+float(max))/2)

        for i in range(len(list)):
            if list[i]==None:
                list[i]=avg

