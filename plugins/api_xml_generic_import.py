#
# Generic XML import (see docs/xml-import.md).
#
# Registered for the upload of /v1.0/import/<format>:
#   publisher=textfileimport2_<format>, event=post, type=before
#
# Reads the uploaded file and fires for every element of the XML the event
#   publisher=<path of the element>, event=<format>, type=before/after
# so the plugins registered for these paths do the actual import.
#

# an invalid file or a failing element plugin (with raise_exception) ends the
# upload with an error instead of an ok
def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})

    if 'file_full_name' not in data or 'format' not in data:
        raise api.errors.BadRequest("missing params: data.file_full_name and data.format are required")

    format=data['format']
    xml=api.file.read_upload(data['file_full_name'], binary=True)

    globals={"format": format, "file_full_name": data['file_full_name']}
    api.xml.read(xml, format, globals=globals)

    api.log.info(f"xml import {format} done: {data['file_full_name']}")
