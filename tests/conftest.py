import os
import tempfile

# ROS-installed pytest plugins on this workstation are not project dependencies.
os.environ.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
# Never let the test suite touch the user's chats, ledger or metrics.
os.environ.setdefault("ACOMPANA_DATA", tempfile.mkdtemp(prefix="acompania-test-"))
