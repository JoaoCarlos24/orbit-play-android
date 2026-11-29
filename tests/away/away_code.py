"""On the console: press Get a code on the helper's page and print the away code."""
import http.client, re
connection = http.client.HTTPConnection('127.0.0.1', 34179, timeout=60)
connection.request('POST', '/away-code', headers={'Host': '127.0.0.1:34179', 'Origin': 'http://127.0.0.1:34179', 'Content-Length': '0'})
page = connection.getresponse().read().decode()
match = re.search(r"class='code away-code'>([A-Z0-9-]+)<", page)
if not match:
    raise SystemExit('no away code on the page: ' + re.sub(r'<[^>]+>', ' ', page)[-400:])
print(match.group(1))
