"""
What happens when code in the node tries to call a service. It cannot.

The sandbox blocks sockets and DNS, so requests and urllib3 reach nothing. The fix is
not in the code: call the service from a connector action in a step before or after this
one, and pass the result in as an input.

Run it:  python noderunner.py nodes/reaches_out.py --input url=https://example.com
"""

import urllib.request


def main(inputs):
    url = (inputs.get("url") or "").strip()
    with urllib.request.urlopen(url, timeout=5) as response:   # blocked in the sandbox
        return {"status": response.status}
