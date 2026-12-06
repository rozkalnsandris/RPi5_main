# GoatCounter SIMPLE — local Settings access (#1594, #1596)

SOURCE CONTRACT; source merge is not a LIVE authorization. Preserve the existing
GoatCounter service, database, site identity, private API and public count path.
No new analytics collector.

The owner selected plain HTTP for the dedicated household LAN IP listener in
#1596, accepting that credentials and session cookies travel unencrypted within
that network. UFW restricts access but does not encrypt traffic. This is a
narrow exception for this listener only, not for public, guest, WAN, tunnel
or other ADMIN services. HTTPS remains the renderer default.

One dedicated Nginx instance binds only the selected household IPv4 address at
port 9195. It permits only the verified household CIDR (/24 through /30,
RFC1918), requires the exact IP Host header, and forwards the native UI to
127.0.0.1:9194 with the existing private site Host. It rewrites matching
private-host redirects and cookie Domain for the IP. It does not authenticate
or bypass native GoatCounter login or CSRF checks. Count routes and /api paths
are denied after Nginx URI normalization. API Authorization and client-supplied
forwarding headers are removed; the forwarded scheme is the actual listener
scheme. The proxy does not strip Secure cookie flags. No access log; no
upstream retry. The native account retains its existing administrative abilities.

## Minimal rollout prerequisite and boundary

Render with scripts/ausmalwiese_goatcounter_lan_proxy_v1.py using --lan-ip,
--household-cidr and, only for this approved replacement, --lan-http.
Do not commit generated configuration or local network coordinates. The renderer
does not install or start anything. HTTP mode requires no certificates, new
packages, trust-store changes or certificate mounts. HTTPS mode retains its IP
SAN certificate and trusted-client-chain requirement.

The authorized replacement must target only the existing dedicated container,
its generated configuration, and the same approved LAN address and port.
Reuse the existing pinned Nginx image and existing interface-specific UFW
rule; do not broaden or duplicate the rule. Use a dedicated unprivileged,
host-network instance with a read-only filesystem, private temporary storage,
fixed config, dropped capabilities, and no unrelated mounts or credentials.
Do not attach this config to the public site container. Leave old TLS files
untouched; they are unused by HTTP mode.

Before an exact owner-authorized deployment, check the selected interface,
CIDR, address, exact existing listener/container, backend loopback bind,
absence of WAN forwards or public tunnel routes, and existing firewall policy.
Validate nginx -t in the intended constrained runtime before starting the new
listener. Do not restart GoatCounter or change its database, site name,
collector or API credentials. Do not change the existing ADMIN ingress policy.
Any failure after the first mutation requires STOP without retry, rollback or
cleanup unless explicitly authorized.

Verify HTTP connectivity from the actual household client, native unauthenticated
login challenge, owner-performed authenticated Settings navigation, correct
cookie/redirect and asset behavior, and deny checks for /count and /api.
No production setting-save test without separate settings authority. Verify the
original backend/collector and public browsing remain unaffected. Native
GoatCounter v2.7.0 login and settings-save compatibility remains unproven; do not
infer it from the synthetic backend fixture. Never weaken authentication,
bypass CSRF or open the listener to other networks to make a test pass.

## Tests

python3 tests/test-ausmalwiese-goatcounter-lan-proxy-v1.py

Four always-run config tests and two real Nginx fixtures with an in-memory
synthetic HTTP backend (not a GoatCounter binary). The real fixtures are
optional only when Nginx or OpenSSL are unavailable; they must pass in a
disconnected suitable environment before any rollout. They exercise explicit
HTTP and default TLS, exact Host, actual forwarded scheme, redirects, cookie
jar, synthetic login/settings and CSRF semantics, assets, header stripping,
encoded count/API paths and denial outside the allowed source network.
No production access.

References:
- https://nginx.org/en/docs/http/ngx_http_proxy_module.html
- https://github.com/arp242/goatcounter/blob/v2.7.0/handlers/user.go
- https://github.com/arp242/goatcounter/blob/v2.7.0/handlers/settings.go
- https://github.com/arp242/zhttp/tree/9a43cabb6d05/auth
