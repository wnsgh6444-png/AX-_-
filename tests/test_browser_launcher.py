"""Regression tests for automatic Windows browser launch readiness."""
import io
import json
from unittest.mock import patch
from agent.browser_launcher import LOCAL_URL, open_when_ready


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return io.BytesIO(json.dumps(self.payload).encode('utf-8'))
    def __exit__(self, *args):
        pass


def test_opens_only_after_expected_server_ready():
    payload = {'status': 'ok', 'by_domain': {'lubricants': 24, 'battery': 24}}
    with patch('agent.browser_launcher.urllib.request.urlopen', return_value=FakeResponse(payload)) as get, \
         patch('agent.browser_launcher.webbrowser.open', return_value=True) as opener:
        assert open_when_ready(max_wait_seconds=0.1) is True
        get.assert_called_once_with(LOCAL_URL + '/api/health', timeout=1.0)
        opener.assert_called_once_with(LOCAL_URL, new=2)


def test_does_not_open_other_service_on_port():
    payload = {'status': 'ok', 'by_domain': {'unknown': 1}}
    with patch('agent.browser_launcher.urllib.request.urlopen', return_value=FakeResponse(payload)), \
         patch('agent.browser_launcher.webbrowser.open') as opener, \
         patch('agent.browser_launcher.time.sleep'):
        assert open_when_ready(max_wait_seconds=0.01) is False
        opener.assert_not_called()
