#!/usr/bin/env python3
"""Render a dedicated LAN Nginx config; no install, certificate or host I/O."""
import argparse
import ipaddress

PORT = 9195
UPSTREAM = "goatcounter.ausmalwiese.invalid"
PRIVATE = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def render(lan_ip: str, household_cidr: str, *, lan_http: bool = False) -> str:
    addr = ipaddress.IPv4Address(lan_ip)
    net = ipaddress.IPv4Network(household_cidr, strict=True)
    if (not any(net.subnet_of(private) for private in PRIVATE)
            or net.prefixlen < 24 or net.prefixlen > 30
            or addr not in net or addr in (net.network_address, net.broadcast_address)):
        raise ValueError("LAN_SCOPE")
    # Plain HTTP is an explicit, owner-accepted LAN-only exception.
    scheme = "http" if lan_http else "https"
    ssl_suffix = "" if lan_http else " ssl"
    tls_config = "" if lan_http else (
        "        ssl_certificate /run/goatcounter-lan/tls.crt;\n"
        "        ssl_certificate_key /run/goatcounter-lan/tls.key;\n"
        "        ssl_protocols TLSv1.2 TLSv1.3;\n"
    )
    # All interpolated values are parsed IPv4 literals, never raw config.
    return f'''# Dedicated LAN-only instance. Not an include in an unrelated public server.
worker_processes 1;
pid /tmp/goatcounter-lan-nginx.pid;
error_log /dev/null crit;
events {{ worker_connections 128; }}
http {{
    access_log off;
    client_body_temp_path /tmp/goatcounter-lan-body;
    proxy_temp_path /tmp/goatcounter-lan-proxy;
    fastcgi_temp_path /tmp/goatcounter-lan-fastcgi;
    uwsgi_temp_path /tmp/goatcounter-lan-uwsgi;
    scgi_temp_path /tmp/goatcounter-lan-scgi;
    server {{
        listen {addr}:{PORT}{ssl_suffix};
        server_name {addr};
{tls_config}        if ($http_host != "{addr}:{PORT}") {{ return 421; }}
        allow {net};
        deny all;
        client_max_body_size 1m;
        # The public count transport and private token API never use this listener.
        location ~* ^/(?:api(?:/|$)|count(?:[./]|$)) {{ return 404; }}
        location / {{
            proxy_pass http://127.0.0.1:9194/;
            proxy_http_version 1.1;
            proxy_set_header Host {UPSTREAM};
            proxy_set_header X-Forwarded-Proto {scheme};
            proxy_set_header Scheme {scheme};
            proxy_set_header Forwarded "";
            proxy_set_header X-Forwarded-Host "";
            proxy_set_header X-Forwarded-For "";
            proxy_set_header X-Real-IP "";
            proxy_set_header CF-Connecting-IP "";
            proxy_set_header Authorization "";
            proxy_set_header Connection "";
            proxy_redirect ~^https?://goatcounter\\.ausmalwiese\\.invalid(?::9194)?(/.*)$ {scheme}://{addr}:{PORT}$1;
            proxy_cookie_domain {UPSTREAM} {addr};
            proxy_connect_timeout 3s;
            proxy_read_timeout 30s;
            proxy_send_timeout 30s;
            proxy_next_upstream off;
            proxy_buffering off;
            proxy_request_buffering off;
        }}
    }}
}}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan-ip", required=True)
    parser.add_argument("--household-cidr", required=True)
    parser.add_argument("--lan-http", action="store_true", help="explicit owner-approved unencrypted LAN-only access")
    args = parser.parse_args()
    try:
        print(render(args.lan_ip, args.household_cidr, lan_http=args.lan_http), end="")
    except ValueError:
        parser.error("LAN_SCOPE")


if __name__ == "__main__":
    main()
