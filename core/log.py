import logging
import os
import sys

_DEFAULT_LEVEL='ERROR'

class _CurrentStderrHandler(logging.StreamHandler):
    """
    Writes to the sys.stderr that is current at the time of the log call,
    not to the one at import time. So redirections of sys.stderr
    (e.g. unittest -b/--buffer) also catch the log output.
    """
    def __init__(self):
        super().__init__(sys.stderr)

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, value):
        pass

def _level_from_env():
    level=os.environ.get('RESTAPI_LOG_LEVEL', _DEFAULT_LEVEL).strip().upper()
    if isinstance(logging.getLevelName(level), int):
        return level
    return _DEFAULT_LEVEL

def create_logger(name):
    # basicConfig only acts once, as long as the root logger has no handler
    logging.basicConfig(level=_level_from_env(), handlers=[_CurrentStderrHandler()],
        format='%(asctime)s %(name)s %(levelname)s:%(module)s - %(message)s')
    return logging.getLogger(name)
