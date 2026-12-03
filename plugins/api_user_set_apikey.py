import secrets

def execute(context, plugin_context, params, api):
    # 32 Byte aus dem kryptografischen Zufallsgenerator (64 Hex-Zeichen)
    params['data']['id']={}
    params['data']['id']['value']=secrets.token_hex(32)
