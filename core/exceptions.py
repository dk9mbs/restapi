class RestApiNotAllowed(Exception):
    pass

class ConfigNotValid(Exception):
    pass

class DataViewNotFound(Exception):
    pass

class TableMetaDataNotFound(Exception):
    pass

class TableAliasNotFoundInFetchXml(Exception):
    pass

class FieldNotFoundInMetaData(Exception):
    pass

class MissingFieldPermisson(Exception):
    pass

class FileNotFoundInDatabase(Exception):
    pass

class UnknownMimeType(Exception):
    pass

class FetchXmlFormat(Exception):
    pass

class SpecialCharsInFetchXml(Exception):
    pass

class MissingArgumentInFetchXml(Exception):
    pass

class OperatorNotAllowedInFetchXml(Exception):
    pass

class OutDataFormatterNotFound(Exception):
    pass

class TypeNotAllowedInFieldList(Exception):
    pass

class WrongFetchMode(Exception):
    pass

class NotAllowedDataClass(Exception):
    pass

class SqlStatementFormat(Exception):
    pass

class IdentifierNotAllowedInSqlStatement(Exception):
    pass

class OperatorNotAllowedInSqlStatement(Exception):
    pass

class FunctionNotAllowedInSqlStatement(Exception):
    pass

class LiteralNotAllowedInJoinCondition(Exception):
    pass

class WrongJwtTokenType(Exception):
    pass

class IdentifierNotAllowedInFetchXml(Exception):
    pass

class RestApiBadRequest(Exception):
    pass

class RestApiNotFound(Exception):
    pass

#
# No plugin (before or after) is registered for the action.
# err.action is the name of the missing action.
#
class ActionNotRegistered(Exception):
    def __init__(self, action):
        super().__init__(f"action not registered: {action}")
        self.action=action

#
# A plugin used something that is not available in plugins
# (e.g. context.get_connection() on the context proxy). A programming error,
# not a permission problem.
#
class PluginApiMisuse(Exception):
    pass

#
# Unknown or disabled MQTT broker profile (api_mqtt_broker), docs/mqtt-relay.md
#
class MqttBrokerNotFound(Exception):
    def __init__(self, broker):
        super().__init__(f"mqtt broker not found or disabled: {broker}")
        self.broker=broker
