#
# Deletes entries of api_process_log older than one hour, whatever their status
# (timer $timer_every_ten_minutes). Kept: jobs still waiting in the queue
# (status_id 0 with run_async -1), the timer service would never run them.
#
def execute(context, plugin_context, params, api):
    xml=f"""
    <restapi type="delete">
        <table name="api_process_log"/>
        <filter type="AND">
            <condition field="created_on" operator="olderThenXHours" value="1"/>
            <filter type="OR">
                <condition field="status_id" operator="neq" value="0"/>
                <condition field="run_async" operator="neq" value="-1"/>
            </filter>
        </filter>
    </restapi>
    """
    api.db.fetchxml(xml)
