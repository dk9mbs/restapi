from core.exceptions import PluginApiMisuse

class Context:
    def __init__(self):
        self.__session_id=None
        self.__connection=None
        self.__userinfo=None
        self.__session_values=None
        self._auto_logoff=False
        self.__args={}
        self.__userdata={}
        self.__auto_commit=False

    def __del__(self):
        pass

    def get_last_inserted_id(self):
        return self.get_connection().insert_id()

    def get_auto_commit(self):
        return self.__auto_commit

    def set_auto_commit(self,value):
        self.__auto_commit=value

    def set_userdata(self, key, data):
        self.__userdata[key]=data

    def get_userdata(self, key, default=None):
        if not key in self.__userdata:
            return default

        return self.__userdata[key]


    def set_arg(self, name, value):
        self.__args[name]=value

    def get_arg(self, name, default=""):
        if name in self.__args:
            return self.__args[name]
        else:
            return default

    def get_args(self):
        return self.__args

    def get_username(self):
        if self.__userinfo==None:
            raise NameError('there is no userinfo object in this context!')
        if not 'username' in self.__userinfo:
            raise NameError('missing attribute username in userinfo in this context')

        return self.__userinfo['username']

    def get_user_id(self):
        if self.__userinfo==None:
            raise NameError('there is no userinfo object in this context!')
        if not 'user_id' in self.__userinfo:
            raise NameError('missing attribute user_id in userinfo in this context')

        return self.__userinfo['user_id']

    def get_auto_logoff(self):
        return self._auto_logoff

    def set_auto_logoff(self, value):
        self._auto_logoff=value

    def get_connection(self, database_id=0):
        return self.__connection

    def get_userinfo(self):
        return self.__userinfo

    def get_session_values(self):
        return self.__session_values

    def get_session_value(self, name, default=None):
        if name in self.__session_values:
            return self.__session_values[name]

        return default

    def set_session_value(self, name, value):
        self.__session_values[name]=value

    def get_session_id(self):
        return self.__session_id

    def set_connection(self, connection, database_id=0):
        self.__connection=connection

    def set_userinfo(self, userinfo):
        self.__userinfo=userinfo

    def set_session_values(self, session_values):
        self.__session_values=session_values

    def set_session_id(self, session_id):
        self.__session_id=session_id

    def commit(self):
        self.__connection.commit()

    """
    Close the context for the moement and commit or rollback the db changes.
    """
    def close(self, rollback=False):
        if not self.__connection==None:
            if rollback==True:
                self.__connection.rollback()
            else:
                self.__connection.commit()
            self.__connection.close()

    def __str__(self):
        return self.__session_id


#
# Context for plugins of the new form (execute with four arguments).
# Only the methods below are available, everything about the database
# connection and the transaction is missing (see docs/plugin-api.md, 6).
#
class ContextProxy:
    __slots__=('_ContextProxy__context',)

    # blocked method -> hint for the message of PluginApiMisuse
    _BLOCKED={
        'get_connection': 'use api.db',
        'set_connection': 'use api.db',
        'commit': 'use api.db.commit()',
        'close': 'the caller closes the context',
        'get_last_inserted_id': 'use Recordset.get_inserted_id() or api.db.insert()',
        'set_auto_commit': 'use api.db.commit()',
        'get_auto_commit': 'use api.db.commit()',
        'set_auto_logoff': 'the caller logs off',
        'get_auto_logoff': 'the caller logs off',
        'set_session_id': 'the session is read only in plugins',
        'set_session_values': 'the session is read only in plugins',
        'set_session_value': 'the session is read only in plugins',
        'set_userinfo': 'the user is read only in plugins',
        'set_arg': 'the request arguments are read only in plugins',
    }

    def __init__(self, context):
        object.__setattr__(self, '_ContextProxy__context', context)

    # only called for names that are not defined in the class
    def __getattr__(self, name):
        if name in ContextProxy._BLOCKED:
            raise PluginApiMisuse(f"{name}() is not available in plugins, {ContextProxy._BLOCKED[name]}")

        raise AttributeError(f"'ContextProxy' object has no attribute '{name}'")

    def __setattr__(self, name, value):
        raise AttributeError("ContextProxy is read only")

    def __repr__(self):
        try:
            username=self.__context.get_username()
        except Exception:
            username=None

        return f"<ContextProxy user={username} session={self.__context.get_session_id()}>"

    def __str__(self):
        return self.__repr__()

    def get_username(self):
        return self.__context.get_username()

    def get_user_id(self):
        return self.__context.get_user_id()

    def get_userinfo(self):
        return self.__context.get_userinfo()

    def get_session_id(self):
        return self.__context.get_session_id()

    def get_session_value(self, name, default=None):
        return self.__context.get_session_value(name, default)

    def get_session_values(self):
        return self.__context.get_session_values()

    def get_arg(self, name, default=""):
        return self.__context.get_arg(name, default)

    def get_args(self):
        return self.__context.get_args()

    def get_userdata(self, key, default=None):
        return self.__context.get_userdata(key, default)

    def set_userdata(self, key, data):
        self.__context.set_userdata(key, data)
