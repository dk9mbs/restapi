#!/bin/bash
#
# Runs the whole test suite.
#
# Default: output (print, logging) of passing tests is discarded (unittest -b),
# a failing test shows its output together with the failure.
#   -v, --verbose   show all output, like before
# Further arguments go to "unittest discover", e.g. -p 'test_permission.py'.
# Log level: RESTAPI_LOG_LEVEL (default ERROR), e.g. RESTAPI_LOG_LEVEL=DEBUG

BUFFER="-b"
ARGS=()
for arg in "$@"; do
    case "$arg" in
        -v|--verbose) BUFFER="" ;;
        *) ARGS+=("$arg") ;;
    esac
done

. ../init.sh

echo "PYTHONPATH: $PYTHONPATH"

cat << EOF > /tmp/plugin_test.py
def execute(context, plugin_context, params):
    print("===== START OF PLUGIN =====")
    print(f"publisher.: {plugin_context['publisher']}")
    print(f"trigger...: {plugin_context['trigger']}")
    print(f"type......: {plugin_context['type']}")
    print(f"cancel....: {plugin_context['cancel']}")
    params['name']="GD77"
    print("===== END OF PLUGIN =====")
EOF



python -m unittest discover -v $BUFFER "${ARGS[@]}"
rc=$?

# The MCP tests need the mcp package and run in their own venv.
# With the restapi venv above they are skipped.
MCPPYTHON=../venv/mcp/bin/python
if [ -x "$MCPPYTHON" ]; then
    "$MCPPYTHON" -m unittest discover -v $BUFFER -p 'test_mcp_docs.py' || rc=1
else
    echo "WARNING: $MCPPYTHON not found, MCP tests not run"
fi

exit $rc
