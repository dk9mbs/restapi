#
# Deletes entries of api_process_log older than the hours in api_setting
# core.process_log.keep_hours (default 1), whatever their status
# (timer $timer_every_ten_minutes). Kept: jobs still waiting in the queue
# (status_id 0 with run_async -1), the timer service would never run them.
#
SETTING="core.process_log.keep_hours"
DEFAULT_HOURS=1


def keep_hours(api):
    value=api.setting.get_value(SETTING, str(DEFAULT_HOURS))
    try:
        hours=int(str(value).strip())
    except ValueError:
        hours=0
    if hours<1:
        api.log.warning(f"{SETTING}={value!r} is not a whole number of at least 1, using {DEFAULT_HOURS}")
        hours=DEFAULT_HOURS
    return hours


def execute(context, plugin_context, params, api):
    xml=f"""
    <restapi type="delete">
        <table name="api_process_log"/>
        <filter type="AND">
            <condition field="created_on" operator="olderThenXHours" value="{keep_hours(api)}"/>
            <filter type="OR">
                <condition field="status_id" operator="neq" value="0"/>
                <condition field="run_async" operator="neq" value="-1"/>
            </filter>
        </filter>
    </restapi>
    """
    api.db.fetchxml(xml)
