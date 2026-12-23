import json
import pymysql.cursors
from flask import Flask, Blueprint
from flask_restx import Resource, Api, reqparse
from flaskext.mysql import MySQL
from pymysql.cursors import DictCursor
from werkzeug.middleware.proxy_fix import ProxyFix
import uuid

from core.context import Context
from config import CONFIG
from core.log import create_logger
from core.exceptions import ConfigNotValid
from core.session_key import read_session_key

logger=create_logger(__name__)

class CustomFlask(Flask):

    def add_url_rule(self, rule, endpoint=None, view_func=None, **options):
        if rule=='/' and endpoint.endswith('root'):
            #logger.info(f"Rule {rule} for endpoint {endpoint} not accepted!")
            return

        #logger.info(f"Add rule {rule} for endpoint {endpoint}")
        return super(CustomFlask, self).add_url_rule(rule, endpoint, view_func, **options)


class AppInfo:
    _app=None
    _api=None
    _content_api=None
    _ui_api=None
    _mysql=None
    _current_config={}

    @classmethod
    def init(cls,name,config):
        cls._current_config=config
        cls._app=CustomFlask(name)
        # behind apache: use X-Forwarded-Proto for absolute urls (redirects stay on https)
        cls._app.wsgi_app=ProxyFix(cls._app.wsgi_app, x_for=0, x_proto=1, x_host=0)
        cls._app.config['MYSQL_DATABASE_USER'] = config['mysql']['user']
        cls._app.config['MYSQL_DATABASE_PASSWORD'] = config['mysql']['password']
        cls._app.config['MYSQL_DATABASE_DB'] = config['mysql']['database']
        cls._app.config['MYSQL_DATABASE_HOST'] = config['mysql']['host']
        cls._app.config['MYSQL_DATABASE_PORT'] = 3306
        cls._app.config['RESTAPI_PORT']=5000
        cls._app.config['RESTAPI_HOST']="127.0.0.1"
        cls._app.config['RESTAPI_PLUGIN_ROOT']=config['plugin']['root']
        if 'server' in config:
            if 'port' in config['server']:
                cls._app.config['RESTAPI_PORT'] = config['server']['port']
            if 'host' in config['server']:
                cls._app.config['RESTAPI_HOST'] = config['server']['host']

        cls._app.secret_key=read_session_key(config)
        # 404 answers without the list of similar urls (flask-restx default)
        cls._app.config['ERROR_404_HELP']=False

        # start of building api
        bp_api=Blueprint('api', __name__)
        bp_ui=Blueprint('ui', __name__)
        bp_portal=Blueprint('portal',__name__)
        bp_solution=Blueprint('solution',__name__)

        cls._api=Api(bp_api, doc='/swagger/')
        cls._ui_api=Api(bp_ui, doc='/swagger/')
        cls._portal_api=Api(bp_portal, doc='/swagger/')
        cls._solution_api=Api(bp_solution, doc='/swagger/')

        cls._app.register_blueprint(bp_api, url_prefix='/api')
        cls._app.register_blueprint(bp_ui, url_prefix='/ui')
        cls._app.register_blueprint(bp_portal)
        cls._app.register_blueprint(bp_solution)

        # buid api
        cls._mysql=MySQL(cls._app ,cursorclass=DictCursor)
        cls._mysql.connect()

    @classmethod
    def set_current_config(cls,section,key,value):
        cls._current_config[section][key]=value

    @classmethod
    def get_current_config(cls, section=None, key=None, default=None, exception=False):
        if section==None:
            return cls._current_config
        else:
            if section in cls._current_config:
                if key in cls._current_config[section]:
                    return cls._current_config[section][key]

            if exception==True:
                raise ConfigNotValid(f"key {key} not found in section {section}")
            else:
                return default

    @classmethod
    def create_connection(cls, database_id=1):
        cnn=None
        if database_id==0:
            cnn=cls._mysql.connect()
        elif database_id==1:
            cnn=pymysql.connect(host=cls._app.config['MYSQL_DATABASE_HOST'],
                        user=cls._app.config['MYSQL_DATABASE_USER'],
                        password=cls._app.config['MYSQL_DATABASE_PASSWORD'],
                        database=cls._app.config['MYSQL_DATABASE_DB'],
                        charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor)
        return cnn

    @classmethod
    def get_server_port(cls):
        return int(cls._app.config['RESTAPI_PORT'])

    @classmethod
    def get_server_host(cls):
        return cls._app.config['RESTAPI_HOST']

    @classmethod
    def get_plugin_root(cls):
        return cls._app.config['RESTAPI_PLUGIN_ROOT']

    @classmethod
    def get_app(cls):
        return cls._app

    @classmethod
    def get_api(cls, name="api"):
        if name=="api":
            return cls._api
        elif name=="portal":
            return cls._portal_api
        elif name=="ui":
            return cls._ui_api
        elif name=="solution":
            return cls._solution_api
        else:
            logger.info(f"{name} is not a valid api name!")

    @classmethod
    def get_mysql(cls):
        return cls._mysql

    """
    Return the open connection of the context or None.
    """
    @classmethod
    def _open_context_connection(cls, context):
        connection=context.get_connection()
        if connection==None or not connection.open:
            return None
        return connection

    """
    Create a context object after start_session.
    connection: optional open connection (e.g. from login()). It becomes
    the connection of the context and must not be closed by the caller.
    """
    @classmethod
    def create_context(cls, session_id, auto_logoff=False, auto_commit=False, connection=None):
        if connection==None:
            connection=cls.create_connection()

        try:
            sql=f"""
            SELECT * FROM api_session WHERE id=%s AND disabled=0
            """
            cursor=connection.cursor()
            cursor.execute(sql, [session_id])
            rest_session=cursor.fetchone()
            cursor.fetchall()

            if rest_session==None:
                raise NameError(f'Session not exists {session_id}')


            sql=f"""
            SELECT id, username from api_user WHERE id=%s
            """
            cursor.execute(sql, [rest_session['user_id']])
            system_user=cursor.fetchone()
            cursor.fetchall()

            # end the read transaction, so the request sees current data
            connection.commit()
        except Exception:
            connection.close()
            raise

        session_values=json.loads(rest_session['session_values'].replace("'", '"'))
        if not 'saved_args' in session_values:
            session_values['saved_args']={}

        ctx=Context()
        ctx.set_connection(connection)
        ctx.set_session_values(session_values)
        ctx.set_userinfo({"user_id": system_user['id'], "username": system_user['username']})
        ctx.set_session_id(session_id)
        ctx.set_auto_logoff(auto_logoff)
        ctx.set_auto_commit(auto_commit)

        return ctx

    """
    Save the session status status and commit the database connection via context.close()
    """
    @classmethod
    def save_context(cls, context, close_context=True):

        sql=f"""
        UPDATE api_session set session_values=%s,last_access_on=now() WHERE id=%s
        """

        connection=cls._open_context_connection(context)
        if connection==None:
            connection=cls.create_connection()
            cursor=connection.cursor()
            cursor.execute(sql, [str(context.get_session_values()), context.get_session_id()])
            connection.commit()
            connection.close()
        else:
            cursor=connection.cursor()
            cursor.execute(sql, [str(context.get_session_values()), context.get_session_id()])
            cursor.close()

        if close_context:
            context.close()
        else:
            context.commit()

    """
    Return the guest credentials
    """
    @classmethod
    def guest_credentials(cls, connection=None):
        return cls._get_user_credentials('guest', connection)

    """
    Return the system credentials
    """
    @classmethod
    def system_credentials(cls, connection=None):
        return cls._get_user_credentials('system', connection)

    #
    # Credentials of the user with the given id (e.g. run_as_user_id of a
    # MQTT broker in msgservice), None if there is no such user.
    #
    @classmethod
    def user_credentials_by_id(cls, user_id, connection=None):
        sql="""
        SELECT * FROM api_user WHERE id=%s;
        """
        return cls._fetch_one(sql, (user_id,), connection)

    @classmethod
    def user_credentials_by_apikey(cls, apikey, connection=None):
        return cls._get_user_credentials_by_apikey(apikey, connection)

    @classmethod
    def _get_user_credentials(cls, username, connection=None):
        sql="""
        SELECT * FROM api_user WHERE username=%s;
        """
        return cls._fetch_one(sql, (username,), connection)

    @classmethod
    def _get_user_credentials_by_apikey(cls, apikey, connection=None):
        sql="""
        SELECT u.*
        FROM api_user u
        INNER JOIN api_user_apikey a ON a.user_id=u.id
        WHERE a.id=%s AND a.disabled=0;
        """
        return cls._fetch_one(sql, (apikey,), connection)

    """
    Execute a select and return the first row.
    Uses the given connection or opens (and closes) an own one.
    """
    @classmethod
    def _fetch_one(cls, sql, params, connection=None):
        own_connection=connection==None
        if own_connection:
            connection=cls.create_connection()

        try:
            cursor=connection.cursor()
            cursor.execute(sql, params)
            row=cursor.fetchone()
            cursor.fetchall()
            cursor.close()
        finally:
            if own_connection:
                connection.close()

        return row


    """
    Log useron and create a valid session id
    in case of wrong username or password returns None
    connection: optional open connection. It is committed but not closed.
    """
    @classmethod
    def login(cls, username, password, connection=None):
        cls.__username=None

        own_connection=connection==None
        if own_connection:
            connection=cls.create_connection()

        try:
            sql=f"""
                SELECT * FROM api_user WHERE username=%s AND password=%s AND disabled=0
            """
            cursor=connection.cursor()
            cursor.execute(sql, (username, password))
            system_user=cursor.fetchone()
            cursor.fetchall()
            if system_user==None:
                return None

            # create a server session
            session_id=str(uuid.uuid4())
            session_values={}

            sql=f"""
                INSERT INTO api_session set id=%s,session_values=%s,user_id=%s
            """

            cursor=connection.cursor()
            cursor.execute(sql, [session_id, str(session_values), system_user['id']])
            cls.__username=username
            connection.commit()
        finally:
            if own_connection:
                connection.close()

        return session_id


    """
    Delete the session. Uses the connection of the context as long as it is open,
    otherwise an own connection.
    """
    @classmethod
    def logoff(cls, context):
        sql=f"""
        DELETE FROM api_session WHERE id=%s
        """
        connection=cls._open_context_connection(context)
        own_connection=connection==None
        if own_connection:
            connection=cls.create_connection()

        try:
            cursor=connection.cursor()
            cursor.execute(sql,[context.get_session_id()])
            cursor.close()

            cls.__username=None

            connection.commit()
        finally:
            if own_connection:
                connection.close()
