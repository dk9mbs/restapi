def config():
      return {"raise_exception": True}

#
# Runs api_event_handler.inline_code. The code sees params, context
# (the context proxy), plugin_context and api, like a plugin of the new form.
#
# One dictionary for globals and locals: functions defined in the code look up
# names only in globals. With separate dictionaries they would not see api,
# imports or other functions of the same code.
#
def execute(context, plugin_context, params, api):
    scope={'params': params,
            'context': context,
            'plugin_context': plugin_context,
            'api': api}

    exec(plugin_context['inline_code'], scope)
