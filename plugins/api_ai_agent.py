#
# KI-Agent als Aktion api_ai_agent_execute (docs/ai-agent.md, 4.9.0).
# api_event_handler: publisher=api_ai_agent_execute, event=execute, type=before,
# run_async=-1, run_queue=-1 (Warteschlange), run_as_caller=-1 (läuft als Aufrufer).
#
# params['input']={"agent": "<name>", "question": "...", ...}
# params['output']={"answer": "...", "steps": 3, "tokens_in": 5120, "tokens_out": 410}
#
# Starten darf nur der Besitzer des Agenten oder ein Administrator. Der Aufrufer
# bekommt sofort $async mit der process_id und holt das Ergebnis mit
# api_process_get_result ab, dort steht auch der Verlauf (transcript).
# Das Ergebnis des letzten Laufs bleibt außerdem am Agenten stehen (last_status,
# last_answer, last_answer_on, last_process_id), bis zum nächsten Lauf.
#
import api_lib_ai_agent


def config():
    return {"raise_exception": True}


def execute(context, plugin_context, params, api):
    input=params['input'] if isinstance(params['input'], dict) else {}
    agent=api_lib_ai_agent.load_agent(api, input.get('agent'))
    api_lib_ai_agent.check_caller(api, agent, input)

    process_id=plugin_context.get('process_id')
    try:
        run=api_lib_ai_agent.Run(api, agent, input)
        api.log.info(f"agent {agent['name']}: {len(run.tools)} tools, context {run.transcript['context_files']}")
        answer=api_lib_ai_agent.run_steps(api, run)
    except Exception as err:
        _save_error(api, agent, process_id, err)
        raise

    api_lib_ai_agent.save_result(api, agent, process_id, "done", answer)
    params['output'].update({"answer": answer, "steps": run.steps,
        "tokens_in": run.tokens_in, "tokens_out": run.tokens_out})


#
# A failed run rolls back its transaction. The error goes to api_ai_agent anyway:
# written and committed before the exception goes on, so last_answer does not keep
# the answer of an older run. Tool calls of the run that wrote data are committed
# with it, as they would be one by one over MCP.
#
def _save_error(api, agent, process_id, err):
    try:
        api_lib_ai_agent.save_result(api, agent, process_id, "error", str(err))
        api.db.commit()
    except Exception as save_err:
        api.log.warning(f"agent {agent['name']}: result not saved: {save_err}")
