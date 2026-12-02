def execute(context, plugin_context, params, api):
    xml=f"""
    <restapi type="delete">
        <table name="api_session"/>
        <filter type="AND">
            <condition field="last_access_on" operator="olderThenXHours" value="24"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(xml, run_as_system=True)
