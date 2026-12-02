def execute(context, plugin_context, params, api):
    xml=f"""
    <restapi type="delete">
        <table name="api_process_log"/>
        <filter type="AND">
            <condition field="status_id" value="10"/>
            <condition field="created_on" operator="olderThenXHours" value="1"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(xml)
