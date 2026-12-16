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
#
import api_lib_ai_agent


def config():
    return {"raise_exception": True}


def execute(context, plugin_context, params, api):
    input=params['input'] if isinstance(params['input'], dict) else {}
    agent=api_lib_ai_agent.load_agent(api, input.get('agent'))
    api_lib_ai_agent.check_caller(api, agent, input)

    run=api_lib_ai_agent.Run(api, agent, input)
    api.log.info(f"agent {agent['name']}: {len(run.tools)} tools, context {run.transcript['context_files']}")
    answer=api_lib_ai_agent.run_steps(api, run)

    params['output'].update({"answer": answer, "steps": run.steps,
        "tokens_in": run.tokens_in, "tokens_out": run.tokens_out})
