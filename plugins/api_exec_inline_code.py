def config():
      return {"raise_exception": True}

#
# Runs api_event_handler.inline_code. The code sees params, context
# (the context proxy), plugin_context and api, like a plugin of the new form.
#
def execute(context, plugin_context, params, api):
    code=plugin_context['inline_code']

    globals = {'xxx__builtins__' : None, 'params': params}

    locals = {'print': print,
            'dir': dir,
            'context': context,
            'plugin_context': plugin_context,
            'api': api}

    exec(code, globals, locals)
