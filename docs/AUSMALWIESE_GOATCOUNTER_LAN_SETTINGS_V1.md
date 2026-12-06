# GoatCounter SIMPLE — local Settings access (#1594)

SOURCE ONLY; not installed, not an authorization to expose a port or change a
setting. Preserve the existing GoatCounter service, database, site identity,
private API and public count path. No new analytics collector.

One dedicated Nginx instance, using an already approved maintained Nginx
runtime if possible, binds only the selected household IPv4 address at port
9195. It permits only the verified household CIDR (/24 through /30, RFC1918),
requires the exact IP Host header, uses HTTPS, and forwards the native UI to
127.0.0.1:9194 with the existing private site Host. It rewrites matching
private-host redirects and cookie Domain for the IP; it does not authenticate
or bypass the native GoatCounter login. The backend remains loopback-only.
Count routes and /api paths are denied after Nginx URI normalization. API
Authorization and client-supplied forwarding headers are removed. Native
cookies, Origin/Referer, form bodies and CSRF checks remain with the backend.
No access log; no upstream retry. The native account retains its existing
administrative abilities; the proxy is not a read-only settings viewer.

## Minimal rollout prerequisite and boundary

Use the approved LAN address and CIDR only as runtime input to
scripts/ausmalwiese_goatcounter_lan_proxy_v1.py. Do not commit generated
configuration or local network coordinates. The renderer does not install or
start anything. A dedicated unprivileged instance must have private temporary
storage (not shared host /tmp), a fixed trusted config, read-only certificate
mount and no unrelated mounts or credentials. If reusing an existing Nginx
container image, review exact image provenance and a dedicated host-network
instance so the upstream loopback and source IP ACL are real; do not attach
this config to the public site container or expose any other listener.
Confirm availability without reading private configuration or keys. No host
Nginx/Caddy service was active in the preceding read-only observation; the
exact reusable runtime has not been verified. No new packages are implied.

HTTPS needs a certificate with the actual IP SAN, a private key protected
locally, and a chain trusted by the owner's client. An existing approved
certificate/CA may be reused only if applicable; otherwise a local CA and
client trust enrollment require separate authorization. Never disable
certificate verification or send login credentials over plain HTTP. Use
runtime-only /run/goatcounter-lan/tls.crt and tls.key in the dedicated
instance. Certificate provisioning and trust enrollment are outside this PR.

Before an exact owner-authorized deployment, check the selected interface,
CIDR, address, free port, backend bind, absence of WAN forwards or public
tunnel routes and applicable firewall policy. Do not change the existing
ADMIN ingress policy. Validate nginx -t in the intended constrained runtime
before starting the new listener. Do not restart GoatCounter or change
its database, site name, collector or API credentials.

Before declaring the feature operational, require successful TLS validation
from the actual household browser, native unauthenticated login challenge,
owner-performed authenticated Settings navigation, correct cookie/redirect
and asset behavior, and deny checks for /count and /api. No production
setting-save test without separate settings authority. Verify the original
backend/collector and public browsing remain unaffected. The actual native
GoatCounter v2.7.0 login and settings-save compatibility remains unproven;
do not infer it from the synthetic backend fixture. If hostname/cookie/CSRF
compatibility or certificate trust cannot be established, STOP without
weakening authentication or opening the port to other networks.

## Tests

python3 tests/test-ausmalwiese-goatcounter-lan-proxy-v1.py

Three always-run config tests and one real Nginx/OpenSSL fixture with an
in-memory synthetic HTTP backend (not a GoatCounter binary). The real fixture
is optional only when Nginx or OpenSSL are unavailable; it must pass in a
disconnected suitable environment before any rollout. It tests TLS/IP SAN
verification, exact Host, redirects, cookie jar, synthetic login/settings
and CSRF semantics, assets, header stripping, encoded count/API paths and
denial outside the allowed source network. No production access.

References:
- https://nginx.org/en/docs/http/ngx_http_proxy_module.html
- https://github.com/arp242/goatcounter/blob/v2.7.0/handlers/user.go
- https://github.com/arp242/goatcounter/blob/v2.7.0/handlers/settings.go
