"""
Key for the session cookies (core/session_key.py) and redirects behind a proxy.
Needs no database, no config.py and no AppInfo.
"""
import unittest

from flask import Flask, redirect
from werkzeug.middleware.proxy_fix import ProxyFix

from core.exceptions import ConfigNotValid
from core.session_key import read_session_key


class TestSessionKey(unittest.TestCase):
    def test_configured(self):
        config={"server": {"secret_key":"abc"}, "jwt": {"secret":"x"}}
        self.assertEqual(read_session_key(config), "abc")

    def test_derived(self):
        key=read_session_key({"server": {}, "jwt": {"secret":"x"}})
        self.assertEqual(key, read_session_key({"jwt": {"secret":"x"}}))
        self.assertNotEqual(key, read_session_key({"jwt": {"secret":"y"}}))
        self.assertNotEqual(key, "x")
        self.assertEqual(len(key), 64)

    def test_missing(self):
        with self.assertRaises(ConfigNotValid):
            read_session_key({"server": {"secret_key":""}})


class TestProxyRedirect(unittest.TestCase):
    def _location(self, headers):
        app=Flask(__name__)
        app.wsgi_app=ProxyFix(app.wsgi_app, x_for=0, x_proto=1, x_host=0)
        app.add_url_rule('/list', 'list', lambda: redirect('/api/v1.0/view/dummy/default', code=302))
        response=app.test_client().get('/list', headers={"Host":"example.org", **headers})
        return response.headers['Location']

    def test_https(self):
        self.assertFalse(self._location({"X-Forwarded-Proto":"https"}).startswith('http://'))

    def test_without_proxy(self):
        self.assertFalse(self._location({}).startswith('https://'))


if __name__=='__main__':
    unittest.main()
